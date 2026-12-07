"""Application bootstrapper for SmartNote."""

from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from smartnote import __app_name__
from smartnote.config import DataPaths, get_resource_dir, setup_logging
from smartnote.ui import MainWindow


def run_app() -> int:
    paths = DataPaths()
    paths.ensure_dirs()
    setup_logging(paths.logs_dir)

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__app_name__)

    res_dir = get_resource_dir()
    icon_path = res_dir / ("icon.png" if sys.platform == "darwin" else "icon.ico")
    if not icon_path.exists():
        icon_path = res_dir / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow(paths=paths)
    window.show()
    return app.exec()
