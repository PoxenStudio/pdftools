import json
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def atomic_write_json(path: Path, data: dict[str, Any], mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if mode is not None:
        try:
            os.chmod(temporary, mode)
        except OSError:
            pass
    os.replace(temporary, path)


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def safe_join(base: Path, relative: str) -> Path:
    candidate = (base / relative).resolve()
    root = base.resolve()
    if candidate != root and root not in candidate.parents:
        raise ApiError(404, "not_found", "路径不在允许范围内")
    return candidate


class DataStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir).expanduser().resolve()
        self.jobs_dir = self.root / "jobs"
        self.uploads_dir = self.root / "uploads"
        self.tools_dir = self.root / "tools"
        self.downloads_dir = self.root / "downloads"
        self.logs_dir = self.root / "logs"
        self.settings_path = self.root / "settings.json"

    def ensure(self) -> None:
        for directory in (
            self.root,
            self.jobs_dir,
            self.uploads_dir,
            self.tools_dir,
            self.downloads_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.root, 0o700)
        except OSError:
            pass

    def job_dir(self, job_id: str) -> Path:
        return self.jobs_dir / job_id

    def job_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "job.json"

    def save_job(self, job: dict[str, Any]) -> None:
        atomic_write_json(self.job_path(job["id"]), job)

    def read_job(self, job_id: str) -> dict[str, Any] | None:
        return read_json(self.job_path(job_id))

    def list_jobs(self) -> list[dict[str, Any]]:
        if not self.jobs_dir.exists():
            return []
        jobs = []
        for directory in sorted(self.jobs_dir.iterdir()):
            if not directory.is_dir():
                continue
            job = read_json(directory / "job.json")
            if job is not None:
                jobs.append(job)
        return jobs

    def delete_job(self, job_id: str) -> None:
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)

    def upload_dir(self, upload_id: str) -> Path:
        return self.uploads_dir / upload_id

    def upload_path(self, upload_id: str) -> Path:
        return self.upload_dir(upload_id) / "upload.json"

    def save_upload(self, session: dict[str, Any]) -> None:
        atomic_write_json(self.upload_path(session["id"]), session)

    def read_upload(self, upload_id: str) -> dict[str, Any] | None:
        return read_json(self.upload_path(upload_id))

    def delete_upload(self, upload_id: str) -> None:
        shutil.rmtree(self.upload_dir(upload_id), ignore_errors=True)

    def list_uploads(self) -> list[dict[str, Any]]:
        if not self.uploads_dir.exists():
            return []
        sessions = []
        for directory in sorted(self.uploads_dir.iterdir()):
            if not directory.is_dir():
                continue
            session = read_json(directory / "upload.json")
            if session is not None:
                sessions.append(session)
        return sessions

    def tool_task_dir(self, task_id: str) -> Path:
        return self.tools_dir / task_id

    def tool_task_path(self, task_id: str) -> Path:
        return self.tool_task_dir(task_id) / "task.json"

    def save_tool_task(self, task: dict[str, Any]) -> None:
        atomic_write_json(self.tool_task_path(task["id"]), task)

    def read_tool_task(self, task_id: str) -> dict[str, Any] | None:
        return read_json(self.tool_task_path(task_id))

    def list_tool_tasks(self) -> list[dict[str, Any]]:
        if not self.tools_dir.exists():
            return []
        tasks = []
        for directory in sorted(self.tools_dir.iterdir()):
            if not directory.is_dir():
                continue
            task = read_json(directory / "task.json")
            if task is not None:
                tasks.append(task)
        return tasks

    def delete_tool_task(self, task_id: str) -> None:
        shutil.rmtree(self.tool_task_dir(task_id), ignore_errors=True)

    def read_settings(self) -> dict[str, Any] | None:
        return read_json(self.settings_path)

    def write_settings(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.settings_path, data, mode=0o600)

    def cleanup(self, retention_days: int, upload_ttl_hours: int) -> dict[str, int]:
        now = datetime.now().astimezone()
        removed_jobs = 0
        removed_uploads = 0
        removed_tools = 0
        for job in self.list_jobs():
            if job.get("status") not in {"succeeded", "partial", "failed", "canceled"}:
                continue
            finished = parse_iso(job.get("finished_at"))
            if finished and now - finished > timedelta(days=retention_days):
                self.delete_job(job["id"])
                removed_jobs += 1
        for session in self.list_uploads():
            if session.get("status") != "uploaded":
                continue
            expires = parse_iso(session.get("expires_at"))
            if expires and now > expires:
                self.delete_upload(session["id"])
                removed_uploads += 1
        for task in self.list_tool_tasks():
            if task.get("status") not in {"succeeded", "failed", "canceled"}:
                continue
            finished = parse_iso(task.get("finished_at"))
            if finished and now - finished > timedelta(days=retention_days):
                self.delete_tool_task(task["id"])
                removed_tools += 1
        return {"jobs": removed_jobs, "uploads": removed_uploads, "tools": removed_tools}
