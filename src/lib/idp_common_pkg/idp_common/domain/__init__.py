# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Domain classification and assessment module for industrial document processing."""

from __future__ import annotations

from idp_common.domain.domain_assessor import AssessmentResult, assess_domain
from idp_common.domain.domain_classifier import ClassificationResult, parse_bedrock_response

__all__ = [
    "ClassificationResult",
    "parse_bedrock_response",
    "AssessmentResult",
    "assess_domain",
]
