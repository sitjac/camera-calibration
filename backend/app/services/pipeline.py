from __future__ import annotations

from pathlib import Path
from typing import Callable

from .artifacts import write_json_artifact, write_opencv_yaml
from .cpp_backend import CppOpenCVBackend
from .frame_io import materialize_inputs
from .models import CalibrationConfig
from .python_backend import PythonOpenCVBackend
from .quality import build_quality_report


ProgressFn = Callable[..., None]


def run_calibration_pipeline(
    config: CalibrationConfig,
    uploaded_images: list[Path],
    uploaded_videos: list[Path],
    workdir: Path,
    update: ProgressFn,
) -> dict:
    update(stage="inspect", status="running", percent=4, message="正在整理输入文件")
    image_paths = materialize_inputs(
        uploaded_images=uploaded_images,
        uploaded_videos=uploaded_videos,
        frame_dir=workdir / "frames",
        max_frames_per_video=config.max_frames,
        update=update,
    )
    if not image_paths:
        raise RuntimeError("没有找到支持的图片或视频输入。")

    if config.backend == "cpp":
        backend = CppOpenCVBackend()
    else:
        backend = PythonOpenCVBackend()

    result = backend.calibrate(image_paths=image_paths, config=config, workdir=workdir, update=update)
    update(stage="quality", status="running", percent=92, message="正在生成质量报告")
    result["quality"] = build_quality_report(result)
    result["artifacts"] = {
        "result_json": "result.json",
        "opencv_yaml": "camera.yml",
    }
    artifact_dir = workdir / "artifacts"
    write_json_artifact(result, artifact_dir / "result.json")
    write_opencv_yaml(result, artifact_dir / "camera.yml")
    update(stage="done", status="completed", percent=100, message="标定完成")
    return result
