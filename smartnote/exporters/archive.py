"""Portable .smartnote ZIP archive export and import for sharing/backing up notebooks."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

from smartnote.database.models import Notebook
from smartnote.database.repository import SmartNoteRepository


class NotebookArchive:
    """Exports and imports a complete notebook (chapters + images) as a .smartnote ZIP file."""

    @staticmethod
    def export_notebook(repo: SmartNoteRepository, notebook_id: str, output_path: Path) -> Path:
        nb = repo.get_notebook(notebook_id)
        if not nb:
            raise ValueError(f"Notebook not found: {notebook_id}")

        output_path = Path(output_path)
        if output_path.suffix.lower() != ".smartnote":
            output_path = output_path.with_suffix(".smartnote")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        chapters_payload: list[dict[str, Any]] = []
        for ch in repo.list_chapters(notebook_id):
            doc = repo.load_chapter_document(ch.id)
            chapters_payload.append(
                {
                    "title": ch.title,
                    "status": ch.status,
                    "direction": doc.direction if doc else "auto",
                    "source_pdf": ch.source_pdf,
                    "source_pages": ch.source_pages,
                    "html": doc.html if doc else "<p></p>",
                }
            )

        manifest = {
            "format": "smartnote-archive-v1",
            "notebook": {
                "title": nb.title,
                "subject": nb.subject,
                "author": nb.author,
                "description": nb.description,
                "default_direction": nb.default_direction,
            },
            "chapters": chapters_payload,
        }

        images_dir = repo.paths.media_images_dir(notebook_id)
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
            if images_dir.exists():
                for img_file in images_dir.iterdir():
                    if img_file.is_file():
                        zf.write(img_file, arcname=f"media/images/{img_file.name}")

        return output_path

    @staticmethod
    def import_notebook(repo: SmartNoteRepository, archive_path: Path) -> Notebook:
        archive_path = Path(archive_path)
        if not archive_path.exists():
            raise FileNotFoundError(f"Archive not found: {archive_path}")

        with zipfile.ZipFile(archive_path, "r") as zf:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            nb_meta = manifest.get("notebook", {})
            nb = repo.create_notebook(
                title=nb_meta.get("title") or archive_path.stem,
                description=nb_meta.get("description", ""),
                subject=nb_meta.get("subject", ""),
                author=nb_meta.get("author", ""),
                default_direction=nb_meta.get("default_direction", "auto"),
            )

            target_images_dir = repo.paths.media_images_dir(nb.id)
            target_images_dir.mkdir(parents=True, exist_ok=True)
            extracted_uris: dict[str, str] = {}

            for member in zf.namelist():
                if member.startswith("media/images/") and not member.endswith("/"):
                    safe_name = Path(member).name
                    if not safe_name or ".." in safe_name:
                        continue
                    dest = target_images_dir / safe_name
                    dest.write_bytes(zf.read(member))
                    extracted_uris[safe_name] = dest.as_uri()

            for ch_data in manifest.get("chapters", []):
                html = ch_data.get("html", "<p></p>")
                for fname, new_uri in extracted_uris.items():
                    html = re.sub(
                        rf'file:///[^"\'\s>]*{re.escape(fname)}',
                        new_uri,
                        html,
                    )
                repo.create_chapter(
                    notebook_id=nb.id,
                    title=ch_data.get("title", "Chapter"),
                    html=html,
                    direction=ch_data.get("direction", "auto"),
                    status=ch_data.get("status", "draft"),
                    source_pdf=ch_data.get("source_pdf", ""),
                    source_pages=ch_data.get("source_pages", ""),
                )

        return nb
