# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Unit tests for idp_common.domain.domain_classifier."""

from __future__ import annotations

import pytest

from idp_common.domain.domain_classifier import (
    ClassificationResult,
    parse_bedrock_response,
    validate_domain_category,
    validate_severity,
)


@pytest.mark.unit
class TestClassificationResult:

    def test_classification_result_to_dict(self):
        result = ClassificationResult(
            domain_category="machine-manual",
            machine_type="CNC-Lathe",
            failure_mode="spindle-vibration",
            severity="high",
            confidence=0.85,
            needs_review=False,
            status="success",
        )
        result_dict = result.to_dict()
        assert result_dict["domain_category"] == "machine-manual"
        assert result_dict["machine_type"] == "CNC-Lathe"
        assert result_dict["confidence"] == 0.85
        assert result_dict["status"] == "success"

    def test_classification_result_defaults(self):
        result = ClassificationResult()
        assert result.domain_category == "other"
        assert result.severity == "medium"
        assert result.confidence == 0.0
        assert result.needs_review is False


@pytest.mark.unit
class TestParseBedrocResponse:

    def test_parse_valid_machine_manual_response(self):
        response = {
            "content": [
                {
                    "text": "domain_category: machine-manual\n"
                    "machine_type: CNC-Lathe\n"
                    "failure_mode: spindle-vibration\n"
                    "severity: high\n"
                    "confidence: 0.85"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.domain_category == "machine-manual"
        assert result.machine_type == "CNC-Lathe"
        assert result.failure_mode == "spindle-vibration"
        assert result.severity == "high"
        assert result.confidence == 0.85
        assert result.needs_review is False
        assert result.status == "success"

    def test_parse_stoppage_report_response(self):
        response = {
            "content": [
                {
                    "text": "domain_category: stoppage-report\n"
                    "machine_type: Hydraulic-Press\n"
                    "failure_mode: pressure-drop\n"
                    "severity: critical\n"
                    "confidence: 0.92"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.domain_category == "stoppage-report"
        assert result.severity == "critical"
        assert result.confidence == 0.92

    def test_parse_marks_for_review_low_confidence(self):
        response = {
            "content": [
                {
                    "text": "domain_category: machine-manual\n"
                    "machine_type: Unknown\n"
                    "failure_mode: unknown\n"
                    "severity: medium\n"
                    "confidence: 0.45"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.needs_review is True
        assert result.status == "needs_review"

    def test_parse_invalid_domain_category_defaults_to_other(self):
        response = {
            "content": [
                {
                    "text": "domain_category: invalid-category\n"
                    "machine_type: Test\n"
                    "failure_mode: test\n"
                    "severity: medium\n"
                    "confidence: 0.8"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.domain_category == "other"

    def test_parse_invalid_severity_defaults_to_medium(self):
        response = {
            "content": [
                {
                    "text": "domain_category: machine-manual\n"
                    "machine_type: Test\n"
                    "failure_mode: test\n"
                    "severity: invalid-severity\n"
                    "confidence: 0.8"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.severity == "medium"

    def test_parse_invalid_confidence_defaults_to_0_5(self):
        response = {
            "content": [
                {
                    "text": "domain_category: machine-manual\n"
                    "machine_type: Test\n"
                    "failure_mode: test\n"
                    "severity: medium\n"
                    "confidence: invalid"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.confidence == 0.5

    def test_parse_confidence_clamped_to_0_1_range(self):
        response = {
            "content": [
                {
                    "text": "domain_category: machine-manual\n"
                    "machine_type: Test\n"
                    "failure_mode: test\n"
                    "severity: medium\n"
                    "confidence: 1.5"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.confidence == 1.0

    def test_parse_missing_fields_uses_defaults(self):
        response = {
            "content": [
                {
                    "text": "domain_category: machine-manual\n"
                    "confidence: 0.8"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.domain_category == "machine-manual"
        assert result.machine_type == ""
        assert result.failure_mode == ""
        assert result.severity == "medium"

    def test_parse_invalid_response_not_dict(self):
        with pytest.raises(ValueError, match="Response must be a dictionary"):
            parse_bedrock_response("invalid", min_confidence=0.6)

    def test_parse_invalid_content_not_list(self):
        response = {"content": "invalid"}
        with pytest.raises(ValueError, match="Response must contain 'content' list"):
            parse_bedrock_response(response, min_confidence=0.6)

    def test_parse_empty_content_list(self):
        response = {"content": []}
        with pytest.raises(ValueError, match="Response must contain 'content' list"):
            parse_bedrock_response(response, min_confidence=0.6)

    def test_parse_case_insensitive_keys(self):
        response = {
            "content": [
                {
                    "text": "DOMAIN_CATEGORY: machine-manual\n"
                    "Machine_Type: CNC-Lathe\n"
                    "FAILURE_MODE: spindle-vibration\n"
                    "Severity: high\n"
                    "CONFIDENCE: 0.85"
                }
            ]
        }
        result = parse_bedrock_response(response, min_confidence=0.6)
        assert result.domain_category == "machine-manual"
        assert result.machine_type == "CNC-Lathe"


@pytest.mark.unit
class TestValidateDomainCategory:

    def test_validate_known_categories(self):
        assert validate_domain_category("machine-manual") is True
        assert validate_domain_category("stoppage-report") is True
        assert validate_domain_category("maintenance-log") is True
        assert validate_domain_category("other") is True

    def test_validate_unknown_category(self):
        assert validate_domain_category("invalid") is False
        assert validate_domain_category("unknown") is False


@pytest.mark.unit
class TestValidateSeverity:

    def test_validate_known_severities(self):
        assert validate_severity("critical") is True
        assert validate_severity("high") is True
        assert validate_severity("medium") is True
        assert validate_severity("low") is True

    def test_validate_unknown_severity(self):
        assert validate_severity("invalid") is False
        assert validate_severity("extreme") is False
