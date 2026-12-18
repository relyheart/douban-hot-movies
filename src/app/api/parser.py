"""豆瓣页面 / JSON 解析器。

数据来源（2026-12 实测）：
- 热映列表与热门城市：内嵌于 ``/cinema/nowplaying/{city_id}/`` 页面 HTML。
  电影为 ``<li class="list-item" data-* >`` 元素；城市为
  ``<a class="city-item" id="..." uid="...">城市名</a>``。
- 搜索建议：``/j/subject_suggest?q=`` 返回 JSON 数组。
- 详情：移动端 rexxar API ``/rexxar/api/v2/movie/{id}`` 返回 JSON，
  失败时回退解析 PC 端 subject 详情页 HTML。

解析器对字段缺失一律容错，保证豆瓣前端改版时尽量降级而非崩溃。
"""
from __future__ import annotations

import html as html_lib
import json
import re

from ..models.movie import City, Movie, MovieDetail


# ---------------------------------------------------------------- 通用工具

def _attrs(tag: str) -> dict[str, str]:
    """提取 HTML 标签内的全部 ``k="v"`` 属性。"""
    return dict(re.findall(r'([\w-]+)\s*=\s*"([^"]*)"', tag))


def _names(items) -> list[str]:
    """从 [{\"name\": ...}] 结构提取名字列表。"""
    result = []
    for item in items or []:
        if isinstance(item, dict) and item.get("name"):
            result.append(str(item["name"]))
        elif isinstance(item, str):
            result.append(item)
    return result


def _to_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _to_int(value) -> int:
    try:
        return int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return 0


def _clean_text(text: str) -> str:
    """去除 HTML 标签并压缩空白。"""
    text = re.sub(r"<[^>]+>", "", text)
    return html_lib.unescape(text).strip()


# ---------------------------------------------------------------- 城市列表

_CITY_ITEM_RE = re.compile(
    r'<a[^>]*class="city-item"[^>]*>', re.S
)


def parse_cities(page_html: str) -> list[City]:
    """从热映页 ``#cities-list`` 解析全部城市（热门在前，保持页面顺序去重）。"""
    cities: list[City] = []
    seen: set[str] = set()
    for tag in _CITY_ITEM_RE.findall(page_html):
        attrs = _attrs(tag)
        city_id = attrs.get("id", "").strip()
        name = re.sub(r"<[^>]+>", "", tag).strip()
        # 名字在标签体内，需要回原文提取
        if not name:
            m = re.search(re.escape(tag) + r"([^<]*)</a>", page_html, re.S)
            name = m.group(1).strip() if m else ""
        if city_id and name and city_id not in seen:
            seen.add(city_id)
            cities.append(City(id=city_id, name=name, uid=attrs.get("uid", "")))
    return cities


# ---------------------------------------------------------------- 热映列表

_LIST_ITEM_RE = re.compile(
    r'<li[^>]*class="list-item"[^>]*data-subject="(?P<sid>\d+)"[^>]*>(?P<body>.*?)'
    r'(?:<li[^>]*class="list-item"|</ul>)',
    re.S,
)
_IMG_SRC_RE = re.compile(r'<img[^>]*\ssrc="([^"]+)"', re.S)


def parse_nowplaying(page_html: str) -> list[Movie]:
    """解析「正在热映」电影列表。"""
    movies: list[Movie] = []
    for m in _LIST_ITEM_RE.finditer(page_html):
        attrs = _attrs(m.group(0))
        subject_id = attrs.get("data-subject") or m.group("sid")
        body = m.group("body")
        img = _IMG_SRC_RE.search(body)

        actors = [a.strip() for a in attrs.get("data-actors", "").split("/") if a.strip()]
        directors = [d.strip() for d in attrs.get("data-director", "").split() if d.strip()]

        score_str = attrs.get("data-score", "").strip()
        movies.append(
            Movie(
                id=subject_id,
                title=attrs.get("data-title", "").strip(),
                rating=_to_float(score_str),
                rating_count=_to_int(attrs.get("data-votecount", "")),
                poster_url=img.group(1) if img else "",
                url=f"https://movie.douban.com/subject/{subject_id}/",
                year=attrs.get("data-release", "").strip(),
                duration=attrs.get("data-duration", "").strip(),
                region=attrs.get("data-region", "").strip(),
                directors=directors,
                actors=actors,
            )
        )
    return movies


# ---------------------------------------------------------------- 搜索建议

def parse_suggest(payload: str) -> list[Movie]:
    """解析 ``/j/subject_suggest`` 返回的 JSON，仅保留电影条目。"""
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    movies: list[Movie] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        if item.get("type") not in ("movie", "b", None):
            continue
        movie_id = str(item.get("id", ""))
        if not movie_id:
            continue
        movies.append(
            Movie(
                id=movie_id,
                title=str(item.get("title", "")).strip(),
                poster_url=str(item.get("img", "")).replace("\\/", "/"),
                url=str(item.get("url", "")).split("?")[0]
                or f"https://movie.douban.com/subject/{movie_id}/",
                year=str(item.get("year", "")).strip(),
            )
        )
    return movies


# ---------------------------------------------------------------- 电影详情

def parse_detail_json(payload: str) -> MovieDetail:
    """解析移动端 rexxar API 详情 JSON。"""
    data = json.loads(payload)
    rating_info = data.get("rating") or {}
    detail = MovieDetail(
        id=str(data.get("id", "")),
        title=str(data.get("title", "")).strip(),
        rating=_to_float(rating_info.get("value")),
        rating_count=_to_int(rating_info.get("count")),
        poster_url=(data.get("pic") or {}).get("large", "")
        if isinstance(data.get("pic"), dict)
        else str(data.get("pic", "")),
        url=f"https://movie.douban.com/subject/{data.get('id', '')}/",
        year=str(data.get("year", "")).strip(),
        intro=str(data.get("intro", "") or "").strip(),
        aka=str(data.get("aka", "") or "").strip(),
    )
    # 演职员：directors / actors 字段为 [{name}] 结构，个别条目仅 actors
    detail.directors = _names(data.get("directors"))
    detail.actors = _names(data.get("actors"))
    durations = data.get("durations")
    if isinstance(durations, list) and durations:
        detail.duration = str(durations[0])
    return detail


_DETAIL_HTML_PATTERNS = {
    "title": re.compile(r'property="v:itemreviewed"[^>]*>([^<]+)<', re.S),
    "rating": re.compile(r'class="ll rating_num"[^>]*>([^<]+)<', re.S),
    "rating_count": re.compile(r'property="v:votes"[^>]*>([^<]+)<', re.S),
    "intro": re.compile(
        r'property="v:summary"[^>]*>(.*?)</span>', re.S
    ),
    "poster": re.compile(r'<img[^>]*rel="v:image"[^>]*src="([^"]+)"', re.S),
}


def parse_detail_html(page_html: str) -> MovieDetail:
    """回退方案：解析 PC 端 subject 详情页 HTML。"""
    def find(key: str) -> str:
        m = _DETAIL_HTML_PATTERNS[key].search(page_html)
        return _clean_text(m.group(1)) if m else ""

    intro = find("intro") or ""
    # 豆瓣简介带“(展开全部)”等残留，做最后清理
    intro = re.sub(r"\(展开全部\)", "", intro).strip()

    detail = MovieDetail(
        id="",
        title=find("title"),
        rating=_to_float(find("rating")),
        rating_count=_to_int(find("rating_count")),
        poster_url=find("poster"),
        intro=intro,
    )

    info = re.search(r'<div id="info">(.*?)</div>', page_html, re.S)
    if info:
        block = info.group(1)

        def info_field(label: str) -> str:
            m = re.search(
                rf"<span[^>]*class=\"pl\"[^>]*>\s*{label}\s*</span>\s*([^<]+(?:<a[^>]*>[^<]*</a>[^<]*)*)",
                block, re.S,
            )
            return _clean_text(m.group(1)) if m else ""

        detail.directors = [s.strip() for s in info_field("导演").split("/") if s.strip()]
        detail.actors = [s.strip() for s in info_field("主演").split("/") if s.strip()]

        year = re.search(r'property="v:initialReleaseDate"[^>]*content="(\d{4})', block)
        if year:
            detail.year = year.group(1)

        duration = re.search(r'property="v:runtime"[^>]*content="([^"]+)"', block)
        if duration:
            detail.duration = duration.group(1)

    return detail
