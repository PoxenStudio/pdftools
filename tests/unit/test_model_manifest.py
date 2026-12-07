from pathlib import Path

from ocr_to_epub.models.downloader import DownloadManager
from ocr_to_epub.models.manifest import (
    ModelEntry,
    ModelFile,
    build_url,
    installed,
    list_models,
    resolve_mirrors,
)


def test_manifest_entries_are_unique_and_urls_are_https() -> None:
    entries = list_models()
    ids = [entry.id for entry in entries]
    assert len(ids) == len(set(ids))
    assert all(entry.size > 0 for entry in entries)
    first = entries[0].files[0]
    for mirror in ("modelscope", "hf-mirror", "huggingface"):
        assert build_url(first, mirror).startswith("https://")
    assert build_url(first, "custom", "https://mirror.example.com") == (
        f"https://mirror.example.com/{first.repo}/{first.source}"
    )


def test_resolve_mirrors_falls_back_for_auto_and_modelscope() -> None:
    assert resolve_mirrors("auto") == ["modelscope", "hf-mirror", "huggingface"]
    assert resolve_mirrors("modelscope") == ["modelscope", "hf-mirror", "huggingface"]
    assert resolve_mirrors("hf-mirror") == ["hf-mirror"]
    assert resolve_mirrors("custom") == ["custom"]


def test_installed_checks_model_files(tmp_path: Path) -> None:
    entry = ModelEntry(
        id="demo",
        engine="docling",
        label="Demo",
        license="MIT",
        files=(ModelFile("a.bin", 4, "repo/demo", "a.bin", "a.bin"),),
    )
    assert installed(tmp_path, entry, preseed_dir=tmp_path / "preseed") is False
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "a.bin").write_bytes(b"data")
    assert installed(tmp_path, entry, preseed_dir=tmp_path / "preseed") is True
