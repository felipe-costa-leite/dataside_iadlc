# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Page partitioner for large document fan-out.

Splits a document's pages into fixed-size batches for parallel processing
via Step Functions Map state.  Contains no AWS dependencies — fully testable
in isolation.

Usage::

    from idp_common.batch.partitioner import partition_pages

    result = partition_pages(
        page_texts={"1": "Error F001 ...", "2": "", ...},
        batch_size=50,
        min_chars=100,
    )
    for batch in result.batches:
        print(batch.batch_id, batch.page_ids)
    for skipped in result.skipped_pages:
        print(skipped.page_id, skipped.reason)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class SkippedPage:
    """A page that was excluded from processing."""

    page_id: str
    reason: str
    char_count: int


@dataclass
class Batch:
    """A single batch of pages to be processed together."""

    batch_id: str
    page_ids: list[str]

    @property
    def size(self) -> int:
        return len(self.page_ids)


@dataclass
class PartitionResult:
    """Result of partitioning a document into batches."""

    batches: list[Batch] = field(default_factory=list)
    skipped_pages: list[SkippedPage] = field(default_factory=list)

    @property
    def total_batches(self) -> int:
        return len(self.batches)

    @property
    def total_pages(self) -> int:
        return sum(b.size for b in self.batches)

    @property
    def total_skipped(self) -> int:
        return len(self.skipped_pages)


def partition_pages(
    page_texts: dict[str, str],
    batch_size: int = 50,
    min_chars: int = 100,
) -> PartitionResult:
    """
    Partition document pages into fixed-size batches, filtering empty pages.

    Pages whose stripped text length is below ``min_chars`` are excluded from
    processing and recorded in ``PartitionResult.skipped_pages``.  The
    remaining pages are divided into batches of at most ``batch_size`` pages.
    The last batch may contain fewer pages.

    Page IDs are sorted numerically (as integers) before partitioning so that
    batches always contain contiguous page ranges in document order.

    Args:
        page_texts: Mapping of page_id → OCR text for that page.
        batch_size: Maximum number of pages per batch (default: 50).
        min_chars: Minimum character count (stripped) to include a page
            (default: 100).  Pages below this threshold are skipped.

    Returns:
        PartitionResult with ``batches`` and ``skipped_pages``.

    Raises:
        ValueError: If ``batch_size`` < 1 or ``min_chars`` < 0.
    """
    if batch_size < 1:
        raise ValueError(f"batch_size must be >= 1, got {batch_size}")
    if min_chars < 0:
        raise ValueError(f"min_chars must be >= 0, got {min_chars}")

    result = PartitionResult()

    # Sort page IDs numerically where possible, lexicographically otherwise
    def _sort_key(pid: str) -> tuple[int, str]:
        try:
            return (int(pid), "")
        except ValueError:
            return (0, pid)

    sorted_page_ids = sorted(page_texts.keys(), key=_sort_key)

    # Separate eligible pages from skipped pages
    eligible: list[str] = []
    for page_id in sorted_page_ids:
        text = page_texts.get(page_id, "")
        char_count = len(text.strip())
        if char_count < min_chars:
            result.skipped_pages.append(
                SkippedPage(
                    page_id=page_id,
                    reason="below_min_chars",
                    char_count=char_count,
                )
            )
        else:
            eligible.append(page_id)

    # Divide eligible pages into fixed-size batches
    total_batches = math.ceil(len(eligible) / batch_size) if eligible else 0
    for batch_index in range(total_batches):
        start = batch_index * batch_size
        end = start + batch_size
        batch_page_ids = eligible[start:end]
        result.batches.append(
            Batch(
                batch_id=f"batch_{batch_index:04d}",
                page_ids=batch_page_ids,
            )
        )

    return result
