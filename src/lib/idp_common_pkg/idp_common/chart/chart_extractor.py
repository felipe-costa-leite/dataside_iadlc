# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Pure logic for extracting structured data from chart OCR responses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AxisData:
    """Axis information extracted from a chart.
    
    Attributes:
        label: Axis label (e.g., 'Time', 'Temperature').
        values: List of axis values (labels or numbers).
        unit: Optional unit of measurement (e.g., 'seconds', 'Celsius').
    """

    label: str = ""
    values: list[str] = field(default_factory=list)
    unit: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "label": self.label,
            "values": self.values,
            "unit": self.unit,
        }


@dataclass
class LegendEntry:
    """Legend entry for a chart series.
    
    Attributes:
        label: Series label (e.g., 'Series A', 'Temperature').
        color: Color code or name (e.g., '#FF0000', 'red').
        symbol: Symbol or marker type (e.g., 'circle', 'square').
    """

    label: str
    color: str = ""
    symbol: str = ""

    def to_dict(self) -> dict[str, str]:
        """Convert to dictionary representation."""
        return {
            "label": self.label,
            "color": self.color,
            "symbol": self.symbol,
        }


@dataclass
class DataPoint:
    """Single data point extracted from a chart.
    
    Attributes:
        x: X-axis value.
        y: Y-axis value.
        series: Series identifier (for multi-series charts).
        label: Optional label for the point.
    """

    x: str
    y: str
    series: str = ""
    label: str = ""

    def to_dict(self) -> dict[str, str]:
        """Convert to dictionary representation."""
        return {
            "x": self.x,
            "y": self.y,
            "series": self.series,
            "label": self.label,
        }


@dataclass
class ExtractionResult:
    """Result of extracting structured data from a chart.
    
    Attributes:
        axes: Dictionary with 'x' and 'y' AxisData.
        values: List of extracted data points.
        legend: List of legend entries.
        confidence: Overall extraction confidence (0.0-1.0).
        needs_review: Whether the chart needs manual review (confidence < threshold).
        status: Extraction status ('success' or 'needs_review').
        error_message: Optional error message if extraction failed.
    """

    axes: dict[str, AxisData] = field(default_factory=dict)
    values: list[DataPoint] = field(default_factory=list)
    legend: list[LegendEntry] = field(default_factory=list)
    confidence: float = 0.0
    needs_review: bool = False
    status: str = "success"
    error_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "axes": {k: v.to_dict() for k, v in self.axes.items()},
            "values": [v.to_dict() for v in self.values],
            "legend": [l.to_dict() for l in self.legend],
            "confidence": self.confidence,
            "needs_review": self.needs_review,
            "status": self.status,
            "error_message": self.error_message,
        }


def extract_chart_data(
    textract_response: dict[str, Any],
    chart_type: str,
    min_confidence: float = 0.7,
) -> ExtractionResult:
    """Extract structured data from Textract OCR response for a chart.
    
    Applies heuristics specific to chart type to structure axes, values, and legend.
    
    Args:
        textract_response: Textract DetectDocumentText response.
        chart_type: Type of chart ('bar', 'line', 'pie', 'scatter', 'table').
        min_confidence: Minimum confidence to accept extraction (0.0-1.0).
    
    Returns:
        ExtractionResult with structured data and confidence score.
    
    Raises:
        ValueError: If response format is invalid.
    """
    if not isinstance(textract_response, dict):
        raise ValueError("Response must be a dictionary")

    blocks = textract_response.get("Blocks", [])
    if not isinstance(blocks, list):
        raise ValueError("Blocks must be a list")

    # Extract text blocks and calculate average confidence
    text_blocks = [b for b in blocks if b.get("BlockType") == "LINE"]
    if not text_blocks:
        return ExtractionResult(
            confidence=0.0,
            needs_review=True,
            status="needs_review",
            error_message="No text blocks found in Textract response",
        )

    avg_confidence = sum(b.get("Confidence", 0.0) for b in text_blocks) / len(text_blocks)

    # Route to chart-type-specific extractor
    if chart_type == "bar":
        result = _extract_bar_chart(text_blocks, avg_confidence)
    elif chart_type == "line":
        result = _extract_line_chart(text_blocks, avg_confidence)
    elif chart_type == "pie":
        result = _extract_pie_chart(text_blocks, avg_confidence)
    elif chart_type == "scatter":
        result = _extract_scatter_chart(text_blocks, avg_confidence)
    elif chart_type == "table":
        result = _extract_table_chart(text_blocks, avg_confidence)
    else:
        result = _extract_generic_chart(text_blocks, avg_confidence)

    # Mark for review if confidence below threshold
    if result.confidence < min_confidence:
        result.needs_review = True
        result.status = "needs_review"

    return result


def _extract_bar_chart(text_blocks: list[dict[str, Any]], avg_confidence: float) -> ExtractionResult:
    """Extract data from a bar chart."""
    result = ExtractionResult(confidence=avg_confidence)

    # Extract text from blocks
    texts = [b.get("Text", "") for b in text_blocks]

    # Simple heuristic: first line is X-axis label, subsequent lines are values
    if texts:
        result.axes["x"] = AxisData(label=texts[0], values=texts[1:])
        result.axes["y"] = AxisData(label="Value")

        # Create data points from values
        for i, value in enumerate(texts[1:]):
            try:
                y_val = float(value.replace(",", "."))
                result.values.append(DataPoint(x=str(i), y=str(y_val)))
            except ValueError:
                # Non-numeric value, treat as label
                result.values.append(DataPoint(x=value, y=""))

    return result


def _extract_line_chart(text_blocks: list[dict[str, Any]], avg_confidence: float) -> ExtractionResult:
    """Extract data from a line chart."""
    result = ExtractionResult(confidence=avg_confidence)

    texts = [b.get("Text", "") for b in text_blocks]

    # Heuristic: assume time-series data
    if texts:
        result.axes["x"] = AxisData(label="Time", values=texts[::2])  # Even indices
        result.axes["y"] = AxisData(label="Value")

        # Create data points
        for i, text in enumerate(texts):
            try:
                y_val = float(text.replace(",", "."))
                result.values.append(DataPoint(x=str(i), y=str(y_val)))
            except ValueError:
                pass

    return result


def _extract_pie_chart(text_blocks: list[dict[str, Any]], avg_confidence: float) -> ExtractionResult:
    """Extract data from a pie chart."""
    result = ExtractionResult(confidence=avg_confidence)

    texts = [b.get("Text", "") for b in text_blocks]

    # Heuristic: labels and percentages
    for i, text in enumerate(texts):
        if "%" in text:
            # Extract percentage
            parts = text.split()
            label = " ".join(parts[:-1])
            percentage = parts[-1]
            result.legend.append(LegendEntry(label=label))
            result.values.append(DataPoint(x=label, y=percentage))

    return result


def _extract_scatter_chart(text_blocks: list[dict[str, Any]], avg_confidence: float) -> ExtractionResult:
    """Extract data from a scatter chart."""
    result = ExtractionResult(confidence=avg_confidence)

    texts = [b.get("Text", "") for b in text_blocks]

    # Heuristic: pairs of numbers (x, y)
    for text in texts:
        # Try to parse as coordinate pair
        if "," in text or " " in text:
            parts = text.replace(",", " ").split()
            if len(parts) >= 2:
                try:
                    x_val = float(parts[0])
                    y_val = float(parts[1])
                    result.values.append(DataPoint(x=str(x_val), y=str(y_val)))
                except ValueError:
                    pass

    result.axes["x"] = AxisData(label="X")
    result.axes["y"] = AxisData(label="Y")

    return result


def _extract_table_chart(text_blocks: list[dict[str, Any]], avg_confidence: float) -> ExtractionResult:
    """Extract data from a table chart."""
    result = ExtractionResult(confidence=avg_confidence)

    texts = [b.get("Text", "") for b in text_blocks]

    # Heuristic: first row is header, subsequent rows are data
    if texts:
        result.axes["x"] = AxisData(label="Column", values=texts[:1])
        result.axes["y"] = AxisData(label="Row")

        for i, text in enumerate(texts[1:]):
            result.values.append(DataPoint(x="0", y=str(i), label=text))

    return result


def _extract_generic_chart(text_blocks: list[dict[str, Any]], avg_confidence: float) -> ExtractionResult:
    """Extract data from an unknown chart type."""
    result = ExtractionResult(confidence=avg_confidence)

    texts = [b.get("Text", "") for b in text_blocks]

    # Generic heuristic: collect all text as values
    for i, text in enumerate(texts):
        result.values.append(DataPoint(x=str(i), y=text))

    return result
