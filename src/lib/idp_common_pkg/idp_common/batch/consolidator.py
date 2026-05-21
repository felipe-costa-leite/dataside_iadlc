# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Batch result consolidator for large document fan-out.

Aggregates partial results from individual page batches into a single
consolidated output.  Contains no AWS dependencies — fully testable in
isolation.

Usage::

    from idp_common.batch.consolidator import consolidate_results

    result = consolidate_results(batch_results)
    print(result.total_errors_extracted)
    print(result.pages_processed)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FailedPage:
    """Metadata about a page that failed during extraction."""

    page_id: str
    error_type: str
    error_message: str


@dataclass
class ConsolidatedResult:
    """Aggregated result from all batches of a document."""

    # Extracted data — errors for industrial-error-manual,
    # records for industrial-stoppage-report
    errors: list[dict[str, Any]] = field(default_factory=list)
    records: list[dict[str, Any]] = field(default_factory=list)

    # Counters
    pages_processed: int = 0
    pages_failed: int = 0
    pages_skipped: int = 0

    # Failure details
    failed_pages: list[FailedPage] = field(default_factory=list)

    @property
    def total_errors_extracted(self) -> int:
        """Total number of error entries extracted across all batches."""
        return len(self.errors)

    @property
    def total_records_extracted(self) -> int:
        """Total number of stoppage records extracted across all batches."""
        return len(self.records)


def consolidate_results(
    batch_results: list[dict[str, Any]],
    pages_skipped: int = 0,
) -> ConsolidatedResult:
    """
    Aggregate partial batch results into a single consolidated output.

    Each element of ``batch_results`` is expected to be a dict matching the
    ``BatchResult`` schema::

        {
            "doc_id": "...",
            "batch_id": "batch_0000",
            "status": "success" | "partial" | "failed",
            "errors": [...],          # for industrial-error-manual
            "records": [...],         # for industrial-stoppage-report
            "pages_processed": 50,
            "pages_failed": 0,
            "failed_pages": [],
        }

    Args:
        batch_results: List of per-batch result dicts read from S3.
        pages_skipped: Number of pages skipped during partitioning (from
            ``PartitionResult.total_skipped``).

    Returns:
        ConsolidatedResult aggregating all batches.
    """
    result = ConsolidatedResult(pages_skipped=pages_skipped)

    for batch in batch_results:
        # Aggregate extracted data
        result.errors.extend(batch.get("errors") or [])
        result.records.extend(batch.get("records") or [])

        # Aggregate counters
        result.pages_processed += int(batch.get("pages_processed", 0))
        result.pages_failed += int(batch.get("pages_failed", 0))

        # Aggregate failed page details
        for fp in batch.get("failed_pages") or []:
            result.failed_pages.append(
                FailedPage(
                    page_id=str(fp.get("page_id", "")),
                    error_type=str(fp.get("error_type", "unknown")),
                    error_message=str(fp.get("error_message", "")),
                )
            )

    return result
