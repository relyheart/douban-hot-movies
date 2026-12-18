"""轻量本地缓存：配置（记住城市）与海报磁盘缓存。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from .constants import APP_ID

_CONFIG_FILE = "config.json"
_POSTER_DIR = "posters"


def get_cache_dir() -> Path:
    """返回应用缓存目录（跨平台）。"""
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".cache"
    path = base / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    (path / _POSTER_DIR).mkdir(exist_ok=True)
    return path


def load_config() -> dict:
    file = get_cache_dir() / _CONFIG_FILE
    if not file.exists():
        return {}
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_config(**kwargs) -> None:
    """合并写入配置项。"""
    config = load_config()
    config.update(kwargs)
    file = get_cache_dir() / _CONFIG_FILE
    file.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def _poster_key(url: str) -> str:
    return hashlib.md5(url.encode("utf-8")).hexdigest()


def load_poster(url: str) -> bytes | None:
    file = get_cache_dir() / _POSTER_DIR / _poster_key(url)
    if file.exists():
        try:
            return file.read_bytes()
        except OSError:
            return None
    return None


def save_poster(url: str, data: bytes) -> None:
    file = get_cache_dir() / _POSTER_DIR / _poster_key(url)
    try:
        file.write_bytes(data)
    except OSError:
        pass  # 缓存失败不影响主流程
