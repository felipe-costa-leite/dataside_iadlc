# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Lambda function for classifying document domain using Bedrock Claude."""

from __future__ import annotations

import json
import os
from typing import Any

import boto3
from aws_lambda_powertools import Logger, Tracer

from idp_common.domain import assess_domain, parse_bedrock_response

logger = Logger()
tracer = Tracer()

bedrock_client = boto3.client("bedrock-runtime")
s3_client = boto3.client("s3")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Classify document domain using Bedrock Claude.
    
    Args:
        event: Step Functions event with:
            - doc_id: Document ID
            - consolidated_text_s3_uri: S3 URI of consolidated text
            - chart_summary_s3_uri: S3 URI of chart summary
        context: Lambda context object
    
    Returns:
        Dictionary with:
            - domain_category: Category of the document
            - machine_type: Type of machine
            - failure_mode: Mode of failure
            - severity: Severity level
            - confidence: Classification confidence
            - needs_review: Whether manual review is needed
    
    Raises:
        ValueError: If required parameters are missing
        Exception: If Bedrock or S3 calls fail
    """
    logger.info("Starting domain classification", extra={"event": event})

    # Extract parameters
    doc_id = event.get("doc_id")
    consolidated_text_s3_uri = event.get("consolidated_text_s3_uri")
    chart_summary_s3_uri = event.get("chart_summary_s3_uri")

    if not all([doc_id, consolidated_text_s3_uri, chart_summary_s3_uri]):
        raise ValueError(
            "Missing required parameters: doc_id, consolidated_text_s3_uri, chart_summary_s3_uri"
        )

    # Read consolidated text from S3
    try:
        logger.info("Reading consolidated text from S3", extra={"uri": consolidated_text_s3_uri})
        consolidated_text = _read_s3_file(consolidated_text_s3_uri)
        logger.info("Consolidated text read successfully", extra={"size": len(consolidated_text)})
    except Exception as e:
        logger.error("Failed to read consolidated text", extra={"error": str(e)})
        raise

    # Read chart summary from S3
    try:
        logger.info("Reading chart summary from S3", extra={"uri": chart_summary_s3_uri})
        chart_summary = _read_s3_file(chart_summary_s3_uri)
        logger.info("Chart summary read successfully", extra={"size": len(chart_summary)})
    except Exception as e:
        logger.error("Failed to read chart summary", extra={"error": str(e)})
        # Chart summary is optional, continue without it
        chart_summary = ""

    # Build prompt for Bedrock Claude
    prompt = _build_classification_prompt(consolidated_text, chart_summary)

    logger.info("Calling Bedrock Claude", extra={"model_id": os.getenv("BEDROCK_MODEL_ID")})

    # Call Bedrock Claude
    try:
        model_id = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0")

        response = bedrock_client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(
                {
                    "anthropic_version": "bedrock-2023-06-01",
                    "max_tokens": 1024,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ),
        )

        response_body = json.loads(response["body"].read())
        logger.info("Bedrock response received", extra={"response": response_body})
    except Exception as e:
        logger.error("Bedrock call failed", extra={"error": str(e)})
        raise

    # Parse response
    min_confidence = float(os.getenv("MIN_CLASSIFICATION_CONFIDENCE", "0.6"))
    classification_result = parse_bedrock_response(response_body, min_confidence=min_confidence)

    logger.info(
        "Classification result",
        extra={
            "domain_category": classification_result.domain_category,
            "confidence": classification_result.confidence,
            "needs_review": classification_result.needs_review,
        },
    )

    # Assess domain
    assessment_result = assess_domain(classification_result)

    # Save assessment to S3
    working_bucket = os.getenv("WORKING_BUCKET")
    if not working_bucket:
        raise ValueError("WORKING_BUCKET environment variable not set")

    assessment_data = {
        "doc_id": doc_id,
        "domain_category": assessment_result.domain_category,
        "machine_type": assessment_result.machine_type,
        "failure_mode": assessment_result.failure_mode,
        "severity": assessment_result.severity,
        "confidence": assessment_result.confidence,
        "assessment_notes": assessment_result.assessment_notes,
        "needs_review": assessment_result.needs_review,
        "classification_timestamp": _get_iso_timestamp(),
    }

    assessment_key = f"domain/{doc_id}/assessment.json"

    try:
        logger.info("Saving assessment to S3", extra={"bucket": working_bucket, "key": assessment_key})

        s3_client.put_object(
            Bucket=working_bucket,
            Key=assessment_key,
            Body=json.dumps(assessment_data, indent=2),
            ContentType="application/json",
        )

        logger.info("Assessment saved successfully")
    except Exception as e:
        logger.error("Failed to save assessment", extra={"error": str(e)})
        raise

    # Return result
    return {
        "domain_category": assessment_result.domain_category,
        "machine_type": assessment_result.machine_type,
        "failure_mode": assessment_result.failure_mode,
        "severity": assessment_result.severity,
        "confidence": assessment_result.confidence,
        "needs_review": assessment_result.needs_review,
        "assessment_notes": assessment_result.assessment_notes,
    }


def _read_s3_file(s3_uri: str) -> str:
    """Read file content from S3 URI.
    
    Args:
        s3_uri: S3 URI in format s3://bucket/key
    
    Returns:
        File content as string
    """
    s3_parts = s3_uri.replace("s3://", "").split("/", 1)
    bucket = s3_parts[0]
    key = s3_parts[1] if len(s3_parts) > 1 else ""

    response = s3_client.get_object(Bucket=bucket, Key=key)
    return response["Body"].read().decode("utf-8")


def _build_classification_prompt(consolidated_text: str, chart_summary: str) -> str:
    """Build prompt for Bedrock Claude classification.
    
    Args:
        consolidated_text: Consolidated document text
        chart_summary: Summary of charts in the document
    
    Returns:
        Prompt string for the model
    """
    prompt = f"""Analyze the following industrial document and classify it.

Document Text:
{consolidated_text[:2000]}  # Limit to first 2000 chars

Chart Summary:
{chart_summary[:500] if chart_summary else "No charts detected"}

Please classify this document and provide the following information in the exact format below:

domain_category: [machine-manual|stoppage-report|maintenance-log|other]
machine_type: [type of machine, e.g., CNC-Lathe, Hydraulic-Press, Assembly-Robot]
failure_mode: [mode of failure if applicable, e.g., spindle-vibration, pressure-drop]
severity: [critical|high|medium|low]
confidence: [0.0-1.0, your confidence in this classification]

Respond with ONLY the above fields, no additional text."""

    return prompt


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO 8601 format."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
