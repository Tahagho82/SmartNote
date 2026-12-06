"""Image and media manager with async downloads, Pillow validation, and hash deduplication."""

from __future__ import annotations

import base64
import hashlib
import io
import logging
import uuid
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage

from smartnote.database.models import MediaAsset
from smartnote.database.repository import SmartNoteRepository

logger = logging.getLogger("smartnote.media")

ALLOWED_MIME_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/gif": "gif",
    "image/webp": "webp",
    "image/bmp": "bmp",
}


class _DownloadSignals(QObject):
    finished = Signal(str, str, str, str, int)  # media_id, local_path, file_hash, mime_type, size_bytes
    failed = Signal(str, str, str)  # media_id, url, error_message


class _ImageDownloadTask(QRunnable):
    """Background worker that downloads and validates a single external image URL."""

    def __init__(
        self,
        media_id: str,
        url: str,
        images_dir: Path,
        max_bytes: int,
        timeout_sec: int,
    ) -> None:
        super().__init__()
        self.media_id = media_id
        self.url = url
        self.images_dir = images_dir
        self.max_bytes = max_bytes
        self.timeout_sec = timeout_sec
        self.signals = _DownloadSignals()

    def run(self) -> None:
        try:
            parsed = urlparse(self.url)
            if parsed.scheme.lower() not in ("http", "https"):
                raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/128.0.0.0 Safari/537.36"
                ),
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            }
            with requests.get(self.url, headers=headers, stream=True, timeout=self.timeout_sec) as resp:
                resp.raise_for_status()
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype and not ctype.startswith("image/"):
                    raise ValueError(f"URL did not return an image (Content-Type: {ctype})")

                clen = resp.headers.get("Content-Length")
                if clen and clen.isdigit() and int(clen) > self.max_bytes:
                    raise ValueError(f"Image exceeds size limit ({int(clen)} bytes)")

                buf = bytearray()
                for chunk in resp.iter_content(chunk_size=32768):
                    if not chunk:
                        continue
                    buf.extend(chunk)
                    if len(buf) > self.max_bytes:
                        raise ValueError("Image exceeds maximum allowed size")

            raw_bytes = bytes(buf)
            ext, mime_type = _validate_image_bytes(raw_bytes)
            file_hash = hashlib.sha256(raw_bytes).hexdigest()
            self.images_dir.mkdir(parents=True, exist_ok=True)
            dest = self.images_dir / f"{file_hash[:24]}.{ext}"
            if not dest.exists():
                dest.write_bytes(raw_bytes)

            self.signals.finished.emit(
                self.media_id,
                str(dest),
                file_hash,
                mime_type,
                len(raw_bytes),
            )
        except Exception as exc:
            logger.warning("Image download failed for %s: %s", self.url, exc)
            self.signals.failed.emit(self.media_id, self.url, str(exc))


def _validate_image_bytes(raw_bytes: bytes) -> tuple[str, str]:
    """Validate actual image bytes with Pillow and return (ext, mime_type)."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img.verify()
    with Image.open(io.BytesIO(raw_bytes)) as img:
        fmt = (img.format or "PNG").upper()
    fmt_map = {
        "PNG": ("png", "image/png"),
        "JPEG": ("jpg", "image/jpeg"),
        "GIF": ("gif", "image/gif"),
        "WEBP": ("webp", "image/webp"),
        "BMP": ("bmp", "image/bmp"),
    }
    if fmt not in fmt_map:
        raise ValueError(f"Unsupported image format: {fmt}")
    return fmt_map[fmt]


class MediaManager(QObject):
    """Handles extracting, saving, deduplicating, and downloading images for chapters."""

    image_ready = Signal(str, str)  # media_id, local_file_url
    image_failed = Signal(str, str, str)  # media_id, original_url, error_message
    queue_changed = Signal(int)  # active download count

    def __init__(
        self,
        repo: SmartNoteRepository,
        max_image_size_mb: int = 15,
        timeout_sec: int = 20,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.repo = repo
        self.max_bytes = max_image_size_mb * 1024 * 1024
        self.timeout_sec = timeout_sec
        self.pool = QThreadPool.globalInstance()
        self._active_downloads = 0
        self._pending_tasks: dict[str, _ImageDownloadTask] = {}

    def update_limits(self, max_image_size_mb: int, timeout_sec: int) -> None:
        self.max_bytes = max(1, max_image_size_mb) * 1024 * 1024
        self.timeout_sec = max(5, timeout_sec)

    def save_qimage(self, notebook_id: str, chapter_id: str | None, qimage: QImage) -> MediaAsset:
        """Save a clipboard QImage into the notebook's local media/images directory."""
        qbuf = QBuffer()
        qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
        qimage.save(qbuf, "PNG")
        raw_bytes = bytes(qbuf.data())
        qbuf.close()
        return self._save_bytes(notebook_id, chapter_id, raw_bytes, source_url="clipboard://image")

    def save_local_file(self, notebook_id: str, chapter_id: str | None, file_path: Path) -> MediaAsset:
        """Import and validate a local image file into the notebook's local media directory."""
        raw_bytes = file_path.read_bytes()
        if len(raw_bytes) > self.max_bytes:
            raise ValueError("Selected image exceeds maximum allowed size.")
        return self._save_bytes(notebook_id, chapter_id, raw_bytes, source_url=file_path.as_uri())

    def _save_bytes(
        self,
        notebook_id: str,
        chapter_id: str | None,
        raw_bytes: bytes,
        source_url: str = "",
    ) -> MediaAsset:
        ext, mime_type = _validate_image_bytes(raw_bytes)
        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        existing = self.repo.find_media_by_file_hash(notebook_id, file_hash)
        if existing and existing.local_path and Path(existing.local_path).exists():
            return existing

        images_dir = self.repo.paths.media_images_dir(notebook_id)
        images_dir.mkdir(parents=True, exist_ok=True)
        dest = images_dir / f"{file_hash[:24]}.{ext}"
        if not dest.exists():
            dest.write_bytes(raw_bytes)

        asset = MediaAsset(
            id=f"med_{uuid.uuid4().hex[:10]}",
            notebook_id=notebook_id,
            chapter_id=chapter_id,
            source_url=source_url,
            url_hash=hashlib.sha256(source_url.encode("utf-8")).hexdigest() if source_url else "",
            file_hash=file_hash,
            local_path=str(dest),
            mime_type=mime_type,
            size_bytes=len(raw_bytes),
            status="ready",
        )
        return self.repo.record_media_asset(asset)

    def process_html_images(
        self,
        notebook_id: str,
        chapter_id: str | None,
        html_content: str,
    ) -> tuple[str, list[MediaAsset]]:
        """
        Inspect all <img> tags in HTML:
        - Convert base64 data URIs to local files immediately.
        - Reuse already-downloaded external URLs by url_hash.
        - Enqueue new HTTP/HTTPS URLs for async download and mark status='downloading'.
        """
        soup = BeautifulSoup(html_content, "html.parser")
        queued_assets: list[MediaAsset] = []

        for img in soup.find_all("img"):
            src = (img.get("src") or "").strip()
            if not src:
                continue

            # 1. Base64 image
            if src.lower().startswith("data:image/"):
                try:
                    header, b64_data = src.split(",", 1)
                    raw_bytes = base64.b64decode(b64_data)
                    asset = self._save_bytes(notebook_id, chapter_id, raw_bytes, source_url="data:image")
                    img["src"] = Path(asset.local_path).as_uri()
                    img["data-media-id"] = asset.id
                    img["data-status"] = "ready"
                except Exception as exc:
                    logger.warning("Failed to decode base64 image: %s", exc)
                    img["data-status"] = "failed"
                continue

            # 2. Already local file
            if src.lower().startswith("file://"):
                img["data-status"] = "ready"
                continue

            # 3. External HTTP/HTTPS URL
            parsed = urlparse(src)
            if parsed.scheme.lower() in ("http", "https"):
                url_hash = hashlib.sha256(src.encode("utf-8")).hexdigest()
                existing = self.repo.find_media_by_url_hash(notebook_id, url_hash)
                if existing and existing.local_path and Path(existing.local_path).exists():
                    img["src"] = Path(existing.local_path).as_uri()
                    img["data-media-id"] = existing.id
                    img["data-original-src"] = src
                    img["data-status"] = "ready"
                    continue

                media_id = f"med_{uuid.uuid4().hex[:10]}"
                asset = MediaAsset(
                    id=media_id,
                    notebook_id=notebook_id,
                    chapter_id=chapter_id,
                    source_url=src,
                    url_hash=url_hash,
                    status="downloading",
                )
                self.repo.record_media_asset(asset)
                img["data-media-id"] = media_id
                img["data-original-src"] = src
                img["data-status"] = "downloading"
                queued_assets.append(asset)
                self._enqueue_download(asset)

        return str(soup), queued_assets

    def retry_download(self, asset: MediaAsset) -> None:
        if not asset.source_url.startswith(("http://", "https://")):
            return
        asset.status = "downloading"
        asset.error_message = ""
        self.repo.record_media_asset(asset)
        self._enqueue_download(asset)

    def _enqueue_download(self, asset: MediaAsset) -> None:
        images_dir = self.repo.paths.media_images_dir(asset.notebook_id)
        task = _ImageDownloadTask(
            media_id=asset.id,
            url=asset.source_url,
            images_dir=images_dir,
            max_bytes=self.max_bytes,
            timeout_sec=self.timeout_sec,
        )
        task.setAutoDelete(False)
        self._pending_tasks[asset.id] = task
        task.signals.finished.connect(
            lambda mid, lpath, fhash, mime, sz, a=asset: self._on_download_finished(a, lpath, fhash, mime, sz)
        )
        task.signals.failed.connect(
            lambda mid, url, err, a=asset: self._on_download_failed(a, err)
        )
        self._active_downloads += 1
        self.queue_changed.emit(self._active_downloads)
        self.pool.start(task)

    def _on_download_finished(
        self,
        asset: MediaAsset,
        local_path: str,
        file_hash: str,
        mime_type: str,
        size_bytes: int,
    ) -> None:
        self._pending_tasks.pop(asset.id, None)
        asset.local_path = local_path
        asset.file_hash = file_hash
        asset.mime_type = mime_type
        asset.size_bytes = size_bytes
        asset.status = "ready"
        asset.error_message = ""
        self.repo.record_media_asset(asset)

        self._active_downloads = max(0, self._active_downloads - 1)
        self.queue_changed.emit(self._active_downloads)
        local_uri = Path(local_path).as_uri()

        # Persist local_uri directly into the chapter JSON so background/split-chapter downloads are never lost
        if asset.chapter_id:
            doc = self.repo.load_chapter_document(asset.chapter_id)
            if doc and asset.id in (doc.html or ""):
                soup = BeautifulSoup(doc.html, "html.parser")
                changed = False
                for img in soup.find_all("img", attrs={"data-media-id": asset.id}):
                    img["src"] = local_uri
                    img["data-status"] = "ready"
                    changed = True
                if changed:
                    self.repo.save_chapter_document(asset.chapter_id, html=str(soup))

        self.image_ready.emit(asset.id, local_uri)

    def _on_download_failed(self, asset: MediaAsset, error: str) -> None:
        self._pending_tasks.pop(asset.id, None)
        asset.status = "failed"
        asset.error_message = error
        self.repo.record_media_asset(asset)

        self._active_downloads = max(0, self._active_downloads - 1)
        self.queue_changed.emit(self._active_downloads)
        self.image_failed.emit(asset.id, asset.source_url, error)
