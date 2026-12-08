import json
import stat
import time
from datetime import datetime, timedelta
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from backend.api.app import create_app


def pdf_bytes(text: str = "MyBooks PDF 转 EPUB 文本层测试。" * 6) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data


def test_settings_api_key_not_echoed(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        initial = client.get("/api/system/settings").json()
        assert "api_key" not in initial["openai"]
        assert initial["openai"]["api_key_configured"] is False

        response = client.put(
            "/api/system/settings",
            json={"openai": {"base_url": "http://127.0.0.1:9000/v1", "model": "test-model", "api_key": "secret-key"}},
        )
        assert response.status_code == 200
        updated = response.json()
        assert updated["openai"]["api_key_configured"] is True
        assert "api_key" not in updated["openai"]
        assert "secret-key" not in json.dumps(updated)

        settings_path = tmp_path / "data" / "settings.json"
        stored = json.loads(settings_path.read_text(encoding="utf-8"))
        assert stored["openai"]["api_key"] == "secret-key"
        assert stat.S_IMODE(settings_path.stat().st_mode) == 0o600

        response = client.put("/api/system/settings", json={"openai": {"api_key": ""}})
        assert response.status_code == 200
        assert response.json()["openai"]["api_key_configured"] is True

        response = client.put("/api/system/settings", json={"openai": {"clear_api_key": True}})
        assert response.status_code == 200
        assert response.json()["openai"]["api_key_configured"] is False
        stored = json.loads(settings_path.read_text(encoding="utf-8"))
        assert stored["openai"]["api_key"] == ""

        response = client.put(
            "/api/system/settings",
            json={"deepseek_ocr": {"api_key": "ds-key", "clear_api_key": True}},
        )
        assert response.status_code == 200
        assert response.json()["deepseek_ocr"]["api_key_configured"] is False

        assert (
            client.put("/api/system/settings", json={"openai": {"clear_api_key": "yes"}}).status_code
            == 400
        )


def test_settings_validation(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        assert client.put("/api/system/settings", json={"openai": {"base_url": "ftp://example.com"}}).status_code == 400
        assert client.put("/api/system/settings", json={"default_engine": "unknown"}).status_code == 400
        assert client.put("/api/system/settings", json={"unknown_field": 1}).status_code == 400
        assert client.put("/api/system/settings", json={"default_engine": "openai"}).status_code == 400
        assert client.get("/api/system/settings").json()["cleanup_hour"] == 0
        assert client.put("/api/system/settings", json={"cleanup_hour": -1}).status_code == 400
        assert client.put("/api/system/settings", json={"cleanup_hour": 24}).status_code == 400
        assert client.put("/api/system/settings", json={"cleanup_hour": 1.5}).status_code == 400
        assert client.put("/api/system/settings", json={"cleanup_hour": "3"}).status_code == 400
        updated = client.put("/api/system/settings", json={"cleanup_hour": 3})
        assert updated.status_code == 200
        assert updated.json()["cleanup_hour"] == 3


def test_manual_cleanup_removes_expired_job(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    app = create_app(data_dir)
    with TestClient(app) as client:
        job_dir = data_dir / "jobs" / "old-job"
        job_dir.mkdir(parents=True)
        finished_at = (datetime.now().astimezone() - timedelta(days=10)).isoformat(timespec="seconds")
        (job_dir / "job.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "id": "old-job",
                    "status": "succeeded",
                    "finished_at": finished_at,
                }
            ),
            encoding="utf-8",
        )

        response = client.post("/api/system/cleanup")

        assert response.status_code == 200
        assert response.json() == {"jobs": 1, "uploads": 0, "tools": 0}
        assert not job_dir.exists()


def test_seconds_until_hour() -> None:
    from backend.api.jobs import seconds_until_hour

    now = datetime(2026, 1, 1, 10, 30)
    assert seconds_until_hour(12, now) == 5400
    assert seconds_until_hour(0, now) == 48600
    assert seconds_until_hour(10, now) == 84600


def test_upload_convert_download_lifecycle(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        upload = client.post(
            "/api/uploads",
            files=[("files", ("book.pdf", pdf_bytes(), "application/pdf"))],
        )
        assert upload.status_code == 200
        session = upload.json()
        assert session["files"][0]["pages"] == 1
        assert session["files"][0]["encrypted"] is False

        created = client.post(
            "/api/jobs",
            json={"upload_id": session["id"], "options": {"engine": "auto", "dpi": 150}},
        )
        assert created.status_code == 201
        job = created.json()
        assert job["status"] == "queued"
        assert job["progress"]["total"] == 1

        status = "queued"
        for _ in range(60):
            job = client.get(f"/api/jobs/{job['id']}").json()
            status = job["status"]
            if status in {"succeeded", "partial", "failed", "canceled"}:
                break
            time.sleep(0.25)
        assert status == "succeeded", job
        assert job["stats"]["chars"] > 0
        assert job["result"]["epub"] == "output.epub"

        report = client.get(f"/api/jobs/{job['id']}/report")
        assert report.status_code == 200
        assert report.json()["ok_pages"] == 1

        page = client.get(f"/api/jobs/{job['id']}/pages/1")
        assert page.status_code == 200
        assert "MyBooks" in page.json()["html"]

        log = client.get(f"/api/jobs/{job['id']}/log")
        assert log.status_code == 200
        assert "worker_done" in log.text

        download = client.get(f"/api/jobs/{job['id']}/download")
        assert download.status_code == 200
        assert download.content[:2] == b"PK"
        assert "filename*=UTF-8''book.epub" in download.headers["content-disposition"]

        listing = client.get("/api/jobs").json()
        assert listing["total"] == 1
        assert listing["items"][0]["id"] == job["id"]

        invalid = client.post(f"/api/jobs/{job['id']}/retry", json={"skip_pages": "9"})
        assert invalid.status_code == 400
        assert invalid.json()["error"]["code"] == "invalid_page_selection"

        deleted = client.delete(f"/api/jobs/{job['id']}")
        assert deleted.status_code == 200
        assert client.get(f"/api/jobs/{job['id']}").status_code == 404


def blank_pdf_bytes() -> bytes:
    document = fitz.open()
    document.new_page()
    data = document.tobytes()
    document.close()
    return data


def test_job_rejects_when_no_ocr_engine_available(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        upload = client.post(
            "/api/uploads",
            files=[("files", ("scan.pdf", blank_pdf_bytes(), "application/pdf"))],
        )
        session = upload.json()

        response = client.post(
            "/api/jobs",
            json={"upload_id": session["id"], "options": {"engine": "auto"}},
        )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "no_engine_available"


def test_upload_rejects_non_pdf_and_unknown_session(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads",
            files=[("files", ("notes.txt", b"hello", "text/plain"))],
        )
        assert response.status_code == 415

        response = client.post("/api/jobs", json={"upload_id": "missing"})
        assert response.status_code == 404

        response = client.post("/api/jobs", json={"options": {"engine": "auto"}})
        assert response.status_code == 400
