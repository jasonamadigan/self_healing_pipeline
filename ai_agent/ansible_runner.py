"""
Ansible Runner
==============

Executes Ansible playbooks to apply fixes to the remote EC2 instance.
"""

import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from .config import AgentConfig
from .models import FixSuggestion

logger = logging.getLogger(__name__)


class AnsibleRunner:
    """
    Runs Ansible playbooks to apply fixes.
    """
    
    def __init__(self, config: AgentConfig):
        """
        Initialize the Ansible runner.
        
        Args:
            config: Agent configuration
        """
        self.config = config
    
    def apply_fix(
        self,
        fix: FixSuggestion,
        function_name: str,
        dry_run: bool = False
    ) -> tuple[bool, str]:
        """
        Apply a fix using Ansible.
        
        Args:
            fix: The fix suggestion to apply
            function_name: Name of the function being fixed
            dry_run: If True, only show what would be done
            
        Returns:
            Tuple of (success, output)
        """
        logger.info(f"Applying fix for function: {function_name}")
        
        if dry_run or self.config.dry_run:
            return self._dry_run(fix, function_name)
        
        # Write fix content to a temporary file
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            delete=False
        ) as f:
            f.write(fix.code_fix)
            fix_file_path = f.name
        
        try:
            # Build Ansible command
            cmd = [
                "ansible-playbook",
                str(self.config.ansible_playbook_path),
                "-i", str(self.config.inventory_path),
                "-e", f"fix_file={fix_file_path}",
                "-e", f"function_name={function_name}",
                "-e", f"fix_explanation={json.dumps(fix.explanation)}",
            ]
            
            logger.debug(f"Running: {' '.join(cmd)}")
            
            # Execute Ansible
            result = subprocess.run(
                cmd,
                cwd=str(self.config.project_root),
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )
            
            output = result.stdout + result.stderr
            
            if result.returncode == 0:
                logger.info("Fix applied successfully")
                return True, output
            else:
                logger.error(f"Ansible failed with return code {result.returncode}")
                logger.error(f"Output: {output}")
                return False, output
                
        except subprocess.TimeoutExpired:
            logger.error("Ansible playbook timed out")
            return False, "Playbook execution timed out after 5 minutes"
        except Exception as e:
            logger.error(f"Failed to run Ansible: {e}")
            return False, str(e)
        finally:
            # Clean up temp file
            try:
                Path(fix_file_path).unlink()
            except Exception:
                pass
    
    def _dry_run(
        self,
        fix: FixSuggestion,
        function_name: str
    ) -> tuple[bool, str]:
        """
        Simulate applying a fix without actually doing it.
        
        Args:
            fix: The fix suggestion
            function_name: Name of the function being fixed
            
        Returns:
            Tuple of (True, description of what would be done)
        """
        output = f"""
=== DRY RUN MODE ===
Would apply the following fix:

Function: {function_name}
Analysis: {fix.analysis}
Explanation: {fix.explanation}

Code to apply:
{'-' * 40}
{fix.code_fix}
{'-' * 40}

Ansible playbook: {self.config.ansible_playbook_path}
Target inventory: {self.config.inventory_path}

To apply for real, run without --dry-run flag.
===================
"""
        logger.info(output)
        return True, output
    
    def test_connectivity(self) -> tuple[bool, str]:
        """
        Test Ansible connectivity to the target host.
        
        Returns:
            Tuple of (success, output)
        """
        logger.info("Testing Ansible connectivity...")
        
        cmd = [
            "ansible",
            "-i", str(self.config.inventory_path),
            "lab_servers",
            "-m", "ping"
        ]
        
        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.config.project_root),
                capture_output=True,
                text=True,
                timeout=60
            )
            
            output = result.stdout + result.stderr
            
            if result.returncode == 0 and "SUCCESS" in output:
                logger.info("Ansible connectivity OK")
                return True, output
            else:
                logger.error(f"Ansible connectivity failed: {output}")
                return False, output
                
        except subprocess.TimeoutExpired:
            return False, "Connection test timed out"
        except Exception as e:
            return False, str(e)
    
    def get_current_app_code(self) -> Optional[str]:
        """
        Fetch the current buggy app code from the remote server.
        
        Returns:
            The current app.py content, or None if failed
        """
        logger.info("Fetching current app code from remote server...")
        
        cmd = [
            "ansible",
            "-i", str(self.config.inventory_path),
            "lab_servers",
            "-m", "slurp",
            "-a", "src=/opt/buggy-app/app.py"
        ]
        
        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.config.project_root),
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode != 0:
                logger.error(f"Failed to fetch app code: {result.stderr}")
                return None
            
            # Parse the JSON output from ansible
            # Format: host | SUCCESS => { "content": "base64...", ... }
            output = result.stdout
            
            # Extract JSON part
            if "SUCCESS =>" in output:
                json_str = output.split("SUCCESS =>")[1].strip()
                data = json.loads(json_str)
                
                # Decode base64 content
                import base64
                content = base64.b64decode(data["content"]).decode("utf-8")
                return content
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to fetch app code: {e}")
            return None
    
    def create_backup(self) -> tuple[bool, str]:
        """
        Create a backup of the current app code.
        
        Returns:
            Tuple of (success, backup_path or error)
        """
        logger.info("Creating backup of current app code...")
        
        cmd = [
            "ansible",
            "-i", str(self.config.inventory_path),
            "lab_servers",
            "-m", "copy",
            "-a", "src=/opt/buggy-app/app.py dest=/opt/buggy-app/app.py.backup remote_src=yes",
            "--become"
        ]
        
        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.config.project_root),
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode == 0:
                return True, "/opt/buggy-app/app.py.backup"
            else:
                return False, result.stderr
                
        except Exception as e:
            return False, str(e)


def create_ansible_runner(config: Optional[AgentConfig] = None) -> AnsibleRunner:
    """
    Factory function to create an AnsibleRunner.
    
    Args:
        config: Optional configuration (uses default if not provided)
        
    Returns:
        AnsibleRunner instance
    """
    if config is None:
        from .config import load_config
        config = load_config()
    
    return AnsibleRunner(config)
