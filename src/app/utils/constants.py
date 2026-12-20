"""全局常量：接口地址、请求头等。"""
from __future__ import annotations

APP_NAME = "豆瓣热映"
APP_ID = "douban-hot-movies"
ORG_NAME = "DoubanHotMovies"

# 豆瓣无公开 API，以下为网页端实际使用（2026-12 实测可用）的数据入口。
NOWPLAYING_URL = "https://movie.douban.com/cinema/nowplaying/{city_id}/"
DETAIL_API_URL = "https://m.douban.com/rexxar/api/v2/movie/{movie_id}"

# 城市列表内嵌在热映页 #cities-list 中，无需单独接口。
CITY_PAGE_URL = NOWPLAYING_URL  # 复用热映页解析城市

# 默认城市：上海
DEFAULT_CITY = {"id": "108296", "name": "上海"}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
}

# 豆瓣部分接口校验 Referer，缺失会被拦截
REFERER_MOVIE = "https://movie.douban.com/"
REFERER_MOBILE_SUBJECT = "https://m.douban.com/movie/subject/{movie_id}/"

REQUEST_TIMEOUT = 10  # 秒
MAX_RETRIES = 3
RETRY_BACKOFF = 1.5  # 退避基数（秒），第 n 次重试等待 n * RETRY_BACKOFF

# 海报下载：单张超时更短、重试更少，避免一张图卡住整个网格
POSTER_TIMEOUT = 8  # 秒
POSTER_RETRIES = 2

POSTER_WIDTH = 120
POSTER_HEIGHT = 180
