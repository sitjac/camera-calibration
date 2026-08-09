from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .services.cpp_backend import CppOpenCVBackend
from .services.jobs import JobStore
from .services.models import CalibrationConfig, MODEL_DEFINITIONS, TARGET_DEFINITIONS, normalize_model, normalize_target
from .services.pipeline import run_calibration_pipeline


BASE_DIR = Path(__file__).resolve().parents[2]
WORK_ROOT = Path(__import__("os").environ.get("CALIBRATION_WORKDIR", BASE_DIR / "data" / "jobs"))
FRONTEND_DIR = Path(__import__("os").environ.get("CALIBRATION_FRONTEND_DIR", BASE_DIR / "frontend" / "dist"))
store = JobStore(WORK_ROOT)

app = FastAPI(title="Industrial Camera Intrinsic Calibration", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    cpp_backend = CppOpenCVBackend()
    return {
        "status": "ok",
        "python_backend": True,
        "cpp_backend": cpp_backend.available(),
        "cpp_binary": str(cpp_backend.binary),
    }


@app.get("/api/capabilities")
def capabilities() -> dict:
    cpp_backend = CppOpenCVBackend()
    return {
        "backends": [
            {"id": "python", "label": "Python OpenCV", "available": True},
            {"id": "cpp", "label": "C++ OpenCV", "available": cpp_backend.available()},
        ],
        "models": MODEL_DEFINITIONS,
        "targets": TARGET_DEFINITIONS,
        "defaults": {
            "backend": "python",
            "model": "pinhole_standard",
            "target_type": "chessboard",
            "board_cols": 11,
            "board_rows": 8,
            "square_size": 1.0,
            "max_frames": 80,
            "min_frames": 12,
            "outlier_percentile": 90,
        },
    }


@app.post("/api/calibrate")
async def calibrate(
    background_tasks: BackgroundTasks,
    backend: Annotated[str, Form()] = "python",
    model: Annotated[str, Form()] = "pinhole_standard",
    target_type: Annotated[str, Form()] = "chessboard",
    pattern: Annotated[str | None, Form()] = None,
    board_cols: Annotated[int, Form()] = 11,
    board_rows: Annotated[int, Form()] = 8,
    square_size: Annotated[float, Form()] = 1.0,
    max_frames: Annotated[int, Form()] = 80,
    min_frames: Annotated[int, Form()] = 12,
    outlier_percentile: Annotated[float, Form()] = 90,
    video: Annotated[list[UploadFile] | None, File()] = None,
    images: Annotated[list[UploadFile] | None, File()] = None,
) -> dict:
    if pattern and target_type == "chessboard":
        target_type = pattern
    model = normalize_model(model)
    target_type = normalize_target(target_type)
    config = CalibrationConfig(
        backend=backend,
        model=model,
        target_type=target_type,
        board_cols=board_cols,
        board_rows=board_rows,
        square_size=square_size,
        max_frames=max_frames,
        min_frames=min_frames,
        outlier_percentile=outlier_percentile,
    )
    try:
        config.validate()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    job_id = uuid.uuid4().hex[:12]
    job_dir = WORK_ROOT / job_id
    upload_dir = job_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    image_paths = await save_uploads(images or [], upload_dir / "images")
    video_paths = await save_uploads(video or [], upload_dir / "videos")
    if not image_paths and not video_paths:
        raise HTTPException(status_code=422, detail="请至少上传一个视频或一组图片。")

    store.create(
        job_id,
        {
            "config": config.__dict__,
            "input": {"images": len(image_paths), "videos": len(video_paths)},
        },
    )
    background_tasks.add_task(process_job, job_id, config, image_paths, video_paths, job_dir)
    return {"job_id": job_id, "status_url": f"/api/jobs/{job_id}"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在。")
    return job


@app.get("/api/jobs/{job_id}/artifacts/{artifact_name}")
def download_artifact(job_id: str, artifact_name: str) -> FileResponse:
    allowed = {"result.json", "camera.yml"}
    if artifact_name not in allowed:
        raise HTTPException(status_code=404, detail="产物不存在。")
    artifact = WORK_ROOT / job_id / "artifacts" / artifact_name
    if not artifact.exists():
        raise HTTPException(status_code=404, detail="产物尚未生成。")
    return FileResponse(str(artifact), filename=artifact_name)


@app.get("/api/jobs/{job_id}/previews/{preview_name}")
def preview(job_id: str, preview_name: str) -> FileResponse:
    preview_path = WORK_ROOT / job_id / "artifacts" / "previews" / preview_name
    if not preview_path.exists():
        raise HTTPException(status_code=404, detail="预览图不存在。")
    return FileResponse(str(preview_path))


async def save_uploads(files: list[UploadFile], target_dir: Path) -> list[Path]:
    target_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for index, upload in enumerate(files):
        if not upload.filename:
            continue
        filename = sanitize_filename(upload.filename)
        output_path = target_dir / f"{index:03d}_{filename}"
        with output_path.open("wb") as output:
            shutil.copyfileobj(upload.file, output)
        saved.append(output_path)
    return saved


def sanitize_filename(filename: str) -> str:
    safe = "".join(char if char.isalnum() or char in {".", "_", "-"} else "_" for char in Path(filename).name)
    return safe or "upload.bin"


def process_job(
    job_id: str,
    config: CalibrationConfig,
    image_paths: list[Path],
    video_paths: list[Path],
    job_dir: Path,
) -> None:
    def update(**fields) -> None:
        store.update(job_id, **fields)

    try:
        update(status="running", stage="start", percent=1, message="标定任务开始")
        result = run_calibration_pipeline(config, image_paths, video_paths, job_dir, update)
        store.update(job_id, status="completed", stage="done", percent=100, message="标定完成", result=result)
    except Exception as exc:
        store.update(job_id, status="failed", stage="failed", percent=100, message=str(exc), error=str(exc))


if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str) -> FileResponse:
        candidate = FRONTEND_DIR / full_path
        if candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIR / "index.html")
