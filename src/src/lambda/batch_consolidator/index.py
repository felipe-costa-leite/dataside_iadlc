# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Batch Consolidator Lambda

After the Step Functions Map state completes, this Lambda aggregates all
partial batch results from S3 into a single consolidated output file and
finalises progress tracking in DynamoDB.

Environment Variables:
    WORKING_BUCKET      S3 bucket containing batch results
    TRACKING_TABLE      DynamoDB table for document progress tracking
    LOG_LEVEL           Logging level (default: INFO)

Input event (from Step Functions, after Map state):
    {
        "doc_id": "jobs/uuid/file.pdf",
        "doc_class": "industrial-error-manual",
        "processing_start_time": "2026-05-21T10:00:00Z",
        "pages_skipped": 5
    }

Output:
    {
        "doc_id": "...",
        "result_s3_uri": "s3://bucket/results/doc_id/result.json",
        "summary": {
            "total_errors_extracted": 1250,
            "total_records_extracted": 0,
            "pages_processed": 2945,
            "pages_failed": 0,
            "pages_skipped": 5,
            "processing_time_seconds": 540
        }
    }
"""

from __future__ import annotations

import json
import logging
import os

import boto3

from idp_common.batch.consolidator import consolidate_results
from idp_common.batch.progress_tracker import finalize_progress

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

WORKING_BUCKET = os.environ.get("WORKING_BUCKET", "")
TRACKING_TABLE = os.environ.get("TRACKING_TABLE", "")

s3_client = boto3.client("s3")


def _list_batch_results(bucket: str, doc_id: str) -> list[str]:
    """
    List all result.json keys under batches/{doc_id}/ in S3.

    Uses paginated list_objects_v2 to handle documents with many batches.
    """
    safe_doc_id = doc_id.replace("//", "/").strip("/")
    prefix = f"batches/{safe_doc_id}/"
    keys: list[str] = []

    paginator = s3_client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key: str = obj["Key"]
            if key.endswith("/result.json"):
                keys.append(key)

    logger.info("Found %d batch result files for doc %s", len(keys), doc_id)
    return keys


def _read_json(bucket: str, key: str) -> dict:
    """Read and parse a JSON object from S3."""
    response = s3_client.get_object(Bucket=bucket, Key=key)
    return json.loads(response["Body"].read().decode("utf-8"))


def _write_result(bucket: str, doc_id: str, result: dict) -> str:
    """Write the consolidated result to S3 and return its URI."""
    safe_doc_id = doc_id.replace("//", "/").strip("/")
    key = f"results/{safe_doc_id}/result.json"
    s3_client.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(result, ensure_ascii=False),
        ContentType="application/json",
    )
    return f"s3://{bucket}/{key}"


def handler(event: dict, context) -> dict:
    """Consolidate all batch results into a single output file."""
    logger.info("batch_consolidator invoked: doc_id=%s", event.get("doc_id"))

    doc_id: str = event["doc_id"]
    processing_start_time: str = event["processing_start_time"]
    pages_skipped: int = int(event.get("pages_skipped", 0))

    # Collect all batch result files from S3
    result_keys = _list_batch_results(WORKING_BUCKET, doc_id)

    batch_results: list[dict] = []
    for key in result_keys:
        try:
            batch_results.append(_read_json(WORKING_BUCKET, key))
        except Exception as exc:
            logger.error("Failed to read batch result %s: %s", key, exc)
            # Continue — missing batches are reflected in pages_failed

    # Aggregate
    consolidated = consolidate_results(
        batch_results=batch_results,
        pages_skipped=pages_skipped,
    )

    # Finalise DynamoDB progress
    processing_time_seconds = 0.0
    if TRACKING_TABLE:
        try:
            processing_time_seconds = finalize_progress(
                doc_id=doc_id,
                processing_start_time=processing_start_time,
                table_name=TRACKING_TABLE,
            )
        except Exception as exc:
            logger.error("Failed to finalise progress for doc %s: %s", doc_id, exc)

    # Build consolidated output
    output = {
        "doc_id": doc_id,
        "errors": consolidated.errors,
        "records": consolidated.records,
        "failed_pages": [
            {
                "page_id": fp.page_id,
                "error_type": fp.error_type,
                "error_message": fp.error_message,
            }
            for fp in consolidated.failed_pages
        ],
        "summary": {
            "total_errors_extracted": consolidated.total_errors_extracted,
            "total_records_extracted": consolidated.total_records_extracted,
            "pages_processed": consolidated.pages_processed,
            "pages_failed": consolidated.pages_failed,
            "pages_skipped": consolidated.pages_skipped,
            "processing_time_seconds": int(processing_time_seconds),
        },
    }

    result_s3_uri = _write_result(WORKING_BUCKET, doc_id, output)
    logger.info(
        "Consolidated doc %s: %d errors, %d records, %d pages processed, "
        "%d failed, %d skipped — written to %s",
        doc_id,
        consolidated.total_errors_extracted,
        consolidated.total_records_extracted,
        consolidated.pages_processed,
        consolidated.pages_failed,
        consolidated.pages_skipped,
        result_s3_uri,
    )

    return {
        "doc_id": doc_id,
        "result_s3_uri": result_s3_uri,
        "summary": output["summary"],
    }
