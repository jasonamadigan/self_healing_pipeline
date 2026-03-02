#!/bin/bash
# ==============================================
# Project1 Self-Healing DevOps Pipeline - Environment Setup Script
# ==============================================
# This script sets up your local environment for the lab.
# Run it once after cloning/copying the project.
#
# Usage: ./setup.sh
# ==============================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo ""
echo "=========================================="
echo "  Project1 Self-Healing DevOps Pipeline - Environment Setup"
echo "=========================================="
echo ""

# Get the directory where the script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# ============================================
# Step 1: Check for Python 3
# ============================================
echo -e "${YELLOW}[1/6]${NC} Checking Python 3..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version)
    echo -e "       ${GREEN}✓${NC} $PYTHON_VERSION"
else
    echo -e "       ${RED}✗${NC} Python 3 not found. Please install Python 3.9+"
    exit 1
fi

# ============================================
# Step 2: Create virtual environment
# ============================================
echo -e "${YELLOW}[2/6]${NC} Creating Python virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo -e "       ${GREEN}✓${NC} Virtual environment created: ./venv"
else
    echo -e "       ${GREEN}✓${NC} Virtual environment already exists"
fi

# Activate venv
source venv/bin/activate
echo -e "       ${GREEN}✓${NC} Virtual environment activated"

# ============================================
# Step 3: Install Python dependencies
# ============================================
echo -e "${YELLOW}[3/6]${NC} Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo -e "       ${GREEN}✓${NC} Python packages installed"

# ============================================
# Step 4: Install Ansible AWS collection
# ============================================
echo -e "${YELLOW}[4/6]${NC} Installing Ansible AWS collection..."
ansible-galaxy collection install amazon.aws -f
echo -e "       ${GREEN}✓${NC} amazon.aws collection installed"

# ============================================
# Step 5: Check AWS CLI
# ============================================
echo -e "${YELLOW}[5/6]${NC} Checking AWS CLI..."
if command -v aws &> /dev/null; then
    AWS_VERSION=$(aws --version 2>&1 | cut -d' ' -f1)
    echo -e "       ${GREEN}✓${NC} $AWS_VERSION"
    
    # Check if configured
    if aws sts get-caller-identity &> /dev/null; then
        ACCOUNT=$(aws sts get-caller-identity --query 'Account' --output text)
        USER=$(aws sts get-caller-identity --query 'Arn' --output text | rev | cut -d'/' -f1 | rev)
        echo -e "       ${GREEN}✓${NC} AWS credentials configured (Account: $ACCOUNT, User: $USER)"
    else
        echo -e "       ${YELLOW}!${NC} AWS CLI not configured. Run 'aws configure' to set up credentials."
    fi
else
    echo -e "       ${YELLOW}!${NC} AWS CLI not found. Install from: https://aws.amazon.com/cli/"
fi

# ============================================
# Step 6: Check SSH key
# ============================================
echo -e "${YELLOW}[6/6]${NC} Checking SSH key..."
if [ -f ~/.ssh/project1-self_healing_devops_pipeline-key ]; then
    echo -e "       ${GREEN}✓${NC} SSH key exists: ~/.ssh/project1-self_healing_devops_pipeline-key"
else
    echo -e "       ${YELLOW}!${NC} SSH key not found. Create with:"
    echo "          ssh-keygen -t ed25519 -f ~/.ssh/project1-self_healing_devops_pipeline-key -N \"\""
fi

# ============================================
# Summary
# ============================================
echo ""
echo "=========================================="
echo "  Setup Complete!"
echo "=========================================="
echo ""
echo "To activate the environment in new terminals:"
echo "  source $(pwd)/venv/bin/activate"
echo ""
echo "Before running playbooks, ensure:"
echo "  1. AWS CLI is configured: aws configure"
echo "  2. SSH key is created and imported to AWS"
echo "  3. Review group_vars/all.yml for your settings"
echo ""
echo "Quick verification command:"
echo "  aws sts get-caller-identity && ansible-galaxy collection list | grep amazon.aws"
echo ""
echo "View README for next steps"