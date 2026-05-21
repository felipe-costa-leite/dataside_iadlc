# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Lambda function for extracting structured data from detected charts."""

from __future__ import annotations

import json
import os
from io import BytesIO
from typing import Any

import boto3
from aws_lambda_powertools import Logger, Tracer
from PIL import Image

from idp_common.chart import extract_chart_data

logger = Logger()
tracer = Tracer()

textract_client = boto3.client("textract")
s3_client = boto3.client("s3")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Extract structured data from a detected chart.
    
    Args:
        event: Step Functions event with:
            - doc_id: Document ID
            - page_id: Page ID
            - chart_id: Chart ID
            - chart_type: Type of chart (bar, line, pie, scatter, table)
            - bounding_box: Chart location {x, y, width, height}
            - page_image_s3_uri: S3 URI of the page image
        context: Lambda context object
    
    Returns:
        Dictionary with:
            - chart_id: Chart ID
            - status: 'success' or 'needs_review'
            - data: Extracted chart data
            - confidence: Extraction confidence score
    
    Raises:
        ValueError: If required parameters are missing
        Exception: If Textract or S3 calls fail
    """
    logger.info("Starting chart extraction", extra={"event": event})

    # Extract parameters
    doc_id = event.get("doc_id")
    page_id = event.get("page_id")
    chart_id = event.get("chart_id")
    chart_type = event.get("chart_type")
    bounding_box = event.get("bounding_box")
    page_image_s3_uri = event.get("page_image_s3_uri")

    if not all([doc_id, page_id, chart_id, chart_type, bounding_box, page_image_s3_uri]):
        raise ValueError(
            "Missing required parameters: doc_id, page_id, chart_id, chart_type, bounding_box, page_image_s3_uri"
        )

    # Parse S3 URI
    s3_parts = page_image_s3_uri.replace("s3://", "").split("/", 1)
    bucket = s3_parts[0]
    key = s3_parts[1] if len(s3_parts) > 1 else ""

    logger.info(
        "Parsed S3 URI",
        extra={"bucket": bucket, "key": key, "doc_id": doc_id, "page_id": page_id, "chart_id": chart_id},
    )

    # Download image from S3
    try:
        logger.info("Downloading image from S3")
        response = s3_client.get_object(Bucket=bucket, Key=key)
        image_data = response["Body"].read()
        image = Image.open(BytesIO(image_data))
        logger.info("Image downloaded successfully", extra={"size": image.size})
    except Exception as e:
        logger.error("Failed to download image", extra={"error": str(e)})
        raise

    # Extract chart region using bounding box
    try:
        logger.info("Extracting chart region", extra={"bounding_box": bounding_box})

        # Bounding box is in normalized coordinates (0.0-1.0)
        width, height = image.size
        x = int(bounding_box["x"] * width)
        y = int(bounding_box["y"] * height)
        w = int(bounding_box["width"] * width)
        h = int(bounding_box["height"] * height)

        chart_image = image.crop((x, y, x + w, y + h))
        logger.info("Chart region extracted", extra={"region_size": chart_image.size})
    except Exception as e:
        logger.error("Failed to extract chart region", extra={"error": str(e)})
        raise

    # Save chart region to temporary S3 location
    temp_key = f"temp/charts/{doc_id}/{page_id}/{chart_id}/region.png"
    try:
        logger.info("Saving chart region to S3", extra={"key": temp_key})

        chart_buffer = BytesIO()
        chart_image.save(chart_buffer, format="PNG")
        chart_buffer.seek(0)

        working_bucket = os.getenv("WORKING_BUCKET")
        if not working_bucket:
            raise ValueError("WORKING_BUCKET environment variable not set")

        s3_client.put_object(
            Bucket=working_bucket,
            Key=temp_key,
            Body=chart_buffer.getvalue(),
            ContentType="image/png",
        )

        logger.info("Chart region saved successfully")
    except Exception as e:
        logger.error("Failed to save chart region", extra={"error": str(e)})
        raise

    # Call Textract to extract text from chart region
    try:
        logger.info("Calling Textract")

        textract_response = textract_client.detect_document_text(
            Document={"S3Object": {"Bucket": working_bucket, "Name": temp_key}}
        )

        logger.info("Textract response received")
    except Exception as e:
        logger.error("Textract call failed", extra={"error": str(e)})
        raise

    # Extract structured data using chart-specific heuristics
    min_confidence = float(os.getenv("MIN_EXTRACTION_CONFIDENCE", "0.7"))
    extraction_result = extract_chart_data(textract_response, chart_type, min_confidence=min_confidence)

    logger.info(
        "Chart data extracted",
        extra={
            "confidence": extraction_result.confidence,
            "needs_review": extraction_result.needs_review,
            "status": extraction_result.status,
        },
    )

    # Save extraction result to S3
    result_data = {
        "chart_id": chart_id,
        "chart_type": chart_type,
        "status": extraction_result.status,
        "data": extraction_result.to_dict(),
        "extraction_timestamp": _get_iso_timestamp(),
    }

    result_key = f"charts/{doc_id}/{page_id}/{chart_id}/data.json"

    try:
        logger.info("Saving extraction result to S3", extra={"key": result_key})

        s3_client.put_object(
            Bucket=working_bucket,
            Key=result_key,
            Body=json.dumps(result_data, indent=2),
            ContentType="application/json",
        )

        logger.info("Extraction result saved successfully")
    except Exception as e:
        logger.error("Failed to save extraction result", extra={"error": str(e)})
        raise

    # Return result
    return {
        "chart_id": chart_id,
        "status": extraction_result.status,
        "data": extraction_result.to_dict(),
        "confidence": extraction_result.confidence,
        "needs_review": extraction_result.needs_review,
    }


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO 8601 format."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
