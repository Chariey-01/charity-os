"""Uploads: allowlist, sniffing, metadata stripping, quota, ownership."""

import io
import struct
import zipfile
import zlib

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from attachments.models import Attachment, AttachmentBlob
from growth.models import VisionItem

pytestmark = pytest.mark.django_db
API = "/api/v1"


def make_user(email):
    return get_user_model().objects.create_user(
        email, "password", timezone="Africa/Nairobi"
    )


@pytest.fixture
def user():
    return make_user("owner@example.com")


@pytest.fixture
def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


@pytest.fixture
def other_client():
    api = APIClient()
    api.force_authenticate(make_user("friend@example.com"))
    return api


def png(width=3, height=2, text_chunk=True):
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    body = chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    if text_chunk:
        body += chunk(b"tEXt", b"Comment\x00secret location")
        body += chunk(b"eXIf", b"MM\x00*GPS-LAT-LONG")
    body += chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + body


def jpeg(width=640, height=480):
    def segment(marker, payload):
        return b"\xff" + bytes([marker]) + struct.pack(">H", len(payload) + 2) + payload

    exif = segment(0xE1, b"Exif\x00\x00GPS 1.2921 S 36.8219 E")
    comment = segment(0xFE, b"taken at home")
    sof = segment(0xC0, struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00")
    sos = segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
    return b"\xff\xd8" + exif + comment + sof + sos + b"\x12\x34\x56" + b"\xff\xd9"


def webp():
    vp8x = bytearray(10)
    vp8x[0] = 0x08 | 0x04  # EXIF and XMP flags
    vp8x[4:7] = (99).to_bytes(3, "little")  # width - 1
    vp8x[7:10] = (49).to_bytes(3, "little")  # height - 1

    def chunk(kind, data):
        pad = b"\x00" if len(data) % 2 else b""
        return kind + struct.pack("<I", len(data)) + bytes(data) + pad

    body = chunk(b"VP8X", vp8x) + chunk(b"EXIF", b"GPS here") + chunk(b"XMP ", b"<x/>")
    body += chunk(b"VP8L", b"\x2f\x00\x00\x00\x00")
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body


def docx(with_macro=False):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        if with_macro:
            archive.writestr("word/vbaProject.bin", b"macro")
    return buffer.getvalue()


def upload(client, name, data, content_type="application/octet-stream"):
    return client.post(
        f"{API}/attachments",
        {"file": SimpleUploadedFile(name, data, content_type=content_type)},
        format="multipart",
    )


def stored(attachment_id):
    return bytes(AttachmentBlob.objects.get(attachment_id=attachment_id).data)


def test_png_upload_strips_text_and_exif_and_reads_size(client):
    response = upload(client, "board.png", png(), "image/png")
    assert response.status_code == 201, response.data
    assert response.data["kind"] == "image"
    assert response.data["content_type"] == "image/png"
    assert (response.data["width"], response.data["height"]) == (3, 2)
    data = stored(response.data["id"])
    assert b"secret location" not in data and b"GPS-LAT-LONG" not in data
    assert b"IDAT" in data and data.endswith(zlib.crc32(b"IEND").to_bytes(4, "big"))
    assert response.data["storage"]["used_bytes"] == len(data)


def test_jpeg_upload_drops_exif_and_comment_but_keeps_image(client):
    response = upload(client, "photo.JPG", jpeg(), "image/jpeg")
    assert response.status_code == 201, response.data
    data = stored(response.data["id"])
    assert b"GPS" not in data and b"taken at home" not in data
    assert data.startswith(b"\xff\xd8") and b"\x12\x34\x56" in data
    assert (response.data["width"], response.data["height"]) == (640, 480)


def test_webp_upload_drops_metadata_chunks_and_flags(client):
    response = upload(client, "vision.webp", webp(), "image/webp")
    assert response.status_code == 201, response.data
    data = stored(response.data["id"])
    assert b"EXIF" not in data and b"XMP " not in data
    flags = data[data.index(b"VP8X") + 8]
    assert flags & 0x0C == 0
    assert struct.unpack("<I", data[4:8])[0] == len(data) - 8
    assert (response.data["width"], response.data["height"]) == (100, 50)


@pytest.mark.parametrize(
    ("name", "data", "kind"),
    [
        ("plan.pdf", b"%PDF-1.7\n%...\n", "application/pdf"),
        (
            "notes.md",
            "# Notes\n- learnt attention".encode(),
            "text/markdown; charset=utf-8",
        ),
        ("data.csv", b"a,b\n1,2\n", "text/csv; charset=utf-8"),
        (
            "brief.docx",
            docx(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
    ],
)
def test_documents_are_accepted_by_their_bytes(client, name, data, kind):
    response = upload(client, name, data)
    assert response.status_code == 201, response.data
    assert response.data["kind"] == "file"
    assert response.data["content_type"] == kind


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("drawing.svg", b"<svg onload=alert(1)></svg>"),
        ("page.html", b"<html><script>alert(1)</script></html>"),
        ("evil.txt", b"<!DOCTYPE html><script>alert(1)</script>"),
        ("photo.png", b"%PDF-1.4 pretending to be a picture"),
        ("photo.jpg", png()),
        ("report.pdf", b"MZ\x90\x00 an executable"),
        ("macro.docx", docx(with_macro=True)),
        ("sheet.xlsx", docx()),
        ("binary.txt", b"abc\x00def"),
        ("latin1.txt", "café".encode("latin-1")),
        ("run.sh", b"#!/bin/sh\nrm -rf /"),
        ("noextension", b"%PDF-1.4"),
        ("broken.png", b"\x89PNG\r\n\x1a\n\x00\x00"),
        ("empty.pdf", b""),
    ],
)
def test_dangerous_or_mismatched_files_are_refused(client, name, data):
    response = upload(client, name, data)
    assert response.status_code == 400, (name, response.data)
    assert Attachment.objects.count() == 0


@override_settings(CHARITYOS_ATTACHMENT_MAX_BYTES=1024)
def test_file_size_limit(client):
    response = upload(client, "big.pdf", b"%PDF-" + b"x" * 2000)
    assert response.status_code == 400
    assert "MB" in str(response.data)


@override_settings(CHARITYOS_ATTACHMENT_QUOTA_BYTES=60)
def test_quota_counts_every_file(client):
    assert upload(client, "a.pdf", b"%PDF-" + b"a" * 40).status_code == 201
    refused = upload(client, "b.pdf", b"%PDF-" + b"b" * 40)
    assert refused.status_code == 400
    assert "storage is full" in str(refused.data)


def test_content_is_owner_only_with_safe_headers(client, other_client):
    image = upload(client, "a.png", png()).data
    document = upload(client, "plan.pdf", b"%PDF-1.7").data
    shown = client.get(f"{API}/attachments/{image['id']}/content")
    assert shown.status_code == 200
    assert shown["Content-Type"] == "image/png"
    assert shown["Content-Disposition"].startswith("inline;")
    assert shown["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in shown["Content-Security-Policy"]
    downloaded = client.get(f"{API}/attachments/{document['id']}/content")
    assert downloaded["Content-Disposition"].startswith("attachment;")
    assert downloaded["Cache-Control"] == "private, no-store"
    assert (
        other_client.get(f"{API}/attachments/{image['id']}/content").status_code == 404
    )
    assert other_client.get(f"{API}/attachments/{image['id']}").status_code == 404
    assert other_client.get(f"{API}/attachments").data == []
    assert (
        APIClient().get(f"{API}/attachments/{image['id']}/content").status_code == 403
    )


def test_filename_is_sanitised(client):
    response = upload(client, "../../etc/pass\x00wd<script>.pdf", b"%PDF-1.7")
    assert response.status_code == 201
    assert "/" not in response.data["filename"] and "<" not in response.data["filename"]
    assert response.data["filename"].endswith(".pdf")


def test_a_file_in_use_cannot_be_removed(client, user):
    image = upload(client, "board.png", png()).data
    vision = client.post(
        f"{API}/vision",
        {"title": "Home by the sea", "image": image["id"]},
        format="json",
    )
    assert vision.status_code == 201, vision.data
    refused = client.delete(f"{API}/attachments/{image['id']}")
    assert refused.status_code == 409
    assert refused.data["error"]["code"] == "attachment_in_use"
    client.patch(f"{API}/vision/{vision.data['id']}", {"image": None}, format="json")
    assert client.delete(f"{API}/attachments/{image['id']}").status_code == 204
    assert not AttachmentBlob.objects.filter(attachment_id=image["id"]).exists()


def test_vision_image_must_be_a_picture_of_your_own(client, other_client):
    document = upload(client, "plan.pdf", b"%PDF-1.7").data
    refused = client.post(
        f"{API}/vision", {"title": "X", "image": document["id"]}, format="json"
    )
    assert refused.status_code == 400
    theirs = upload(other_client, "theirs.png", png()).data
    refused = client.post(
        f"{API}/vision", {"title": "Y", "image": theirs["id"]}, format="json"
    )
    assert refused.status_code == 400


def test_usage_endpoint(client):
    upload(client, "a.pdf", b"%PDF-1.7")
    usage = client.get(f"{API}/attachments/usage").data
    assert usage["used_bytes"] == 8
    assert (
        "png" in usage["allowed_extensions"]
        and "svg" not in usage["allowed_extensions"]
    )


def test_erasing_a_user_removes_their_files(client, user):
    image = upload(client, "board.png", png()).data
    client.post(f"{API}/vision", {"title": "Home", "image": image["id"]}, format="json")
    call_command("erase_user", user.email, "--confirm", user.email)
    assert not Attachment.objects.exists()
    assert not AttachmentBlob.objects.exists()
    assert not VisionItem.objects.exists()
