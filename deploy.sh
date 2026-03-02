#!/bin/bash
# ==============================================
# Full Deployment Script
# ==============================================
# Deploys the entire Project1 Self-Healing DevOps Pipeline infrastructure
#
# Usage:
#   ./deploy.sh          # Full deployment
#   ./deploy.sh --quick  # Skip if already exists (idempotent)
#   ./deploy.sh --reset  # Teardown first, then deploy
# ==============================================

set -e  # Exit on error

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Get script directory
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Timing
START_TIME=$(date +%s)

# Functions
log_stage() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}  $1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
}

log_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

log_error() {
    echo -e "${RED}✗ $1${NC}"
}

log_info() {
    echo -e "${YELLOW}→ $1${NC}"
}

elapsed_time() {
    local END_TIME=$(date +%s)
    local ELAPSED=$((END_TIME - START_TIME))
    local MINS=$((ELAPSED / 60))
    local SECS=$((ELAPSED % 60))
    echo "${MINS}m ${SECS}s"
}

# Header
echo ""
echo "==========================================================="
echo "   Project1 Self-Healing DevOps Pipeline - Full Deployment"
echo "==========================================================="
echo ""

# Handle arguments
if [ "$1" == "--reset" ]; then
    log_stage "STAGE 0: Teardown Existing Infrastructure"
    log_info "Running teardown playbook..."
    ansible-playbook playbooks/99_teardown.yml -e "confirm_destroy=true" || true
    log_success "Teardown complete"
fi

# Stage 1: VPC
log_stage "STAGE 1/4: Provision VPC and Networking"
log_info "Creating VPC, subnets, internet gateway, route tables, security groups..."
if ansible-playbook playbooks/01_provision_vpc.yml; then
    log_success "VPC provisioned ($(elapsed_time))"
else
    log_error "VPC provisioning failed"
    exit 1
fi

# Stage 2: EC2
log_stage "STAGE 2/4: Provision EC2 Instance"
log_info "Launching EC2 instance and waiting for SSH..."
if ansible-playbook playbooks/02_provision_ec2.yml; then
    log_success "EC2 instance launched ($(elapsed_time))"
else
    log_error "EC2 provisioning failed"
    exit 1
fi

# Stage 3: IAM
log_stage "STAGE 3/4: Create IAM Role for CloudWatch"
log_info "Creating IAM role, instance profile, and attaching to EC2..."
log_info "Note: This will stop/start the instance to attach the profile"
if ansible-playbook playbooks/03_create_iam_role.yml; then
    log_success "IAM role attached ($(elapsed_time))"
else
    log_error "IAM setup failed"
    exit 1
fi

# Stage 4: Configure
log_stage "STAGE 4/4: Configure Instance"
log_info "Installing CloudWatch Agent and deploying buggy Flask app..."
if ansible-playbook playbooks/04_configure_instance.yml; then
    log_success "Instance configured ($(elapsed_time))"
else
    log_error "Configuration failed"
    exit 1
fi

# Get EC2 IP
EC2_IP=$(cat group_vars/ec2_instance.yml 2>/dev/null | grep ec2_public_ip | cut -d'"' -f2)

# Summary
echo ""
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║       ✓ DEPLOYMENT COMPLETE                               ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo ""
echo -e "  ${GREEN}Total time: $(elapsed_time)${NC}"
echo ""
echo "  EC2 Public IP: $EC2_IP"
echo ""
echo "  Quick Commands:"
echo "    curl http://$EC2_IP:5000/health     # Health check"
echo "    curl http://$EC2_IP:5000/crash/divide   # Trigger error"
echo ""
echo "  Run the AI Agent:"
echo "    python -m ai_agent.agent --dry-run --once"
echo ""
echo "  SSH to instance:"
echo "    ssh -i ~/.ssh/project1-self_healing_devops_pipeline-key ubuntu@$EC2_IP"
echo ""
