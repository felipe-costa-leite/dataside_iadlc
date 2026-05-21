# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Document Partitioner Lambda

Receives a document with >100 pages from the Step Functions workflow,
partitions it into fixed-size batches for parallel extraction via Map state,
filters empty pages, writes batch manifests to S3, and initialises progress
tracking in DynamoDB.

Environment Variables:
    BATCH_SIZE          Pages per batch (default: 50)
    MIN_PAGE_CHARS      Minimum chars to include a page (default: 100)
    WORKING_BUCKET      S3 bucket for batch manifests and results
    TRACKING_TABLE      DynamoDB table for document progress tracking
    LOG_LEVEL           Logging level (default: INFO)

Input event (from Step Functions):
    {
        "doc_id": "jobs/uuid/file.pdf",
        "doc_class": "industrial-error-manual",
        "page_texts": {"1": "...", "2": "...", ...},
        "processing_start_time": "2026-05-21T10:00:00Z"
    }

Output (returned to Step Functions Map state):
    {
        "doc_id": "...",
        "doc_class": "...",
        "processing_start_time": "...",
        "pages_skipped": 5,
        "batches": [
            {
                "batch_id": "batch_0000",
                "batch_s3_uri": "s3://bucket/batches/doc_id/batch_0000/manifest.json",
                "page_ids": ["1", "2", ...],
                "doc_id": "...",
                "doc_class": "...",
                "max_concurrency": 10
            },
            ...
        ]
    }
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone

import boto3

from idp_common.batch.partitioner import partition_pages
from idp_common.batch.progress_tracker import initialize_progress

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "50"))
MIN_PAGE_CHARS = int(os.environ.get("MIN_PAGE_CHARS", "100"))
WORKING_BUCKET = os.environ.get("WORKING_BUCKET", "")
TRACKING_TABLE = os.environ.get("TRACKING_TABLE", "")

# Default max_concurrent_pages per document class
_DEFAULT_MAX_CONCURRENCY: dict[str, int] = {
    "industrial-error-manual": 10,
    "industrial-stoppage-report": 20,
}
_FALLBACK_MAX_CONCURRENCY = 10

s3_client = boto3.client("s3")


def _get_max_concurrency(doc_class: str) -> int:
    """
    Return the max_concurrent_pages for a document class.

    Reads from the class config YAML if available; falls back to hardcoded
    defaults.  The config lookup is best-effort — failures are logged and
    the default is used.
    """
    try:
        from idp_common.config import load_config  # type: ignore[import-untyped]

        cfg = load_config(doc_class)
        if cfg and hasattr(cfg, "extraction") and cfg.extraction:
            val = getattr(cfg.extraction, "max_concurrent_pages", None)
            if val is not None:
                return int(val)
    except Exception as exc:
        logger.warning(
            "Could not read max_concurrent_pages from config for class %s: %s",
            doc_class,
            exc,
        )
    return _DEFAULT_MAX_CONCURRENCY.get(doc_class, _FALLBACK_MAX_CONCURRENCY)


def _write_manifest(
    bucket: str,
    doc_id: str,
    batch_id: str,
    manifest: dict,
) -> str:
    """Write a batch manifest to S3 and return its URI."""
    # Sanitise doc_id for use as S3 key prefix
    safe_doc_id = doc_id.replace("//", "/").strip("/")
    key = f"batches/{safe_doc_id}/{batch_id}/manifest.json"
    s3_client.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(manifest, ensure_ascii=False),
        ContentType="application/json",
    )
    return f"s3://{bucket}/{key}"


def handler(event: dict, context) -> dict:
    """Partition a document into batches for parallel extraction."""
    logger.info("document_partitioner invoked: doc_id=%s", event.get("doc_id"))

    doc_id: str = event["doc_id"]
    doc_class: str = event["doc_class"]
    page_texts: dict[str, str] = event["page_texts"]
    processing_start_time: str = event.get(
        "processing_start_time",
        datetime.now(timezone.utc).isoformat(),
    )

    # Partition pages
    partition_result = partition_pages(
        page_texts=page_texts,
        batch_size=BATCH_SIZE,
        min_chars=MIN_PAGE_CHARS,
    )

    logger.info(
        "Partitioned doc %s: %d batches, %d pages, %d skipped",
        doc_id,
        partition_result.total_batches,
        partition_result.total_pages,
        partition_result.total_skipped,
    )

    # Initialise DynamoDB progress
    if TRACKING_TABLE:
        initialize_progress(
            doc_id=doc_id,
            pages_total=partition_result.total_pages,
            pages_skipped=partition_result.total_skipped,
            table_name=TRACKING_TABLE,
        )

    max_concurrency = _get_max_concurrency(doc_class)

    # Write manifests to S3 and build batch descriptor list
    batches = []
    for batch in partition_result.batches:
        manifest = {
            "doc_id": doc_id,
            "batch_id": batch.batch_id,
            "doc_class": doc_class,
            "page_ids": batch.page_ids,
            "batch_index": int(batch.batch_id.split("_")[1]),
            "total_batches": partition_result.total_batches,
        }
        batch_s3_uri = _write_manifest(
            bucket=WORKING_BUCKET,
            doc_id=doc_id,
            batch_id=batch.batch_id,
            manifest=manifest,
        )
        batches.append(
            {
                "batch_id": batch.batch_id,
                "batch_s3_uri": batch_s3_uri,
                "page_ids": batch.page_ids,
                "doc_id": doc_id,
                "doc_class": doc_class,
                "max_concurrency": max_concurrency,
            }
        )

    return {
        "doc_id": doc_id,
        "doc_class": doc_class,
        "processing_start_time": processing_start_time,
        "pages_skipped": partition_result.total_skipped,
        "skipped_pages": [
            {
                "page_id": sp.page_id,
                "reason": sp.reason,
                "char_count": sp.char_count,
            }
            for sp in partition_result.skipped_pages
        ],
        "batches": batches,
    }
