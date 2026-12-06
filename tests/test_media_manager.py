"""Tests for MediaManager: base64 extraction, QImage saving, local HTTP download, and validation."""

from __future__ import annotations

import base64
import functools
import http.server
import io
import threading
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QImage

from smartnote.config import DataPaths
from smartnote.database import DatabaseManager, SmartNoteRepository
from smartnote.media import MediaManager


def _make_png_bytes(color: tuple[int, int, int] = (37, 99, 235)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (32, 32), color=color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_base64_and_qimage_extraction_and_dedup(tmp_path: Path) -> None:
    paths = DataPaths(tmp_path / "SmartNoteData")
    db = DatabaseManager(paths)
    repo = SmartNoteRepository(db)
    nb = repo.create_notebook("Media NB")
    ch = repo.create_chapter(nb.id, "Ch1")
    mm = MediaManager(repo)

    png_bytes = _make_png_bytes()
    b64 = base64.b64encode(png_bytes).decode("ascii")
    html = f'<p>Pic: <img src="data:image/png;base64,{b64}" alt="sample"/></p>'

    out_html, queued = mm.process_html_images(nb.id, ch.id, html)
    assert len(queued) == 0
    assert "data:image/" not in out_html
    assert "file:///" in out_html
    assert 'data-status="ready"' in out_html

    # QImage save + dedup
    qimg = QImage.fromData(png_bytes, "PNG")
    a1 = mm.save_qimage(nb.id, ch.id, qimg)
    a2 = mm.save_qimage(nb.id, ch.id, qimg)
    assert a1.file_hash == a2.file_hash
    assert Path(a1.local_path).exists()


def test_async_http_image_download_and_invalid_type_rejection(tmp_path: Path) -> None:
    app = QCoreApplication.instance() or QCoreApplication([])

    serve_dir = tmp_path / "www"
    serve_dir.mkdir()
    (serve_dir / "valid.png").write_bytes(_make_png_bytes((16, 185, 129)))
    (serve_dir / "not_an_image.html").write_text("<html>not an image</html>", encoding="utf-8")

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(serve_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        paths = DataPaths(tmp_path / "SmartNoteData")
        db = DatabaseManager(paths)
        repo = SmartNoteRepository(db)
        nb = repo.create_notebook("Download NB")
        ch = repo.create_chapter(nb.id, "Ch1")
        mm = MediaManager(repo)

        ready_events: list[tuple[str, str]] = []
        failed_events: list[tuple[str, str, str]] = []
        mm.image_ready.connect(lambda mid, uri: ready_events.append((mid, uri)))
        mm.image_failed.connect(lambda mid, url, err: failed_events.append((mid, url, err)))

        html = (
            f'<img src="http://127.0.0.1:{port}/valid.png" alt="ok"/>'
            f'<img src="http://127.0.0.1:{port}/not_an_image.html" alt="bad"/>'
        )
        _out, queued = mm.process_html_images(nb.id, ch.id, html)
        assert len(queued) == 2

        deadline = time.time() + 5.0
        while time.time() < deadline and (len(ready_events) + len(failed_events)) < 2:
            app.processEvents()
            time.sleep(0.05)

        assert len(ready_events) == 1
        assert len(failed_events) == 1
    finally:
        server.shutdown()
        server.server_close()
