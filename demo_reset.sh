#!/bin/bash
# ==============================================
# Demo Reset Script
# ==============================================
# Quickly resets the buggy app for demo purposes.
# Does NOT rebuild infrastructure - just redeploys the app.
#
# Usage:
#   ./demo_reset.sh
# ==============================================

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

echo ""
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║       Demo Reset - Restoring Buggy App                    ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo ""

# Check if infrastructure exists
if [ ! -f "group_vars/ec2_instance.yml" ]; then
    echo -e "${YELLOW}No infrastructure found. Run ./deploy.sh first.${NC}"
    exit 1
fi

EC2_IP=$(cat group_vars/ec2_instance.yml | grep ec2_public_ip | cut -d'"' -f2)
echo -e "${YELLOW}→ Resetting app on $EC2_IP...${NC}"

# Just redeploy the app (fast - about 30 seconds)
ansible-playbook playbooks/04_configure_instance.yml --tags application

echo ""
echo -e "${GREEN}✓ Demo reset complete!${NC}"
echo ""
echo "  Test it:"
echo "    curl http://$EC2_IP:5000/health"
echo "    curl http://$EC2_IP:5000/crash/divide"
echo ""
echo "  Run AI Agent:"
echo "    python -m ai_agent.agent --once"
echo ""
