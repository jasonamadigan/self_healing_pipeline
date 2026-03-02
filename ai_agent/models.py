"""
Data Models for AI Agent
=========================

Dataclasses for representing errors, fixes, and agent state.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class ErrorSeverity(Enum):
    """Severity levels for errors."""
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class FixStatus(Enum):
    """Status of a fix attempt."""
    PENDING = "pending"
    ANALYZING = "analyzing"
    FIX_GENERATED = "fix_generated"
    APPLYING = "applying"
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class ErrorEvent:
    """
    Represents an error detected in CloudWatch Logs.
    """
    timestamp: datetime
    message: str
    log_stream: str
    exception_type: str = ""
    traceback: str = ""
    
    # Unique identifier for deduplication
    error_hash: str = ""
    
    def __post_init__(self):
        """Generate error hash for deduplication."""
        if not self.error_hash:
            # Hash based on exception type and first line of traceback
            key_parts = [self.exception_type]
            if self.traceback:
                # Get the line that caused the error
                lines = self.traceback.strip().split("\n")
                if lines:
                    key_parts.append(lines[-1][:100])  # Last line, truncated
            self.error_hash = hash(tuple(key_parts))
    
    @classmethod
    def from_log_message(cls, timestamp: datetime, message: str, log_stream: str) -> "ErrorEvent":
        """
        Parse a CloudWatch log message into an ErrorEvent.
        
        Args:
            timestamp: Event timestamp
            message: Raw log message
            log_stream: CloudWatch log stream name
            
        Returns:
            ErrorEvent instance
        """
        exception_type = ""
        traceback = ""
        
        # Try to extract exception type
        if "UNHANDLED EXCEPTION:" in message:
            parts = message.split("UNHANDLED EXCEPTION:", 1)
            if len(parts) > 1:
                exc_part = parts[1].strip()
                # Format: "ExceptionType: message"
                if ":" in exc_part:
                    exception_type = exc_part.split(":")[0].strip()
        
        # Extract traceback if present
        if "Traceback:" in message:
            traceback = message.split("Traceback:", 1)[1].strip()
        elif "Traceback (most recent call last):" in message:
            traceback = message.split("Traceback (most recent call last):", 1)[1].strip()
        
        return cls(
            timestamp=timestamp,
            message=message,
            log_stream=log_stream,
            exception_type=exception_type,
            traceback=traceback
        )


@dataclass
class FixSuggestion:
    """
    Represents a fix suggested by Claude.
    """
    analysis: str
    code_fix: str
    explanation: str
    confidence: float = 0.0  # 0-1, how confident the model seems
    
    # Metadata
    model_used: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass
class FixAttempt:
    """
    Represents an attempt to fix an error.
    """
    error: ErrorEvent
    status: FixStatus = FixStatus.PENDING
    fix: Optional[FixSuggestion] = None
    
    # Tracking
    attempt_number: int = 1
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Results
    ansible_output: str = ""
    success: bool = False
    failure_reason: str = ""
    
    def mark_started(self):
        """Mark the fix attempt as started."""
        self.started_at = datetime.now(timezone.utc)
        self.status = FixStatus.ANALYZING
    
    def mark_fix_generated(self, fix: FixSuggestion):
        """Mark that a fix has been generated."""
        self.fix = fix
        self.status = FixStatus.FIX_GENERATED
    
    def mark_applying(self):
        """Mark that the fix is being applied."""
        self.status = FixStatus.APPLYING
    
    def mark_success(self, ansible_output: str = ""):
        """Mark the fix as successfully applied."""
        self.status = FixStatus.APPLIED
        self.success = True
        self.ansible_output = ansible_output
        self.completed_at = datetime.now(timezone.utc)
    
    def mark_failed(self, reason: str, ansible_output: str = ""):
        """Mark the fix as failed."""
        self.status = FixStatus.FAILED
        self.success = False
        self.failure_reason = reason
        self.ansible_output = ansible_output
        self.completed_at = datetime.now(timezone.utc)
    
    def mark_skipped(self, reason: str):
        """Mark the fix as skipped."""
        self.status = FixStatus.SKIPPED
        self.failure_reason = reason
        self.completed_at = datetime.now(timezone.utc)


@dataclass
class AgentState:
    """
    Tracks the overall state of the agent.
    """
    # Tracking processed errors to avoid duplicates
    processed_error_hashes: set = field(default_factory=set)
    
    # Fix attempt history
    fix_attempts: list[FixAttempt] = field(default_factory=list)
    
    # Counters per exception type (for max attempts)
    attempts_by_type: dict[str, int] = field(default_factory=dict)
    
    # Session info
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    total_errors_detected: int = 0
    total_fixes_applied: int = 0
    total_fixes_failed: int = 0
    
    def has_processed(self, error: ErrorEvent) -> bool:
        """Check if an error has already been processed."""
        return error.error_hash in self.processed_error_hashes
    
    def mark_processed(self, error: ErrorEvent):
        """Mark an error as processed."""
        self.processed_error_hashes.add(error.error_hash)
        self.total_errors_detected += 1
    
    def can_attempt_fix(self, error: ErrorEvent, max_attempts: int) -> bool:
        """Check if we can attempt another fix for this error type."""
        current = self.attempts_by_type.get(error.exception_type, 0)
        return current < max_attempts
    
    def record_attempt(self, error: ErrorEvent):
        """Record a fix attempt for an error type."""
        current = self.attempts_by_type.get(error.exception_type, 0)
        self.attempts_by_type[error.exception_type] = current + 1
    
    def record_fix_result(self, attempt: FixAttempt):
        """Record the result of a fix attempt."""
        self.fix_attempts.append(attempt)
        if attempt.success:
            self.total_fixes_applied += 1
        else:
            self.total_fixes_failed += 1
    
    def get_summary(self) -> dict:
        """Get a summary of agent activity."""
        return {
            "started_at": self.started_at.isoformat(),
            "runtime_seconds": (datetime.now(timezone.utc) - self.started_at).total_seconds(),
            "errors_detected": self.total_errors_detected,
            "fixes_applied": self.total_fixes_applied,
            "fixes_failed": self.total_fixes_failed,
            "attempts_by_type": dict(self.attempts_by_type)
        }
