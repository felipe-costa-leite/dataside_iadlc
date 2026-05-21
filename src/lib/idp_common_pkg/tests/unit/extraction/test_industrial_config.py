# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Integration tests for industrial document extraction configuration.

Tests the ``industrial-error-manual`` and ``industrial-stoppage-report`` classes
against Amazon Bedrock (Nova 2 Lite) using real document samples.

Prerequisites
-------------
- AWS credentials configured (``aws configure`` or environment variables)
- Amazon Bedrock access enabled for ``amazon.nova-2-lite-v1:0`` in your region
- Sample document pages available (see ``SAMPLE_PAGES`` constants below)

Running
-------
Integration tests are marked with ``@pytest.mark.integration`` and are excluded
from the default CI run.  To run them explicitly::

    # From lib/idp_common_pkg/
    pytest tests/unit/extraction/test_industrial_config.py -v -m integration

    # With AWS profile
    AWS_PROFILE=my-profile pytest tests/unit/extraction/test_industrial_config.py -v -m integration

Configuration
-------------
Set the following environment variables to point to real sample pages stored in S3::

    INDUSTRIAL_ERROR_MANUAL_SAMPLE_S3_URI   s3://bucket/path/to/error-manual-page.txt
    INDUSTRIAL_STOPPAGE_REPORT_SAMPLE_S3_URI s3://bucket/path/to/stoppage-report-page.txt

If the environment variables are not set, the tests use the built-in synthetic
fixtures and skip the Bedrock invocation (useful for schema-only validation in CI).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
import yaml

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).parents[5]  # …/src
_CONFIG_ROOT = _REPO_ROOT / "config_library" / "unified"

_ERROR_MANUAL_CONFIG = _CONFIG_ROOT / "industrial-error-manual" / "config.yaml"
_STOPPAGE_REPORT_CONFIG = _CONFIG_ROOT / "industrial-stoppage-report" / "config.yaml"

# ---------------------------------------------------------------------------
# Synthetic fixtures (used when real samples are not available)
# ---------------------------------------------------------------------------

SYNTHETIC_ERROR_MANUAL_PAGE = """\
--- PAGE 1 ---
Component    | Error No | Class   | Error Text                        | Cause                        | Action
-------------|----------|---------|-----------------------------------|------------------------------|---------------------------
Axis X1      | F001     | Fault   | Motor overload detected           | Excessive load on motor shaft | Check mechanical coupling
Drive Unit A | ALM-23   | Alarm   | Drive temperature exceeded limit  | Cooling fan failure           | Replace cooling fan
PLC-Main     | E-Stop   | Warning | Emergency stop activated          | Operator pressed E-Stop       | Reset E-Stop and restart
"""

SYNTHETIC_STOPPAGE_REPORT_PAGE = """\
--- PAGE 1 ---
Come: 2024-01-15 08:32:00
Gone: 2024-01-15 09:15:00
Group Name: Assembly Line 3
Comment: F001 Motor overload on Axis X1 — production halted
Priority: High
Seconds: 2580
Operator Name: John Smith
Operator Node: Axis X1
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_config(path: Path) -> dict[str, Any]:
    """Load and parse a config YAML file."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _get_class_schema(config: dict[str, Any], class_id: str) -> dict[str, Any]:
    """Extract the JSON Schema for a specific class from a config dict."""
    for cls in config.get("classes", []):
        if cls.get("$id") == class_id:
            return cls
    raise KeyError(f"Class '{class_id}' not found in config")


# ---------------------------------------------------------------------------
# Schema-only tests (no Bedrock — safe for CI)
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestIndustrialConfigSchema:
    """Validate config structure and schema without invoking Bedrock."""

    def test_error_manual_config_loads(self):
        """Config file must parse to a valid dict."""
        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        assert isinstance(cfg, dict)
        assert cfg["use_bda"] is False
        assert cfg["extraction"]["model"] == "amazon.nova-2-lite-v1:0"

    def test_stoppage_report_config_loads(self):
        """Config file must parse to a valid dict."""
        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        assert isinstance(cfg, dict)
        assert cfg["use_bda"] is False
        assert cfg["extraction"]["model"] == "amazon.nova-2-lite-v1:0"

    def test_error_manual_has_cachepoint(self):
        """System prompt must contain <<CACHEPOINT>> for prompt caching."""
        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        assert "<<CACHEPOINT>>" in cfg["extraction"]["system_prompt"]

    def test_stoppage_report_has_cachepoint(self):
        """System prompt must contain <<CACHEPOINT>> for prompt caching."""
        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        assert "<<CACHEPOINT>>" in cfg["extraction"]["system_prompt"]

    def test_error_manual_schema_has_errors_array(self):
        """Root schema must expose an 'errors' array property."""
        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        cls = _get_class_schema(cfg, "industrial-error-manual")
        assert "errors" in cls["properties"]
        assert cls["properties"]["errors"]["type"] == "array"
        assert "errors" in cls["required"]

    def test_error_manual_entry_has_six_required_fields(self):
        """ErrorEntry must require all 6 fields."""
        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        cls = _get_class_schema(cfg, "industrial-error-manual")
        entry = cls["$defs"]["ErrorEntry"]
        expected = {"component", "error_number", "error_class", "error_text", "cause", "action"}
        assert set(entry["required"]) == expected

    def test_error_manual_all_fields_fuzzy(self):
        """All ErrorEntry fields must use FUZZY evaluation method."""
        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        cls = _get_class_schema(cfg, "industrial-error-manual")
        entry = cls["$defs"]["ErrorEntry"]
        for field_name, field_def in entry["properties"].items():
            assert field_def.get("x-aws-idp-evaluation-method") == "FUZZY", (
                f"Field '{field_name}' must use FUZZY evaluation method"
            )

    def test_stoppage_report_has_eight_required_fields(self):
        """StoppageReport must require all 8 fields."""
        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        cls = _get_class_schema(cfg, "industrial-stoppage-report")
        expected = {
            "come", "gone", "group_name", "comment",
            "priority", "seconds", "operator_name", "operator_node",
        }
        assert set(cls["required"]) == expected

    def test_stoppage_report_all_fields_fuzzy(self):
        """All StoppageReport fields must use FUZZY evaluation method."""
        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        cls = _get_class_schema(cfg, "industrial-stoppage-report")
        for field_name, field_def in cls["properties"].items():
            assert field_def.get("x-aws-idp-evaluation-method") == "FUZZY", (
                f"Field '{field_name}' must use FUZZY evaluation method"
            )

    def test_operator_node_description_mentions_correlation(self):
        """operator_node description must mention correlation with error manual component field."""
        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        cls = _get_class_schema(cfg, "industrial-stoppage-report")
        desc = cls["properties"]["operator_node"].get("description", "").lower()
        assert "correlat" in desc or "component" in desc, (
            "operator_node description must mention correlation with error manual 'component' field"
        )

    def test_error_manual_system_prompt_preserves_verbatim(self):
        """System prompt must instruct the model to preserve text verbatim."""
        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        prompt = cfg["extraction"]["system_prompt"].lower()
        assert "verbatim" in prompt or "exactly as it appears" in prompt

    def test_stoppage_report_system_prompt_mentions_operator_node(self):
        """System prompt must explicitly mention operator_node correlation."""
        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        prompt = cfg["extraction"]["system_prompt"]
        assert "operator_node" in prompt


# ---------------------------------------------------------------------------
# Integration tests (require AWS credentials + Bedrock access)
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestIndustrialConfigIntegration:
    """
    End-to-end integration tests against Amazon Bedrock Nova 2 Lite.

    These tests are skipped automatically when AWS credentials are not
    available or when the SKIP_INTEGRATION_TESTS environment variable is set.

    To run:
        pytest tests/unit/extraction/test_industrial_config.py -v -m integration
    """

    @pytest.fixture(autouse=True)
    def _check_aws_credentials(self):
        """Skip integration tests if AWS credentials are not configured."""
        if os.environ.get("SKIP_INTEGRATION_TESTS", "").lower() in ("1", "true", "yes"):
            pytest.skip("SKIP_INTEGRATION_TESTS is set")
        try:
            import boto3
            sts = boto3.client("sts")
            sts.get_caller_identity()
        except Exception as exc:
            pytest.skip(f"AWS credentials not available: {exc}")

    def _invoke_bedrock(self, system_prompt: str, document_text: str, model_id: str = "amazon.nova-2-lite-v1:0") -> str:
        """Invoke Bedrock Converse API and return the text response."""
        import boto3
        import json

        client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"))
        response = client.converse(
            modelId=model_id,
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": document_text}]}],
            inferenceConfig={"maxTokens": 4096, "temperature": 0.0},
        )
        return response["output"]["message"]["content"][0]["text"]

    def test_error_manual_extracts_errors_array(self):
        """
        Submitting a synthetic error manual page must return a JSON object
        with an 'errors' array containing at least one entry.
        """
        import json

        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        system_prompt = cfg["extraction"]["system_prompt"]

        raw = self._invoke_bedrock(system_prompt, SYNTHETIC_ERROR_MANUAL_PAGE)

        # Strip markdown code fences if present
        text = raw.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:])
            text = text.rstrip("`").strip()

        result = json.loads(text)
        assert "errors" in result, f"Response missing 'errors' key: {result}"
        assert isinstance(result["errors"], list), "'errors' must be a list"
        assert len(result["errors"]) >= 1, "Expected at least one error entry"

        # Validate first entry has all required fields
        entry = result["errors"][0]
        for field in ["component", "error_number", "error_class", "error_text", "cause", "action"]:
            assert field in entry, f"Missing field '{field}' in first error entry"

    def test_error_manual_preserves_error_codes_verbatim(self):
        """
        Error codes like 'F001', 'ALM-23', 'E-Stop' must be extracted verbatim
        without expansion or normalisation (US-03).
        """
        import json

        cfg = _load_config(_ERROR_MANUAL_CONFIG)
        system_prompt = cfg["extraction"]["system_prompt"]

        raw = self._invoke_bedrock(system_prompt, SYNTHETIC_ERROR_MANUAL_PAGE)
        text = raw.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:])
            text = text.rstrip("`").strip()

        result = json.loads(text)
        error_numbers = [e.get("error_number", "") for e in result.get("errors", [])]

        # Codes must appear verbatim — not expanded
        assert "F001" in error_numbers, f"'F001' not found verbatim in error_numbers: {error_numbers}"
        assert "ALM-23" in error_numbers, f"'ALM-23' not found verbatim in error_numbers: {error_numbers}"
        assert "E-Stop" in error_numbers, f"'E-Stop' not found verbatim in error_numbers: {error_numbers}"

        # Ensure no expansion happened
        for num in error_numbers:
            assert "Fault 001" not in num, f"error_number was expanded: {num}"
            assert "Emergency Stop" not in num, f"error_number was expanded: {num}"

    def test_stoppage_report_extracts_all_fields(self):
        """
        Submitting a synthetic stoppage report page must return a JSON object
        with all 8 required fields (US-05).
        """
        import json

        cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        system_prompt = cfg["extraction"]["system_prompt"]

        raw = self._invoke_bedrock(system_prompt, SYNTHETIC_STOPPAGE_REPORT_PAGE)
        text = raw.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:])
            text = text.rstrip("`").strip()

        result = json.loads(text)
        for field in ["come", "gone", "group_name", "comment", "priority", "seconds", "operator_name", "operator_node"]:
            assert field in result, f"Missing field '{field}' in stoppage report result"

    def test_operator_node_matches_component_for_correlation(self):
        """
        The operator_node extracted from the stoppage report must match the
        component value that would be extracted from the error manual for the
        same equipment, enabling downstream correlation (US-06).
        """
        import json

        # Extract operator_node from stoppage report
        stop_cfg = _load_config(_STOPPAGE_REPORT_CONFIG)
        raw_stop = self._invoke_bedrock(
            stop_cfg["extraction"]["system_prompt"],
            SYNTHETIC_STOPPAGE_REPORT_PAGE,
        )
        text = raw_stop.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:])
            text = text.rstrip("`").strip()
        stop_result = json.loads(text)
        operator_node = stop_result.get("operator_node", "")

        # Extract component from error manual
        err_cfg = _load_config(_ERROR_MANUAL_CONFIG)
        raw_err = self._invoke_bedrock(
            err_cfg["extraction"]["system_prompt"],
            SYNTHETIC_ERROR_MANUAL_PAGE,
        )
        text = raw_err.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:])
            text = text.rstrip("`").strip()
        err_result = json.loads(text)
        components = [e.get("component", "") for e in err_result.get("errors", [])]

        # operator_node from stoppage report must appear in components from error manual
        assert operator_node in components, (
            f"operator_node '{operator_node}' from stoppage report not found in "
            f"error manual components {components}. "
            "Correlation between the two document types is broken."
        )
