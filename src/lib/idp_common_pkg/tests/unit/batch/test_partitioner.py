# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Unit tests for idp_common.batch.partitioner."""

from __future__ import annotations

import pytest

from idp_common.batch.partitioner import Batch, PartitionResult, SkippedPage, partition_pages


def _make_page_texts(n: int, chars: int = 200) -> dict[str, str]:
    """Generate n pages each with `chars` characters of text."""
    return {str(i + 1): "x" * chars for i in range(n)}


def _make_sparse_texts(n: int, empty_indices: set[int], chars: int = 200) -> dict[str, str]:
    """Generate n pages; pages at empty_indices have < 100 chars."""
    texts = {}
    for i in range(n):
        page_id = str(i + 1)
        texts[page_id] = "" if i in empty_indices else "x" * chars
    return texts


@pytest.mark.unit
class TestPartitionPages:

    def test_150_pages_produces_3_batches_of_50(self):
        texts = _make_page_texts(150)
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert result.total_batches == 3
        assert all(b.size == 50 for b in result.batches)
        assert result.total_skipped == 0

    def test_3000_pages_produces_60_batches_of_50(self):
        texts = _make_page_texts(3000)
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert result.total_batches == 60
        assert result.total_pages == 3000

    def test_last_batch_can_be_smaller(self):
        texts = _make_page_texts(55)
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert result.total_batches == 2
        assert result.batches[0].size == 50
        assert result.batches[1].size == 5

    def test_empty_pages_are_skipped(self):
        texts = _make_sparse_texts(10, empty_indices={0, 4, 9})
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert result.total_skipped == 3
        assert result.total_pages == 7
        skipped_ids = {sp.page_id for sp in result.skipped_pages}
        assert "1" in skipped_ids
        assert "5" in skipped_ids
        assert "10" in skipped_ids

    def test_skipped_pages_have_correct_reason(self):
        texts = {"1": "short", "2": "x" * 200}
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert len(result.skipped_pages) == 1
        assert result.skipped_pages[0].reason == "below_min_chars"
        assert result.skipped_pages[0].char_count == len("short")

    def test_batch_ids_are_zero_padded(self):
        texts = _make_page_texts(150)
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert result.batches[0].batch_id == "batch_0000"
        assert result.batches[1].batch_id == "batch_0001"
        assert result.batches[2].batch_id == "batch_0002"

    def test_pages_are_sorted_numerically(self):
        # Page IDs as strings — must sort as integers, not lexicographically
        texts = {str(i): "x" * 200 for i in range(1, 12)}
        result = partition_pages(texts, batch_size=50, min_chars=100)
        all_page_ids = [pid for b in result.batches for pid in b.page_ids]
        assert all_page_ids == [str(i) for i in range(1, 12)]

    def test_empty_document_returns_empty_result(self):
        result = partition_pages({}, batch_size=50, min_chars=100)
        assert result.total_batches == 0
        assert result.total_pages == 0
        assert result.total_skipped == 0

    def test_all_pages_empty_returns_no_batches(self):
        texts = {str(i): "" for i in range(1, 11)}
        result = partition_pages(texts, batch_size=50, min_chars=100)
        assert result.total_batches == 0
        assert result.total_skipped == 10

    def test_invalid_batch_size_raises(self):
        with pytest.raises(ValueError, match="batch_size"):
            partition_pages({"1": "x" * 200}, batch_size=0)

    def test_invalid_min_chars_raises(self):
        with pytest.raises(ValueError, match="min_chars"):
            partition_pages({"1": "x" * 200}, min_chars=-1)

    def test_min_chars_zero_includes_all_pages(self):
        texts = {"1": "", "2": "x" * 200}
        result = partition_pages(texts, batch_size=50, min_chars=0)
        assert result.total_pages == 2
        assert result.total_skipped == 0

    def test_250_pages_with_default_settings(self):
        texts = _make_page_texts(250)
        result = partition_pages(texts)  # defaults: batch_size=50, min_chars=100
        assert result.total_batches == 5
        assert result.total_pages == 250
