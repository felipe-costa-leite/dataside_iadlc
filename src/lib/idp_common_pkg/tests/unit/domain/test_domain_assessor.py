# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Unit tests for idp_common.domain.domain_assessor."""

from __future__ import annotations

import pytest

from idp_common.domain.domain_assessor import (
    AssessmentResult,
    apply_business_rules,
    assess_domain,
)
from idp_common.domain.domain_classifier import ClassificationResult


@pytest.mark.unit
class TestAssessmentResult:

    def test_assessment_result_to_dict(self):
        result = AssessmentResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
            assessment_notes="Test notes",
            needs_review=False,
        )
        result_dict = result.to_dict()
        assert result_dict["domain_category"] == "machine-manual"
        assert result_dict["machine_type"] == "CNC-Lathe"
        assert result_dict["assessment_notes"] == "Test notes"

    def test_assessment_result_defaults(self):
        result = AssessmentResult()
        assert result.domain_category == "other"
        assert result.severity == "medium"
        assert result.confidence == 0.0
        assert result.needs_review is False


@pytest.mark.unit
class TestAssessDomain:

    def test_assess_machine_manual(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
        )
        result = assess_domain(classification)
        assert result.domain_category == "machine-manual"
        assert result.machine_type == "CNC-Lathe"
        assert "Machine manual" in result.assessment_notes
        assert "spindle-vibration" in result.assessment_notes

    def test_assess_stoppage_report(self):
        classification = ClassificationResult(
            domain_category="stoppage-report",
            machine_type="Hydraulic-Press",
            failure_mode="pressure-drop",
            severity="critical",
            confidence=0.92,
        )
        result = assess_domain(classification)
        assert result.domain_category == "stoppage-report"
        assert "Stoppage report" in result.assessment_notes
        assert "critical" in result.assessment_notes.lower()

    def test_assess_maintenance_log(self):
        classification = ClassificationResult(
            domain_category="maintenance-log",
            machine_type="Assembly-Robot",
            failure_mode="servo-error",
            severity="medium",
            confidence=0.78,
        )
        result = assess_domain(classification)
        assert result.domain_category == "maintenance-log"
        assert "Maintenance log" in result.assessment_notes

    def test_assess_unknown_domain(self):
        classification = ClassificationResult(
            domain_category="other",
            machine_type="",
            failure_mode="",
            severity="medium",
            confidence=0.45,
        )
        result = assess_domain(classification)
        assert result.domain_category == "other"
        assert "could not be determined" in result.assessment_notes

    def test_assess_low_confidence_adds_review_note(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.55,
            needs_review=True,
        )
        result = assess_domain(classification)
        assert "manual review" in result.assessment_notes.lower()

    def test_assess_high_confidence_adds_confidence_note(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.95,
        )
        result = assess_domain(classification)
        assert "High confidence" in result.assessment_notes

    def test_assess_with_metadata_large_document(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
        )
        metadata = {"page_count": 150, "chart_count": 8}
        result = assess_domain(classification, metadata)
        assert "Large document" in result.assessment_notes
        assert "Multiple charts" in result.assessment_notes

    def test_assess_with_metadata_small_document(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
        )
        metadata = {"page_count": 10, "chart_count": 1}
        result = assess_domain(classification, metadata)
        assert "Large document" not in result.assessment_notes


@pytest.mark.unit
class TestApplyBusinessRules:

    def test_critical_severity_requires_immediate_review(self):
        classification = ClassificationResult(
            domain_category="stoppage-report",
            machine_type="Hydraulic-Press",
            failure_mode="pressure-drop",
            severity="critical",
            confidence=0.92,
        )
        rules = apply_business_rules(classification)
        assert rules.get("immediate_review_required") is True
        assert rules.get("escalation_level") == "urgent"

    def test_low_confidence_requires_manual_review(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.45,
        )
        rules = apply_business_rules(classification)
        assert rules.get("manual_review_required") is True

    def test_unknown_machine_type_requires_verification(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
        )
        rules = apply_business_rules(classification)
        assert rules.get("machine_type_verification_required") is True

    def test_large_document_with_many_charts_recommends_detailed_analysis(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
        )
        metadata = {"page_count": 150, "chart_count": 10}
        rules = apply_business_rules(classification, metadata)
        assert rules.get("detailed_analysis_recommended") is True

    def test_no_rules_applied_for_normal_case(self):
        classification = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="medium",
            confidence=0.85,
        )
        metadata = {"page_count": 50, "chart_count": 2}
        rules = apply_business_rules(classification, metadata)
        assert len(rules) == 0

    def test_multiple_rules_applied_simultaneously(self):
        classification = ClassificationResult(
            domain_category="stoppage-report",
            machine_type="",
            failure_mode="pressure-drop",
            severity="critical",
            confidence=0.45,
        )
        rules = apply_business_rules(classification)
        assert rules.get("immediate_review_required") is True
        assert rules.get("manual_review_required") is True
        assert rules.get("machine_type_verification_required") is True
