# Quick Command Reference

## Environment Setup

### Activate Python Environment
```bash
source ~/projects/project1-self_healing_devops_pipeline/venv/bin/activate
```

### Verify All Prerequisites
```bash
# Run all checks at once
echo "=== AWS CLI ===" && aws --version && \
echo "=== AWS Identity ===" && aws sts get-caller-identity && \
echo "=== Ansible ===" && ansible --version | head -1 && \
echo "=== Boto3 ===" && python -c "import boto3; print(f'boto3: {boto3.__version__}')" && \
echo "=== AWS Collection ===" && ansible-galaxy collection list | grep amazon.aws
```

---

## Ansible Playbook Commands

### Sprint 1: Infrastructure

```bash
# Provision VPC (run first)
ansible-playbook playbooks/01_provision_vpc.yml

# Provision EC2 (run after VPC)
ansible-playbook playbooks/02_provision_ec2.yml

# Verbose mode for debugging
ansible-playbook playbooks/01_provision_vpc.yml -vvv

# Dry run (check mode - not all modules support this)
ansible-playbook playbooks/01_provision_vpc.yml --check

# Teardown everything
ansible-playbook playbooks/99_teardown.yml -e "confirm_destroy=true"
```

### Sprint 2: Configuration

```bash
# Create IAM role and attach to EC2 (run first in Sprint 2)
ansible-playbook playbooks/03_create_iam_role.yml

# Configure CloudWatch Agent and deploy Buggy App
ansible-playbook playbooks/04_configure_instance.yml

# Run only CloudWatch Agent role
ansible-playbook playbooks/04_configure_instance.yml --tags cloudwatch

# Run only Buggy App role
ansible-playbook playbooks/04_configure_instance.yml --tags application
```

### Trigger Crashes (Sprint 2)

```bash
# Get EC2 IP
EC2_IP=$(cat group_vars/ec2_instance.yml | grep ec2_public_ip | cut -d'"' -f2)

# Test healthy endpoint
curl http://$EC2_IP:5000/health

# Trigger crashes
curl http://$EC2_IP:5000/crash/divide      # ZeroDivisionError
curl http://$EC2_IP:5000/crash/keyerror    # KeyError
curl http://$EC2_IP:5000/crash/typeerror   # TypeError
curl http://$EC2_IP:5000/crash/random      # Random exception

# View app info
curl http://$EC2_IP:5000/
```

### Sprint 3: Remediation

```bash
# Apply AI-generated fix
ansible-playbook playbooks/05_apply_fix.yml -e "fix_content='<fix here>'"
```

### Sprint 3: AI Agent Commands

```bash
# Set API key (required)
export ANTHROPIC_API_KEY="sk-ant-api03-..."

# Or use .env file
echo 'ANTHROPIC_API_KEY=sk-ant-api03-...' >> .env

# Run agent in dry-run mode (safe testing)
python -m ai_agent.agent --dry-run

# Run agent once (no loop)
python -m ai_agent.agent --once

# Run agent with debug logging
python -m ai_agent.agent --log-level DEBUG

# Run agent with custom interval (30 seconds)
python -m ai_agent.agent --interval 30

# Full loop (continuous)
python -m ai_agent.agent

# Test individual components
python -c "from ai_agent.log_fetcher import create_log_fetcher; \
  lf = create_log_fetcher(); \
  print(lf.fetch_unhandled_exceptions())"

python -c "from ai_agent.ansible_runner import create_ansible_runner; \
  ar = create_ansible_runner(); \
  print(ar.test_connectivity())"
```

---

## AWS CLI Commands

### EC2 Operations

```bash
# List all project instances
aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
  --query "Reservations[].Instances[].{ID:InstanceId,State:State.Name,IP:PublicIpAddress,Type:InstanceType}" \
  --output table

# Get just the public IP
aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].PublicIpAddress" \
  --output text

# Stop instance (saves money, keeps data)
aws ec2 stop-instances --instance-ids <INSTANCE_ID>

# Start instance
aws ec2 start-instances --instance-ids <INSTANCE_ID>

# Terminate instance (permanent!)
aws ec2 terminate-instances --instance-ids <INSTANCE_ID>
```

### VPC Operations

```bash
# List project VPCs
aws ec2 describe-vpcs \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
  --query "Vpcs[].{ID:VpcId,CIDR:CidrBlock}" \
  --output table

# List subnets
aws ec2 describe-subnets \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
  --query "Subnets[].{ID:SubnetId,AZ:AvailabilityZone,CIDR:CidrBlock}" \
  --output table

# List security groups
aws ec2 describe-security-groups \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
  --query "SecurityGroups[].{ID:GroupId,Name:GroupName}" \
  --output table
```

### CloudWatch Operations

```bash
# List log groups
aws logs describe-log-groups \
  --log-group-name-prefix "/project1-self_healing_devops_pipeline" \
  --query "logGroups[].logGroupName"

# List log streams
aws logs describe-log-streams \
  --log-group-name "/project1-self_healing_devops_pipeline/application" \
  --order-by LastEventTime \
  --descending \
  --query "logStreams[].{Name:logStreamName,LastEvent:lastEventTimestamp}"

# Get recent log events (last 10 minutes)
aws logs filter-log-events \
  --log-group-name "/project1-self_healing_devops_pipeline/application" \
  --start-time $(($(date +%s) - 600))000 \
  --query "events[].message" \
  --output text

# Search for errors
aws logs filter-log-events \
  --log-group-name "/project1-self_healing_devops_pipeline/application" \
  --filter-pattern "ERROR" \
  --query "events[].message"

# Search for specific exception types
aws logs filter-log-events \
  --log-group-name "/project1-self_healing_devops_pipeline/application" \
  --filter-pattern "ZeroDivisionError"

# Use test_logs.py script (easier)
python test_logs.py
python test_logs.py --errors-only
python test_logs.py --last-minutes 30

# View logs on EC2 directly
ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$EC2_IP \
  "sudo tail -50 /var/log/buggy-app/application.log"

# Check CloudWatch Agent status on EC2
ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$EC2_IP \
  "sudo systemctl status amazon-cloudwatch-agent"

# Check CloudWatch Agent logs
ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$EC2_IP \
  "sudo tail -30 /opt/aws/amazon-cloudwatch-agent/logs/amazon-cloudwatch-agent.log"
```

### Key Pair Operations

```bash
# List key pairs
aws ec2 describe-key-pairs --query "KeyPairs[].KeyName"

# Delete key pair (if recreating)
aws ec2 delete-key-pair --key-name project1-self_healing_devops_pipeline-key

# Import key pair
aws ec2 import-key-pair \
  --key-name "project1-self_healing_devops_pipeline-key" \
  --public-key-material fileb://~/.ssh/project1-self_healing_devops_pipeline-key.pub
```

---

## SSH Commands

### Connect to Instance

```bash
# Using saved config
ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$(cat group_vars/ec2_instance.yml | grep ec2_public_ip | cut -d'"' -f2)

# Or get IP dynamically
ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$(aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].PublicIpAddress" --output text)
```

### Test Ansible Connectivity

```bash
# Ping all lab servers
ansible -i inventory/hosts lab_servers -m ping

# Run ad-hoc command
ansible -i inventory/hosts lab_servers -m shell -a "uptime"

# Check Python on remote
ansible -i inventory/hosts lab_servers -m shell -a "python3 --version"
```

---

## Python / AI Agent Commands

### Run AI Agent (Sprint 3)

```bash
# Activate venv first
source ~/projects/project1-self_healing_devops_pipeline/venv/bin/activate

# Run agent
python ai_agent/agent.py

# Run with debug logging
python ai_agent/agent.py --debug

# Test log fetcher only
python -c "from ai_agent.log_fetcher import fetch_recent_errors; print(fetch_recent_errors())"
```

---

---

## Demo Commands (Sprint 4)

### Pre-Demo Setup
```bash
# Get EC2 IP into environment
EC2_IP=$(cat group_vars/ec2_instance.yml | grep ec2_public_ip | cut -d'"' -f2)
echo "EC2 IP: $EC2_IP"

# Verify app is running
curl -s http://$EC2_IP:5000/health | jq

# Reset to buggy state
ansible-playbook playbooks/04_configure_instance.yml --tags application
```

### Demo Sequence
```bash
# 1. Trigger a crash
curl http://$EC2_IP:5000/crash/divide

# 2. Run agent (in another terminal)
python -m ai_agent.agent --once

# 3. Verify fix worked
curl http://$EC2_IP:5000/crash/divide
# Should now return JSON error, not crash
```

### Emergency Reset
```bash
# If app is broken, redeploy from template
ansible-playbook playbooks/04_configure_instance.yml --tags application

# If you need to restart services on EC2
ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$EC2_IP "sudo systemctl restart buggy-app amazon-cloudwatch-agent"
```

---

## Cost & Cleanup Commands

### Check Costs

```bash
# Rough cost check (requires Cost Explorer access)
aws ce get-cost-and-usage \
  --time-period Start=$(date -d '7 days ago' +%Y-%m-%d),End=$(date +%Y-%m-%d) \
  --granularity DAILY \
  --metrics BlendedCost \
  --output table

# If Cost Explorer isn't enabled, check EC2 running instances instead
aws ec2 describe-instances \
  --filters "Name=instance-state-name,Values=running" \
  --query "length(Reservations[].Instances[])"
```

### Full Cleanup

```bash
# Option 1: Ansible teardown (recommended)
ansible-playbook playbooks/99_teardown.yml -e "confirm_destroy=true"

# Option 2: Manual cleanup order
# 1. Terminate EC2
# 2. Delete security groups
# 3. Delete subnets
# 4. Detach and delete internet gateway
# 5. Delete VPC
# 6. Delete key pair (optional)
```

### Stop Instance for Break (keeps data)

```bash
INSTANCE_ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].InstanceId" --output text)

aws ec2 stop-instances --instance-ids $INSTANCE_ID
echo "Instance stopped. Run 'aws ec2 start-instances --instance-ids $INSTANCE_ID' to resume."
```

---

## Troubleshooting Commands

### AWS Credential Issues

```bash
# Check current identity
aws sts get-caller-identity

# Check credential source
aws configure list

# Test specific permission
aws ec2 describe-vpcs --dry-run 2>&1 | grep -q "DryRunOperation" && echo "EC2 permissions OK"
```

### Ansible Issues

```bash
# Check inventory
ansible-inventory -i inventory/hosts --list

# Test connection with verbose
ansible -i inventory/hosts lab_servers -m ping -vvv

# Check module documentation
ansible-doc amazon.aws.ec2_instance
```

### Network Issues

```bash
# Test if port is open (from local)
nc -zv <EC2_PUBLIC_IP> 22
nc -zv <EC2_PUBLIC_IP> 5000

# Check security group rules
aws ec2 describe-security-groups \
  --filters "Name=tag:Project,Values=Project1-Self-Healing-DevOps-Pipeline" \
  --query "SecurityGroups[].IpPermissions"
```
