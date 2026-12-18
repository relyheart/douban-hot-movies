"""豆瓣数据客户端：统一入口，内置重试 / 退避 / Referer 处理。"""
from __future__ import annotations

import time
from urllib.parse import quote

import requests

from ..models.movie import City, Movie, MovieDetail
from ..utils import constants
from . import parser
from .errors import DoubanError


class DoubanClient:
    """所有网络请求的唯一出口。"""

    def __init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update(constants.HEADERS)
        # 豆瓣为国内站点，必须直连：忽略系统代理（Clash/V2Ray 等开启系统代理时，
        # requests 默认会走代理导致国内站点 read timeout）
        self._session.trust_env = False

    # ------------------------------------------------------------ 基础请求

    def _get(self, url: str, referer: str | None = None) -> requests.Response:
        """带重试与指数退避的 GET。全部重试失败抛出 DoubanError。"""
        headers = {"Referer": referer} if referer else {}
        last_error: Exception | None = None
        for attempt in range(1, constants.MAX_RETRIES + 1):
            try:
                resp = self._session.get(
                    url, headers=headers, timeout=constants.REQUEST_TIMEOUT
                )
                # 418/403 等反爬拦截也视为可重试错误
                if resp.status_code in (403, 418, 429, 502, 503):
                    raise DoubanError(f"HTTP {resp.status_code}")
                resp.raise_for_status()
                return resp
            except (requests.RequestException, DoubanError) as exc:
                last_error = exc
                if attempt < constants.MAX_RETRIES:
                    time.sleep(constants.RETRY_BACKOFF * attempt)
        hint = ""
        if last_error and any(s in str(last_error) for s in ("403", "418", "004")):
            hint = "——可能触发了豆瓣风控限流，请过几分钟再试，或更换网络（如手机热点）"
        raise DoubanError(f"请求失败（已重试 {constants.MAX_RETRIES} 次）：{last_error}{hint}")

    @staticmethod
    def _parse_html_list(html: str, parse_func, empty_hint: str):
        try:
            result = parse_func(html)
        except Exception as exc:  # 解析容错：豆瓣改版时给出可读错误
            raise DoubanError(f"页面解析失败：{exc}") from exc
        if not result:
            raise DoubanError(empty_hint)
        return result

    # ------------------------------------------------------------ 业务接口

    def fetch_cities(self) -> list[City]:
        """获取支持的城市列表（内嵌在热映页）。"""
        url = constants.NOWPLAYING_URL.format(
            city_id=constants.DEFAULT_CITY["id"]
        )
        html = self._get(url, referer=constants.REFERER_MOVIE).text
        cities = parser.parse_cities(html)
        if not cities:  # 解析不到时至少保证默认城市可用
            cities = [City(**constants.DEFAULT_CITY)]
        return cities

    def fetch_nowplaying(self, city_id: str) -> list[Movie]:
        """获取某城市「正在热映」列表。"""
        url = constants.NOWPLAYING_URL.format(city_id=city_id)
        html = self._get(url, referer=constants.REFERER_MOVIE).text
        return self._parse_html_list(html, parser.parse_nowplaying, "该城市暂无我热映数据")

    def search_movies(self, keyword: str) -> list[Movie]:
        """按关键字搜索电影（豆瓣搜索为全国范围）。"""
        keyword = keyword.strip()
        if not keyword:
            return []
        url = constants.SUGGEST_URL.format(keyword=quote(keyword))
        resp = self._get(url, referer=constants.REFERER_MOVIE)
        movies = parser.parse_suggest(resp.text)
        if not movies:
            raise DoubanError(f"未找到与「{keyword}」相关的电影")
        return movies

    def fetch_detail(self, movie_id: str) -> MovieDetail:
        """获取电影详情：优先移动端 JSON API，失败回退 PC 详情页解析。"""
        api_url = constants.DETAIL_API_URL.format(movie_id=movie_id)
        referer = constants.REFERER_MOBILE_SUBJECT.format(movie_id=movie_id)
        try:
            resp = self._get(api_url, referer=referer)
            detail = parser.parse_detail_json(resp.text)
        except (DoubanError, ValueError, KeyError):
            # 移动端接口失效时回退 PC 详情页
            page_url = f"https://movie.douban.com/subject/{movie_id}/"
            html = self._get(page_url, referer=constants.REFERER_MOVIE).text
            detail = parser.parse_detail_html(html)
            detail.id = movie_id
        if not detail.title:
            raise DoubanError("详情解析失败")
        return detail
