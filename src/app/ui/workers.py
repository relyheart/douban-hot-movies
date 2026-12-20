"""后台工作线程：所有网络请求放在 QThread 中执行，避免阻塞 UI。

注意：自定义结果信号一律命名为 ``succeeded``，不能叫 ``finished``——
那会覆盖 QThread 内建的 ``finished`` 信号，导致清理/销毁时序错乱引发崩溃。
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QThread, Signal

from ..api.douban_client import DoubanClient
from ..api.errors import DoubanError
from ..utils import cache, constants

# 海报下载并发上限：同时多路请求豆瓣图床容易触发 418 风控，全部下载失败。
_POSTER_SEMAPHORE = threading.Semaphore(4)

# 窗口关闭时仍未结束的线程登记表：脱离窗口后台自跑，finished 后自行销毁。
_ORPHAN_WORKERS: set[QThread] = set()


def release_worker(worker: QThread) -> None:
    """把仍在运行的线程从窗口解绑，交给后台自毁（替代危险的 terminate()）。"""
    try:
        worker.setParent(None)
    except RuntimeError:
        return
    _ORPHAN_WORKERS.add(worker)

    def _cleanup(w=worker) -> None:
        _ORPHAN_WORKERS.discard(w)
        w.deleteLater()

    worker.finished.connect(_cleanup)
    worker.requestInterruption()


class CityListWorker(QThread):
    succeeded = Signal(list)   # list[City]
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.succeeded.emit(DoubanClient().fetch_cities())
        except DoubanError as exc:
            self.failed.emit(str(exc))


class MovieListWorker(QThread):
    """拉取某城市的热映电影列表。"""

    succeeded = Signal(list)   # list[Movie]
    failed = Signal(str)

    def __init__(self, city_id: str, parent=None):
        super().__init__(parent)
        self._city_id = city_id

    def run(self) -> None:
        try:
            self.succeeded.emit(DoubanClient().fetch_nowplaying(self._city_id))
        except DoubanError as exc:
            self.failed.emit(str(exc))


class DetailWorker(QThread):
    succeeded = Signal(object)  # MovieDetail
    failed = Signal(str)

    def __init__(self, movie_id: str, parent=None):
        super().__init__(parent)
        self._movie_id = movie_id

    def run(self) -> None:
        try:
            self.succeeded.emit(DoubanClient().fetch_detail(self._movie_id))
        except DoubanError as exc:
            self.failed.emit(str(exc))


class PosterWorker(QThread):
    """海报图加载：优先磁盘缓存，未命中才走网络（受并发信号量限制）。"""

    loaded = Signal(str, bytes)   # url, image_bytes
    failed = Signal(str)          # url

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self._url = url

    def run(self) -> None:
        if self.isInterruptionRequested():
            self.failed.emit(self._url)
            return
        cached = cache.load_poster(self._url)
        if cached:
            self.loaded.emit(self._url, cached)
            return
        # 可中断地等待并发额度，避免窗口关闭时卡在信号量上
        while not _POSTER_SEMAPHORE.acquire(timeout=0.2):
            if self.isInterruptionRequested():
                self.failed.emit(self._url)
                return
        try:
            if self.isInterruptionRequested():
                self.failed.emit(self._url)
                return
            try:
                # 豆瓣图片服务器（*.doubanio.com）有防盗链：不带 Referer 会返回 418
                data = DoubanClient()._get(
                    self._url,
                    referer=constants.REFERER_MOVIE,
                    timeout=constants.POSTER_TIMEOUT,
                    retries=constants.POSTER_RETRIES,
                ).content
            except Exception:
                self.failed.emit(self._url)
                return
        finally:
            _POSTER_SEMAPHORE.release()
        cache.save_poster(self._url, data)
        self.loaded.emit(self._url, data)
