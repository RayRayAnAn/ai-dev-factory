from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path


def _account_project(client, monkeypatch, tmp_path, name="up-a", slug="upload-project"):
    base = tmp_path / "projects"
    monkeypatch.setenv("PROJECT_BASE_ROOT", str(base))
    reg = client.post("/api/accounts/register",
                      json={"username": name, "password": "upload-pass", "nickname": f"{name} owner"})
    assert reg.status_code == 201, reg.text
    account_id = reg.json()["account"]["id"]
    proj = client.post("/api/projects", json={"name": "Upload Project", "slug": slug})
    assert proj.status_code == 201, proj.text
    body = proj.json()
    assert body["owner_account_id"] == account_id
    return body


def test_text_upload_extracts_and_downloads(client, monkeypatch, tmp_path):
    project = _account_project(client, monkeypatch, tmp_path)
    payload = "需求 UPLOAD-SMOKE-XYZ\n验收：登录页 375/768".encode()
    response = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("requirements.txt", payload, "text/plain")},
    )
    assert response.status_code == 201, response.text
    item = response.json()["item"]
    assert item["kind"] == "doc" and item["text_status"] == "ok"
    assert "UPLOAD-SMOKE-XYZ" in item["text_preview"]
    assert len(item["sha256"]) == 64 and "uploads/" in item["rel_path"]
    assert not Path(item["rel_path"]).is_absolute()
    workspace = Path(project["workspace_root"])
    assert (workspace / item["rel_path"]).read_bytes() == payload

    listing = client.get(f"/api/projects/{project['id']}/uploads").json()
    assert listing["count"] == 1 and listing["items"][0]["id"] == item["id"]
    download = client.get(item["download_url"])
    assert download.status_code == 200 and download.content == payload


def test_image_upload_is_path_only_and_secret_names_rejected(client, monkeypatch, tmp_path):
    project = _account_project(client, monkeypatch, tmp_path)
    png = b"\x89PNG\r\n\x1a\nfake-smoke-image-bytes"
    image = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("mock.png", png, "image/png")},
    )
    assert image.status_code == 201, image.text
    item = image.json()["item"]
    assert item["kind"] == "image" and item["text_status"] == "image_path"
    assert item["text_preview"] == ""

    unsafe = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("prod.env", b"non-secret-content-never-store", "text/plain")},
    )
    assert unsafe.status_code == 422 and "unsafe_secret_filename" in unsafe.json()["detail"]
    key = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("deploy.key", b"never-store-key", "text/plain")},
    )
    assert key.status_code == 422
    unknown = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("payload.exe", b"MZfake", "application/octet-stream")},
    )
    assert unknown.status_code == 422 and "upload_extension_not_allowed" in unknown.json()["detail"]


def test_docx_and_malformed_pdf_extraction_are_honest(client, monkeypatch, tmp_path):
    project = _account_project(client, monkeypatch, tmp_path)
    docx_buffer = io.BytesIO()
    with zipfile.ZipFile(docx_buffer, "w") as archive:
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:t>需求DOCX-SMOKE</w:t></w:p></w:body></w:document>'
        archive.writestr("word/document.xml", xml)
    docx = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("spec.docx", docx_buffer.getvalue(),
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert docx.status_code == 201, docx.text
    item = docx.json()["item"]
    assert item["text_status"] == "ok" and "需求DOCX-SMOKE" in item["text_preview"]

    bad_pdf = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("broken.pdf", b"not-a-real-pdf-stream", "application/pdf")},
    )
    assert bad_pdf.status_code == 201, bad_pdf.text
    pdf_item = bad_pdf.json()["item"]
    assert pdf_item["text_status"] == "extract_unavailable"
    assert pdf_item["extract_reason"].startswith(("pdf_", "extractor_failed"))
    assert pdf_item["text_preview"] == ""


def test_size_cap_reported_413(client, monkeypatch, tmp_path):
    project = _account_project(client, monkeypatch, tmp_path)
    monkeypatch.setattr("app.uploads.MAX_DOC_BYTES", 1024)
    response = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("large.md", b"x" * 2048, "text/markdown")},
    )
    assert response.status_code == 413 and "file_too_large" in response.json()["detail"]


def test_cross_account_upload_and_list_are_404(client, monkeypatch, tmp_path):
    project = _account_project(client, monkeypatch, tmp_path, name="up-owner-a", slug="upload-cross-project")
    uploaded = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("owner.md", b"owner only token", "text/markdown")},
    )
    assert uploaded.status_code == 201, uploaded.text

    client.post("/api/accounts/logout")
    reg_b = client.post("/api/accounts/register",
                        json={"username": "up-owner-b", "password": "upload-pass-b", "nickname": "B owner"})
    assert reg_b.status_code == 201, reg_b.text

    list_resp = client.get(f"/api/projects/{project['id']}/uploads")
    assert list_resp.status_code == 404
    post_resp = client.post(
        f"/api/projects/{project['id']}/uploads",
        files={"file": ("evil.md", b"cross account", "text/markdown")},
    )
    assert post_resp.status_code == 404
