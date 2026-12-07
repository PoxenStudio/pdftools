import time
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from ocr_to_epub.api.app import create_app

TERMINAL = {"succeeded", "failed", "canceled"}


def _pdf(path: Path, pages: int = 2) -> Path:
    document = fitz.open()
    for index in range(pages):
        page = document.new_page()
        page.insert_text((72, 72), f"page {index + 1}", fontsize=20)
        page.insert_text((72, 120), "DRAFT", fontsize=30)
    document.save(path)
    document.close()
    return path


def _upload(client: TestClient, path: Path) -> dict:
    with path.open("rb") as stream:
        response = client.post("/api/uploads", files=[("files", (path.name, stream, "application/pdf"))])
    assert response.status_code == 200
    return response.json()


def _wait(client: TestClient, task_id: str, timeout: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        task = client.get(f"/api/tools/tasks/{task_id}").json()
        if task["status"] in TERMINAL:
            return task
        time.sleep(0.05)
    raise AssertionError(f"工具任务未在 {timeout} 秒内结束")


def test_tools_listing(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        data = client.get("/api/tools").json()
        ids = {item["id"] for item in data["items"]}
        assert {"merge", "split", "watermark-add", "watermark-remove", "metadata", "extract-text"} <= ids
        assert "fields" in data["items"][0]
        assert set(data["limits"]) == {"max_upload_mb", "queue_size", "timeout_sec"}


def test_metadata_task_roundtrip(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    source = _pdf(tmp_path / "book.pdf")
    with TestClient(app) as client:
        session = _upload(client, source)
        response = client.post(
            "/api/tools/metadata",
            json={"upload_id": session["id"], "options": {"action": "read"}},
        )
        assert response.status_code in {200, 201}
        task = _wait(client, response.json()["id"])
        assert task["status"] == "succeeded"
        assert task["result"]["download_name"] == "book-metadata.json"
        download = client.get(f"/api/tools/tasks/{task['id']}/download")
        assert download.status_code == 200
        assert download.headers["content-type"].startswith("application/json")
        assert b'"pages": 2' in download.content
        retried = client.post(f"/api/tools/tasks/{task['id']}/retry")
        assert retried.status_code == 200
        assert retried.json()["id"] != task["id"]
        assert _wait(client, retried.json()["id"])["status"] == "succeeded"
        assert client.delete(f"/api/tools/tasks/{task['id']}").status_code == 200
        assert client.get(f"/api/tools/tasks/{task['id']}").status_code == 404


def test_invalid_options_and_authorization(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    source = _pdf(tmp_path / "book.pdf")
    with TestClient(app) as client:
        session = _upload(client, source)
        response = client.post(
            "/api/tools/metadata",
            json={"upload_id": session["id"], "options": {"unknown": True}},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "unknown_option"

        response = client.post("/api/tools/watermark/remove", json={"upload_id": session["id"]})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "authorization_required"

        response = client.post("/api/tools/unknown", json={"upload_id": session["id"]})
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "unknown_tool"


def test_watermark_analyze_and_preview(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    source = _pdf(tmp_path / "book.pdf")
    with TestClient(app) as client:
        session = _upload(client, source)
        response = client.post("/api/tools/watermark/analyze", json={"upload_id": session["id"]})
        assert response.status_code in {200, 201}
        task = _wait(client, response.json()["id"])
        assert task["status"] == "succeeded"
        assert task["analysis"]["pages"]
        page = next(item for item in task["analysis"]["pages"] if item.get("preview"))
        preview = client.get(f"/api/tools/tasks/{task['id']}/preview/{page['page']}")
        assert preview.status_code == 200
        assert preview.headers["content-type"] == "image/png"


def test_multipart_task(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    source = _pdf(tmp_path / "book.pdf")
    with TestClient(app) as client:
        with source.open("rb") as stream:
            response = client.post(
                "/api/tools/metadata",
                files={"file": (source.name, stream, "application/pdf")},
                data={"options": '{"title": "Direct"}'},
            )
        assert response.status_code in {200, 201}
        task = _wait(client, response.json()["id"])
        assert task["status"] == "succeeded"
        download = client.get(f"/api/tools/tasks/{task['id']}/download")
        assert download.status_code == 200
        assert download.headers["content-type"] == "application/pdf"
