from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable

import cv2 as cv
import numpy as np

from .models import CalibrationConfig, MODEL_DEFINITIONS


ProgressFn = Callable[..., None]


class CalibrationError(RuntimeError):
    pass


@dataclass
class Detection:
    source: Path
    image_points: np.ndarray
    object_points: np.ndarray
    coverage: float
    spread_x: float
    spread_y: float
    image_size: tuple[int, int]
    preview_path: str | None


class PythonOpenCVBackend:
    name = "python"

    def calibrate(
        self,
        image_paths: list[Path],
        config: CalibrationConfig,
        workdir: Path,
        update: ProgressFn,
    ) -> dict[str, Any]:
        if not image_paths:
            raise CalibrationError("没有可用于标定的图片或抽帧结果。")

        preview_dir = workdir / "artifacts" / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        object_template = build_object_points(config)
        detections: list[Detection] = []
        image_size: tuple[int, int] | None = None

        total = len(image_paths)
        for index, image_path in enumerate(image_paths, start=1):
            detection = detect_target(image_path, config, object_template, preview_dir, len(detections) < 12)
            if detection:
                if image_size is None:
                    image_size = detection.image_size
                elif image_size != detection.image_size:
                    raise CalibrationError("输入图片分辨率不一致，请按同一相机原始分辨率导入样本。")
                detections.append(detection)
            update(
                stage="detect",
                percent=30 + int(35 * index / max(total, 1)),
                message="正在检测标定板角点",
                sampled=index,
                total=total,
                detected=len(detections),
            )

        if image_size is None or len(detections) < config.min_frames:
            raise CalibrationError(
                f"有效标定帧不足：检测到 {len(detections)} 张，至少需要 {config.min_frames} 张。"
            )

        update(stage="initial_calibration", percent=68, message="正在进行初次标定", detected=len(detections), total=total)
        initial = run_calibration(detections, config, list(range(len(detections))), image_size)
        keep_indices, rejected_indices = select_inlier_indices(initial["per_view_errors"], config.min_frames, config.outlier_percentile)

        if rejected_indices:
            update(stage="refine", percent=78, message="正在剔除离群帧并重标定", detected=len(keep_indices), total=len(detections))
            final = run_calibration(detections, config, keep_indices, image_size)
        else:
            final = initial

        used_views = []
        for local_index, detection_index in enumerate(final["indices"]):
            detection = detections[detection_index]
            used_views.append(
                {
                    "index": detection_index,
                    "source": detection.source.name,
                    "coverage": round(detection.coverage, 6),
                    "spread_x": round(detection.spread_x, 6),
                    "spread_y": round(detection.spread_y, 6),
                    "reprojection_error": round(final["per_view_errors"][local_index], 6),
                    "preview": detection.preview_path,
                }
            )

        result = {
            "backend": self.name,
            "model": config.model,
            "model_label": MODEL_DEFINITIONS[config.model]["label"],
            "target_type": config.target_type,
            "board": {
                "cols": config.board_cols,
                "rows": config.board_rows,
                "square_size": config.square_size,
            },
            "image_size": {"width": image_size[0], "height": image_size[1]},
            "opencv_version": cv.__version__,
            "calibration_time": datetime.now(timezone.utc).isoformat(),
            "rms_reprojection_error": round(float(final["rms"]), 10),
            "camera_matrix": matrix_to_list(final["camera_matrix"]),
            "distortion_coefficients": trim_distortion(config.model, final["distortion_coefficients"]),
            "distortion_coefficient_names": MODEL_DEFINITIONS[config.model]["distortion_names"],
            "active_distortion_coefficients": MODEL_DEFINITIONS[config.model]["active_names"],
            "intrinsic_parameters": build_intrinsic_parameters(
                final["camera_matrix"],
                trim_distortion(config.model, final["distortion_coefficients"]),
                MODEL_DEFINITIONS[config.model]["distortion_names"],
            ),
            "frames": {
                "input": len(image_paths),
                "detected": len(detections),
                "used": len(final["indices"]),
                "rejected": len(rejected_indices),
                "rejected_indices": rejected_indices,
                "per_view_reprojection_error": [
                    round(float(value), 6) for value in final["per_view_errors"]
                ],
                "used_views": used_views,
            },
            "flags": final["flags"],
        }
        return result


def build_object_points(config: CalibrationConfig) -> np.ndarray:
    cols, rows = config.board_cols, config.board_rows
    points = np.zeros((rows * cols, 3), np.float32)
    if config.target_type in {"chessboard", "circles_grid"}:
        points[:, :2] = np.indices((cols, rows)).T.reshape(-1, 2)
    elif config.target_type == "asymmetric_circles_grid":
        coords = []
        for row in range(rows):
            for col in range(cols):
                coords.append(((2 * col + row % 2), row))
        points[:, :2] = np.array(coords, dtype=np.float32)
    else:
        raise CalibrationError(f"不支持的标定板类型：{config.target_type}")
    points *= float(config.square_size)
    return points


def detect_target(
    image_path: Path,
    config: CalibrationConfig,
    object_template: np.ndarray,
    preview_dir: Path,
    write_preview: bool,
) -> Detection | None:
    gray = cv.imread(str(image_path), cv.IMREAD_GRAYSCALE)
    if gray is None:
        return None
    height, width = gray.shape[:2]
    pattern_size = (config.board_cols, config.board_rows)
    found = False
    corners: np.ndarray | None = None

    if config.target_type == "chessboard":
        sb_flags = cv.CALIB_CB_EXHAUSTIVE | cv.CALIB_CB_ACCURACY
        if hasattr(cv, "findChessboardCornersSB"):
            found, corners = cv.findChessboardCornersSB(gray, pattern_size, flags=sb_flags)
        if not found:
            flags = cv.CALIB_CB_ADAPTIVE_THRESH | cv.CALIB_CB_NORMALIZE_IMAGE | cv.CALIB_CB_FAST_CHECK
            found, corners = cv.findChessboardCorners(gray, pattern_size, flags)
            if found and corners is not None:
                term = (cv.TERM_CRITERIA_EPS + cv.TERM_CRITERIA_COUNT, 40, 0.001)
                cv.cornerSubPix(gray, corners, (11, 11), (-1, -1), term)
    elif config.target_type == "circles_grid":
        found, corners = cv.findCirclesGrid(gray, pattern_size, flags=cv.CALIB_CB_SYMMETRIC_GRID)
    elif config.target_type == "asymmetric_circles_grid":
        found, corners = cv.findCirclesGrid(gray, pattern_size, flags=cv.CALIB_CB_ASYMMETRIC_GRID)

    if not found or corners is None:
        return None

    corners = corners.astype(np.float32).reshape(-1, 1, 2)
    coverage, spread_x, spread_y = compute_coverage(corners, width, height)
    preview_path = None
    if write_preview:
        vis = cv.cvtColor(gray, cv.COLOR_GRAY2BGR)
        cv.drawChessboardCorners(vis, pattern_size, corners, found)
        preview = preview_dir / f"{image_path.stem}_corners.jpg"
        cv.imwrite(str(preview), vis, [int(cv.IMWRITE_JPEG_QUALITY), 90])
        preview_path = f"previews/{preview.name}"

    return Detection(
        source=image_path,
        image_points=corners,
        object_points=object_template.copy(),
        coverage=coverage,
        spread_x=spread_x,
        spread_y=spread_y,
        image_size=(width, height),
        preview_path=preview_path,
    )


def compute_coverage(corners: np.ndarray, width: int, height: int) -> tuple[float, float, float]:
    points = corners.reshape(-1, 2).astype(np.float32)
    hull = cv.convexHull(points)
    area = float(cv.contourArea(hull))
    x_min, y_min = np.min(points, axis=0)
    x_max, y_max = np.max(points, axis=0)
    return (
        clamp(area / max(width * height, 1)),
        clamp(float((x_max - x_min) / max(width, 1))),
        clamp(float((y_max - y_min) / max(height, 1))),
    )


def run_calibration(
    detections: list[Detection],
    config: CalibrationConfig,
    indices: list[int],
    image_size: tuple[int, int],
) -> dict[str, Any]:
    if MODEL_DEFINITIONS[config.model]["family"] == "fisheye":
        return run_fisheye_calibration(detections, config, indices, image_size)
    return run_pinhole_calibration(detections, config, indices, image_size)


def run_pinhole_calibration(
    detections: list[Detection],
    config: CalibrationConfig,
    indices: list[int],
    image_size: tuple[int, int],
) -> dict[str, Any]:
    object_points = [detections[index].object_points.astype(np.float32) for index in indices]
    image_points = [detections[index].image_points.astype(np.float32) for index in indices]
    flags, flag_names = pinhole_flags(config.model)
    criteria = (cv.TERM_CRITERIA_EPS + cv.TERM_CRITERIA_COUNT, 100, 1e-7)
    rms, camera_matrix, dist_coeffs, rvecs, tvecs = cv.calibrateCamera(
        object_points,
        image_points,
        image_size,
        None,
        None,
        flags=flags,
        criteria=criteria,
    )
    per_view = compute_pinhole_errors(object_points, image_points, rvecs, tvecs, camera_matrix, dist_coeffs)
    return {
        "family": "pinhole",
        "indices": indices,
        "rms": rms,
        "camera_matrix": camera_matrix,
        "distortion_coefficients": dist_coeffs,
        "per_view_errors": per_view,
        "flags": flag_names,
    }


def run_fisheye_calibration(
    detections: list[Detection],
    config: CalibrationConfig,
    indices: list[int],
    image_size: tuple[int, int],
) -> dict[str, Any]:
    object_points = [detections[index].object_points.reshape(1, -1, 3).astype(np.float64) for index in indices]
    image_points = [detections[index].image_points.reshape(1, -1, 2).astype(np.float64) for index in indices]
    camera_matrix = np.zeros((3, 3), dtype=np.float64)
    distortion = np.zeros((4, 1), dtype=np.float64)
    flags = cv.fisheye.CALIB_RECOMPUTE_EXTRINSIC | cv.fisheye.CALIB_FIX_SKEW
    criteria = (cv.TERM_CRITERIA_EPS + cv.TERM_CRITERIA_COUNT, 120, 1e-7)
    rms, camera_matrix, distortion, rvecs, tvecs = cv.fisheye.calibrate(
        object_points,
        image_points,
        image_size,
        camera_matrix,
        distortion,
        None,
        None,
        flags,
        criteria,
    )
    per_view = compute_fisheye_errors(object_points, image_points, rvecs, tvecs, camera_matrix, distortion)
    return {
        "family": "fisheye",
        "indices": indices,
        "rms": rms,
        "camera_matrix": camera_matrix,
        "distortion_coefficients": distortion,
        "per_view_errors": per_view,
        "flags": ["fisheye.CALIB_RECOMPUTE_EXTRINSIC", "fisheye.CALIB_FIX_SKEW"],
    }


def pinhole_flags(model: str) -> tuple[int, list[str]]:
    fix_high_order = cv.CALIB_FIX_K4 | cv.CALIB_FIX_K5 | cv.CALIB_FIX_K6
    if model == "pinhole_radial2":
        return (
            cv.CALIB_ZERO_TANGENT_DIST | cv.CALIB_FIX_K3 | fix_high_order,
            ["CALIB_ZERO_TANGENT_DIST", "CALIB_FIX_K3", "CALIB_FIX_K4", "CALIB_FIX_K5", "CALIB_FIX_K6"],
        )
    if model == "pinhole_radial3":
        return (
            cv.CALIB_ZERO_TANGENT_DIST | fix_high_order,
            ["CALIB_ZERO_TANGENT_DIST", "CALIB_FIX_K4", "CALIB_FIX_K5", "CALIB_FIX_K6"],
        )
    if model == "pinhole_standard":
        return (fix_high_order, ["CALIB_FIX_K4", "CALIB_FIX_K5", "CALIB_FIX_K6"])
    if model == "pinhole_rational":
        return (cv.CALIB_RATIONAL_MODEL, ["CALIB_RATIONAL_MODEL"])
    if model == "pinhole_thin_prism":
        return (
            cv.CALIB_RATIONAL_MODEL | cv.CALIB_THIN_PRISM_MODEL,
            ["CALIB_RATIONAL_MODEL", "CALIB_THIN_PRISM_MODEL"],
        )
    raise CalibrationError(f"不支持的针孔模型：{model}")


def compute_pinhole_errors(
    object_points: list[np.ndarray],
    image_points: list[np.ndarray],
    rvecs: tuple[np.ndarray, ...],
    tvecs: tuple[np.ndarray, ...],
    camera_matrix: np.ndarray,
    distortion: np.ndarray,
) -> list[float]:
    errors: list[float] = []
    for obj, img, rvec, tvec in zip(object_points, image_points, rvecs, tvecs):
        projected, _ = cv.projectPoints(obj, rvec, tvec, camera_matrix, distortion)
        errors.append(float(cv.norm(img, projected, cv.NORM_L2) / math.sqrt(len(projected))))
    return errors


def compute_fisheye_errors(
    object_points: list[np.ndarray],
    image_points: list[np.ndarray],
    rvecs: tuple[np.ndarray, ...],
    tvecs: tuple[np.ndarray, ...],
    camera_matrix: np.ndarray,
    distortion: np.ndarray,
) -> list[float]:
    errors: list[float] = []
    for obj, img, rvec, tvec in zip(object_points, image_points, rvecs, tvecs):
        projected, _ = cv.fisheye.projectPoints(obj, rvec, tvec, camera_matrix, distortion)
        errors.append(float(cv.norm(img, projected, cv.NORM_L2) / math.sqrt(projected.shape[1])))
    return errors


def select_inlier_indices(errors: list[float], min_frames: int, percentile: float) -> tuple[list[int], list[int]]:
    if len(errors) <= min_frames + 2:
        return list(range(len(errors))), []
    sorted_errors = sorted(float(error) for error in errors)
    med = median(sorted_errors)
    percentile_threshold = float(np.percentile(sorted_errors, percentile))
    robust_threshold = max(percentile_threshold, med * 2.5)
    keep = [index for index, error in enumerate(errors) if error <= robust_threshold]
    rejected = [index for index, error in enumerate(errors) if error > robust_threshold]
    if len(keep) < min_frames:
        return list(range(len(errors))), []
    return keep, rejected


def matrix_to_list(matrix: np.ndarray) -> list[list[float]]:
    return [[round(float(value), 10) for value in row] for row in matrix.tolist()]


def trim_distortion(model: str, distortion: np.ndarray) -> list[float]:
    values = [float(value) for value in np.asarray(distortion).reshape(-1)]
    expected = len(MODEL_DEFINITIONS[model]["distortion_names"])
    if len(values) < expected:
        values.extend([0.0] * (expected - len(values)))
    return [round(value, 12) for value in values[:expected]]


def build_intrinsic_parameters(camera_matrix: np.ndarray, distortion: list[float], names: list[str]) -> dict[str, float]:
    params = {
        "fx": round(float(camera_matrix[0, 0]), 10),
        "fy": round(float(camera_matrix[1, 1]), 10),
        "cx": round(float(camera_matrix[0, 2]), 10),
        "cy": round(float(camera_matrix[1, 2]), 10),
    }
    for name, value in zip(names, distortion):
        params[name] = round(float(value), 12)
    return params


def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))
