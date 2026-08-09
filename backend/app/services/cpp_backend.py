from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import cv2 as cv

from .models import CalibrationConfig, MODEL_DEFINITIONS


ProgressFn = Callable[..., None]


class CppOpenCVBackend:
    name = "cpp"

    def __init__(self, binary: Path | None = None) -> None:
        default_binary = Path(__file__).resolve().parents[2] / "cpp" / "build" / "calibration_cpp"
        self.binary = binary or Path(os.getenv("CALIBRATION_CPP_BINARY", default_binary))

    def available(self) -> bool:
        return self.binary.exists() and os.access(self.binary, os.X_OK)

    def calibrate(
        self,
        image_paths: list[Path],
        config: CalibrationConfig,
        workdir: Path,
        update: ProgressFn,
    ) -> dict[str, Any]:
        if not self.available():
            raise RuntimeError(
                "C++ 后端未构建。请运行 `cmake -S backend/cpp -B backend/cpp/build && "
                "cmake --build backend/cpp/build`，或设置 CALIBRATION_CPP_BINARY。"
            )

        input_list = workdir / "cpp_image_list.txt"
        output_json = workdir / "cpp_result.json"
        input_list.write_text("\n".join(str(path) for path in image_paths), encoding="utf-8")
        update(stage="cpp", percent=36, message="C++ 后端正在检测角点并标定", sampled=0, total=len(image_paths))
        cmd = [
            str(self.binary),
            "--image-list",
            str(input_list),
            "--output",
            str(output_json),
            "--model",
            config.model,
            "--target",
            config.target_type,
            "--board-cols",
            str(config.board_cols),
            "--board-rows",
            str(config.board_rows),
            "--square-size",
            str(config.square_size),
            "--min-frames",
            str(config.min_frames),
            "--outlier-percentile",
            str(config.outlier_percentile),
        ]
        completed = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip() or "C++ 后端执行失败。"
            raise RuntimeError(detail)
        payload = json.loads(output_json.read_text(encoding="utf-8"))
        payload["backend"] = self.name
        payload["opencv_version_python_runtime"] = cv.__version__
        payload["calibration_time"] = datetime.now(timezone.utc).isoformat()
        payload["model_label"] = MODEL_DEFINITIONS[config.model]["label"]
        payload["active_distortion_coefficients"] = MODEL_DEFINITIONS[config.model]["active_names"]
        payload["intrinsic_parameters"] = build_intrinsic_parameters(
            payload["camera_matrix"],
            payload["distortion_coefficients"],
            payload["distortion_coefficient_names"],
        )
        return payload


def build_intrinsic_parameters(matrix: list[list[float]], distortion: list[float], names: list[str]) -> dict[str, float]:
    params = {
        "fx": round(float(matrix[0][0]), 10),
        "fy": round(float(matrix[1][1]), 10),
        "cx": round(float(matrix[0][2]), 10),
        "cy": round(float(matrix[1][2]), 10),
    }
    for name, value in zip(names, distortion):
        params[name] = round(float(value), 12)
    return params
