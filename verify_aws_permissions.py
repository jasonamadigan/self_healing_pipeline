#!/usr/bin/env python3
"""
AWS Permission Verification Script
----------------------------------
Verifies that the current AWS credentials have sufficient permissions to:
1. Connect to AWS (sts:GetCallerIdentity)
2. Create VPC resources (ec2:CreateVpc) - via DryRun
3. Launch EC2 instances (ec2:RunInstances) - via DryRun
4. Manage IAM roles (iam:CreateRole) - via SimulatePrincipalPolicy

Usage:
    python3 verify_aws_permissions.py
"""

import boto3
import botocore.exceptions
import sys
from typing import Tuple, List

def print_status(message: str, status: str, details: str = ""):
    """Print a formatted status message."""
    color_code = "\033[92m" if status == "PASS" else "\033[91m" if status == "FAIL" else "\033[93m"
    reset_code = "\033[0m"
    print(f"{message:<50} [{color_code}{status}{reset_code}] {details}")

def get_aws_identity() -> Tuple[str, str]:
    """Check connectivity and return the ARN and Account ID."""
    try:
        sts = boto3.client('sts')
        identity = sts.get_caller_identity()
        return identity['Arn'], identity['Account']
    except Exception as e:
        print_status("AWS Connectivity Check", "FAIL", str(e))
        sys.exit(1)

def check_ec2_dry_run(action_name: str, client_method, **kwargs) -> bool:
    """
    Check permission using DryRun=True.
    Returns True if permission is granted (DryRunOperation or specific errors implying auth success),
    False if UnauthorizedOperation.
    """
    try:
        client_method(DryRun=True, **kwargs)
    except botocore.exceptions.ClientError as e:
        code = e.response['Error']['Code']
        if code == 'DryRunOperation':
            print_status(f"Permission Check: {action_name}", "PASS", "DryRun confirmed")
            return True
        elif code == 'UnauthorizedOperation':
            print_status(f"Permission Check: {action_name}", "FAIL", "Access Denied")
            return False
        elif code in ('InvalidAMIID.NotFound', 'InvalidParameterValue'):
            # These errors imply authentication passed but parameters were invalid (expected in DryRun with dummy data)
            print_status(f"Permission Check: {action_name}", "PASS", f"Auth passed, params invalid ({code})")
            return True
        else:
            print_status(f"Permission Check: {action_name}", "WARN", f"Unexpected error: {code} - {e}")
            return False
    except Exception as e:
        print_status(f"Permission Check: {action_name}", "FAIL", str(e))
        return False
    
    # Should not reach here if DryRun=True works as expected (it always raises)
    return True

def check_iam_permissions(iam_client, action_names: List[str], context_arn: str):
    """
    Check IAM permissions using simulate_principal_policy.
    If simulate_principal_policy itself is denied, we can't verify.
    """
    try:
        # Determine PolicySourceArn from context_arn
        # ARN format: arn:aws:sts::ACCOUNT:assumed-role/ROLE_NAME/SESSION
        # or arn:aws:iam::ACCOUNT:user/USER_NAME
        
        policy_source_arn = context_arn
        if ":assumed-role/" in context_arn:
            # Extract the role ARN
            # arn:aws:sts::123456789012:assumed-role/MyRole/Session
            parts = context_arn.split(":")
            account_id = parts[4]
            role_part = parts[5] # "assumed-role/MyRole/Session"
            # role_part.split("/") gives ["assumed-role", "MyRole", "Session"]
            # But role name might contain slashes? Usually not for assumed roles unless path is involved.
            # Standard assumed-role ARN: ...:assumed-role/role-name/role-session-name
            role_name_parts = role_part.split("/")
            if len(role_name_parts) >= 2:
                role_name = role_name_parts[1]
                policy_source_arn = f"arn:aws:iam::{account_id}:role/{role_name}"
        elif ":user/" in context_arn:
            # It's already an IAM user ARN, usually safe to use as is
            pass
            
        # print(f"DEBUG: Simulating permissions for: {policy_source_arn}")
        
        response = iam_client.simulate_principal_policy(
            PolicySourceArn=policy_source_arn,
            ActionNames=action_names
        )
        
        for result in response['EvaluationResults']:
            action = result['EvalActionName']
            decision = result['EvalDecision'] # allowed, implicitDeny, explicitDeny
            status = "PASS" if decision == 'allowed' else "FAIL"
            print_status(f"Permission Check: {action}", status, decision)
            
    except botocore.exceptions.ClientError as e:
        code = e.response['Error']['Code']
        if code == 'AccessDenied':
            print_status("IAM Simulation Check", "WARN", "Missing iam:SimulatePrincipalPolicy permission. Cannot verify IAM roles.")
        else:
            print_status("IAM Simulation Check", "WARN", f"Error: {code} - {e}")
    except Exception as e:
        print_status("IAM Simulation Check", "WARN", f"Unexpected error: {str(e)}")

def main():
    print("Verifying AWS Permissions for Project1...\n")
    
    # 1. Connectivity & Identity
    arn, account_id = get_aws_identity()
    print_status("AWS Connectivity Check", "PASS", f"Connected as {arn}")
    
    session = boto3.Session()
    ec2 = session.client('ec2')
    iam = session.client('iam')
    
    # 2. VPC Creation (ec2:CreateVpc)
    check_ec2_dry_run("ec2:CreateVpc", ec2.create_vpc, CidrBlock='10.0.0.0/16')
    
    # 3. EC2 Run Instances (ec2:RunInstances)
    # We use a dummy AMI ID. DryRun verifies permission before existence usually,
    # or fails with InvalidAMIID which also implies permission granted.
    check_ec2_dry_run("ec2:RunInstances", ec2.run_instances, 
                      ImageId='ami-00000000', MinCount=1, MaxCount=1, InstanceType='t2.micro')

    # 4. IAM Role Creation (iam:CreateRole)
    # Using Simulation
    iam_actions = ['iam:CreateRole', 'iam:AttachRolePolicy', 'iam:PassRole']
    check_iam_permissions(iam, iam_actions, arn)

if __name__ == "__main__":
    main()
