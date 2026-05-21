# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Lambda function for detecting charts in document pages using Rekognition."""

from __future__ import annotations

import json
import os
from typing import Any

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.data_classes.event_source import EventSource
from aws_lambda_powertools.utilities.data_classes.lambda_event import LambdaEvent

from idp_common.chart import parse_rekognition_response

logger = Logger()
tracer = Tracer()

rekognition_client = boto3.client("rekognition")
s3_client = boto3.client("s3")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Detect charts in a document page using Rekognition Custom Labels.
    
    Args:
        event: Step Functions event with:
            - doc_id: Document ID
            - page_id: Page ID
            - page_image_s3_uri: S3 URI of the page image (s3://bucket/key)
            - rekognition_model_arn: ARN of the Rekognition Custom Labels model
        context: Lambda context object
    
    Returns:
        Dictionary with:
            - charts: List of detected charts
            - page_id: Page ID
            - doc_id: Document ID
            - charts_detected: Number of charts detected
    
    Raises:
        ValueError: If required parameters are missing
        Exception: If Rekognition or S3 calls fail
    """
    logger.info("Starting chart detection", extra={"event": event})

    # Extract parameters
    doc_id = event.get("doc_id")
    page_id = event.get("page_id")
    page_image_s3_uri = event.get("page_image_s3_uri")
    rekognition_model_arn = event.get("rekognition_model_arn")

    if not all([doc_id, page_id, page_image_s3_uri, rekognition_model_arn]):
        raise ValueError("Missing required parameters: doc_id, page_id, page_image_s3_uri, rekognition_model_arn")

    # Parse S3 URI
    s3_parts = page_image_s3_uri.replace("s3://", "").split("/", 1)
    bucket = s3_parts[0]
    key = s3_parts[1] if len(s3_parts) > 1 else ""

    logger.info(
        "Parsed S3 URI",
        extra={"bucket": bucket, "key": key, "doc_id": doc_id, "page_id": page_id},
    )

    # Call Rekognition Custom Labels
    try:
        logger.info("Calling Rekognition CustomLabels", extra={"model_arn": rekognition_model_arn})

        response = rekognition_client.detect_custom_labels(
            Image={"S3Object": {"Bucket": bucket, "Name": key}},
            ProjectVersionArn=rekognition_model_arn,
            MinConfidence=float(os.getenv("MIN_DETECTION_CONFIDENCE", "0.5")),
        )

        logger.info("Rekognition response received", extra={"response": response})
    except Exception as e:
        logger.error("Rekognition call failed", extra={"error": str(e)})
        raise

    # Parse response
    min_confidence = float(os.getenv("MIN_DETECTION_CONFIDENCE", "0.5"))
    detection_result = parse_rekognition_response(response, min_confidence=min_confidence)

    logger.info(
        "Charts detected",
        extra={
            "charts_detected": len(detection_result.charts),
            "detection_count": detection_result.detection_count,
        },
    )

    # Save metadata to S3
    working_bucket = os.getenv("WORKING_BUCKET")
    if not working_bucket:
        raise ValueError("WORKING_BUCKET environment variable not set")

    metadata = {
        "doc_id": doc_id,
        "page_id": page_id,
        "charts": [chart.to_dict() for chart in detection_result.charts],
        "detection_timestamp": _get_iso_timestamp(),
    }

    metadata_key = f"charts/{doc_id}/{page_id}/charts.json"

    try:
        logger.info("Saving metadata to S3", extra={"bucket": working_bucket, "key": metadata_key})

        s3_client.put_object(
            Bucket=working_bucket,
            Key=metadata_key,
            Body=json.dumps(metadata, indent=2),
            ContentType="application/json",
        )

        logger.info("Metadata saved successfully")
    except Exception as e:
        logger.error("Failed to save metadata", extra={"error": str(e)})
        raise

    # Return chart descriptors for next Lambda
    return {
        "charts": [
            {
                "chart_id": chart.chart_id,
                "chart_type": chart.chart_type,
                "confidence": chart.confidence,
                "bounding_box": chart.bounding_box.to_dict(),
            }
            for chart in detection_result.charts
        ],
        "page_id": page_id,
        "doc_id": doc_id,
        "charts_detected": len(detection_result.charts),
        "page_image_s3_uri": page_image_s3_uri,
    }


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO 8601 format."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
