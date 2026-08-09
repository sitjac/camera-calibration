from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_json_artifact(result: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def write_opencv_yaml(result: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    width = result["image_size"]["width"]
    height = result["image_size"]["height"]
    matrix = result["camera_matrix"]
    dist = result["distortion_coefficients"]
    rows = len(dist)
    matrix_values = ", ".join(f"{float(value):.12g}" for row in matrix for value in row)
    dist_values = ", ".join(f"{float(value):.12g}" for value in dist)
    output_path.write_text(
        "\n".join(
            [
                "%YAML:1.0",
                "---",
                f"calibration_time: \"{result.get('calibration_time', '')}\"",
                f"backend: \"{result.get('backend', '')}\"",
                f"model: \"{result.get('model', '')}\"",
                f"image_width: {width}",
                f"image_height: {height}",
                f"rms_reprojection_error: {float(result.get('rms_reprojection_error', 0.0)):.12g}",
                "camera_matrix: !!opencv-matrix",
                "   rows: 3",
                "   cols: 3",
                "   dt: d",
                f"   data: [ {matrix_values} ]",
                "distortion_coefficients: !!opencv-matrix",
                f"   rows: {rows}",
                "   cols: 1",
                "   dt: d",
                f"   data: [ {dist_values} ]",
                "",
            ]
        ),
        encoding="utf-8",
    )
