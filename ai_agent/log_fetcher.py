"""
CloudWatch Log Fetcher
======================

Retrieves and parses error logs from CloudWatch Logs using Boto3.
"""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import boto3
from botocore.exceptions import ClientError

from .config import AgentConfig
from .models import ErrorEvent

logger = logging.getLogger(__name__)


class LogFetcher:
    """
    Fetches error logs from CloudWatch Logs.
    """

    def __init__(self, config: AgentConfig):
        """
        Initialize the log fetcher.

        Args:
            config: Agent configuration
        """
        self.config = config
        self.client = boto3.client("logs", region_name=config.aws_region)
        self._state_file = config.state_dir / "last_fetch_time.json"
        self._last_fetch_time: Optional[datetime] = self._load_last_fetch_time()
    
    def fetch_errors(
        self,
        minutes_back: int = 10,
        filter_pattern: str = "ERROR"
    ) -> list[ErrorEvent]:
        """
        Fetch recent error logs from CloudWatch.
        
        Args:
            minutes_back: How many minutes of logs to fetch
            filter_pattern: CloudWatch filter pattern (default: "ERROR")
            
        Returns:
            List of ErrorEvent objects
        """
        # Calculate time range
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(minutes=minutes_back)
        
        # Use last fetch time if available (for incremental fetching)
        if self._last_fetch_time and self._last_fetch_time > start_time:
            start_time = self._last_fetch_time
        
        # Convert to milliseconds since epoch
        start_ms = int(start_time.timestamp() * 1000)
        end_ms = int(end_time.timestamp() * 1000)
        
        logger.info(
            f"Fetching logs from {start_time.isoformat()} to {end_time.isoformat()}"
        )
        
        try:
            response = self.client.filter_log_events(
                logGroupName=self.config.cloudwatch_log_group,
                startTime=start_ms,
                endTime=end_ms,
                filterPattern=filter_pattern,
                limit=100  # Reasonable limit for processing
            )
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            if error_code == "ResourceNotFoundException":
                logger.warning(
                    f"Log group '{self.config.cloudwatch_log_group}' not found. "
                    "Has the CloudWatch Agent created it yet?"
                )
                return []
            else:
                logger.error(f"CloudWatch API error: {e}")
                raise
        
        events = response.get("events", [])
        logger.info(f"Found {len(events)} log events matching filter")

        # Update last fetch time for incremental fetching
        self._last_fetch_time = end_time
        self._save_last_fetch_time(end_time)

        # Parse events into ErrorEvent objects
        error_events = []
        for event in events:
            timestamp = datetime.fromtimestamp(event["timestamp"] / 1000, tz=timezone.utc)
            message = event["message"]
            log_stream = event.get("logStreamName", "unknown")
            
            error_event = ErrorEvent.from_log_message(
                timestamp=timestamp,
                message=message,
                log_stream=log_stream
            )
            error_events.append(error_event)
        
        return error_events
    
    def fetch_unhandled_exceptions(self, minutes_back: int = 10) -> list[ErrorEvent]:
        """
        Fetch specifically unhandled exception logs.

        These are the errors our buggy app generates with full tracebacks.
        Filters out HTTP 404 errors as they are normal web traffic.

        Args:
            minutes_back: How many minutes of logs to fetch

        Returns:
            List of ErrorEvent objects, excluding normal HTTP 404s
        """
        all_errors = self.fetch_errors(
            minutes_back=minutes_back,
            filter_pattern="UNHANDLED EXCEPTION"
        )

        # Filter out HTTP 404s - they're normal web traffic, not bugs to fix
        filtered_errors = [
            error for error in all_errors
            if "404" not in error.exception_type and "NotFound" not in error.exception_type
        ]

        if len(all_errors) > len(filtered_errors):
            logger.info(
                f"Filtered out {len(all_errors) - len(filtered_errors)} HTTP 404 error(s) "
                "(normal web traffic)"
            )

        return filtered_errors
    
    def get_full_error_context(
        self,
        error: ErrorEvent,
        context_lines: int = 20
    ) -> str:
        """
        Get additional context around an error.
        
        Fetches logs from slightly before the error to get full context.
        
        Args:
            error: The error event to get context for
            context_lines: Number of surrounding lines to fetch
            
        Returns:
            String containing the full error context
        """
        # Fetch a window around the error time
        start_time = error.timestamp - timedelta(seconds=30)
        end_time = error.timestamp + timedelta(seconds=5)
        
        start_ms = int(start_time.timestamp() * 1000)
        end_ms = int(end_time.timestamp() * 1000)
        
        try:
            response = self.client.filter_log_events(
                logGroupName=self.config.cloudwatch_log_group,
                logStreamNames=[error.log_stream],
                startTime=start_ms,
                endTime=end_ms,
                limit=context_lines
            )
        except ClientError as e:
            logger.error(f"Failed to fetch error context: {e}")
            return error.message  # Fall back to just the error message
        
        events = response.get("events", [])
        
        # Combine all messages into context
        context_parts = []
        for event in events:
            context_parts.append(event["message"])
        
        return "\n".join(context_parts)
    
    def check_log_group_exists(self) -> bool:
        """
        Check if the configured log group exists.
        
        Returns:
            True if log group exists, False otherwise
        """
        try:
            response = self.client.describe_log_groups(
                logGroupNamePrefix=self.config.cloudwatch_log_group,
                limit=1
            )
            groups = response.get("logGroups", [])
            return any(
                g["logGroupName"] == self.config.cloudwatch_log_group
                for g in groups
            )
        except ClientError as e:
            logger.error(f"Failed to check log group: {e}")
            return False
    
    def get_log_streams(self) -> list[str]:
        """
        Get list of log streams in the configured log group.

        Returns:
            List of log stream names
        """
        try:
            response = self.client.describe_log_streams(
                logGroupName=self.config.cloudwatch_log_group,
                orderBy="LastEventTime",
                descending=True,
                limit=10
            )
            return [s["logStreamName"] for s in response.get("logStreams", [])]
        except ClientError as e:
            logger.error(f"Failed to list log streams: {e}")
            return []

    def _load_last_fetch_time(self) -> Optional[datetime]:
        """
        Load the last fetch timestamp from persistent state.

        Returns:
            Last fetch time, or None if not found
        """
        if not self._state_file.exists():
            logger.debug("No previous fetch time found - starting fresh")
            return None

        try:
            with open(self._state_file, "r") as f:
                data = json.load(f)
                timestamp_str = data.get("last_fetch_time")
                if timestamp_str:
                    last_time = datetime.fromisoformat(timestamp_str)
                    logger.info(f"Loaded last fetch time: {last_time.isoformat()}")
                    return last_time
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning(f"Failed to load last fetch time: {e}")

        return None

    def _save_last_fetch_time(self, timestamp: datetime):
        """
        Save the last fetch timestamp to persistent state.

        Args:
            timestamp: Timestamp to save
        """
        try:
            with open(self._state_file, "w") as f:
                json.dump(
                    {"last_fetch_time": timestamp.isoformat()},
                    f,
                    indent=2
                )
            logger.debug(f"Saved last fetch time: {timestamp.isoformat()}")
        except Exception as e:
            logger.warning(f"Failed to save last fetch time: {e}")

    def reset_fetch_time(self):
        """
        Reset the last fetch time (useful for testing or fresh start).
        """
        if self._state_file.exists():
            self._state_file.unlink()
            logger.info("Reset last fetch time")
        self._last_fetch_time = None


def create_log_fetcher(config: Optional[AgentConfig] = None) -> LogFetcher:
    """
    Factory function to create a LogFetcher.
    
    Args:
        config: Optional configuration (uses default if not provided)
        
    Returns:
        LogFetcher instance
    """
    if config is None:
        from .config import load_config
        config = load_config()
    
    return LogFetcher(config)
