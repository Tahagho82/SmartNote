"""Light and Dark QSS themes for SmartNote."""

LIGHT_QSS = """
QMainWindow, QDialog {
    background-color: #f8fafc;
    color: #0f172a;
    font-family: "SF Pro Text", "Segoe UI", "Vazirmatn", "Geeza Pro", Tahoma, sans-serif;
    font-size: 13px;
}
QWidget#LeftSidebar, QWidget#MiddleSidebar {
    background-color: #f1f5f9;
    border-right: 1px solid #e2e8f0;
}
QWidget#Workspace {
    background-color: #ffffff;
}
QLineEdit, QComboBox, QSpinBox, QTextEdit {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px 8px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #2563eb;
}
QListWidget {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    outline: none;
    padding: 4px;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
    margin-bottom: 2px;
}
QListWidget::item:selected {
    background-color: #dbeafe;
    color: #1e40af;
    font-weight: 600;
}
QListWidget::item:hover:!selected {
    background-color: #f1f5f9;
}
QPushButton {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 12px;
}
QPushButton:hover {
    background-color: #f1f5f9;
}
QPushButton#AccentButton {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #1d4ed8;
    font-weight: 600;
}
QPushButton#AccentButton:hover {
    background-color: #1d4ed8;
}
QToolBar {
    background-color: #f8fafc;
    border-bottom: 1px solid #e2e8f0;
    spacing: 4px;
    padding: 4px 6px;
}
QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 7px;
}
QToolButton:hover {
    background-color: #e2e8f0;
}
QLabel#SectionHeader {
    font-size: 14px;
    font-weight: 700;
    color: #0f172a;
}
QLabel#SaveBadge {
    color: #15803d;
    background-color: #dcfce7;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}
"""

DARK_QSS = """
QMainWindow, QDialog {
    background-color: #121418;
    color: #e6edf3;
    font-family: "SF Pro Text", "Segoe UI", "Vazirmatn", "Geeza Pro", Tahoma, sans-serif;
    font-size: 13px;
}
QWidget#LeftSidebar, QWidget#MiddleSidebar {
    background-color: #181b20;
    border-right: 1px solid #2d333b;
}
QWidget#Workspace {
    background-color: #181a1f;
}
QLineEdit, QComboBox, QSpinBox, QTextEdit {
    background-color: #21252b;
    color: #e6edf3;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 5px 8px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #60a5fa;
}
QListWidget {
    background-color: #1e222a;
    border: 1px solid #30363d;
    border-radius: 8px;
    outline: none;
    padding: 4px;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
    margin-bottom: 2px;
}
QListWidget::item:selected {
    background-color: #1e3a5f;
    color: #93c5fd;
    font-weight: 600;
}
QListWidget::item:hover:!selected {
    background-color: #262b33;
}
QPushButton {
    background-color: #21252b;
    color: #e6edf3;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 6px 12px;
}
QPushButton:hover {
    background-color: #2c323b;
}
QPushButton#AccentButton {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #3b82f6;
    font-weight: 600;
}
QPushButton#AccentButton:hover {
    background-color: #1d4ed8;
}
QToolBar {
    background-color: #181b20;
    border-bottom: 1px solid #2d333b;
    spacing: 4px;
    padding: 4px 6px;
}
QToolButton {
    background: transparent;
    color: #e6edf3;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 7px;
}
QToolButton:hover {
    background-color: #2c323b;
}
QLabel#SectionHeader {
    font-size: 14px;
    font-weight: 700;
    color: #f1f5f9;
}
QLabel#SaveBadge {
    color: #86efac;
    background-color: #14532d;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}
"""
