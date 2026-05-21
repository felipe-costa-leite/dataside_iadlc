# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Batch processing utilities for large document fan-out.

Provides partitioning, consolidation, and progress tracking for documents
with more than 100 pages processed via Step Functions Map state.
"""

from __future__ import annotations

from idp_common.batch.consolidator import ConsolidatedResult, consolidate_results
from idp_common.batch.partitioner import (
    Batch,
    PartitionResult,
    SkippedPage,
    partition_pages,
)
from idp_common.batch.progress_tracker import (
    finalize_progress,
    initialize_progress,
    update_batch_progress,
)

__all__ = [
    # partitioner
    "partition_pages",
    "PartitionResult",
    "Batch",
    "SkippedPage",
    # consolidator
    "consolidate_results",
    "ConsolidatedResult",
    # progress_tracker
    "initialize_progress",
    "update_batch_progress",
    "finalize_progress",
]
