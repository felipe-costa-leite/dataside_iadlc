# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Unit tests for idp_common.chart.chart_detector."""

from __future__ import annotations

import pytest

from idp_common.chart.chart_detector import BoundingBox, Chart, parse_rekognition_response


@pytest.mark.unit
class TestBoundingBox:

    def test_bounding_box_to_dict(self):
        bbox = BoundingBox(x=10.0, y=20.0, width=100.0, height=50.0)
        result = bbox.to_dict()
        assert result == {"x": 10.0, "y": 20.0, "width": 100.0, "height": 50.0}

    def test_bounding_box_from_dict(self):
        data = {"x": 10.0, "y": 20.0, "width": 100.0, "height": 50.0}
        bbox = BoundingBox.from_dict(data)
        assert bbox.x == 10.0
        assert bbox.y == 20.0
        assert bbox.width == 100.0
        assert bbox.height == 50.0


@pytest.mark.unit
class TestChart:

    def test_chart_to_dict(self):
        bbox = BoundingBox(x=10.0, y=20.0, width=100.0, height=50.0)
        chart = Chart(chart_id="chart_0000", chart_type="bar", confidence=0.95, bounding_box=bbox)
        result = chart.to_dict()
        assert result["chart_id"] == "chart_0000"
        assert result["chart_type"] == "bar"
        assert result["confidence"] == 0.95
        assert result["bounding_box"]["x"] == 10.0

    def test_chart_from_dict(self):
        data = {
            "chart_id": "chart_0000",
            "chart_type": "bar",
            "confidence": 0.95,
            "bounding_box": {"x": 10.0, "y": 20.0, "width": 100.0, "height": 50.0},
        }
        chart = Chart.from_dict(data)
        assert chart.chart_id == "chart_0000"
        assert chart.chart_type == "bar"
        assert chart.confidence == 0.95


@pytest.mark.unit
class TestParseRekognitionResponse:

    def test_parse_single_chart_above_threshold(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "bar_chart",
                    "Confidence": 0.95,
                    "Geometry": {
                        "BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.8, "Height": 0.6}
                    },
                }
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert len(result.charts) == 1
        assert result.charts[0].chart_id == "chart_0000"
        assert result.charts[0].chart_type == "bar"
        assert result.charts[0].confidence == 0.95
        assert result.detection_count == 1

    def test_parse_multiple_charts_mixed_confidence(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "bar_chart",
                    "Confidence": 0.95,
                    "Geometry": {"BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.3, "Height": 0.3}},
                },
                {
                    "Name": "line_chart",
                    "Confidence": 0.45,
                    "Geometry": {"BoundingBox": {"Left": 0.5, "Top": 0.2, "Width": 0.3, "Height": 0.3}},
                },
                {
                    "Name": "pie_chart",
                    "Confidence": 0.88,
                    "Geometry": {"BoundingBox": {"Left": 0.1, "Top": 0.6, "Width": 0.3, "Height": 0.3}},
                },
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert len(result.charts) == 2  # Only bar and pie (line is below threshold)
        assert result.detection_count == 3
        assert result.charts[0].chart_type == "bar"
        assert result.charts[1].chart_type == "pie"

    def test_parse_filters_by_confidence_threshold(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "bar_chart",
                    "Confidence": 0.6,
                    "Geometry": {"BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.3, "Height": 0.3}},
                },
                {
                    "Name": "line_chart",
                    "Confidence": 0.4,
                    "Geometry": {"BoundingBox": {"Left": 0.5, "Top": 0.2, "Width": 0.3, "Height": 0.3}},
                },
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert len(result.charts) == 1
        assert result.charts[0].chart_type == "bar"

    def test_parse_chart_type_normalization(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "BarChart",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.0, "Top": 0.0, "Width": 0.5, "Height": 0.5}},
                },
                {
                    "Name": "line_chart",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.5, "Top": 0.0, "Width": 0.5, "Height": 0.5}},
                },
                {
                    "Name": "PIE CHART",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.0, "Top": 0.5, "Width": 0.5, "Height": 0.5}},
                },
                {
                    "Name": "scatter_plot",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.5, "Top": 0.5, "Width": 0.5, "Height": 0.5}},
                },
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert len(result.charts) == 4
        assert result.charts[0].chart_type == "bar"
        assert result.charts[1].chart_type == "line"
        assert result.charts[2].chart_type == "pie"
        assert result.charts[3].chart_type == "scatter"

    def test_parse_chart_id_generation(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "bar_chart",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.0, "Top": 0.0, "Width": 0.5, "Height": 0.5}},
                },
                {
                    "Name": "line_chart",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.5, "Top": 0.0, "Width": 0.5, "Height": 0.5}},
                },
                {
                    "Name": "pie_chart",
                    "Confidence": 0.9,
                    "Geometry": {"BoundingBox": {"Left": 0.0, "Top": 0.5, "Width": 0.5, "Height": 0.5}},
                },
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert result.charts[0].chart_id == "chart_0000"
        assert result.charts[1].chart_id == "chart_0001"
        assert result.charts[2].chart_id == "chart_0002"

    def test_parse_empty_response(self):
        response = {"CustomLabels": []}
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert len(result.charts) == 0
        assert result.detection_count == 0

    def test_parse_invalid_response_not_dict(self):
        with pytest.raises(ValueError, match="Response must be a dictionary"):
            parse_rekognition_response("invalid", min_confidence=0.5)

    def test_parse_invalid_custom_labels_not_list(self):
        response = {"CustomLabels": "invalid"}
        with pytest.raises(ValueError, match="CustomLabels must be a list"):
            parse_rekognition_response(response, min_confidence=0.5)

    def test_parse_missing_geometry(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "bar_chart",
                    "Confidence": 0.9,
                    # Missing Geometry
                }
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        assert len(result.charts) == 1
        assert result.charts[0].bounding_box.x == 0.0
        assert result.charts[0].bounding_box.y == 0.0

    def test_parse_bounding_box_extraction(self):
        response = {
            "CustomLabels": [
                {
                    "Name": "bar_chart",
                    "Confidence": 0.9,
                    "Geometry": {
                        "BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.3, "Height": 0.4}
                    },
                }
            ]
        }
        result = parse_rekognition_response(response, min_confidence=0.5)
        bbox = result.charts[0].bounding_box
        assert bbox.x == 0.1
        assert bbox.y == 0.2
        assert bbox.width == 0.3
        assert bbox.height == 0.4
