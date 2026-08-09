from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class JobStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def create(self, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        job = {
            "job_id": job_id,
            "status": "queued",
            "stage": "queued",
            "percent": 0,
            "message": "任务已创建",
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._persist(job_id)
        return job

    def update(self, job_id: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id) or self._load(job_id)
            job.update(fields)
            job["updated_at"] = utc_now()
            self._jobs[job_id] = job
            self._persist(job_id)
            return dict(job)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            if job_id in self._jobs:
                return dict(self._jobs[job_id])
            try:
                return dict(self._load(job_id))
            except FileNotFoundError:
                return None

    def _job_file(self, job_id: str) -> Path:
        return self.root / job_id / "job.json"

    def _persist(self, job_id: str) -> None:
        job_file = self._job_file(job_id)
        job_file.parent.mkdir(parents=True, exist_ok=True)
        job_file.write_text(json.dumps(self._jobs[job_id], ensure_ascii=False, indent=2), encoding="utf-8")

    def _load(self, job_id: str) -> dict[str, Any]:
        job_file = self._job_file(job_id)
        job = json.loads(job_file.read_text(encoding="utf-8"))
        self._jobs[job_id] = job
        return job


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
