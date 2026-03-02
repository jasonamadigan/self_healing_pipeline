# Troubleshooting Guide

## Quick Diagnosis Checklist

Before diving into specific issues, run through this:

```bash
# 1. Are AWS credentials working?
aws sts get-caller-identity

# 2. Is the venv activated?
which python  # Should show ~/projects/project1-self_healing_devops_pipeline/venv/bin/python

# 3. Is boto3 importable?
python -c "import boto3; print('OK')"

# 4. Is Ansible AWS collection installed?
ansible-galaxy collection list | grep amazon.aws

# 5. What's the state of AWS resources?
aws ec2 describe-instances --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
  --query "Reservations[].Instances[].{ID:InstanceId,State:State.Name}"
```

---

## AWS Credential Issues

### Problem: "Unable to locate credentials"

**Symptoms:**
```
botocore.exceptions.NoCredentialsError: Unable to locate credentials
```

**Solutions:**

1. **Run `aws configure`** and enter your access key/secret:
   ```bash
   aws configure
   ```

2. **Check credential file exists:**
   ```bash
   cat ~/.aws/credentials
   # Should show [default] section with aws_access_key_id and aws_secret_access_key
   ```

3. **Check environment variables aren't overriding:**
   ```bash
   env | grep AWS
   # If AWS_ACCESS_KEY_ID is set but wrong, unset it:
   unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
   ```

### Problem: "Access Denied" or "UnauthorizedOperation"

**Symptoms:**
```
botocore.exceptions.ClientError: An error occurred (UnauthorizedOperation)
```

**Solutions:**

1. **Verify IAM permissions** in AWS Console:
   - Go to IAM → Users → ansible-lab-user → Permissions
   - Ensure these policies are attached:
     - AmazonEC2FullAccess
     - AmazonVPCFullAccess
     - CloudWatchLogsFullAccess

2. **Check you're using the right user:**
   ```bash
   aws sts get-caller-identity
   # Arn should end with :user/ansible-lab-user
   ```

3. **Wait 1-2 minutes** after adding policies (IAM propagation delay)

---

## Ansible Issues

### Problem: "couldn't resolve module/action 'amazon.aws.ec2_instance'"

**Symptoms:**
```
ERROR! couldn't resolve module/action 'amazon.aws.ec2_instance'
```

**Solutions:**

1. **Install the collection:**
   ```bash
   ansible-galaxy collection install amazon.aws
   ```

2. **Check it's installed:**
   ```bash
   ansible-galaxy collection list | grep amazon.aws
   # Should show: amazon.aws  X.X.X
   ```

3. **Check ansible.cfg roles_path isn't breaking it:**
   ```bash
   ansible-config dump | grep COLLECTIONS_PATH
   ```

### Problem: "No module named 'boto3'"

**Symptoms:**
```
ModuleNotFoundError: No module named 'boto3'
```

**Solutions:**

1. **Ensure venv is activated:**
   ```bash
   source ~/projects/project1-self_healing_devops_pipeline/venv/bin/activate
   pip install boto3 botocore
   ```

2. **Check Ansible is using the right Python:**
   ```bash
   ansible --version | grep python
   # Should show your venv Python path
   ```

3. **Explicitly set interpreter in ansible.cfg:**
   ```ini
   [defaults]
   interpreter_python = ~/projects/project1-self_healing_devops_pipeline/venv/bin/python
   ```

### Problem: SSH connection timeout to EC2

**Symptoms:**
```
fatal: [X.X.X.X]: UNREACHABLE! => {"msg": "Failed to connect to the host via ssh: ssh: connect to host X.X.X.X port 22: Connection timed out"
```

**Solutions:**

1. **Check instance is running:**
   ```bash
   aws ec2 describe-instances --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
     --query "Reservations[].Instances[].State.Name"
   ```

2. **Check security group allows SSH:**
   ```bash
   aws ec2 describe-security-groups --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
     --query "SecurityGroups[].IpPermissions[?FromPort==\`22\`]"
   ```

3. **Check you have a public IP:**
   ```bash
   aws ec2 describe-instances --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
     --query "Reservations[].Instances[].PublicIpAddress"
   ```

4. **Test SSH manually with verbose:**
   ```bash
   ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key -vvv ubuntu@<IP>
   ```

5. **Check route table has internet gateway:**
   - The subnet needs a route to 0.0.0.0/0 via the IGW

### Problem: "Permission denied (publickey)"

**Symptoms:**
```
Permission denied (publickey).
```

**Solutions:**

1. **Check key file permissions:**
   ```bash
   chmod 600 ~/.ssh/project1-self_healing_devops_pipeline-key
   ```

2. **Verify key exists in AWS:**
   ```bash
   aws ec2 describe-key-pairs --key-names project1-self_healing_devops_pipeline-key
   ```

3. **Verify instance was launched with this key:**
   ```bash
   aws ec2 describe-instances --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
     --query "Reservations[].Instances[].KeyName"
   ```

4. **Check username** (Ubuntu uses `ubuntu`, Amazon Linux uses `ec2-user`):
   ```bash
   ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@<IP>  # For Ubuntu
   ```

---

## VPC / Network Issues

### Problem: "VpcLimitExceeded"

**Symptoms:**
```
VpcLimitExceeded: The maximum number of VPCs has been reached.
```

**Solutions:**

1. **Check existing VPCs:**
   ```bash
   aws ec2 describe-vpcs --query "Vpcs[].{ID:VpcId,CIDR:CidrBlock,Default:IsDefault}"
   ```

2. **Delete unused VPCs** (NOT the default one):
   - Must delete all dependencies first (instances, subnets, IGWs, etc.)

3. **Request limit increase** via AWS Console (Service Quotas)

### Problem: "DependencyViolation" during teardown

**Symptoms:**
```
DependencyViolation: The vpc 'vpc-xxx' has dependencies and cannot be deleted.
```

**Solutions:**

Delete in this order:
```bash
# 1. Terminate EC2 instances
aws ec2 terminate-instances --instance-ids <ID>

# 2. Wait for termination
aws ec2 wait instance-terminated --instance-ids <ID>

# 3. Delete security groups (not the default one)
aws ec2 delete-security-group --group-id <SG_ID>

# 4. Delete subnets
aws ec2 delete-subnet --subnet-id <SUBNET_ID>

# 5. Detach and delete internet gateway
aws ec2 detach-internet-gateway --internet-gateway-id <IGW_ID> --vpc-id <VPC_ID>
aws ec2 delete-internet-gateway --internet-gateway-id <IGW_ID>

# 6. Delete route tables (not the main one)
aws ec2 delete-route-table --route-table-id <RT_ID>

# 7. Finally delete VPC
aws ec2 delete-vpc --vpc-id <VPC_ID>
```

### Problem: Instance has no public IP

**Solutions:**

1. **Check subnet has auto-assign public IP:**
   ```bash
   aws ec2 describe-subnets --subnet-ids <SUBNET_ID> \
     --query "Subnets[].MapPublicIpOnLaunch"
   # Should be true
   ```

2. **Modify subnet setting:**
   ```bash
   aws ec2 modify-subnet-attribute --subnet-id <SUBNET_ID> --map-public-ip-on-launch
   ```

3. **Or allocate Elastic IP:**
   ```bash
   aws ec2 allocate-address --domain vpc
   aws ec2 associate-address --instance-id <ID> --allocation-id <EIP_ID>
   ```

---

## CloudWatch Issues (Sprint 2+)

### Problem: Logs not appearing in CloudWatch

**Solutions:**

1. **Check CloudWatch Agent is running on EC2:**
   ```bash
   ssh ... "sudo systemctl status amazon-cloudwatch-agent"
   ```

2. **Check agent logs:**
   ```bash
   ssh ... "sudo cat /opt/aws/amazon-cloudwatch-agent/logs/amazon-cloudwatch-agent.log"
   ```

3. **Verify IAM role on EC2** has CloudWatch permissions

4. **Check log group exists:**
   ```bash
   aws logs describe-log-groups --log-group-name-prefix "/project1-self_healing_devops_pipeline"
   ```

---

## Common AMI Issues

### Problem: "InvalidAMIID.NotFound"

**Symptoms:**
```
InvalidAMIID.NotFound: The image id 'ami-xxx' does not exist
```

**Solutions:**

1. **AMIs are region-specific.** The AMI ID in the template is for us-east-1.

2. **Find the correct AMI for your region:**
   ```bash
   aws ec2 describe-images \
     --owners 099720109477 \
     --filters "Name=name,Values=ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*" \
     --query "sort_by(Images, &CreationDate)[-1].ImageId" \
     --output text
   ```

3. **Update group_vars/all.yml** with the correct AMI ID

---

## Performance / Timeout Issues

### Problem: Playbook hangs on "Gathering Facts"

**Solutions:**

1. **Disable fact gathering** if not needed:
   ```yaml
   gather_facts: false
   ```

2. **Increase SSH timeout** in ansible.cfg:
   ```ini
   [defaults]
   timeout = 60
   ```

3. **Check instance is responding:**
   ```bash
   ping <PUBLIC_IP>
   ```

### Problem: AWS API rate limiting

**Symptoms:**
```
Throttling: Rate exceeded
```

**Solutions:**

1. **Add retry logic** (Ansible does this automatically)

2. **Slow down playbook execution:**
   ```yaml
   - name: Task
     throttle: 1
     ...
   ```

3. **Request API limit increase** via AWS Support

---

## **Misc**

1. **Add `-vvv`** to any Ansible command for verbose output
2. **Check AWS Console** to see actual resource state
3. **Check CloudTrail** for API error details
4. **Return to the main Claude.ai chat** with:
   - The exact error message
   - The command you ran
   - Output of `aws sts get-caller-identity`
   - Output of the verbose command
