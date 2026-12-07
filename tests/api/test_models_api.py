from pathlib import Path

from fastapi.testclient import TestClient

from ocr_to_epub.api.app import create_app


def test_models_listing_and_validation(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    with TestClient(app) as client:
        data = client.get("/api/system/models").json()
        assert data["available"] is True
        assert data["mirrors"] == ["auto", "modelscope", "hf-mirror", "huggingface", "custom"]
        assert len(data["items"]) == len({item["id"] for item in data["items"]})
        first = data["items"][0]
        assert {"id", "engine", "label", "size", "license", "installed", "files"} <= set(first)

        response = client.post("/api/system/models/download", json={})
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_models"

        response = client.post("/api/system/models/download", json={"models": ["unknown"]})
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "unknown_model"

        response = client.post(
            "/api/system/models/download",
            json={"models": ["docling-layout"], "mirror": "custom", "mirror_url": "http://mirror.test"},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_mirror_url"

        assert client.get("/api/system/models/download/missing").status_code == 404
