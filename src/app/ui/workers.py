"""后台工作线程：所有网络请求放在 QThread 中执行，避免阻塞 UI。"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..api.douban_client import DoubanClient
from ..api.errors import DoubanError
from ..utils import cache, constants


class CityListWorker(QThread):
    finished = Signal(list)   # list[City]
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.finished.emit(DoubanClient().fetch_cities())
        except DoubanError as exc:
            self.failed.emit(str(exc))


class MovieListWorker(QThread):
    """拉取电影列表：mode 为 nowplaying（按城市）或 search（按关键字）。"""

    finished = Signal(list)   # list[Movie]
    failed = Signal(str)

    def __init__(self, mode: str, city_id: str = "", keyword: str = "", parent=None):
        super().__init__(parent)
        self._mode = mode
        self._city_id = city_id
        self._keyword = keyword

    def run(self) -> None:
        client = DoubanClient()
        try:
            if self._mode == "search":
                movies = client.search_movies(self._keyword)
            else:
                movies = client.fetch_nowplaying(self._city_id)
            self.finished.emit(movies)
        except DoubanError as exc:
            self.failed.emit(str(exc))


class DetailWorker(QThread):
    finished = Signal(object)  # MovieDetail
    failed = Signal(str)

    def __init__(self, movie_id: str, parent=None):
        super().__init__(parent)
        self._movie_id = movie_id

    def run(self) -> None:
        try:
            self.finished.emit(DoubanClient().fetch_detail(self._movie_id))
        except DoubanError as exc:
            self.failed.emit(str(exc))


class PosterWorker(QThread):
    """海报图加载：优先磁盘缓存，未命中才走网络。"""

    loaded = Signal(str, bytes)   # url, image_bytes
    failed = Signal(str)          # url

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self._url = url

    def run(self) -> None:
        cached = cache.load_poster(self._url)
        if cached:
            self.loaded.emit(self._url, cached)
            return
        try:
            # 豆瓣图片服务器（*.doubanio.com）有防盗链：不带 Referer 会返回 418
            data = DoubanClient()._get(
                self._url, referer=constants.REFERER_MOVIE
            ).content
        except Exception:
            self.failed.emit(self._url)
            return
        cache.save_poster(self._url, data)
        self.loaded.emit(self._url, data)
