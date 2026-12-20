"""电影详情弹窗：海报 + 评分 + 基本信息 + 简介，异步加载。"""
from __future__ import annotations

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..models.movie import Movie, MovieDetail
from ..utils import constants
from .workers import DetailWorker, PosterWorker, release_worker


def _rating_text(rating: float, count: int) -> str:
    if rating <= 0:
        return "暂无评分"
    text = f"★ {rating:.1f}"
    if count:
        text += f"（{count:,} 人评价）"
    return text


class DetailDialog(QDialog):
    POSTER_W = 200
    POSTER_H = 300

    def __init__(self, movie: Movie, parent: QWidget | None = None):
        super().__init__(parent)
        self._movie = movie
        self._workers: list[QThread] = []
        self._poster_url = ""

        self.setWindowTitle(f"{movie.title} - 电影详情")
        self.setMinimumSize(680, 520)
        self.setModal(True)

        self._build_ui()

        # 列表页已带的信息先展示，其余异步补齐
        self._fill_basic(movie)
        if movie.poster_url:
            self._load_poster(movie.poster_url)
        self._load_detail(movie.id)

    # ---------------------------------------------------------------- UI

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        top = QHBoxLayout()
        self.poster_label = QLabel("加载中…")
        self.poster_label.setFixedSize(self.POSTER_W, self.POSTER_H)
        self.poster_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster_label.setStyleSheet(
            "background:#f0f0f0; color:#999; border:1px solid #ddd;"
        )
        top.addWidget(self.poster_label)

        info = QVBoxLayout()
        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-size:18px; font-weight:bold;")
        self.title_label.setWordWrap(True)
        self.rating_label = QLabel()
        self.rating_label.setStyleSheet("color:#e09015; font-size:14px;")
        self.meta_label = QLabel()
        self.meta_label.setWordWrap(True)
        self.meta_label.setStyleSheet("color:#666;")
        info.addWidget(self.title_label)
        info.addWidget(self.rating_label)
        info.addWidget(self.meta_label)
        info.addStretch(1)
        top.addLayout(info, 1)
        root.addLayout(top)

        root.addWidget(QLabel("简介"))
        self.intro_browser = QTextBrowser()
        self.intro_browser.setStyleSheet("border:1px solid #ddd; background:#fafafa;")
        root.addWidget(self.intro_browser, 1)

    # ---------------------------------------------------------------- 填充

    def _fill_basic(self, movie: Movie) -> None:
        self.title_label.setText(movie.title or "未知标题")
        self.rating_label.setText(_rating_text(movie.rating, movie.rating_count))
        self._refresh_meta(movie)

    def _refresh_meta(self, m: Movie | MovieDetail) -> None:
        lines = []
        if getattr(m, "year", ""):
            lines.append(f"年份：{m.year}")
        if getattr(m, "region", ""):
            lines.append(f"地区：{m.region}")
        if getattr(m, "duration", ""):
            lines.append(f"片长：{m.duration}")
        if getattr(m, "directors", None):
            lines.append("导演：" + " / ".join(m.directors))
        if getattr(m, "actors", None):
            actors = m.actors[:6]
            more = " 等" if len(m.actors) > len(actors) else ""
            lines.append("主演：" + " / ".join(actors) + more)
        if isinstance(m, MovieDetail) and getattr(m, "aka", ""):
            lines.append(f"又名：{m.aka}")
        self.meta_label.setText("\n".join(lines) if lines else "暂无更多信息")

    def _fill_detail(self, detail: MovieDetail) -> None:
        self.title_label.setText(detail.title)
        self.rating_label.setText(_rating_text(detail.rating, detail.rating_count))
        self._refresh_meta(detail)
        self.intro_browser.setPlainText(detail.intro or "暂无简介")

    # ---------------------------------------------------------------- 异步加载

    def _track(self, worker: QThread) -> None:
        self._workers.append(worker)
        # QThread 内建 finished 信号（线程真正结束后才触发）负责清理
        worker.finished.connect(lambda *args, w=worker: self._untrack(w))
        worker.start()

    def _untrack(self, worker: QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()

    def _load_poster(self, url: str) -> None:
        self._poster_url = url
        worker = PosterWorker(url, self)
        worker.loaded.connect(self._on_poster_loaded)
        worker.failed.connect(lambda _u: self.poster_label.setText("海报加载失败"))
        self._track(worker)

    def _on_poster_loaded(self, url: str, data: bytes) -> None:
        if url != self._poster_url:
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            self.poster_label.setPixmap(
                pixmap.scaled(
                    self.POSTER_W,
                    self.POSTER_H,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            self.poster_label.setStyleSheet("")

    def _load_detail(self, movie_id: str) -> None:
        self.intro_browser.setPlainText("正在加载详情…")
        worker = DetailWorker(movie_id, self)
        worker.succeeded.connect(self._fill_detail)
        worker.failed.connect(self._on_detail_failed)
        self._track(worker)

    def _on_detail_failed(self, message: str) -> None:
        self.intro_browser.setPlainText("")
        QMessageBox.warning(self, "加载失败", f"无法获取电影详情：\n{message}")

    # ---------------------------------------------------------------- 关闭

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt 命名约定)
        # 与主窗口一致：绝不 terminate() 运行中的线程，改为后台自毁
        for worker in list(self._workers):
            worker.requestInterruption()
            if worker.wait(2000):
                worker.deleteLater()
            else:
                release_worker(worker)
        self._workers.clear()
        super().closeEvent(event)
