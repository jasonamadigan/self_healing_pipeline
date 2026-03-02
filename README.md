# Self-Healing DevOps Pipeline

An autonomous AI agent that monitors application logs, diagnoses errors using Claude, and applies fixes automatically through Ansible.

![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![AWS](https://img.shields.io/badge/AWS-EC2%20%7C%20CloudWatch-orange.svg)
![Ansible](https://img.shields.io/badge/Ansible-2.15+-red.svg)
![Claude](https://img.shields.io/badge/AI-Claude%20API-blueviolet.svg)

## 🎯 What This Demonstrates

| Skill Area | Technologies |
|------------|--------------|
| **Cloud Architecture** | VPC, EC2, IAM Roles, Security Groups |
| **Observability** | CloudWatch Logs, Unified CloudWatch Agent |
| **Infrastructure as Code** | Ansible Playbooks, Roles, Templates |
| **Agentic AI** | Claude API, Prompt Engineering, Autonomous Remediation |
| **Python** | Boto3, Subprocess, Dataclasses, Type Hints |

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              LOCAL MACHINE                                  │
│  ┌─────────────┐     ┌─────────────────┐     ┌─────────────────────────┐   │
│  │   Ansible   │     │    AI Agent     │     │      Claude API         │   │
│  │  Playbooks  │     │    (Python)     │◄───►│   (Error Diagnosis)     │   │
│  └──────┬──────┘     └────────┬────────┘     └─────────────────────────┘   │
│         │                     │                                             │
└─────────┼─────────────────────┼─────────────────────────────────────────────┘
          │ SSH/Ansible         │ CloudWatch Logs API
          ▼                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              AWS CLOUD                                      │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                            VPC (10.0.0.0/16)                         │   │
│  │   ┌─────────────────────────────────────────────────────────────┐   │   │
│  │   │                     Public Subnet                            │   │   │
│  │   │  ┌───────────────────┐        ┌────────────────────────┐    │   │   │
│  │   │  │   EC2 Instance    │───────►│    CloudWatch Logs     │    │   │   │
│  │   │  │  ┌─────────────┐  │        │  /project1/.../app     │    │   │   │
│  │   │  │  │ Flask App   │  │        └────────────────────────┘    │   │   │
│  │   │  │  │ (Buggy)     │  │                                       │   │   │
│  │   │  │  └─────────────┘  │                                       │   │   │
│  │   │  │  ┌─────────────┐  │                                       │   │   │
│  │   │  │  │ CloudWatch  │  │                                       │   │   │
│  │   │  │  │ Agent       │  │                                       │   │   │
│  │   │  │  └─────────────┘  │                                       │   │   │
│  │   │  └───────────────────┘                                       │   │   │
│  │   └─────────────────────────────────────────────────────────────┘   │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 🔄 The Self-Healing Loop

```
    ┌─────────┐         ┌─────────┐         ┌─────────┐         ┌─────────┐
    │ OBSERVE │────────►│ ORIENT  │────────►│ DECIDE  │────────►│   ACT   │
    │         │         │         │         │         │         │         │
    │  Poll   │         │  Parse  │         │  Send   │         │  Apply  │
    │  Cloud- │         │  error  │         │  to     │         │  fix    │
    │  Watch  │         │  logs   │         │  Claude │         │  via    │
    │  Logs   │         │         │         │  API    │         │  Ansible│
    └─────────┘         └─────────┘         └─────────┘         └────┬────┘
         ▲                                                           │
         └───────────────────────────────────────────────────────────┘
                              (Loop continues)
```

![Pipeline Demo](self_healing_pipeline_demo.svg)

## 🧠 AI Diagnosis with Claude

The agent utilizes the Claude API to analyze error logs and generate targeted code fixes. The prompt is meticulously crafted to enforce a strict, parseable response structure using XML-style tags. This guarantees the AI output can be reliably interpreted and safely executed via Ansible.

### Example: Fixing "Divide By Zero"

When the app crashes on the `/crash/divide` endpoint, the agent observes the `ZeroDivisionError` in CloudWatch Logs. It extracts the traceback and the current source code of the faulty function, then sends them to Claude.

Claude is instructed to respond with exactly three sections:
1. `<analysis>`: A brief explanation of the bug.
2. `<fix>`: The corrected Python code for ONLY the affected function.
3. `<explanation>`: A one-sentence summary of the change.

**Mock Claude Response:**

```xml
<analysis>
The `crash_divide` function raises a `ZeroDivisionError` because the variable `divisor` is hardcoded to 0, which crashes the division operation `numerator / divisor`.
</analysis>

<fix>
@app.route("/crash/divide")
def crash_divide():
    """
    BUG: Division by zero error.
    
    The AI agent should suggest:
    - Adding a check for zero divisor
    - Returning an error response instead of crashing
    """
    logger.warning("Attempting division operation...")
    numerator = 100
    divisor = 0  # BUG: This will cause ZeroDivisionError
    
    if divisor == 0:
        logger.error("Cannot divide by zero")
        return jsonify({"error": "Division by zero is not allowed"}), 400
        
    result = numerator / divisor
    return jsonify({"result": result})
</fix>

<explanation>
Added an `if divisor == 0:` check to return a 400 JSON error response instead of attempting the division and crashing.
</explanation>
```

The Python agent uses regular expressions to extract the content inside the `<fix>` tags. The code is checked for syntax validity and then injected into the `05_apply_fix.yml` Ansible playbook to patch the live application autonomously.

## 🛡️ Safety Guardrails

| Guardrail | Description |
|-----------|-------------|
| **Dry-run mode** | Test fixes without applying changes |
| **Syntax validation** | Verify Python syntax before applying |
| **Automatic backup** | Backup created before every patch |
| **Health check** | Verify app responds after restart |
| **Attempt limiting** | Max 3 fix attempts per error type |
| **Audit logging** | All actions logged with timestamps |

## 🚀 Quick Start

### Prerequisites



- AWS account with Free Tier access
- AWS CLI configured (`aws configure`)
- Python 3.9+
- Ansible 2.15+
- Anthropic API key

### Installation

```bash
# Clone the repository
git clone <repo-url>
cd <repo>

# Run setup script to setup local environment (aws-cli, Python, Ansible)
./setup.sh

# Set your API key
export ANTHROPIC_API_KEY="sk-ant-api03-..."
```

### Deploy Infrastructure

```bash
# Provision VPC and networking
ansible-playbook playbooks/01_provision_vpc.yml

# Launch EC2 instance
ansible-playbook playbooks/02_provision_ec2.yml

# Create IAM role for CloudWatch access
ansible-playbook playbooks/03_create_iam_role.yml

# Install CloudWatch Agent and deploy buggy app
ansible-playbook playbooks/04_configure_instance.yml
```

### Run the AI Agent

```bash
# Dry-run mode (safe testing)
python -m ai_agent.agent --dry-run --once

# Live mode (applies fixes)
python -m ai_agent.agent --once

# Continuous monitoring
python -m ai_agent.agent --interval 60
```

## 📁 Project Structure

```
project1-self_healing_devops_pipeline/
├── ai_agent/                # AI Agent Python package
│   ├── agent.py             # Main orchestrator loop
│   ├── log_fetcher.py       # CloudWatch Logs retrieval
│   ├── claude_client.py     # Claude API integration
│   ├── ansible_runner.py    # Ansible subprocess wrapper
│   ├── config.py            # Configuration management
│   └── models.py            # Data classes
├── playbooks/               # Ansible playbooks
│   ├── 01_provision_vpc.yml
│   ├── 02_provision_ec2.yml
│   ├── 03_create_iam_role.yml
│   ├── 04_configure_instance.yml
│   ├── 05_apply_fix.yml
│   └── 99_teardown.yml
├── roles/                   # Ansible roles
│   ├── cloudwatch_agent/    # CW Agent installation
│   └── buggy_app/           # Flask app deployment
├── group_vars/              # Ansible variables
├── inventory/               # Ansible inventory
└── test_logs.py             # Log retrieval test script
```

## 💡 The Buggy App

The Flask application has intentional bugs for demonstration:

| Endpoint | Bug | Exception |
|----------|-----|-----------|
| `/crash/divide` | Division by zero | `ZeroDivisionError` |
| `/crash/keyerror` | Missing dict key | `KeyError` |
| `/crash/typeerror` | String + int | `TypeError` |
| `/crash/memory` | Huge allocation | `MemoryError` |
| `/crash/random` | Random choice | Various |

## 🎓 Key Learnings

### Observability
- Unified CloudWatch Agent for logs and metrics
- Log group organization and retention policies
- Filter patterns for efficient log querying

### AI Integration
- Prompt engineering for structured output
- XML-style tags for reliable parsing
- Confidence estimation and validation

### Automation
- Ansible for both provisioning and configuration
- Subprocess orchestration from Python
- Idempotent playbook design

## 📊 Metrics

| Metric | Value |
|--------|-------|
| Infrastructure deploy time | ~5 minutes |
| Log latency (app → CloudWatch) | ~5 seconds |
| Fix generation time | ~3 seconds |
| Fix application time | ~15 seconds |
| API cost per diagnosis | ~$0.02 |

## 🧹 Cleanup

```bash
# Full teardown (removes all AWS resources)
ansible-playbook playbooks/99_teardown.yml -e "confirm_destroy=true"

# Or just stop the instance (preserves data)
aws ec2 stop-instances --instance-ids <instance-id>
```

## 🔮 Future Enhancements

- [ ] Human-in-the-loop approval for fixes
- [ ] Multi-file fix support
- [ ] Integration with ticketing systems (Jira, PagerDuty)
- [ ] Kubernetes deployment with Helm
- [ ] Comparative analysis: Claude vs GPT-4 for diagnosis

## 📝 License

MIT License - See LICENSE file for details.

