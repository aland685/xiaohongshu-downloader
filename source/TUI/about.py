from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, Link

from ..module import (
    INFO,
    MASTER,
    PROJECT,
    PROMPT,
    REPOSITORY,
)
from ..translation import _

__all__ = ["About"]


class About(Screen):
    BINDINGS = [
        Binding(key="Q", action="quit", description=_("退出程序")),
        Binding(key="U", action="update", description=_("检查更新")),
        Binding(key="B", action="back", description=_("返回首页")),
    ]

    def __init__(
        self,
    ):
        super().__init__()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Label(
            Text(PROJECT, style=MASTER),
            classes="prompt",
        )
        yield Label(
            Text(
                _(
                    "小红书作品下载工具，基于 XHS-Downloader 修改，遵循 GNU General Public License v3.0。"
                ),
                style=INFO,
            ),
            classes="prompt",
        )
        yield Label(
            Text(_("开源协议：GNU General Public License v3.0"), style=PROMPT),
            classes="prompt",
        )
        yield Link(
            _("项目源码：") + REPOSITORY,
            url=REPOSITORY,
            tooltip=_("点击访问"),
        )
        yield Footer()

    def on_mount(self) -> None:
        self.title = PROJECT

    async def action_quit(self) -> None:
        await self.app.action_quit()

    async def action_back(self) -> None:
        await self.app.action_back()

    async def action_update(self):
        await self.app.run_action("update")
