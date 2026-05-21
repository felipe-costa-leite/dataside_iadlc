# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Unit tests for idp_common.chart.chart_extractor."""

from __future__ import annotations

import pytest

from idp_common.chart.chart_extractor import (
    AxisData,
    DataPoint,
    ExtractionResult,
    LegendEntry,
    extract_chart_data,
)


@pytest.mark.unit
class TestAxisData:

    def test_axis_data_to_dict(self):
        axis = AxisData(label="Time", values=["00:00", "01:00", "02:00"], unit="hours")
        result = axis.to_dict()
        assert result["label"] == "Time"
        assert result["values"] == ["00:00", "01:00", "02:00"]
        assert result["unit"] == "hours"

    def test_axis_data_defaults(self):
        axis = AxisData()
        assert axis.label == ""
        assert axis.values == []
        assert axis.unit == ""


@pytest.mark.unit
class TestLegendEntry:

    def test_legend_entry_to_dict(self):
        entry = LegendEntry(label="Series A", color="#FF0000", symbol="circle")
        result = entry.to_dict()
        assert result["label"] == "Series A"
        assert result["color"] == "#FF0000"
        assert result["symbol"] == "circle"


@pytest.mark.unit
class TestDataPoint:

    def test_data_point_to_dict(self):
        point = DataPoint(x="10", y="20", series="A", label="Point 1")
        result = point.to_dict()
        assert result["x"] == "10"
        assert result["y"] == "20"
        assert result["series"] == "A"
        assert result["label"] == "Point 1"


@pytest.mark.unit
class TestExtractionResult:

    def test_extraction_result_to_dict(self):
        result = ExtractionResult(
            axes={"x": AxisData(label="X"), "y": AxisData(label="Y")},
            values=[DataPoint(x="1", y="2")],
            legend=[LegendEntry(label="Series A")],
            confidence=0.85,
            needs_review=False,
            status="success",
        )
        result_dict = result.to_dict()
        assert result_dict["confidence"] == 0.85
        assert result_dict["status"] == "success"
        assert len(result_dict["axes"]) == 2
        assert len(result_dict["values"]) == 1
        assert len(result_dict["legend"]) == 1


@pytest.mark.unit
class TestExtractChartData:

    def test_extract_bar_chart(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Categories", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "100", "Confidence": 0.90},
                {"BlockType": "LINE", "Text": "200", "Confidence": 0.92},
                {"BlockType": "LINE", "Text": "150", "Confidence": 0.88},
            ]
        }
        result = extract_chart_data(response, chart_type="bar", min_confidence=0.7)
        assert result.status == "success"
        assert result.confidence > 0.85
        assert len(result.values) > 0
        assert "x" in result.axes
        assert "y" in result.axes

    def test_extract_line_chart(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "00:00", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "25.5", "Confidence": 0.90},
                {"BlockType": "LINE", "Text": "01:00", "Confidence": 0.92},
                {"BlockType": "LINE", "Text": "26.3", "Confidence": 0.88},
            ]
        }
        result = extract_chart_data(response, chart_type="line", min_confidence=0.7)
        assert result.status == "success"
        assert "x" in result.axes
        assert result.axes["x"].label == "Time"

    def test_extract_pie_chart(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Category A 45%", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "Category B 30%", "Confidence": 0.90},
                {"BlockType": "LINE", "Text": "Category C 25%", "Confidence": 0.92},
            ]
        }
        result = extract_chart_data(response, chart_type="pie", min_confidence=0.7)
        assert result.status == "success"
        assert len(result.legend) > 0
        assert len(result.values) > 0

    def test_extract_scatter_chart(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "10, 20", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "15, 25", "Confidence": 0.90},
                {"BlockType": "LINE", "Text": "20, 30", "Confidence": 0.92},
            ]
        }
        result = extract_chart_data(response, chart_type="scatter", min_confidence=0.7)
        assert result.status == "success"
        assert "x" in result.axes
        assert "y" in result.axes
        assert len(result.values) > 0

    def test_extract_table_chart(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Header", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "Row 1", "Confidence": 0.90},
                {"BlockType": "LINE", "Text": "Row 2", "Confidence": 0.92},
            ]
        }
        result = extract_chart_data(response, chart_type="table", min_confidence=0.7)
        assert result.status == "success"
        assert len(result.values) > 0

    def test_extract_marks_for_review_low_confidence(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Data", "Confidence": 0.5},
                {"BlockType": "LINE", "Text": "100", "Confidence": 0.55},
            ]
        }
        result = extract_chart_data(response, chart_type="bar", min_confidence=0.7)
        assert result.needs_review is True
        assert result.status == "needs_review"

    def test_extract_no_text_blocks(self):
        response = {"Blocks": []}
        result = extract_chart_data(response, chart_type="bar", min_confidence=0.7)
        assert result.needs_review is True
        assert result.status == "needs_review"
        assert result.confidence == 0.0
        assert "No text blocks found" in result.error_message

    def test_extract_invalid_response_not_dict(self):
        with pytest.raises(ValueError, match="Response must be a dictionary"):
            extract_chart_data("invalid", chart_type="bar")

    def test_extract_invalid_blocks_not_list(self):
        response = {"Blocks": "invalid"}
        with pytest.raises(ValueError, match="Blocks must be a list"):
            extract_chart_data(response, chart_type="bar")

    def test_extract_unknown_chart_type(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Data 1", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "Data 2", "Confidence": 0.90},
            ]
        }
        result = extract_chart_data(response, chart_type="unknown", min_confidence=0.7)
        assert result.status == "success"
        assert len(result.values) > 0

    def test_extract_confidence_calculation(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Data", "Confidence": 0.8},
                {"BlockType": "LINE", "Text": "100", "Confidence": 0.9},
                {"BlockType": "LINE", "Text": "200", "Confidence": 0.85},
            ]
        }
        result = extract_chart_data(response, chart_type="bar", min_confidence=0.7)
        # Average confidence should be (0.8 + 0.9 + 0.85) / 3 = 0.85
        assert abs(result.confidence - 0.85) < 0.01

    def test_extract_numeric_value_parsing(self):
        response = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "Values", "Confidence": 0.95},
                {"BlockType": "LINE", "Text": "100.5", "Confidence": 0.90},
                {"BlockType": "LINE", "Text": "200,5", "Confidence": 0.92},  # European format
            ]
        }
        result = extract_chart_data(response, chart_type="bar", min_confidence=0.7)
        assert len(result.values) > 0
        # Should handle both dot and comma as decimal separator
