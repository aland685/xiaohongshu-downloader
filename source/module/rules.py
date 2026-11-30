from json import dumps, loads
from os import environ
from pathlib import Path
from re import compile
from re import error as RegexError
from typing import Any
from urllib.parse import urlsplit

from .static import VERSION_MAJOR, VERSION_MINOR, VOLUME

__all__ = ["RULES", "Rules"]

LOCALE = r"(?:/[A-Za-z]{2}(?:[-_][A-Za-z]{2})?)?"

# 内置规则：网络规则文件不可用时的兜底。
DEFAULT_RULES = {
    "schema": 1,
    "rules_version": 1,
    "min_app_version": "2.9.0",
    "max_app_version": "2.9.99",
    "updated_at": "",
    "impersonate": "chrome146",
    "links": {
        "link_xhs": (
            r"(?:https?://)?www\.xiaohongshu\.com" + LOCALE + r"/explore/\S+"
        ),
        "user": (
            r"(?:https?://)?www\.(?:xiaohongshu|rednote)\.com"
            + LOCALE
            + r"/user/profile/[a-z0-9]+/\S+"
        ),
        "share": (
            r"(?:https?://)?www\.(?:xiaohongshu|rednote)\.com"
            + LOCALE
            + r"/discovery/item/\S+"
        ),
        "short": (
            r"(?:https?://)?xhslink\.(?:com|cn)/[^\s\"<>\\^`{|}，。；！？、【】《》]+"
        ),
        "id": r"(?:explore|discovery/item|item|user/profile/[a-z0-9]+)/([^/?#\s]+)",
    },
    "headers": {
        "accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,"
            "image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"
        ),
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
    },
    "hosts": {
        "video": "https://sns-video-bd.xhscdn.com",
        "image": "https://sns-img-bd.xhscdn.com",
        "image_fixed": "https://ci.xiaohongshu.com",
        "short": "https://xhslink.com",
    },
    "paths": {
        "title": "title",
        "desc": "desc",
        "type": "type",
        "note_id": "noteId",
        "video_key": "video.consumer.originVideoKey",
        "video_stream": "video.media.stream",
        "image_list": "imageList",
        "image_file_id": "fileId",
        "image_url_default": "urlDefault",
        "image_url_pre": "urlPre",
        "image_live_stream": "stream",
        "nickname": "user.nickname",
        "nickname_alt": "user.nickName",
        "user_id": "user.userId",
        "tag_list": "tagList",
        "time": "time",
        "last_update_time": "lastUpdateTime",
        "interact_favorite": "interactInfo.collectedCount",
        "interact_comment": "interactInfo.commentCount",
        "interact_share": "interactInfo.shareCount",
        "interact_like": "interactInfo.likedCount",
    },
}

RULES_URL = environ.get(
    "XHS_RULES_URL",
    "https://github.com/aland685/xiaohongshu-downloader/"
    "releases/download/rules-latest/rules.json",
)

HOST_SUFFIXES = (
    ".xhscdn.com",
    ".xiaohongshu.com",
    ".rednote.com",
    ".xhslink.com",
    ".xhslink.cn",
)


def version_tuple(value: Any) -> tuple[int, int, int]:
    """把 2.9 / 2.9.1 / 2.9.1-c1 转成可比较的三段版本号。"""

    parts = str(value or "").split(".")
    numbers = []
    for part in parts[:3]:
        digits = ""
        for char in part:
            if char.isdigit():
                digits += char
            else:
                break
        numbers.append(int(digits) if digits else 0)
    while len(numbers) < 3:
        numbers.append(0)
    return tuple(numbers)  # type: ignore[return-value]


class Rules:
    MAX_SIZE = 100 * 1024
    LINK_KEYS = ("link_xhs", "user", "share", "short", "id")
    HOST_KEYS = ("video", "image", "image_fixed", "short")

    def __init__(self, root: Path = VOLUME):
        self.file = root.joinpath("rules.json")
        self.version = 0
        self.updated_at = ""
        self.source = "builtin"
        self.last_error = ""
        self.url = RULES_URL
        self.headers: dict[str, str] = {}
        self.hosts: dict[str, str] = {}
        self.paths: dict[str, str] = {}
        self.impersonate = "chrome146"
        self.patterns: dict[str, Any] = {}
        self.restore_builtin(save=False)

    def info(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "updated_at": self.updated_at,
            "source": self.source,
            "error": self.last_error,
            "url": self.url,
            "cache": str(self.file),
        }

    def load_cache(self) -> None:
        """加载上次校验通过的本地规则；失败时保留内置规则。"""

        if not self.file.is_file():
            return
        try:
            text = self.file.read_text(encoding="utf-8")
            self.apply(loads(text), source="cache", save=False)
        except Exception as error:
            self.last_error = str(error)
            self.source = "builtin"

    def restore_builtin(self, save: bool = True) -> None:
        self.apply(DEFAULT_RULES, source="builtin", save=False)
        self.last_error = ""
        if save:
            self.remove_cache()

    def remove_cache(self) -> None:
        if self.file.exists():
            self.file.unlink()

    def apply(
        self,
        data: dict[str, Any],
        source: str = "remote",
        save: bool = True,
    ) -> None:
        normalized = self.validate(data)
        self.version = normalized["rules_version"]
        self.updated_at = normalized.get("updated_at", "")
        self.source = source
        self.headers = normalized["headers"]
        self.hosts = normalized["hosts"]
        self.paths = normalized["paths"]
        self.impersonate = normalized["impersonate"]
        self.patterns = {
            key: compile(normalized["links"][key]) for key in self.LINK_KEYS
        }
        self.last_error = ""
        if save:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(
                dumps(normalized, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    def validate(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("规则文件必须是 JSON 对象")
        raw_size = len(dumps(data, ensure_ascii=False).encode("utf-8"))
        if raw_size > self.MAX_SIZE:
            raise ValueError("规则文件超过 100 KB")
        if data.get("schema") != 1:
            raise ValueError("不支持的规则 schema")
        try:
            version = int(data.get("rules_version", 0))
        except (TypeError, ValueError) as error:
            raise ValueError("rules_version 无效") from error
        if version <= 0:
            raise ValueError("rules_version 必须大于 0")

        current = (VERSION_MAJOR, VERSION_MINOR, 0)
        minimum = version_tuple(data.get("min_app_version", "0.0.0"))
        maximum = version_tuple(data.get("max_app_version", "999.999.999"))
        if not minimum <= current <= maximum:
            raise ValueError("规则适用的程序版本不匹配")

        links = data.get("links")
        if not isinstance(links, dict):
            raise ValueError("links 缺失")
        compiled_links = {}
        for key in self.LINK_KEYS:
            pattern = links.get(key)
            if not isinstance(pattern, str) or not pattern or len(pattern) > 500:
                raise ValueError(f"links.{key} 无效")
            try:
                compile(pattern)
            except RegexError as error:
                raise ValueError(f"links.{key} 正则无效：{error}") from error
            compiled_links[key] = pattern

        headers = data.get("headers", DEFAULT_RULES["headers"])
        if not isinstance(headers, dict):
            raise ValueError("headers 无效")
        normalized_headers = {}
        for key, value in list(headers.items())[:20]:
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError("headers 必须为字符串键值")
            if len(key) > 80 or len(value) > 1000:
                raise ValueError("headers 长度超限")
            normalized_headers[key] = value
        if not normalized_headers:
            raise ValueError("headers 不能为空")

        hosts = data.get("hosts", DEFAULT_RULES["hosts"])
        if not isinstance(hosts, dict):
            raise ValueError("hosts 无效")
        normalized_hosts = {}
        for key in self.HOST_KEYS:
            value = hosts.get(key, DEFAULT_RULES["hosts"][key])
            if not isinstance(value, str):
                raise ValueError(f"hosts.{key} 无效")
            parsed = urlsplit(value)
            hostname = (parsed.hostname or "").lower()
            if parsed.scheme != "https" or not hostname:
                raise ValueError(f"hosts.{key} 必须为 HTTPS 地址")
            if not any(
                hostname == suffix[1:] or hostname.endswith(suffix)
                for suffix in HOST_SUFFIXES
            ):
                raise ValueError(f"hosts.{key} 不在允许的域名范围内")
            normalized_hosts[key] = value.rstrip("/")

        paths = data.get("paths", DEFAULT_RULES["paths"])
        if not isinstance(paths, dict):
            raise ValueError("paths 无效")
        normalized_paths = {}
        for key, default in DEFAULT_RULES["paths"].items():
            value = paths.get(key, default)
            if not isinstance(value, str) or not value or len(value) > 200:
                raise ValueError(f"paths.{key} 无效")
            normalized_paths[key] = value

        impersonate = data.get("impersonate", DEFAULT_RULES["impersonate"])
        if not isinstance(impersonate, str) or len(impersonate) > 40:
            raise ValueError("impersonate 无效")

        return {
            "schema": 1,
            "rules_version": version,
            "min_app_version": str(data.get("min_app_version", "0.0.0")),
            "max_app_version": str(data.get("max_app_version", "999.999.999")),
            "updated_at": str(data.get("updated_at", "")),
            "impersonate": impersonate,
            "links": compiled_links,
            "headers": normalized_headers,
            "hosts": normalized_hosts,
            "paths": normalized_paths,
        }

    def path(self, key: str) -> str:
        return self.paths.get(key, DEFAULT_RULES["paths"].get(key, key))


RULES = Rules()
