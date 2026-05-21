# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
DynamoDB progress tracker for large document fan-out.

Updates the document record in DynamoDB with real-time processing progress
so users can monitor long-running documents (US-15).

Fields written to DynamoDB:
    pages_total          — total pages to process (excluding skipped)
    pages_skipped        — pages excluded by content heuristic
    pages_completed      — pages successfully processed so far
    pages_failed         — pages that failed so far
    estimated_completion — ISO-8601 timestamp of estimated completion
    processing_start_time — ISO-8601 timestamp when partitioning started

Usage::

    from idp_common.batch.progress_tracker import (
        initialize_progress,
        update_batch_progress,
        finalize_progress,
    )

    initialize_progress("doc-123", pages_total=3000, pages_skipped=50,
                        table_name="IDP-Tracking")
    update_batch_progress("doc-123", "batch_0000", pages_in_batch=50,
                          failed_pages=0, table_name="IDP-Tracking")
    finalize_progress("doc-123", processing_start_time="2026-05-21T10:00:00Z",
                      table_name="IDP-Tracking")
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)

_THROUGHPUT_PAGES_PER_SEC = 0.5  # conservative estimate: ~2s per page


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_table(table_name: str, dynamodb_resource: Any | None = None) -> Any:
    resource = dynamodb_resource or boto3.resource("dynamodb")
    return resource.Table(table_name)


def initialize_progress(
    doc_id: str,
    pages_total: int,
    pages_skipped: int,
    table_name: str,
    dynamodb_resource: Any | None = None,
) -> None:
    """
    Write the initial progress record for a document being partitioned.

    Args:
        doc_id: Document identifier (DynamoDB partition key).
        pages_total: Number of pages that will be processed (after filtering).
        pages_skipped: Number of pages excluded by the content heuristic.
        table_name: DynamoDB table name.
        dynamodb_resource: Optional boto3 DynamoDB resource (for testing).
    """
    table = _get_table(table_name, dynamodb_resource)
    start_time = _now_iso()

    # Estimate completion based on conservative throughput
    estimated_seconds = pages_total / _THROUGHPUT_PAGES_PER_SEC
    estimated_completion = (
        datetime.now(timezone.utc) + timedelta(seconds=estimated_seconds)
    ).isoformat()

    try:
        table.update_item(
            Key={"document_id": doc_id},
            UpdateExpression=(
                "SET pages_total = :total, "
                "pages_skipped = :skipped, "
                "pages_completed = :zero, "
                "pages_failed = :zero, "
                "estimated_completion = :eta, "
                "processing_start_time = :start"
            ),
            ExpressionAttributeValues={
                ":total": pages_total,
                ":skipped": pages_skipped,
                ":zero": 0,
                ":eta": estimated_completion,
                ":start": start_time,
            },
        )
        logger.info(
            "Initialized progress for doc %s: total=%d skipped=%d eta=%s",
            doc_id,
            pages_total,
            pages_skipped,
            estimated_completion,
        )
    except ClientError as exc:
        logger.error("Failed to initialize progress for doc %s: %s", doc_id, exc)
        raise


def update_batch_progress(
    doc_id: str,
    batch_id: str,
    pages_in_batch: int,
    failed_pages: int,
    table_name: str,
    dynamodb_resource: Any | None = None,
) -> None:
    """
    Atomically increment pages_completed and pages_failed after a batch finishes.

    Also recalculates estimated_completion based on current throughput.

    Args:
        doc_id: Document identifier.
        batch_id: Batch identifier (for logging).
        pages_in_batch: Number of pages successfully processed in this batch.
        failed_pages: Number of pages that failed in this batch.
        table_name: DynamoDB table name.
        dynamodb_resource: Optional boto3 DynamoDB resource (for testing).
    """
    table = _get_table(table_name, dynamodb_resource)
    successful = pages_in_batch - failed_pages

    try:
        response = table.update_item(
            Key={"document_id": doc_id},
            UpdateExpression=(
                "ADD pages_completed :success, pages_failed :failed"
            ),
            ExpressionAttributeValues={
                ":success": successful,
                ":failed": failed_pages,
            },
            ReturnValues="ALL_NEW",
        )
        attrs = response.get("Attributes", {})
        completed = int(attrs.get("pages_completed", 0))
        total = int(attrs.get("pages_total", 0))
        remaining = max(0, total - completed)

        # Recalculate ETA
        if remaining > 0:
            estimated_seconds = remaining / _THROUGHPUT_PAGES_PER_SEC
            eta = (
                datetime.now(timezone.utc) + timedelta(seconds=estimated_seconds)
            ).isoformat()
            table.update_item(
                Key={"document_id": doc_id},
                UpdateExpression="SET estimated_completion = :eta",
                ExpressionAttributeValues={":eta": eta},
            )

        logger.info(
            "Batch %s done for doc %s: +%d completed +%d failed (%d/%d total)",
            batch_id,
            doc_id,
            successful,
            failed_pages,
            completed,
            total,
        )
    except ClientError as exc:
        logger.error(
            "Failed to update progress for doc %s batch %s: %s",
            doc_id,
            batch_id,
            exc,
        )
        raise


def finalize_progress(
    doc_id: str,
    processing_start_time: str,
    table_name: str,
    dynamodb_resource: Any | None = None,
) -> float:
    """
    Mark processing as complete: clear estimated_completion, write processing_time_seconds.

    Args:
        doc_id: Document identifier.
        processing_start_time: ISO-8601 timestamp when partitioning started.
        table_name: DynamoDB table name.
        dynamodb_resource: Optional boto3 DynamoDB resource (for testing).

    Returns:
        Total processing time in seconds.
    """
    table = _get_table(table_name, dynamodb_resource)

    start_dt = datetime.fromisoformat(processing_start_time)
    now_dt = datetime.now(timezone.utc)
    processing_seconds = (now_dt - start_dt).total_seconds()

    try:
        table.update_item(
            Key={"document_id": doc_id},
            UpdateExpression=(
                "SET processing_time_seconds = :secs "
                "REMOVE estimated_completion"
            ),
            ExpressionAttributeValues={":secs": int(processing_seconds)},
        )
        logger.info(
            "Finalized progress for doc %s: %.1fs total processing time",
            doc_id,
            processing_seconds,
        )
    except ClientError as exc:
        logger.error("Failed to finalize progress for doc %s: %s", doc_id, exc)
        raise

    return processing_seconds
