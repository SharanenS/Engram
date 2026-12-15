"""Bounded document parsing and deterministic, provenance-preserving chunks. No AI."""

import hashlib
import io
import json
import math
import os
import re
import socket
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import PurePosixPath
from typing import Any

MAX_BYTES = 10 * 1024 * 1024
MAX_TEXT = 1_000_000
PARSER_VERSION = "phase03-v1"


class DocumentError(ValueError):
    pass


def file_kind(name: str, content: bytes) -> tuple[str, str]:
    name = unicodedata.normalize("NFC", name.replace("\\", "/").split("/")[-1]).strip()
    if not 1 <= len(name) <= 180 or any(unicodedata.category(c).startswith("C") for c in name):
        raise DocumentError("unsupported")
    kind = name.rsplit(".", 1)[-1].lower()
    if kind not in {"pdf", "docx", "md", "txt"} or not 0 < len(content) <= MAX_BYTES:
        raise DocumentError("unsupported")
    if kind == "pdf" and not content.startswith(b"%PDF-"):
        raise DocumentError("invalid_document")
    if kind == "docx":
        inspect_docx(content)
    elif kind in {"md", "txt"}:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise DocumentError("unsupported") from None
        if "\x00" in text or content.startswith((b"MZ", b"PK\x03\x04", b"\x7fELF", b"%PDF-")):
            raise DocumentError("unsupported")
    return name, kind


def inspect_docx(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as package:
            entries = package.infolist()
            names = {entry.filename for entry in entries}
            if not {"[Content_Types].xml", "word/document.xml"} <= names or len(entries) > 500:
                raise DocumentError("invalid_document")
            total = 0
            for entry in entries:
                path = PurePosixPath(entry.filename)
                total += entry.file_size
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in entry.filename
                    or entry.flag_bits & 1
                    or "vbaproject" in entry.filename.lower()
                    or "/embeddings/" in entry.filename.lower()
                    or (entry.external_attr >> 16) & 0o170000 == 0o120000
                    or entry.file_size > 20_000_000
                    or entry.file_size > max(entry.compress_size, 1) * 100
                    or total > 30_000_000
                ):
                    raise DocumentError("parser_limits")
    except (zipfile.BadZipFile, OSError):
        raise DocumentError("invalid_document") from None


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(c for c in text if c in "\n\t" or not unicodedata.category(c).startswith("C"))
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", text).strip()


def has_secret(text: str) -> bool:
    patterns = (
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        r"\bAIza[A-Za-z0-9_-]{30,}",
        r"\b(?:ghp_|github_pat_|sk-(?:proj-)?)[A-Za-z0-9_-]{20,}",
        r"\bAKIA[A-Z0-9]{16}\b",
        r"\bsb_secret_[A-Za-z0-9_-]{15,}",
        r"(?i)\b(?:password|api_key|client_secret|access_token)\s*[:=]\s*[\"']?[^\s\"']{8,}",
    )
    return any(re.search(pattern, text) for pattern in patterns)


def estimated_tokens(text: str) -> int:
    # A sizing estimate, not a Gemini tokenizer count. Benchmark in Phase 04.
    return max(1, math.ceil(len(text.encode("utf-8")) / 4), len(re.findall(r"\w+|[^\w\s]", text)))


def reject_active_pdf(reader: Any) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    stack = [reader.trailer["/Root"]]
    seen = set()
    while stack:
        item = stack.pop()
        if isinstance(item, IndirectObject):
            item = item.get_object()
        identity = id(item)
        if identity in seen:
            continue
        seen.add(identity)
        if len(seen) > 20000:
            raise DocumentError("parser_limits")
        if isinstance(item, DictionaryObject):
            if any(
                key in item
                for key in ("/JavaScript", "/JS", "/Launch", "/EmbeddedFiles", "/RichMedia")
            ):
                raise DocumentError("unsupported")
            if item.get("/S") in ("/JavaScript", "/Launch", "/SubmitForm", "/ImportData"):
                raise DocumentError("unsupported")
            stack.extend(item.values())
        elif isinstance(item, ArrayObject):
            stack.extend(item)


def chunk_sections(sections: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    total = 0
    for raw, location in sections:
        location = {
            key: value[:200] if isinstance(value, str) else value
            for key, value in location.items()
            if key in {"heading", "page"}
        }
        text = normalize(raw)
        total += len(text)
        if total > MAX_TEXT:
            raise DocumentError("parser_limits")
        if has_secret(text):
            raise DocumentError("secret_detected")
        start = 0
        while start < len(text):
            # Prefer paragraph/line boundaries near a 500-estimated-token target.
            end = min(len(text), start + 2000)
            while estimated_tokens(text[start:end]) > 500 and end > start + 1:
                end -= max(1, (end - start) // 12)
            if end < len(text):
                boundary = text.rfind("\n", start + (end - start) // 2, end)
                if boundary > start:
                    end = boundary
            piece = text[start:end]
            if piece.strip():
                chunks.append(
                    {
                        "ordinal": len(chunks),
                        "text": piece,
                        "location": {**location, "start": start, "end": end},
                        "sha256": hashlib.sha256(piece.encode()).hexdigest(),
                        "estimated_tokens": estimated_tokens(piece),
                    }
                )
            if len(chunks) > 1000:
                raise DocumentError("parser_limits")
            if end == len(text):
                break
            overlap = min(300, (end - start) // 4)
            while overlap > 0 and estimated_tokens(text[end - overlap : end]) > 75:
                overlap -= 1
            start = max(start + 1, end - overlap)
    if not chunks:
        raise DocumentError("no_text")
    return chunks


def parse_document(content: bytes, kind: str) -> list[dict[str, Any]]:
    if not 0 < len(content) <= MAX_BYTES:
        raise DocumentError("parser_limits")
    file_kind("document." + kind, content)
    sections: list[tuple[str, dict[str, Any]]] = []
    if kind == "pdf":
        from pypdf import PdfReader, apply_configuration

        with apply_configuration(
            jbig2dec_binary=None,
            disable_legacy_handling=True,
            maximum_declared_stream_length=10_000_000,
            array_based_stream_maximum_output_length=10_000_000,
            zlib_maximum_output_length=10_000_000,
            lzw_maximum_output_length=10_000_000,
            run_length_maximum_output_length=10_000_000,
            brotli_maximum_output_length=10_000_000,
            jbig2_maximum_output_length=10_000_000,
            stream_decoding_work_maximum_length=20_000_000,
            stream_parsing_work_maximum_count=100_000,
            image_maximum_buffer_size=10_000_000,
            array_maximum_element_count=20_000,
            dictionary_maximum_element_count=20_000,
        ):
            reader = PdfReader(
                io.BytesIO(content),
                strict=True,
                root_object_recovery_limit=1000,
                xref_stream_maximum_entries=50000,
                xref_rebuild_maximum_entries=50000,
            )
            if reader.is_encrypted:
                raise DocumentError("encrypted")
            reject_active_pdf(reader)
            if len(reader.pages) > 200:
                raise DocumentError("parser_limits")
            total = 0
            for number, page in enumerate(reader.pages, 1):
                # Reject disproportionate decoded streams before text extraction.
                stream = page.get_contents()
                if stream is not None and len(stream.get_data()) > 10_000_000:
                    raise DocumentError("parser_limits")
                text = page.extract_text() or ""
                total += len(text)
                if total > MAX_TEXT:
                    raise DocumentError("parser_limits")
                sections.append((text, {"page": number}))
    elif kind == "docx":
        from defusedxml import ElementTree
        from docx import Document

        inspect_docx(content)
        with zipfile.ZipFile(io.BytesIO(content)) as package:
            nodes = 0
            for entry in package.namelist():
                if entry.endswith((".xml", ".rels")):
                    depth = 0
                    for event, element in ElementTree.iterparse(
                        io.BytesIO(package.read(entry)), events=("start", "end"), forbid_dtd=True
                    ):
                        if event == "start":
                            nodes += 1
                            depth += 1
                            if nodes > 50000 or depth > 100:
                                raise DocumentError("parser_limits")
                        else:
                            if element.attrib.get(
                                "TargetMode"
                            ) == "External" and not element.attrib.get("Type", "").endswith(
                                "/hyperlink"
                            ):
                                raise DocumentError("unsupported")
                            depth -= 1
                            element.clear()
        document = Document(io.BytesIO(content))
        heading = "Document"
        paragraphs: list[str] = []
        total = 0
        for paragraph in document.paragraphs:
            total += len(paragraph.text)
            if total > MAX_TEXT:
                raise DocumentError("parser_limits")
            if paragraph.style and paragraph.style.name.startswith("Heading"):
                if paragraphs:
                    sections.append(("\n\n".join(paragraphs), {"heading": heading}))
                heading = paragraph.text[:200]
                paragraphs = []
            paragraphs.append(paragraph.text)
        if paragraphs:
            sections.append(("\n\n".join(paragraphs), {"heading": heading}))
    elif kind in {"md", "txt"}:
        text = content.decode("utf-8-sig")
        if len(text) > MAX_TEXT:
            raise DocumentError("parser_limits")
        heading = "Document"
        lines: list[str] = []
        fenced = False
        for line in text.splitlines(keepends=True):
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
            if kind == "md" and not fenced and re.match(r"^#{1,6} ", line):
                if lines:
                    sections.append(("".join(lines), {"heading": heading}))
                heading = line.strip().lstrip("# ")[:200]
                lines = []
            lines.append(line)
        if lines:
            sections.append(("".join(lines), {"heading": heading}))
    else:
        raise DocumentError("unsupported")
    return chunk_sections(sections)


def isolated_parse(content: bytes, kind: str) -> list[dict[str, Any]]:
    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        result = subprocess.run(  # noqa: S603 -- fixed interpreter/module; no source execution.
            [sys.executable, "-I", "-m", "engram.documents", kind],
            input=content,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={
                key: os.environ[key]
                for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
                if key in os.environ
            },
            timeout=25,
            check=False,
            creationflags=creation_flags,
            start_new_session=sys.platform != "win32",
        )
    except subprocess.TimeoutExpired:
        raise DocumentError("parser_limits") from None
    if len(result.stdout) > 6_000_000:
        raise DocumentError("parser_limits")
    if result.returncode:
        code = result.stdout.decode("ascii", errors="ignore").strip()
        raise DocumentError(
            code
            if code in {"secret_detected", "unsupported", "encrypted", "no_text", "parser_limits"}
            else "invalid_document"
        )
    value: list[dict[str, Any]] = json.loads(result.stdout)
    return value


def child() -> None:
    def denied(*args: Any, **kwargs: Any) -> Any:
        raise PermissionError("Parser network is disabled")

    # Deliberate child-only network denial; the library's socket type is replaced.
    socket.socket = denied  # type: ignore[misc, assignment]
    socket.create_connection = denied
    socket.getaddrinfo = denied
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    try:
        chunks = parse_document(sys.stdin.buffer.read(MAX_BYTES + 1), sys.argv[1])
        sys.stdout.buffer.write(json.dumps(chunks, ensure_ascii=False).encode("utf-8"))
    except DocumentError as error:
        sys.stdout.write(str(error))
        raise SystemExit(1) from None
    except Exception:
        sys.stdout.write("invalid_document")
        raise SystemExit(1) from None


if __name__ == "__main__":
    child()
