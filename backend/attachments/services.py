"""Accepting, checking and serving uploaded files.

Rules (docs/project-workspaces-design.md section 6, adapted to the $0 host):

* Allowlist only: PNG, JPEG and WebP images; PDF; plain text, Markdown and
  CSV; Word, Excel and PowerPoint (OOXML, no macros). The type is sniffed from
  the bytes with the standard library and must agree with the extension. SVG,
  HTML, scripts and anything unrecognised are refused.
* Images lose their metadata (EXIF location, camera serials, XMP, text
  chunks) before they are stored, so a phone photo never leaks where it was
  taken. The browser also re-encodes photos before upload; this is the
  server-side guarantee.
* 4 MB per file, and a per-user quota.
* Files are stored under random ids; the original name is sanitised and only
  ever sent back in a Content-Disposition header.
"""

import hashlib
import io
import re
import struct
import unicodedata
import zipfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from .models import Attachment, AttachmentBlob

IMAGE_TYPES = {
    "image/png": ("png",),
    "image/jpeg": ("jpg", "jpeg"),
    "image/webp": ("webp",),
}
TEXT_TYPES = {
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
}
OOXML = {
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "word/",
    ),
    "xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xl/",
    ),
    "pptx": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "ppt/",
    ),
}
ALLOWED_EXTENSIONS = sorted(
    {ext for exts in IMAGE_TYPES.values() for ext in exts}
    | set(TEXT_TYPES)
    | set(OOXML)
    | {"pdf"}
)


def max_bytes():
    return int(getattr(settings, "CHARITYOS_ATTACHMENT_MAX_BYTES", 4 * 1024 * 1024))


def quota_bytes():
    return int(getattr(settings, "CHARITYOS_ATTACHMENT_QUOTA_BYTES", 100 * 1024 * 1024))


def refuse(message, code="invalid_file"):
    raise ValidationError({"file": message}, code=code)


# --- Names --------------------------------------------------------------------

_UNSAFE = re.compile(r"[\x00-\x1f\x7f/\\:*?\"<>|]+")


def clean_filename(raw):
    name = (
        unicodedata.normalize("NFC", str(raw or ""))
        .rsplit("/", 1)[-1]
        .rsplit("\\", 1)[-1]
    )
    name = _UNSAFE.sub("_", name).strip(" .") or "file"
    if "." in name:
        stem, ext = name.rsplit(".", 1)
        return f"{stem[:100]}.{ext[:10]}"
    return name[:110]


def extension(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


# --- Sniffing -----------------------------------------------------------------


def sniff_image(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _ooxml_kind(data, ext):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
    except (zipfile.BadZipFile, ValueError, OSError):
        return None
    if "[Content_Types].xml" not in names:
        return None
    if any(name.lower().endswith("vbaproject.bin") for name in names):
        refuse("Documents with macros are not accepted.")
    expected_prefix = OOXML[ext][1]
    if not any(name.startswith(expected_prefix) for name in names):
        return None
    return OOXML[ext][0]


def sniff(data, filename):
    """(content_type, kind) when the bytes and the extension agree."""
    ext = extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        refuse(
            "This kind of file is not accepted. Use an image (PNG, JPEG, WebP), "
            "a PDF, a text or CSV file, or a Word, Excel or PowerPoint document."
        )
    image_type = sniff_image(data)
    if image_type:
        if ext not in IMAGE_TYPES[image_type]:
            refuse("The file's contents do not match its name.")
        return image_type, Attachment.Kind.IMAGE
    if ext in {e for exts in IMAGE_TYPES.values() for e in exts}:
        refuse("This image could not be read. Try a PNG, JPEG or WebP photo.")
    if ext == "pdf":
        if not data.startswith(b"%PDF-"):
            refuse("The file's contents do not match its name.")
        return "application/pdf", Attachment.Kind.FILE
    if ext in OOXML:
        if not data.startswith(b"PK\x03\x04"):
            refuse("The file's contents do not match its name.")
        kind = _ooxml_kind(data, ext)
        if not kind:
            refuse("The file's contents do not match its name.")
        return kind, Attachment.Kind.FILE
    # Text: valid UTF-8, no NUL bytes, and not markup a browser would run.
    if b"\x00" in data:
        refuse("The file's contents do not match its name.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        refuse("Text files must be UTF-8.")
    head = text.lstrip()[:200].lower()
    if head.startswith(("<!doctype html", "<html", "<svg", "<?xml", "<script")):
        refuse("HTML, SVG and script files are not accepted.")
    return TEXT_TYPES[ext], Attachment.Kind.FILE


# --- Image metadata -----------------------------------------------------------

_JPEG_DROP = {0xE1, 0xED, 0xFE}  # APP1 (EXIF/XMP), APP13 (IPTC), COM
_PNG_DROP = {b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"}


def _strip_jpeg(data):
    out = bytearray(data[:2])
    i = 2
    width = height = None
    while i < len(data):
        if data[i] != 0xFF:
            raise ValueError("bad marker")
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker == 0xDA:  # start of scan: copy the rest verbatim
            out += data[i:]
            return bytes(out), width, height
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            out += data[i : i + 2]
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2 : i + 4])[0]
        segment = data[i : i + 2 + length]
        if len(segment) < 2 + length:
            raise ValueError("truncated")
        if marker in (0xC0, 0xC1, 0xC2) and length >= 7:
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
        if marker not in _JPEG_DROP:
            out += segment
        i += 2 + length
    raise ValueError("no image data")


def _strip_png(data):
    out = bytearray(data[:8])
    i = 8
    width = height = None
    while i < len(data):
        length = struct.unpack(">I", data[i : i + 4])[0]
        kind = data[i + 4 : i + 8]
        chunk = data[i : i + 12 + length]
        if len(chunk) < 12 + length:
            raise ValueError("truncated")
        if kind == b"IHDR":
            width, height = struct.unpack(">II", data[i + 8 : i + 16])
        if kind not in _PNG_DROP:
            out += chunk
        i += 12 + length
        if kind == b"IEND":
            return bytes(out), width, height
    raise ValueError("no IEND")


def _strip_webp(data):
    out = bytearray()
    i = 12
    width = height = None
    while i + 8 <= len(data):
        kind = data[i : i + 4]
        size = struct.unpack("<I", data[i + 4 : i + 8])[0]
        padded = size + (size & 1)
        chunk = bytearray(data[i : i + 8 + padded])
        if len(chunk) < 8 + size:
            raise ValueError("truncated")
        if kind == b"VP8X":
            chunk[8] &= ~(0x08 | 0x04) & 0xFF  # no EXIF, no XMP
            width = 1 + int.from_bytes(chunk[12:15], "little")
            height = 1 + int.from_bytes(chunk[15:18], "little")
        elif kind == b"VP8 " and width is None and size >= 10:
            w, h = struct.unpack("<HH", bytes(chunk[14:18]))
            width, height = w & 0x3FFF, h & 0x3FFF
        elif kind == b"VP8L" and width is None and size >= 5:
            bits = int.from_bytes(chunk[9:13], "little")
            width, height = (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if kind not in (b"EXIF", b"XMP "):
            out += chunk
        i += 8 + padded
    if not out:
        raise ValueError("empty")
    return (
        b"RIFF" + struct.pack("<I", len(out) + 4) + b"WEBP" + bytes(out),
        width,
        height,
    )


def strip_image_metadata(data, content_type):
    """(clean bytes, width, height). Raises ValidationError on a damaged image."""
    try:
        if content_type == "image/jpeg":
            return _strip_jpeg(data)
        if content_type == "image/png":
            return _strip_png(data)
        if content_type == "image/webp":
            return _strip_webp(data)
    except (ValueError, IndexError, struct.error):
        refuse("This image could not be read. Try a PNG, JPEG or WebP photo.")
    return data, None, None


# --- Storing ------------------------------------------------------------------


def used_bytes(user):
    return (
        Attachment.objects.filter(user=user).aggregate(total=Sum("byte_size"))["total"]
        or 0
    )


@transaction.atomic
def store(*, user, uploaded):
    """Check and save one uploaded file; returns the Attachment."""
    if uploaded is None:
        refuse("Choose a file to upload.")
    if uploaded.size > max_bytes():
        refuse(
            f"Files can be up to {max_bytes() // (1024 * 1024)} MB.", code="too_large"
        )
    data = uploaded.read(max_bytes() + 1)
    if len(data) > max_bytes():
        refuse(
            f"Files can be up to {max_bytes() // (1024 * 1024)} MB.", code="too_large"
        )
    if not data:
        refuse("This file is empty.")
    filename = clean_filename(uploaded.name)
    content_type, kind = sniff(data, filename)
    width = height = None
    if kind == Attachment.Kind.IMAGE:
        data, width, height = strip_image_metadata(data, content_type)
    # Serialise uploads per user so two at once cannot both slip under quota.
    get_user_model().objects.select_for_update().only("pk").get(pk=user.pk)
    if used_bytes(user) + len(data) > quota_bytes():
        refuse(
            "Your storage is full. Remove files you no longer need, or use links.",
            code="quota_exceeded",
        )
    attachment = Attachment.objects.create(
        user=user,
        kind=kind,
        content_type=content_type,
        filename=filename,
        byte_size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        width=width,
        height=height,
    )
    AttachmentBlob.objects.create(attachment=attachment, data=data)
    return attachment


def references(attachment):
    """Records that use this file. A referenced file cannot be removed."""
    found = []
    for relation in attachment._meta.related_objects:
        if relation.related_model is AttachmentBlob:
            continue
        model = relation.related_model
        if model._base_manager.filter(**{relation.field.name: attachment}).exists():
            found.append(model._meta.label)
    return found


def stored_bytes(attachment):
    return bytes(AttachmentBlob.objects.get(attachment=attachment).data)
