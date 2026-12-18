"""数据模型定义。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class City:
    """城市。"""

    id: str
    name: str
    uid: str = ""

    def __str__(self) -> str:  # 便于 QComboBox 显示
        return self.name


@dataclass
class Movie:
    """电影列表项（热映列表 / 搜索结果）。"""

    id: str
    title: str
    rating: float = 0.0  # 0 表示暂无评分
    rating_count: int = 0
    poster_url: str = ""
    url: str = ""
    year: str = ""
    duration: str = ""
    region: str = ""
    directors: list[str] = field(default_factory=list)
    actors: list[str] = field(default_factory=list)


@dataclass
class MovieDetail(Movie):
    """电影详情。"""

    intro: str = ""
    aka: str = ""
