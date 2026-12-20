"""主窗口：城市切换 + 搜索 + 热映/搜索结果网格 + 详情入口。"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QThread
from PySide6.QtGui import QBrush, QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..models.movie import City, Movie
from ..utils import cache, constants
from .detail_dialog import DetailDialog
from .workers import CityListWorker, MovieListWorker, PosterWorker, release_worker

MOVIE_ROLE = Qt.ItemDataRole.UserRole
CITY_ROLE = Qt.ItemDataRole.UserRole

# 切换城市后「新增电影」的高亮底色
HIGHLIGHT_NEW = QColor(198, 239, 206)  # 浅绿


def _poster_placeholder(title: str, w: int, h: int) -> QPixmap:
    """无海报时的占位图：灰底 + 片名首字符。"""
    pixmap = QPixmap(w, h)
    pixmap.fill(Qt.GlobalColor.lightGray)
    return pixmap


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(constants.APP_NAME)
        self.resize(940, 640)

        config = cache.load_config()
        self._city = City(
            id=config.get("city_id", constants.DEFAULT_CITY["id"]),
            name=config.get("city_name", constants.DEFAULT_CITY["name"]),
        )
        self._cities: list[City] = []
        self._workers: list[QThread] = []
        self._current_keyword = ""
        # 当前城市完整热映片单（搜索时在此范围内过滤，而非全网搜索）
        self._all_movies: list[Movie] = []
        # 城市切换差异高亮：记录上一城市片单与名称
        self._last_city_movie_ids: set[str] = set()
        self._last_city_movie_titles: dict[str, str] = {}
        self._diff_prev_city_name = ""
        self._pending_city_diff = False

        self._build_ui()
        self._load_cities()
        self._load_nowplaying()

    # ---------------------------------------------------------------- UI

    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # 顶部工具栏：城市 | 刷新 | 搜索
        bar = QHBoxLayout()
        bar.addWidget(QLabel("城市："))
        self.city_combo = QComboBox()
        self.city_combo.setEditable(True)
        self.city_combo.setMinimumWidth(130)
        self.city_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.city_combo.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.city_combo.setCurrentText(self._city.name)
        self.city_combo.setEnabled(False)  # 城市列表加载完成前不可用
        self.city_combo.activated.connect(self._on_city_activated)
        bar.addWidget(self.city_combo)

        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.clicked.connect(self._on_refresh)
        bar.addWidget(self.refresh_btn)
        bar.addStretch(1)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索当前城市热映电影，回车确认…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMaximumWidth(240)
        self.search_edit.returnPressed.connect(self._on_search)
        bar.addWidget(self.search_edit)
        search_btn = QPushButton("搜索")
        search_btn.clicked.connect(self._on_search)
        bar.addWidget(search_btn)
        root.addLayout(bar)

        # 电影网格
        self.list_widget = QListWidget()
        self.list_widget.setViewMode(QListWidget.ViewMode.IconMode)
        self.list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_widget.setMovement(QListWidget.Movement.Static)
        self.list_widget.setIconSize(
            QSize(constants.POSTER_WIDTH, constants.POSTER_HEIGHT)
        )
        self.list_widget.setGridSize(
            QSize(constants.POSTER_WIDTH + 30, constants.POSTER_HEIGHT + 60)
        )
        self.list_widget.setWordWrap(True)
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.itemClicked.connect(self._on_movie_clicked)
        root.addWidget(self.list_widget, 1)

        self.setCentralWidget(central)
        self.statusBar().showMessage("就绪")

    # ---------------------------------------------------------------- 工具方法

    def _track(self, worker: QThread) -> None:
        self._workers.append(worker)
        # QThread 内建 finished 信号（线程真正结束后才触发）负责清理
        worker.finished.connect(lambda *args, w=worker: self._untrack(w))
        worker.start()

    def _untrack(self, worker: QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.refresh_btn.setEnabled(not busy)
        self.city_combo.setEnabled(not busy and bool(self._cities))
        if busy:
            self.statusBar().showMessage(message or "加载中…")
            QApplication.instance().setOverrideCursor(Qt.CursorShape.WaitCursor)
        else:
            QApplication.instance().restoreOverrideCursor()
            if message:
                self.statusBar().showMessage(message)

    def _current_city(self) -> City:
        return self._city

    # ---------------------------------------------------------------- 城市

    def _load_cities(self) -> None:
        worker = CityListWorker(self)
        worker.succeeded.connect(self._on_cities_loaded)
        # 城市列表加载失败不阻塞主流程：保留默认城市即可
        worker.failed.connect(lambda _msg: self._on_cities_loaded([]))
        self._track(worker)

    def _on_cities_loaded(self, cities: list[City]) -> None:
        self._cities = cities or [City(**constants.DEFAULT_CITY)]
        self.city_combo.blockSignals(True)
        self.city_combo.clear()
        saved_index = 0
        for index, city in enumerate(self._cities):
            self.city_combo.addItem(city.name, city)
            if city.id == self._city.id:
                saved_index = index
        self.city_combo.setCurrentIndex(saved_index)
        self.city_combo.blockSignals(False)
        self.city_combo.setEnabled(True)

    def _on_city_activated(self, index: int) -> None:
        if index < 0 or index >= self.city_combo.count():
            return
        city: City = self.city_combo.itemData(index)
        if not city or city.id == self._city.id:
            return
        self._diff_prev_city_name = self._city.name
        self._city = city
        cache.save_config(city_id=city.id, city_name=city.name)
        self.search_edit.clear()
        self._current_keyword = ""
        self._load_nowplaying(diff_with_prev=True)

    # ---------------------------------------------------------------- 电影列表

    def _clear_movies(self) -> None:
        self.list_widget.clear()

    def _populate_movies(self, movies: list[Movie]) -> None:
        # 计算与上一城市片单的差异（仅切换城市时启用）
        new_ids: set[str] = set()
        removed_titles: list[str] = []
        if self._pending_city_diff and self._last_city_movie_ids:
            current_ids = {m.id for m in movies}
            new_ids = current_ids - self._last_city_movie_ids
            removed_titles = [
                self._last_city_movie_titles[mid]
                for mid in self._last_city_movie_ids - current_ids
                if mid in self._last_city_movie_titles
            ]

        self._clear_movies()
        for movie in movies:
            rating = f"★ {movie.rating:.1f}" if movie.rating > 0 else "暂无评分"
            item = QListWidgetItem(f"{movie.title}\n{rating}")
            item.setData(MOVIE_ROLE, movie)
            item.setIcon(
                QIcon(_poster_placeholder(movie.title, constants.POSTER_WIDTH, constants.POSTER_HEIGHT))
            )
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            if movie.id in new_ids:  # 相比上一城市新增的电影：绿色高亮
                item.setBackground(QBrush(HIGHLIGHT_NEW))
            self.list_widget.addItem(item)
            if movie.poster_url:
                worker = PosterWorker(movie.poster_url, self)
                worker.loaded.connect(self._on_poster_loaded)
                # 失败保持灰色占位图；并发信号量已避免触发豆瓣图床风控
                worker.failed.connect(lambda _u: None)
                self._track(worker)

        # 状态栏：数量 + 与上一城市的差异摘要
        scope = f"搜索「{self._current_keyword}」" if self._current_keyword else f"「{self._city.name}」"
        message = f"{scope}共 {len(movies)} 部电影"
        if self._pending_city_diff and self._last_city_movie_ids:
            removed_text = "、".join(removed_titles[:3])
            if len(removed_titles) > 3:
                removed_text += "…"
            detail = f"新增 {len(new_ids)} 部（绿色标注）"
            if removed_titles:
                detail += f"，减少 {len(removed_titles)} 部：{removed_text}"
            message += f" · 与「{self._diff_prev_city_name}」相比：{detail}"
        self.statusBar().showMessage(message)

        # 记录本次片单，供下次切换城市时对比（搜索结果不记录）
        if not self._current_keyword:
            self._last_city_movie_ids = {m.id for m in movies}
            self._last_city_movie_titles = {m.id: m.title for m in movies}
        self._pending_city_diff = False

    def _on_poster_loaded(self, url: str, data: bytes) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            return
        scaled = pixmap.scaled(
            constants.POSTER_WIDTH,
            constants.POSTER_HEIGHT,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        for row in range(self.list_widget.count()):
            item = self.list_widget.item(row)
            movie: Movie = item.data(MOVIE_ROLE)
            if movie and movie.poster_url == url:
                item.setIcon(QIcon(scaled))

    def _load_nowplaying(self, diff_with_prev: bool = False) -> None:
        city = self._current_city()
        self._pending_city_diff = diff_with_prev
        self.setWindowTitle(f"{constants.APP_NAME} · {city.name} · 正在热映")
        self._set_busy(True, f"正在加载「{city.name}」热映电影…")
        worker = MovieListWorker(city_id=city.id, parent=self)
        worker.succeeded.connect(self._on_movies_loaded)
        worker.failed.connect(self._on_load_failed)
        self._track(worker)

    def _load_search(self, keyword: str) -> None:
        """在当前城市热映片单内按片名过滤（不是全网搜索）。"""
        if not self._all_movies:
            self.statusBar().showMessage("片单尚未加载完成，请稍后再搜索")
            return
        keyword_lower = keyword.lower()
        matched = [
            m for m in self._all_movies
            if keyword_lower in m.title.lower()
            or any(keyword_lower in a.lower() for a in m.actors)
            or any(keyword_lower in d.lower() for d in m.directors)
        ]
        self._current_keyword = keyword
        self.setWindowTitle(f"{constants.APP_NAME} · {self._city.name} · 搜索「{keyword}」")
        self._set_busy(False)
        self._populate_movies(matched)

    def _on_movies_loaded(self, movies: list[Movie]) -> None:
        self._set_busy(False)
        self._all_movies = movies
        # 若搜索框仍有关键字，加载完自动过滤
        if self._current_keyword:
            self._load_search(self._current_keyword)
            return
        self._populate_movies(movies)

    def _on_load_failed(self, message: str) -> None:
        self._set_busy(False)
        self._pending_city_diff = False
        self._clear_movies()
        self.statusBar().showMessage("加载失败")
        QMessageBox.warning(self, "加载失败", message)

    # ---------------------------------------------------------------- 交互

    def _on_search(self) -> None:
        keyword = self.search_edit.text().strip()
        if keyword:
            self._load_search(keyword)
        else:  # 清空搜索框后搜索 = 回到当前城市热映列表
            self._current_keyword = ""
            self._populate_movies(self._all_movies or [])

    def _on_refresh(self) -> None:
        self._current_keyword = self.search_edit.text().strip()
        self._load_nowplaying()

    def _on_movie_clicked(self, item: QListWidgetItem) -> None:
        movie: Movie | None = item.data(MOVIE_ROLE)
        if movie:
            DetailDialog(movie, self).exec()

    # ---------------------------------------------------------------- 关闭

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt 命名约定)
        # 关键：绝不能 terminate() 正在运行的 QThread（会强杀 Python 执行栈导致闪退）。
        # 做法：请求中断 → 短暂等待；仍未结束的线程脱离窗口（setParent(None)）挂到
        # 全局登记表后台自跑，finished 后自行销毁，窗口立刻安全关闭。
        for worker in list(self._workers):
            worker.requestInterruption()
            if worker.wait(2000):
                worker.deleteLater()
            else:
                release_worker(worker)
        self._workers.clear()
        super().closeEvent(event)
