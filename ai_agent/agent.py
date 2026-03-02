#!/usr/bin/env python3
"""
AI Agent - Main Orchestrator
=============================

The main agent loop that:
1. Monitors CloudWatch Logs for errors
2. Sends errors to Claude for diagnosis
3. Applies fixes via Ansible

Usage:
    python -m ai_agent.agent [options]
    
Options:
    --dry-run       Show what would be done without applying fixes
    --once          Run once and exit (no loop)
    --log-level     Set logging level (DEBUG, INFO, WARNING, ERROR)
    --interval      Polling interval in seconds (default: 60)
"""

import argparse
import logging
import re
import sys
import time
from datetime import datetime, timezone

from .config import load_config, AgentConfig
from .log_fetcher import LogFetcher
from .claude_client import ClaudeClient
from .ansible_runner import AnsibleRunner
from .models import AgentState, ErrorEvent, FixAttempt, FixStatus

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("ai_agent")


class SelfHealingAgent:
    """
    The main AI agent that orchestrates the self-healing loop.
    """
    
    def __init__(self, config: AgentConfig):
        """
        Initialize the agent.
        
        Args:
            config: Agent configuration
        """
        self.config = config
        self.state = AgentState()
        
        # Initialize components
        self.log_fetcher = LogFetcher(config)
        self.claude_client = ClaudeClient(config)
        self.ansible_runner = AnsibleRunner(config)
        
        # Cache for current app code
        self._app_code_cache: str = ""
        self._app_code_cache_time: datetime = datetime.min.replace(tzinfo=timezone.utc)
    
    def run(self, once: bool = False):
        """
        Run the agent loop.
        
        Args:
            once: If True, run once and exit
        """
        logger.info("=" * 60)
        logger.info("Starting Self-Healing AI Agent")
        logger.info(f"Dry run mode: {self.config.dry_run}")
        logger.info(f"Poll interval: {self.config.poll_interval_seconds}s")
        logger.info(f"Max fix attempts per error type: {self.config.max_fix_attempts}")
        logger.info("=" * 60)
        
        # Validate configuration
        errors = self.config.validate()
        if errors:
            for error in errors:
                logger.error(f"Configuration error: {error}")
            sys.exit(1)
        
        # Test connectivity
        if not self._test_connectivity():
            logger.error("Connectivity tests failed. Exiting.")
            sys.exit(1)
        
        # Main loop
        try:
            while True:
                self._run_cycle()
                
                if once:
                    logger.info("Single run completed. Exiting.")
                    break
                
                logger.info(f"Sleeping for {self.config.poll_interval_seconds} seconds...")
                time.sleep(self.config.poll_interval_seconds)
                
        except KeyboardInterrupt:
            logger.info("Agent stopped by user")
        finally:
            self._print_summary()
    
    def _test_connectivity(self) -> bool:
        """Test all required connectivity."""
        logger.info("Testing connectivity...")
        
        # Test CloudWatch Logs
        if not self.log_fetcher.check_log_group_exists():
            logger.warning(
                f"Log group '{self.config.cloudwatch_log_group}' not found. "
                "Continuing anyway - it may be created when logs arrive."
            )
        
        # Test Ansible
        success, output = self.ansible_runner.test_connectivity()
        if not success:
            logger.error("Ansible connectivity failed!")
            logger.error(output)
            return False
        
        logger.info("All connectivity tests passed")
        return True
    
    def _run_cycle(self):
        """Run one cycle of the agent loop."""
        logger.info("-" * 40)
        logger.info(f"Agent cycle starting at {datetime.now(timezone.utc).isoformat()}")
        
        # Step 1: Fetch errors from CloudWatch
        errors = self.log_fetcher.fetch_unhandled_exceptions(minutes_back=10)
        
        if not errors:
            logger.info("No new errors found")
            return
        
        logger.info(f"Found {len(errors)} error(s) in logs")
        
        # Step 2: Process each error
        for error in errors:
            self._process_error(error)
    
    def _process_error(self, error: ErrorEvent):
        """
        Process a single error event.
        
        Args:
            error: The error to process
        """
        # Skip if already processed
        if self.state.has_processed(error):
            logger.debug(f"Skipping already processed error: {error.exception_type}")
            return
        
        logger.info(f"Processing error: {error.exception_type}")
        
        # Check if we've exceeded max attempts for this error type
        if not self.state.can_attempt_fix(error, self.config.max_fix_attempts):
            logger.warning(
                f"Max fix attempts ({self.config.max_fix_attempts}) reached "
                f"for {error.exception_type}. Skipping."
            )
            self.state.mark_processed(error)
            return
        
        # Create fix attempt
        attempt = FixAttempt(error=error)
        attempt.mark_started()
        
        try:
            # Step 1: Get current app code
            app_code = self._get_app_code()
            if not app_code:
                attempt.mark_failed("Could not retrieve current app code")
                self.state.record_fix_result(attempt)
                return
            
            # Step 2: Send to Claude for diagnosis
            fix = self.claude_client.diagnose_error(error, app_code)
            
            if not fix:
                attempt.mark_failed("Claude could not generate a fix")
                self.state.record_fix_result(attempt)
                return
            
            attempt.mark_fix_generated(fix)
            
            # Step 3: Validate fix syntax
            is_valid, syntax_error = self.claude_client.validate_fix_syntax(fix.code_fix)
            if not is_valid:
                attempt.mark_failed(f"Fix has invalid syntax: {syntax_error}")
                self.state.record_fix_result(attempt)
                return
            
            # Step 4: Extract function name from the fix
            function_name = self._extract_function_name(fix.code_fix)
            if not function_name:
                attempt.mark_failed("Could not determine function name from fix")
                self.state.record_fix_result(attempt)
                return
            
            logger.info(f"Fix generated for function: {function_name}")
            logger.info(f"Analysis: {fix.analysis}")
            logger.info(f"Explanation: {fix.explanation}")
            
            # Step 5: Apply the fix
            attempt.mark_applying()
            success, output = self.ansible_runner.apply_fix(
                fix=fix,
                function_name=function_name,
                dry_run=self.config.dry_run
            )
            
            if success:
                attempt.mark_success(output)
                logger.info("Fix applied successfully!")
                # Invalidate app code cache
                self._app_code_cache = ""
            else:
                attempt.mark_failed("Ansible playbook failed", output)
                logger.error("Fix application failed")
            
        except Exception as e:
            logger.exception(f"Error processing: {e}")
            attempt.mark_failed(str(e))
        
        # Record results
        self.state.mark_processed(error)
        self.state.record_attempt(error)
        self.state.record_fix_result(attempt)
    
    def _get_app_code(self) -> str:
        """
        Get the current app code, using cache if fresh.
        
        Returns:
            Current app.py content
        """
        # Cache for 5 minutes
        cache_age = (datetime.now(timezone.utc) - self._app_code_cache_time).total_seconds()
        if self._app_code_cache and cache_age < 300:
            return self._app_code_cache

        code = self.ansible_runner.get_current_app_code()
        if code:
            self._app_code_cache = code
            self._app_code_cache_time = datetime.now(timezone.utc)
        
        return code or ""
    
    def _extract_function_name(self, code: str) -> str:
        """
        Extract the function name from fix code.
        
        Args:
            code: Python code containing a function definition
            
        Returns:
            Function name, or empty string if not found
        """
        match = re.search(r"def\s+(\w+)\s*\(", code)
        if match:
            return match.group(1)
        return ""
    
    def _print_summary(self):
        """Print a summary of agent activity."""
        summary = self.state.get_summary()
        
        logger.info("=" * 60)
        logger.info("Agent Session Summary")
        logger.info("=" * 60)
        logger.info(f"Started at: {summary['started_at']}")
        logger.info(f"Runtime: {summary['runtime_seconds']:.1f} seconds")
        logger.info(f"Errors detected: {summary['errors_detected']}")
        logger.info(f"Fixes applied: {summary['fixes_applied']}")
        logger.info(f"Fixes failed: {summary['fixes_failed']}")
        
        if summary['attempts_by_type']:
            logger.info("Attempts by error type:")
            for exc_type, count in summary['attempts_by_type'].items():
                logger.info(f"  - {exc_type}: {count}")
        
        logger.info("=" * 60)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Self-Healing AI Agent for DevOps Pipeline"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without applying fixes"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run once and exit (no loop)"
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="Set logging level"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=None,
        help="Polling interval in seconds"
    )
    
    args = parser.parse_args()
    
    # Load configuration
    config = load_config()
    
    # Override config with command line args
    if args.dry_run:
        config.dry_run = True
    if args.log_level:
        config.log_level = args.log_level
        logging.getLogger().setLevel(getattr(logging, args.log_level))
    if args.interval:
        config.poll_interval_seconds = args.interval
    
    # Create and run agent
    agent = SelfHealingAgent(config)
    agent.run(once=args.once)


if __name__ == "__main__":
    main()
