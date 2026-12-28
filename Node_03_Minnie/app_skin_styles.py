# FILENAME: app_skin_styles.py

from typing import Dict

TITANUS_COLOR_TOKENS: Dict[str, str] = {
    "bg_window": "#121214",
    "bg_card": "#1A1A24",
    "bg_terminal": "#0A0A0C",
    "border_subtle": "#2A2A38",
    "accent_violet": "#A020F0",
    "accent_cyan": "#00E5FF",
    "text_primary": "#E2E2E6",
    "status_stable": "#00E5FF",
    "status_warning": "#FFB300",
    "status_failed": "#FF2A6D",
}


def get_tension_status_color(status: str) -> str:
    """
    Maps a fabric tension status ('STABLE', 'WARNING', 'FAILED') to a Titanus HUD hex color.
    """
    normalized = (status or "STABLE").strip().upper()
    if normalized == "FAILED":
        return TITANUS_COLOR_TOKENS["status_failed"]
    if normalized == "WARNING":
        return TITANUS_COLOR_TOKENS["status_warning"]
    return TITANUS_COLOR_TOKENS["status_stable"]


def get_node_theme_metadata() -> Dict[str, str]:
    """
    Returns lightweight theme metadata for embedding in MINNIE_APPAREL_PACKET.
    """
    return {
        "node_name": "Minnie Parker",
        "node_accent_hex": TITANUS_COLOR_TOKENS["accent_violet"],
        "telemetry_cyan_hex": TITANUS_COLOR_TOKENS["accent_cyan"],
        "warning_amber_hex": TITANUS_COLOR_TOKENS["status_warning"],
        "failure_crimson_hex": TITANUS_COLOR_TOKENS["status_failed"],
    }


def generate_titanus_premium_skin_sheet() -> str:
    """
    Returns an enterprise-grade cascading style string (QSS) to skin the PyQt6 dashboard.
    """
    return """
    /* Main Window Workspace Core */
    QMainWindow {
        background-color: #121214;
    }

    /* Component Container Cards */
    QGroupBox {
        background-color: #1A1A24;
        border: 1px solid #2A2A38;
        border-radius: 4px;
        margin-top: 12px;
        padding-top: 16px;
        font-weight: bold;
        color: #A020F0; /* Premium Titanus Violet */
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        padding: 0 5px;
        left: 10px;
    }

    /* Interactive UI Dial Rotational Wheels */
    QSlider::groove:horizontal {
        border: 1px solid #2A2A38;
        height: 6px;
        background: #121214;
        border-radius: 3px;
    }
    QSlider::handle:horizontal {
        background: #00E5FF; /* Electric Cyan */
        border: 1px solid #00B3CC;
        width: 14px;
        height: 14px;
        margin: -4px 0;
        border-radius: 7px;
    }

    /* Terminal Console Real-Time Text Boxes */
    QTextEdit {
        background-color: #0A0A0C;
        border: 1px solid #2A2A38;
        border-radius: 4px;
        color: #00E5FF;
        font-family: 'Consolas', 'Courier New', monospace;
        font-size: 11px;
    }

    /* Interface Data Label Controls */
    QLabel {
        color: #E2E2E6;
        font-family: 'Segoe UI', Arial, sans-serif;
    }
    QLabel[tensionState="STABLE"] {
        color: #00E5FF;
        font-weight: bold;
    }
    QLabel[tensionState="WARNING"] {
        color: #FFB300;
        font-weight: bold;
    }
    QLabel[tensionState="FAILED"] {
        color: #FF2A6D;
        font-weight: bold;
    }

    /* Dropdowns & Numeric Inputs */
    QComboBox, QSpinBox, QDoubleSpinBox {
        background-color: #121214;
        border: 1px solid #2A2A38;
        border-radius: 4px;
        color: #E2E2E6;
        padding: 4px 8px;
    }
    QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
        border: 1px solid #A020F0;
    }

    /* Strain Utilization Progress Bars */
    QProgressBar {
        background-color: #0A0A0C;
        border: 1px solid #2A2A38;
        border-radius: 4px;
        text-align: center;
        color: #E2E2E6;
    }
    QProgressBar::chunk {
        background-color: #00E5FF;
    }
    QProgressBar[tensionState="WARNING"]::chunk {
        background-color: #FFB300;
    }
    QProgressBar[tensionState="FAILED"]::chunk {
        background-color: #FF2A6D;
    }

    /* Custom Command Button Layouts */
    QPushButton {
        background-color: #22222F;
        border: 1px solid #3A3A4E;
        border-radius: 4px;
        color: #E2E2E6;
        font-weight: bold;
        padding: 6px 12px;
    }
    QPushButton:hover {
        background-color: #2A2A3A;
        border: 1px solid #A020F0; /* Violet highlight on mouse hover */
    }
    QPushButton:pressed {
        background-color: #1A1A24;
    }
    """