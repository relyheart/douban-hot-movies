"""程序入口：python src/main.py（开发运行）或运行打包后的 .exe。"""
from __future__ import annotations

import sys
from pathlib import Path

# 兼容直接以脚本方式运行：确保 src/ 在 import 路径上
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui.main_window import MainWindow  # noqa: E402
from app.utils import constants  # noqa: E402


def _load_window_icon(app: QApplication) -> None:
    """若仓库 assets/ 下存在图标则应用（开发模式；打包由 PyInstaller 处理）。"""
    icon = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(constants.APP_NAME)
    app.setOrganizationName(constants.ORG_NAME)
    _load_window_icon(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
