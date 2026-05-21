# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Pure logic for parsing Bedrock domain classification responses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# Known domain categories
KNOWN_DOMAIN_CATEGORIES = {
    "machine-manual",
    "stoppage-report",
    "maintenance-log",
    "other",
}

# Known severity levels
KNOWN_SEVERITIES = {
    "critical",
    "high",
    "medium",
    "low",
}


@dataclass
class ClassificationResult:
    """Result of domain classification.
    
    Attributes:
        domain_category: Category of the document ('machine-manual', 'stoppage-report', etc.).
        machine_type: Type of machine (e.g., 'CNC-Lathe', 'Hydraulic-Press').
        failure_mode: Mode of failure (e.g., 'spindle-vibration', 'pressure-drop').
        severity: Severity level ('critical', 'high', 'medium', 'low').
        confidence: Classification confidence score (0.0-1.0).
        needs_review: Whether the classification needs manual review.
        status: Classification status ('success' or 'needs_review').
        error_message: Optional error message if classification failed.
    """

    domain_category: str = "other"
    machine_type: str = ""
    failure_mode: str = ""
    severity: str = "medium"
    confidence: float = 0.0
    needs_review: bool = False
    status: str = "success"
    error_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "domain_category": self.domain_category,
            "machine_type": self.machine_type,
            "failure_mode": self.failure_mode,
            "severity": self.severity,
            "confidence": self.confidence,
            "needs_review": self.needs_review,
            "status": self.status,
            "error_message": self.error_message,
        }


def parse_bedrock_response(
    response: dict[str, Any], min_confidence: float = 0.6
) -> ClassificationResult:
    """Parse Bedrock Claude classification response.
    
    Extracts structured fields from the model's response and validates them.
    
    Args:
        response: Bedrock response dict with 'content' key containing model output.
        min_confidence: Minimum confidence score to accept classification (0.0-1.0).
    
    Returns:
        ClassificationResult with extracted fields and confidence score.
    
    Raises:
        ValueError: If response format is invalid.
    
    Example:
        >>> response = {
        ...     'content': [
        ...         {
        ...             'text': 'domain_category: machine-manual\\n'
        ...                      'machine_type: CNC-Lathe\\n'
        ...                      'failure_mode: spindle-vibration\\n'
        ...                      'severity: high\\n'
        ...                      'confidence: 0.85'
        ...         }
        ...     ]
        ... }
        >>> result = parse_bedrock_response(response, min_confidence=0.6)
        >>> result.domain_category
        'machine-manual'
    """
    if not isinstance(response, dict):
        raise ValueError("Response must be a dictionary")

    # Extract content from response
    content_list = response.get("content", [])
    if not isinstance(content_list, list) or len(content_list) == 0:
        raise ValueError("Response must contain 'content' list with at least one item")

    # Get text from first content item
    text_content = content_list[0].get("text", "")
    if not isinstance(text_content, str):
        raise ValueError("Content text must be a string")

    # Parse key-value pairs from text
    result = ClassificationResult()
    lines = text_content.strip().split("\n")

    for line in lines:
        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()

        if key == "domain_category":
            # Validate against known categories
            if value in KNOWN_DOMAIN_CATEGORIES:
                result.domain_category = value
            else:
                result.domain_category = "other"

        elif key == "machine_type":
            result.machine_type = value

        elif key == "failure_mode":
            result.failure_mode = value

        elif key == "severity":
            # Validate against known severities
            if value in KNOWN_SEVERITIES:
                result.severity = value
            else:
                result.severity = "medium"

        elif key == "confidence":
            try:
                conf_value = float(value)
                result.confidence = max(0.0, min(1.0, conf_value))
            except ValueError:
                result.confidence = 0.5

    # Mark for review if confidence below threshold
    if result.confidence < min_confidence:
        result.needs_review = True
        result.status = "needs_review"

    return result


def validate_domain_category(category: str) -> bool:
    """Validate if a domain category is known.
    
    Args:
        category: Domain category to validate.
    
    Returns:
        True if category is known, False otherwise.
    """
    return category in KNOWN_DOMAIN_CATEGORIES


def validate_severity(severity: str) -> bool:
    """Validate if a severity level is known.
    
    Args:
        severity: Severity level to validate.
    
    Returns:
        True if severity is known, False otherwise.
    """
    return severity in KNOWN_SEVERITIES
