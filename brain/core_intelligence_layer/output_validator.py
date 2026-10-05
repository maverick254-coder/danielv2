"""Lightweight final-response validator for Daniel."""

import re
from typing import Tuple


def validate_response(text: str, user_requested_code: bool = False) -> tuple[bool, str]:
    """
    Returns (is_clean, cleaned_text).
    Strips internal plumbing that leaked into the response.
    """
    cleaned = str(text or "").strip()
    issues = []

    if re.search(r'^(\s*\{|\s*\[)', cleaned):
        issues.append("response_starts_with_json")
        cleaned = re.sub(r'^\s*[\{\[].*?[\}\]]\s*', '', cleaned, flags=re.DOTALL).strip()

    if not user_requested_code and '```' in cleaned:
        issues.append("unexpected_code_block")
        cleaned = re.sub(r'```[\s\S]*?```', '', cleaned).strip()

    tool_patterns = [r'"action"\s*:', r'"tool_call"\s*:', r'"function"\s*:']
    for pattern in tool_patterns:
        if re.search(pattern, cleaned):
            issues.append("tool_plumbing")
            cleaned = re.sub(pattern, '', cleaned)

    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
    return (len(issues) == 0, cleaned)