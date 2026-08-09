from __future__ import annotations

from pathlib import Path
from typing import Callable

import cv2 as cv
import numpy as np

from .models import SUPPORTED_IMAGE_EXTENSIONS, SUPPORTED_VIDEO_EXTENSIONS


ProgressFn = Callable[..., None]


def is_supported_image(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS


def is_supported_video(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS


def collect_image_paths(uploaded_images: list[Path]) -> list[Path]:
    return [path for path in uploaded_images if is_supported_image(path)]


def materialize_inputs(
    uploaded_images: list[Path],
    uploaded_videos: list[Path],
    frame_dir: Path,
    max_frames_per_video: int,
    update: ProgressFn,
) -> list[Path]:
    frame_dir.mkdir(parents=True, exist_ok=True)
    image_paths = collect_image_paths(uploaded_images)

    for video_index, video_path in enumerate(uploaded_videos, start=1):
        if not is_supported_video(video_path):
            continue
        extracted = extract_video_frames(
            video_path=video_path,
            output_dir=frame_dir / video_path.stem,
            max_frames=max_frames_per_video,
            video_index=video_index,
            video_count=len(uploaded_videos),
            update=update,
        )
        image_paths.extend(extracted)

    return image_paths


def extract_video_frames(
    video_path: Path,
    output_dir: Path,
    max_frames: int,
    video_index: int,
    video_count: int,
    update: ProgressFn,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    cap = cv.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"无法打开视频：{video_path.name}")

    total = int(cap.get(cv.CAP_PROP_FRAME_COUNT) or 0)
    if total > 0:
        sample_count = min(max_frames, total)
        frame_indices = sorted(set(int(i) for i in np.linspace(0, max(total - 1, 0), sample_count)))
        extracted = extract_known_frame_indices(cap, frame_indices, output_dir, video_index, video_count, update)
    else:
        extracted = extract_unknown_length_video(cap, output_dir, max_frames, video_index, video_count, update)

    cap.release()
    if not extracted:
        raise RuntimeError(f"视频中没有抽取到有效帧：{video_path.name}")
    return extracted


def extract_known_frame_indices(
    cap: cv.VideoCapture,
    frame_indices: list[int],
    output_dir: Path,
    video_index: int,
    video_count: int,
    update: ProgressFn,
) -> list[Path]:
    extracted: list[Path] = []
    total_targets = len(frame_indices)
    for sampled, frame_index in enumerate(frame_indices, start=1):
        cap.set(cv.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        output_path = output_dir / f"frame_{frame_index:06d}.jpg"
        cv.imwrite(str(output_path), frame, [int(cv.IMWRITE_JPEG_QUALITY), 92])
        extracted.append(output_path)
        update(
            stage="sample",
            percent=min(28, 8 + int(20 * sampled / max(total_targets, 1))),
            message="正在从视频均匀抽帧",
            video_index=video_index,
            video_count=video_count,
            sampled=sampled,
            total=total_targets,
        )
    return extracted


def extract_unknown_length_video(
    cap: cv.VideoCapture,
    output_dir: Path,
    max_frames: int,
    video_index: int,
    video_count: int,
    update: ProgressFn,
) -> list[Path]:
    reservoir: list[tuple[int, np.ndarray]] = []
    frame_index = 0
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if len(reservoir) < max_frames:
            reservoir.append((frame_index, frame.copy()))
        else:
            replace_at = frame_index % max_frames
            reservoir[replace_at] = (frame_index, frame.copy())
        frame_index += 1

    extracted: list[Path] = []
    for sampled, (source_index, frame) in enumerate(sorted(reservoir, key=lambda item: item[0]), start=1):
        output_path = output_dir / f"frame_{source_index:06d}.jpg"
        cv.imwrite(str(output_path), frame, [int(cv.IMWRITE_JPEG_QUALITY), 92])
        extracted.append(output_path)
        update(
            stage="sample",
            percent=min(28, 8 + int(20 * sampled / max(len(reservoir), 1))),
            message="正在从视频抽帧",
            video_index=video_index,
            video_count=video_count,
            sampled=sampled,
            total=len(reservoir),
        )
    return extracted
