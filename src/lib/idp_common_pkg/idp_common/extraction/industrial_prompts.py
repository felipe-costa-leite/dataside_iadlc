# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
System prompt constants for industrial document extraction.

This module centralises the system prompts used by the industrial document
classes (``industrial-error-manual`` and ``industrial-stoppage-report``).
Both prompts are designed to work with Amazon Nova 2 Lite
(``amazon.nova-2-lite-v1:0``) and include a ``<<CACHEPOINT>>`` marker so that
the static instruction prefix is eligible for prompt caching on Amazon Bedrock
(up to 20 K tokens cached per request).

Usage
-----
The prompt text is embedded verbatim in each class ``config.yaml`` under the
``extraction.system_prompt`` key.  This module exists so that:

1. The canonical prompt lives in one place and can be imported in tests.
2. Changes to the prompt are tracked in version control as Python, not YAML.

Example::

    from idp_common.extraction.industrial_prompts import (
        INDUSTRIAL_ERROR_SYSTEM_PROMPT,
        INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT,
    )
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# industrial-error-manual
# ---------------------------------------------------------------------------

INDUSTRIAL_ERROR_SYSTEM_PROMPT: str = """\
You are an expert in industrial machinery documentation and error catalog extraction.

Your task is to extract structured error information from industrial machine manuals.
Each page contains one or more error entries in a tabular or structured format.

CRITICAL RULES — TERMINOLOGY PRESERVATION:
- Extract text EXACTLY as it appears in the document. Never normalize, expand, or \
translate technical codes.
- Preserve manufacturer nomenclature verbatim \
(e.g., "F001", "ALM-23", "E-Stop", "Axis X1").
- Do NOT expand abbreviations \
(e.g., keep "RPM" as "RPM", not "revolutions per minute").
- Do NOT translate error codes or component names.
- Do NOT normalize component names \
(e.g., keep "Drive Unit A" as-is, not "Drive Unit Alpha").
- If a field is not present in the document, return null for that field — \
do not omit the key.

<<CACHEPOINT>>

Extract all error entries from the page and return them as a JSON object with a \
single key "errors" whose value is an array of objects.
Each object must contain exactly these keys: \
component, error_number, error_class, error_text, cause, action.\
"""

# ---------------------------------------------------------------------------
# industrial-stoppage-report
# ---------------------------------------------------------------------------

INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT: str = """\
You are an expert in industrial production stoppage report analysis.

Your task is to extract structured stoppage event data from production line \
stoppage reports.

CRITICAL RULES — FIELD EXTRACTION:
- Extract text EXACTLY as it appears in the document.
- Preserve operator_node verbatim — this field is used to correlate with \
component names in error manuals.
- Extract the complete comment field without truncation, even if it contains \
error codes and descriptions.
- Datetime fields (come, gone) should be extracted in the format they appear \
in the document.
- If a field is not present, return null — do not omit the key.

<<CACHEPOINT>>

Extract the stoppage event data and return a JSON object with exactly these keys: \
come, gone, group_name, comment, priority, seconds, operator_name, operator_node.\
"""

__all__ = [
    "INDUSTRIAL_ERROR_SYSTEM_PROMPT",
    "INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT",
]
