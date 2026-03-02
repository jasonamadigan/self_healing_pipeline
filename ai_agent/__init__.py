"""
AI Agent for Self-Healing DevOps Pipeline
==========================================

This package implements an autonomous agent that:
1. Monitors CloudWatch Logs for application errors
2. Sends errors to Claude for diagnosis
3. Applies fixes via Ansible automation

Usage:
    python -m ai_agent.agent --help
"""

__version__ = "0.1.0"
