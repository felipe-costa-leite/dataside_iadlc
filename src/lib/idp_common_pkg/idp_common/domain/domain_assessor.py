# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Pure logic for assessing domain-specific information."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from idp_common.domain.domain_classifier import ClassificationResult


@dataclass
class AssessmentResult:
    """Result of domain assessment.
    
    Attributes:
        domain_category: Category of the document.
        machine_type: Type of machine.
        failure_mode: Mode of failure.
        severity: Severity level.
        confidence: Overall confidence score.
        assessment_notes: Human-readable assessment notes.
        needs_review: Whether the assessment needs manual review.
    """

    domain_category: str = "other"
    machine_type: str = ""
    failure_mode: str = ""
    severity: str = "medium"
    confidence: float = 0.0
    assessment_notes: str = ""
    needs_review: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "domain_category": self.domain_category,
            "machine_type": self.machine_type,
            "failure_mode": self.failure_mode,
            "severity": self.severity,
            "confidence": self.confidence,
            "assessment_notes": self.assessment_notes,
            "needs_review": self.needs_review,
        }


def assess_domain(
    classification: ClassificationResult, document_metadata: dict[str, Any] | None = None
) -> AssessmentResult:
    """Assess domain-specific information based on classification.
    
    Applies business rules and generates assessment notes.
    
    Args:
        classification: Classification result from parse_bedrock_response.
        document_metadata: Optional metadata about the document (e.g., page count, chart count).
    
    Returns:
        AssessmentResult with assessment notes and business rule applications.
    """
    if document_metadata is None:
        document_metadata = {}

    result = AssessmentResult(
        domain_category=classification.domain_category,
        machine_type=classification.machine_type,
        failure_mode=classification.failure_mode,
        severity=classification.severity,
        confidence=classification.confidence,
        needs_review=classification.needs_review,
    )

    # Generate assessment notes based on domain category
    notes = _generate_assessment_notes(classification, document_metadata)
    result.assessment_notes = notes

    return result


def _generate_assessment_notes(
    classification: ClassificationResult, metadata: dict[str, Any]
) -> str:
    """Generate human-readable assessment notes.
    
    Args:
        classification: Classification result.
        metadata: Document metadata.
    
    Returns:
        Assessment notes as a string.
    """
    notes_parts = []

    # Add domain-specific notes
    if classification.domain_category == "machine-manual":
        notes_parts.append(f"Machine manual for {classification.machine_type}.")
        if classification.failure_mode:
            notes_parts.append(f"Potential failure mode: {classification.failure_mode}.")

    elif classification.domain_category == "stoppage-report":
        notes_parts.append("Stoppage report detected.")
        if classification.failure_mode:
            notes_parts.append(f"Failure mode: {classification.failure_mode}.")
        if classification.severity:
            notes_parts.append(f"Severity: {classification.severity}.")

    elif classification.domain_category == "maintenance-log":
        notes_parts.append("Maintenance log detected.")
        if classification.machine_type:
            notes_parts.append(f"Machine: {classification.machine_type}.")

    else:
        notes_parts.append("Document domain could not be determined.")

    # Add confidence note
    if classification.confidence < 0.6:
        notes_parts.append("Low confidence classification - manual review recommended.")
    elif classification.confidence < 0.8:
        notes_parts.append("Moderate confidence classification.")
    else:
        notes_parts.append("High confidence classification.")

    # Add metadata-based notes
    if metadata:
        page_count = metadata.get("page_count", 0)
        chart_count = metadata.get("chart_count", 0)

        if page_count > 100:
            notes_parts.append(f"Large document ({page_count} pages).")
        if chart_count > 5:
            notes_parts.append(f"Multiple charts detected ({chart_count}).")

    return " ".join(notes_parts)


def apply_business_rules(
    classification: ClassificationResult, metadata: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Apply business rules to classification result.
    
    Args:
        classification: Classification result.
        metadata: Optional document metadata.
    
    Returns:
        Dictionary with applied business rules and recommendations.
    """
    if metadata is None:
        metadata = {}

    rules_applied = {}

    # Rule 1: Critical severity requires immediate review
    if classification.severity == "critical":
        rules_applied["immediate_review_required"] = True
        rules_applied["escalation_level"] = "urgent"

    # Rule 2: Low confidence requires manual review
    if classification.confidence < 0.6:
        rules_applied["manual_review_required"] = True

    # Rule 3: Unknown machine type requires verification
    if not classification.machine_type or classification.machine_type == "unknown":
        rules_applied["machine_type_verification_required"] = True

    # Rule 4: Large documents with multiple charts need detailed analysis
    page_count = metadata.get("page_count", 0)
    chart_count = metadata.get("chart_count", 0)

    if page_count > 100 and chart_count > 5:
        rules_applied["detailed_analysis_recommended"] = True

    return rules_applied
