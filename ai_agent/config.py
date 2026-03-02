"""
Configuration Management for AI Agent
======================================

Loads configuration from environment variables and .env file.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Try to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional


@dataclass
class AgentConfig:
    """Configuration for the AI Agent."""
    
    # AWS Configuration
    aws_region: str = field(default_factory=lambda: os.getenv("AWS_DEFAULT_REGION", "us-east-1"))
    cloudwatch_log_group: str = field(default_factory=lambda: os.getenv("CLOUDWATCH_LOG_GROUP", "/project1-self_healing_devops_pipeline/application"))
    
    # Claude API
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    claude_model: str = field(default_factory=lambda: os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514"))
    
    # Agent Behavior
    poll_interval_seconds: int = field(default_factory=lambda: int(os.getenv("AGENT_POLL_INTERVAL", "60")))
    max_fix_attempts: int = field(default_factory=lambda: int(os.getenv("AGENT_MAX_FIX_ATTEMPTS", "3")))
    dry_run: bool = field(default_factory=lambda: os.getenv("AGENT_DRY_RUN", "false").lower() == "true")
    log_level: str = field(default_factory=lambda: os.getenv("AGENT_LOG_LEVEL", "INFO"))
    
    # Paths
    project_root: Path = field(default_factory=lambda: Path(__file__).parent.parent)
    ansible_playbook_path: Path = field(default=None)
    ec2_host_file: Path = field(default=None)
    inventory_path: Path = field(default=None)
    state_dir: Path = field(default=None)

    def __post_init__(self):
        """Set derived paths after initialization."""
        if self.ansible_playbook_path is None:
            self.ansible_playbook_path = self.project_root / "playbooks" / "05_apply_fix.yml"
        if self.ec2_host_file is None:
            self.ec2_host_file = self.project_root / "group_vars" / "ec2_instance.yml"
        if self.inventory_path is None:
            self.inventory_path = self.project_root / "inventory" / "hosts"
        if self.state_dir is None:
            self.state_dir = self.project_root / ".agent_state"
            # Create state directory if it doesn't exist
            self.state_dir.mkdir(exist_ok=True)
    
    def validate(self) -> list[str]:
        """
        Validate configuration and return list of errors.
        
        Returns:
            List of error messages (empty if valid)
        """
        errors = []
        
        if not self.anthropic_api_key:
            errors.append("ANTHROPIC_API_KEY is not set")
        
        if not self.ec2_host_file.exists():
            errors.append(f"EC2 host file not found: {self.ec2_host_file}")
        
        if not self.inventory_path.exists():
            errors.append(f"Ansible inventory not found: {self.inventory_path}")
        
        return errors
    
    def get_ec2_ip(self) -> Optional[str]:
        """
        Read EC2 public IP from the host file.
        
        Returns:
            EC2 public IP address or None if not found
        """
        if not self.ec2_host_file.exists():
            return None
        
        content = self.ec2_host_file.read_text()
        for line in content.split("\n"):
            if "ec2_public_ip" in line:
                # Parse YAML-style: ec2_public_ip: "1.2.3.4"
                parts = line.split(":", 1)
                if len(parts) == 2:
                    return parts[1].strip().strip('"').strip("'")
        return None


def get_config() -> AgentConfig:
    """
    Get the agent configuration.
    
    Returns:
        AgentConfig instance
    """
    return AgentConfig()


# Singleton config instance
_config: Optional[AgentConfig] = None


def load_config() -> AgentConfig:
    """
    Load and cache configuration.
    
    Returns:
        Cached AgentConfig instance
    """
    global _config
    if _config is None:
        _config = AgentConfig()
    return _config
