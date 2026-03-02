"""
Claude API Client
==================

Integrates with Claude API for intelligent error diagnosis and fix generation.
"""

import logging
import re
from typing import Optional

from .config import AgentConfig
from .models import ErrorEvent, FixSuggestion

logger = logging.getLogger(__name__)

# The diagnostic prompt template
# This is carefully crafted to get consistent, parseable output
DIAGNOSTIC_PROMPT = '''You are a Python debugging assistant helping to fix a Flask application.

## Error Information

**Exception Type:** {exception_type}

**Error Log:**
```
{error_log}
```

## Current Application Code

```python
{current_code}
```

## Your Task

Analyze the error and provide a minimal, targeted fix. Only fix the specific function that is causing the error.

## Response Format

You MUST respond in exactly this format with XML-style tags:

<analysis>
A brief 1-2 sentence explanation of what is causing the bug.
</analysis>

<fix>
The corrected Python code for ONLY the affected function. Include the complete function definition.
Do NOT include imports, other functions, or any code outside the fixed function.
</fix>

<explanation>
One sentence explaining what was changed to fix the bug.
</explanation>

## Important Rules

1. Only fix the specific function mentioned in the traceback
2. Make the minimal change needed to fix the error
3. Keep the function signature the same
4. Do not add new dependencies or imports
5. Preserve the existing logging behavior
6. The fix should handle edge cases gracefully
'''


class ClaudeClient:
    """
    Client for interacting with Claude API for code diagnosis.
    """
    
    def __init__(self, config: AgentConfig):
        """
        Initialize the Claude client.
        
        Args:
            config: Agent configuration
        """
        self.config = config
        self._client = None
    
    @property
    def client(self):
        """Lazy-load the Anthropic client."""
        if self._client is None:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.config.anthropic_api_key)
            except ImportError:
                raise ImportError(
                    "The 'anthropic' package is required. "
                    "Install it with: pip install anthropic"
                )
        return self._client
    
    def diagnose_error(
        self,
        error: ErrorEvent,
        current_code: str
    ) -> Optional[FixSuggestion]:
        """
        Send an error to Claude for diagnosis and get a fix suggestion.
        
        Args:
            error: The error event to diagnose
            current_code: The current source code of the application
            
        Returns:
            FixSuggestion if successful, None otherwise
        """
        # Build the prompt
        prompt = DIAGNOSTIC_PROMPT.format(
            exception_type=error.exception_type or "Unknown",
            error_log=error.message,
            current_code=current_code
        )
        
        logger.info(f"Sending error to Claude for diagnosis: {error.exception_type}")
        logger.debug(f"Prompt length: {len(prompt)} characters")
        
        try:
            response = self.client.messages.create(
                model=self.config.claude_model,
                max_tokens=2000,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
        except Exception as e:
            logger.error(f"Claude API error: {e}")
            return None
        
        # Extract the response text
        if not response.content:
            logger.error("Empty response from Claude")
            return None
        
        response_text = response.content[0].text
        logger.debug(f"Claude response:\n{response_text}")
        
        # Parse the response
        fix = self._parse_response(response_text)
        
        if fix:
            # Add metadata
            fix.model_used = self.config.claude_model
            fix.prompt_tokens = response.usage.input_tokens
            fix.completion_tokens = response.usage.output_tokens
            
            logger.info(
                f"Fix generated: {fix.explanation[:100]}... "
                f"(tokens: {fix.prompt_tokens}+{fix.completion_tokens})"
            )
        
        return fix
    
    def _parse_response(self, response_text: str) -> Optional[FixSuggestion]:
        """
        Parse Claude's response into a FixSuggestion.
        
        Args:
            response_text: Raw response from Claude
            
        Returns:
            FixSuggestion if parsing succeeds, None otherwise
        """
        # Extract sections using regex
        analysis_match = re.search(
            r"<analysis>(.*?)</analysis>",
            response_text,
            re.DOTALL
        )
        fix_match = re.search(
            r"<fix>(.*?)</fix>",
            response_text,
            re.DOTALL
        )
        explanation_match = re.search(
            r"<explanation>(.*?)</explanation>",
            response_text,
            re.DOTALL
        )
        
        # All sections are required
        if not all([analysis_match, fix_match, explanation_match]):
            logger.warning("Failed to parse Claude response - missing sections")
            logger.debug(f"Response was: {response_text}")
            return None
        
        analysis = analysis_match.group(1).strip()
        code_fix = fix_match.group(1).strip()
        explanation = explanation_match.group(1).strip()
        
        # Clean up code fix (remove markdown code blocks if present)
        code_fix = self._clean_code_block(code_fix)
        
        # Basic validation
        if not code_fix or len(code_fix) < 10:
            logger.warning("Fix code seems too short or empty")
            return None
        
        # Check for function definition
        if "def " not in code_fix:
            logger.warning("Fix code doesn't contain a function definition")
            return None
        
        return FixSuggestion(
            analysis=analysis,
            code_fix=code_fix,
            explanation=explanation,
            confidence=self._estimate_confidence(analysis, code_fix)
        )
    
    def _clean_code_block(self, code: str) -> str:
        """
        Remove markdown code block markers if present.
        
        Args:
            code: Code string that might have markdown markers
            
        Returns:
            Cleaned code string
        """
        # Remove ```python or ``` markers
        code = re.sub(r"^```python\s*\n?", "", code)
        code = re.sub(r"^```\s*\n?", "", code)
        code = re.sub(r"\n?```\s*$", "", code)
        return code.strip()
    
    def _estimate_confidence(self, analysis: str, code_fix: str) -> float:
        """
        Estimate confidence in the fix based on response characteristics.
        
        This is a heuristic - not a true confidence score.
        
        Args:
            analysis: The analysis text
            code_fix: The suggested fix code
            
        Returns:
            Confidence score between 0 and 1
        """
        confidence = 0.5  # Base confidence
        
        # Higher confidence if analysis is detailed
        if len(analysis) > 50:
            confidence += 0.1
        
        # Higher confidence if fix is substantial but not too long
        if 50 < len(code_fix) < 500:
            confidence += 0.1
        
        # Higher confidence if common fix patterns are present
        fix_patterns = [
            "try:", "except:", "if ", "is not None",
            ".get(", "return", "raise"
        ]
        for pattern in fix_patterns:
            if pattern in code_fix:
                confidence += 0.05
        
        # Cap at 0.95 (never 100% confident)
        return min(confidence, 0.95)
    
    def validate_fix_syntax(self, code_fix: str) -> tuple[bool, str]:
        """
        Validate that the fix code has valid Python syntax.
        
        Args:
            code_fix: The code to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            compile(code_fix, "<fix>", "exec")
            return True, ""
        except SyntaxError as e:
            return False, f"Syntax error at line {e.lineno}: {e.msg}"


def create_claude_client(config: Optional[AgentConfig] = None) -> ClaudeClient:
    """
    Factory function to create a ClaudeClient.
    
    Args:
        config: Optional configuration (uses default if not provided)
        
    Returns:
        ClaudeClient instance
    """
    if config is None:
        from .config import load_config
        config = load_config()
    
    return ClaudeClient(config)
