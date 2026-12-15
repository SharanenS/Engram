import hashlib
import io
import secrets
import zipfile

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from engram import source_api
from engram.core.config import Settings
from engram.documents import (
    DocumentError,
    chunk_sections,
    file_kind,
    isolated_parse,
    parse_document,
)
from engram.main import create_app
from engram.workers import ingestion


def pdf_bytes(encrypted=False):
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Helvetica"),
                        }
                    )
                }
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 100 Td (Synthetic incident evidence.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt(secrets.token_urlsafe(16))
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize("kind", ["md", "txt", "docx", "pdf"])
def test_supported_formats_produce_located_hashed_chunks(kind):
    if kind == "pdf":
        content = pdf_bytes()
    elif kind == "docx":
        document = Document()
        document.add_heading("Incident", 1)
        document.add_paragraph("Synthetic incident evidence.")
        output = io.BytesIO()
        document.save(output)
        content = output.getvalue()
    else:
        content = b"# Incident\n\nSynthetic incident evidence."
    assert file_kind("Synthetic." + kind, content)[1] == kind
    chunks = parse_document(content, kind)
    assert "Synthetic incident evidence." in "".join(c["text"] for c in chunks)
    for chunk in chunks:
        assert chunk["location"]
        assert chunk["sha256"] == hashlib.sha256(chunk["text"].encode()).hexdigest()
        assert 1 <= chunk["estimated_tokens"] <= 800


def test_chunking_preserves_sections_locations_and_bounded_overlap():
    text = ("Idempotent retry protects synthetic payments.\n\n" * 300).strip()
    chunks = chunk_sections([(text, {"heading": "Retries"})])
    assert len(chunks) > 1
    assert all(c["location"]["heading"] == "Retries" for c in chunks)
    for chunk in chunks:
        assert chunk["text"] == text[chunk["location"]["start"] : chunk["location"]["end"]]
    for previous, current in zip(chunks, chunks[1:], strict=False):
        assert current["location"]["start"] < previous["location"]["end"]
        assert current["location"]["end"] > previous["location"]["end"]


def test_large_heading_is_not_duplicated_unboundedly_in_chunk_metadata():
    chunks = parse_document(("# " + "A" * 6000 + "\n\nSynthetic text.").encode(), "md")
    assert all(len(chunk["location"]["heading"]) <= 200 for chunk in chunks)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("payload.exe", b"MZ123"),
        ("fake.pdf", b"not a PDF"),
        ("binary.txt", b"\x00\x01"),
        ("binary.md", b"\xff\xfe"),
        ("secret.docm", b"PK123"),
        ("big.txt", b"a" * 10485761),
    ],
)
def test_unsupported_and_oversized_inputs_rejected(name, content):
    with pytest.raises(DocumentError):
        file_kind(name, content)


def test_docx_zip_expansion_and_macro_payloads_rejected():
    for extra in ("word/vbaProject.bin", "word/embeddings/program.bin", "../escape"):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as package:
            package.writestr("[Content_Types].xml", "<Types/>")
            package.writestr("word/document.xml", "<document/>")
            package.writestr(extra, b"payload")
        with pytest.raises(DocumentError):
            file_kind("Unsafe.docx", output.getvalue())
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", "<Types/>")
        package.writestr("word/document.xml", "x" * 100000)
    with pytest.raises(DocumentError):
        file_kind("Bomb.docx", output.getvalue())


def test_secrets_and_unreadable_pdf_are_honest_terminal_failures():
    with pytest.raises(DocumentError, match="secret_detected"):
        parse_document(("api_key=" + secrets.token_urlsafe(32)).encode(), "txt")
    with pytest.raises(DocumentError, match="encrypted"):
        parse_document(pdf_bytes(True), "pdf")
    with pytest.raises(DocumentError, match="no_text"):
        parse_document(b" \n\t", "txt")


def test_pdf_javascript_is_rejected_without_execution():
    from pypdf.actions import JavaScript

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_open_action(JavaScript('app.alert("Synthetic active content")'))
    output = io.BytesIO()
    writer.write(output)
    with pytest.raises(DocumentError, match="unsupported"):
        parse_document(output.getvalue(), "pdf")


def test_real_isolated_parser_process_without_network_or_ai():
    chunks = isolated_parse(b"# Synthetic\n\nEvidence stays local.", "md")
    assert chunks[0]["location"]["heading"] == "Synthetic"
    assert "Evidence stays local." in chunks[0]["text"]


def test_upload_is_accepted_only_after_storage_and_durable_finalize(monkeypatch):
    events = []
    monkeypatch.setattr(source_api, "authenticate", lambda *args: ("synthetic-token", object()))

    def command(*args):
        events.append(args[2])
        return {
            "source_id": "synthetic-source",
            "version_id": "synthetic-version",
            "object_path": "generated/path.txt",
            "reused": False,
        }

    monkeypatch.setattr(source_api, "document_command", command)
    monkeypatch.setattr(source_api, "storage", lambda *args: events.append("storage"))
    with TestClient(create_app(Settings())) as client:
        result = client.post(
            "/api/v1/documents/upload",
            content=b"Synthetic evidence",
            headers={
                "x-engram-filename": "Synthetic.txt",
                "x-engram-workspace": "synthetic-workspace",
                "x-engram-development-data": "true",
            },
        )
    assert result.status_code == 200
    assert events == ["upload_start", "storage", "upload_finish"]


def test_deduplication_does_not_upload_original_twice(monkeypatch):
    monkeypatch.setattr(source_api, "authenticate", lambda *args: ("synthetic-token", object()))
    monkeypatch.setattr(
        source_api, "document_command", lambda *args: {"source_id": "synthetic", "reused": True}
    )

    def forbidden(*args):
        raise AssertionError("No duplicate Storage write")

    monkeypatch.setattr(source_api, "storage", forbidden)
    with TestClient(create_app(Settings())) as client:
        result = client.post(
            "/api/v1/documents/upload",
            content=b"Synthetic evidence",
            headers={"x-engram-filename": "Synthetic.txt"},
        )
    assert result.status_code == 200
    assert result.json()["reused"]


def test_failed_storage_never_returns_success_or_finalizes(monkeypatch):
    calls = []
    monkeypatch.setattr(source_api, "authenticate", lambda *args: ("synthetic-token", object()))

    def command(*args):
        calls.append(args[2])
        return {"source_id": "synthetic", "object_path": "generated/path.txt", "reused": False}

    def unavailable(*args):
        raise source_api.StorageError("Private provider detail")

    monkeypatch.setattr(source_api, "document_command", command)
    monkeypatch.setattr(source_api, "storage", unavailable)
    with TestClient(create_app(Settings())) as client:
        result = client.post(
            "/api/v1/documents/upload",
            content=b"Synthetic evidence",
            headers={"x-engram-filename": "Synthetic.txt"},
        )
    assert result.status_code == 503
    assert calls == ["upload_start"]
    assert "Private provider detail" not in result.text


def test_retry_after_uploaded_original_verifies_bytes_before_finalize(monkeypatch):
    content = b"Synthetic evidence"
    events = []
    monkeypatch.setattr(source_api, "authenticate", lambda *args: ("synthetic-token", object()))

    def command(*args):
        events.append(args[2])
        return {
            "source_id": "synthetic",
            "version_id": "version",
            "object_path": "generated/path.txt",
            "reused": False,
        }

    def storage(*args, **kwargs):
        events.append(args[2])
        if args[2] == "POST":
            raise source_api.StorageError("Already exists", 409)
        return content

    monkeypatch.setattr(source_api, "document_command", command)
    monkeypatch.setattr(source_api, "storage", storage)
    with TestClient(create_app(Settings())) as client:
        result = client.post(
            "/api/v1/documents/upload",
            content=content,
            headers={"x-engram-filename": "Synthetic.txt"},
        )
    assert result.status_code == 200
    assert events == ["upload_start", "POST", "GET", "upload_finish"]


def test_worker_hash_mismatch_never_commits_chunks(monkeypatch):
    config = Settings(
        worker_email="synthetic@example.com", worker_password=secrets.token_urlsafe(16)
    )
    worker = ingestion.IngestionWorker(config)
    calls = []
    monkeypatch.setattr(worker, "session", lambda: "synthetic-token")

    def rpc(command, body=None):
        calls.append((command, body))
        return (
            {
                "id": "job",
                "lease_token": "lease",
                "lease_version": 2,
                "kind": "parse",
                "object_path": "generated/path.txt",
                "byte_size": 10,
                "sha256": "wrong",
                "format": "txt",
            }
            if command == "claim"
            else {}
        )

    monkeypatch.setattr(worker, "rpc", rpc)
    monkeypatch.setattr(ingestion, "storage", lambda *args: b"Other data")
    assert worker.once()
    assert calls[-1][0] == "fail"
    assert calls[-1][1]["error_code"] == "hash_mismatch"
    assert all(command != "complete" for command, _body in calls)


def test_worker_revalidates_files_created_outside_the_app_upload_endpoint(monkeypatch):
    config = Settings(
        worker_email="synthetic@example.com", worker_password=secrets.token_urlsafe(16)
    )
    worker = ingestion.IngestionWorker(config)
    calls = []
    content = b"MZ synthetic executable"
    monkeypatch.setattr(worker, "session", lambda: "synthetic-token")

    def rpc(command, body=None):
        calls.append((command, body))
        return (
            {
                "id": "job",
                "lease_token": "lease",
                "lease_version": 1,
                "kind": "parse",
                "object_path": "generated/path.txt",
                "byte_size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "format": "txt",
                "original_name": "Unsafe.exe",
            }
            if command == "claim"
            else {}
        )

    monkeypatch.setattr(worker, "rpc", rpc)
    monkeypatch.setattr(ingestion, "storage", lambda *args: content)
    assert worker.once()
    assert calls[-1][0] == "fail"
    assert calls[-1][1]["error_code"] == "unsupported"
    assert all(command != "complete" for command, _body in calls)


def test_large_json_request_is_rejected_before_provider_work(monkeypatch):
    def forbidden(*args):
        raise AssertionError("No external work on oversized JSON")

    monkeypatch.setattr(source_api, "authenticate", forbidden)
    with TestClient(create_app(Settings())) as client:
        result = client.post("/api/v1/documents/list", json={"body": {"query": "x" * 9000}})
    assert result.status_code == 413


def test_original_is_not_exposed_after_permission_revocation(monkeypatch):
    from fastapi import HTTPException

    calls = []
    monkeypatch.setattr(source_api, "authenticate", lambda *args: ("synthetic-token", object()))

    def command(*args):
        calls.append(1)
        if len(calls) > 1:
            raise HTTPException(403, "Revoked")
        return {"object_path": "generated/path.txt", "name": "Synthetic.txt"}

    monkeypatch.setattr(source_api, "document_command", command)
    monkeypatch.setattr(source_api, "storage", lambda *args: b"Protected synthetic content")
    with TestClient(create_app(Settings())) as client:
        result = client.post("/api/v1/documents/original", json={"body": {}})
    assert result.status_code == 403
    assert "Protected synthetic content" not in result.text


def test_cleanup_requires_confirmed_object_absence(monkeypatch):
    config = Settings(
        worker_email="synthetic@example.com", worker_password=secrets.token_urlsafe(16)
    )
    worker = ingestion.IngestionWorker(config)
    calls = []
    monkeypatch.setattr(worker, "session", lambda: "synthetic-token")

    def rpc(command, body=None):
        calls.append((command, body))
        return (
            {
                "id": "job",
                "lease_token": "lease",
                "lease_version": 1,
                "kind": "cleanup",
                "object_path": "generated/path.txt",
            }
            if command == "claim"
            else {}
        )

    monkeypatch.setattr(worker, "rpc", rpc)
    monkeypatch.setattr(ingestion, "storage", lambda *args, **kwargs: b'{"still_exists":true}')
    assert worker.once()
    assert calls[-1][0] == "fail"
    assert all(command != "complete" for command, _body in calls)


def test_worker_once_reports_service_failure_as_a_failed_command(monkeypatch):
    import sys
    from types import SimpleNamespace

    from engram.workers import main as worker_main

    def unavailable():
        raise RuntimeError("Synthetic service unavailable")

    monkeypatch.setattr(sys, "argv", ["engram-worker", "--once"])
    monkeypatch.setattr(worker_main.signal, "signal", lambda *args: None)
    monkeypatch.setattr(
        worker_main, "IngestionWorker", lambda _config: SimpleNamespace(once=unavailable)
    )
    with pytest.raises(SystemExit) as result:
        worker_main.main()
    assert result.value.code == 1
