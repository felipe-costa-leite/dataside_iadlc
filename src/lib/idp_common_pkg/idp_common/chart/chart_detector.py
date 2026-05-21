# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Pure logic for parsing Rekognition chart detection responses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class BoundingBox:
    """Bounding box coordinates for a detected chart.
    
    Attributes:
        x: Left edge in pixels (0-based).
        y: Top edge in pixels (0-based).
        width: Width in pixels.
        height: Height in pixels.
    """

    x: float
    y: float
    width: float
    height: float

    def to_dict(self) -> dict[str, float]:
        """Convert to dictionary representation."""
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}

    @classmethod
    def from_dict(cls, data: dict[str, float]) -> BoundingBox:
        """Create from dictionary representation."""
        return cls(x=data["x"], y=data["y"], width=data["width"], height=data["height"])


@dataclass
class Chart:
    """Detected chart metadata.
    
    Attributes:
        chart_id: Unique identifier for the chart (e.g., 'chart_0000').
        chart_type: Type of chart ('bar', 'line', 'pie', 'scatter', 'table', 'other').
        confidence: Detection confidence score (0.0-1.0).
        bounding_box: Spatial location of the chart in the image.
    """

    chart_id: str
    chart_type: str
    confidence: float
    bounding_box: BoundingBox

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "chart_id": self.chart_id,
            "chart_type": self.chart_type,
            "confidence": self.confidence,
            "bounding_box": self.bounding_box.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chart:
        """Create from dictionary representation."""
        return cls(
            chart_id=data["chart_id"],
            chart_type=data["chart_type"],
            confidence=data["confidence"],
            bounding_box=BoundingBox.from_dict(data["bounding_box"]),
        )


@dataclass
class DetectionResult:
    """Result of parsing Rekognition detection response.
    
    Attributes:
        charts: List of detected charts.
        detection_count: Total number of charts detected (before filtering).
    """

    charts: list[Chart] = field(default_factory=list)
    detection_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "charts": [chart.to_dict() for chart in self.charts],
            "detection_count": self.detection_count,
        }


def parse_rekognition_response(
    response: dict[str, Any], min_confidence: float = 0.5
) -> DetectionResult:
    """Parse Rekognition CustomLabels detection response.
    
    Filters detections by confidence threshold and generates chart IDs.
    
    Args:
        response: Rekognition CustomLabels response dict with 'CustomLabels' key.
        min_confidence: Minimum confidence score to accept a detection (0.0-1.0).
    
    Returns:
        DetectionResult with filtered charts and detection count.
    
    Raises:
        ValueError: If response format is invalid.
    
    Example:
        >>> response = {
        ...     'CustomLabels': [
        ...         {'Name': 'bar_chart', 'Confidence': 0.95, 'Geometry': {...}},
        ...         {'Name': 'line_chart', 'Confidence': 0.45, 'Geometry': {...}},
        ...     ]
        ... }
        >>> result = parse_rekognition_response(response, min_confidence=0.5)
        >>> len(result.charts)
        1
        >>> result.charts[0].chart_id
        'chart_0000'
    """
    if not isinstance(response, dict):
        raise ValueError("Response must be a dictionary")

    custom_labels = response.get("CustomLabels", [])
    if not isinstance(custom_labels, list):
        raise ValueError("CustomLabels must be a list")

    charts: list[Chart] = []
    detection_count = len(custom_labels)

    for index, label in enumerate(custom_labels):
        confidence = label.get("Confidence", 0.0)

        # Filter by confidence threshold
        if confidence < min_confidence:
            continue

        # Extract chart type from label name
        chart_type_raw = label.get("Name", "other").lower()
        chart_type = _normalize_chart_type(chart_type_raw)

        # Extract bounding box from Geometry
        geometry = label.get("Geometry", {})
        bounding_box_data = geometry.get("BoundingBox", {})

        # Rekognition returns normalized coordinates (0.0-1.0), convert to pixels
        # Assuming image dimensions are provided or we work with normalized coords
        bounding_box = BoundingBox(
            x=bounding_box_data.get("Left", 0.0),
            y=bounding_box_data.get("Top", 0.0),
            width=bounding_box_data.get("Width", 0.0),
            height=bounding_box_data.get("Height", 0.0),
        )

        # Generate chart ID
        chart_id = f"chart_{len(charts):04d}"

        chart = Chart(
            chart_id=chart_id,
            chart_type=chart_type,
            confidence=confidence,
            bounding_box=bounding_box,
        )
        charts.append(chart)

    return DetectionResult(charts=charts, detection_count=detection_count)


def _normalize_chart_type(raw_type: str) -> str:
    """Normalize chart type name to standard categories.
    
    Args:
        raw_type: Raw chart type from Rekognition (e.g., 'bar_chart', 'BarChart').
    
    Returns:
        Normalized chart type ('bar', 'line', 'pie', 'scatter', 'table', 'other').
    """
    normalized = raw_type.lower().replace("_", "").replace(" ", "")

    if "bar" in normalized:
        return "bar"
    elif "line" in normalized:
        return "line"
    elif "pie" in normalized:
        return "pie"
    elif "scatter" in normalized:
        return "scatter"
    elif "table" in normalized or "grid" in normalized:
        return "table"
    else:
        return "other"
