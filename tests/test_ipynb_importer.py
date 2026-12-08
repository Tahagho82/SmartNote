"""Tests for Jupyter Notebook (.ipynb) chapter importer."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from PIL import Image
from PySide6.QtWidgets import QApplication

from smartnote.config import DataPaths
from smartnote.importers import IpynbImporter
from smartnote.ui import MainWindow


def _sample_png_b64() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(37, 99, 235)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_ipynb_importer_parses_markdown_code_latex_and_outputs(tmp_path: Path) -> None:
    nb_path = tmp_path / "lecture1.ipynb"
    nb_json = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {
                "cell_type": "markdown",
                "source": ["# Linear Regression\n", "Cost function: $J(\\theta) = \\frac{1}{2m} \\sum e^2$"],
            },
            {
                "cell_type": "code",
                "source": ["import numpy as np\n", "print('hello')"],
                "outputs": [
                    {"output_type": "stream", "name": "stdout", "text": ["hello\n"]},
                    {"output_type": "display_data", "data": {"image/png": _sample_png_b64()}},
                    {"output_type": "error", "ename": "ValueError", "evalue": "bad shape"},
                ],
            },
        ],
    }
    nb_path.write_text(json.dumps(nb_json), encoding="utf-8")

    title, html = IpynbImporter.parse_file(nb_path)
    assert title == "Linear Regression"
    assert 'data-type="math-inline"' in html
    assert 'class="language-python"' in html
    assert "import numpy as np" in html
    assert 'data-type="code-output"' in html
    assert "hello" in html
    assert "data:image/png;base64," in html
    assert 'data-callout-type="warning"' in html
    assert "ValueError" in html


def test_main_window_imports_ipynb_and_extracts_plot_images(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    paths = DataPaths(tmp_path / "SmartNoteData")
    win = MainWindow(paths=paths)

    nb_path = tmp_path / "ml_notes.ipynb"
    nb_json = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {"cell_type": "markdown", "source": "# Neural Nets\nIntro"},
            {
                "cell_type": "code",
                "source": "plot()",
                "outputs": [{"output_type": "execute_result", "data": {"image/png": _sample_png_b64()}}],
            },
        ],
    }
    nb_path.write_text(json.dumps(nb_json), encoding="utf-8")

    created = win.import_ipynb_files([nb_path])
    assert len(created) == 1
    ch = win.repo.get_chapter(created[0])
    assert ch is not None and ch.title == "Neural Nets"
    doc = win.repo.load_chapter_document(ch.id)
    assert doc is not None and "file:///" in doc.html
    assert len(win.repo.list_media_for_notebook(ch.notebook_id)) >= 1
    win.close()
