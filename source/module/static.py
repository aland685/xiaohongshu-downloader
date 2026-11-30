import os
import shutil
import sys
from pathlib import Path

VERSION_MAJOR = 2
VERSION_MINOR = 9
VERSION_PATCH = 1
VERSION_BETA = False
__VERSION__ = (
    f"{VERSION_MAJOR}.{VERSION_MINOR}.{VERSION_PATCH}"
    f"{'-beta' if VERSION_BETA else ''}"
)
FROZEN = bool(getattr(sys, "frozen", False))
APP_ROOT: Path = (
    Path(sys.executable).resolve().parent
    if FROZEN
    else Path(__file__).resolve().parent.parent.parent
)
ROOT: Path = APP_ROOT
APP_NAME = "小红书下载器"


def _data_root() -> Path:
    """安装版使用用户数据目录，便携版继续使用 exe 旁的 Volume。"""

    override = os.environ.get("XHS_DATA_DIR")
    if override:
        return Path(override)
    if not FROZEN or APP_ROOT.joinpath("portable.flag").exists():
        return APP_ROOT.joinpath("Volume")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or (
            Path.home().joinpath("AppData", "Local")
        )
    elif sys.platform == "darwin":
        base = Path.home().joinpath("Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home().joinpath(
            ".local", "share"
        )
    return Path(base).joinpath(APP_NAME)


DATA_ROOT: Path = _data_root()
VOLUME: Path = DATA_ROOT
VOLUME.mkdir(parents=True, exist_ok=True)


def _migrate_legacy_volume() -> None:
    old = APP_ROOT.joinpath("Volume")
    if old == VOLUME or not old.is_dir():
        return
    for name in ("settings.json", "ExploreID.db", "MappingData.db", "rules.json"):
        source = old.joinpath(name)
        target = VOLUME.joinpath(name)
        if source.is_file() and not target.exists():
            try:
                shutil.copy2(source, target)
            except OSError:
                pass


_migrate_legacy_volume()

PROJECT = f"{APP_NAME} V{__VERSION__}"

REPOSITORY = "https://github.com/aland685/xiaohongshu-downloader"
LICENCE = "GNU General Public License v3.0"
RELEASES = os.environ.get(
    "XHS_RELEASES_URL",
    "https://github.com/aland685/xiaohongshu-downloader/releases/latest",
)

USERSCRIPT = "https://raw.githubusercontent.com/JoeanAmier/XHS-Downloader/master/static/XHS-Downloader.js"

IMPERSONATE = "chrome146"

HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
}

MASTER = "#fff200"
PROMPT = "turquoise2"
GENERAL = "bright_white"
PROGRESS = "bright_magenta"
ERROR = "bright_red"
WARNING = "bright_yellow"
INFO = "bright_green"

FILE_SIGNATURES: tuple[
    tuple[
        int,
        bytes,
        str,
    ],
    ...,
] = (
    # 分别为偏移量(字节)、十六进制签名、后缀
    # 参考：https://en.wikipedia.org/wiki/List_of_file_signatures
    # 参考：https://www.garykessler.net/library/file_sigs.html
    (0, b"\xff\xd8\xff", "jpeg"),
    (0, b"\x89\x50\x4e\x47\x0d\x0a\x1a\x0a", "png"),
    (4, b"\x66\x74\x79\x70\x61\x76\x69\x66", "avif"),
    (4, b"\x66\x74\x79\x70\x68\x65\x69\x63", "heic"),
    (8, b"\x57\x45\x42\x50", "webp"),
    (4, b"\x66\x74\x79\x70\x4d\x53\x4e\x56", "mp4"),
    (4, b"\x66\x74\x79\x70\x69\x73\x6f\x6d", "mp4"),
    (4, b"\x66\x74\x79\x70\x6d\x70\x34\x32", "m4v"),
    (4, b"\x66\x74\x79\x70\x71\x74\x20\x20", "mov"),
    (0, b"\x1a\x45\xdf\xa3", "mkv"),
    (0, b"\x00\x00\x01\xb3", "mpg"),
    (0, b"\x00\x00\x01\xba", "mpg"),
    (0, b"\x46\x4c\x56\x01", "flv"),
    (8, b"\x41\x56\x49\x20", "avi"),
)
FILE_SIGNATURES_LENGTH = max(
    offset + len(signature) for offset, signature, _ in FILE_SIGNATURES
)

MAX_WORKERS: int = 4

if __name__ == "__main__":
    print(__VERSION__)
