from asyncio import CancelledError
from contextlib import suppress
from shutil import move
from sqlite3 import connect as sqlite_connect
from typing import TYPE_CHECKING

from aiosqlite import connect

if TYPE_CHECKING:
    from ..module import Manager

__all__ = ["IDRecorder", "DataRecorder", "MapRecorder"]


class IDRecorder:
    STATUS = {"success", "failed", "skipped"}
    COLUMNS = (
        ("TITLE", "TEXT"),
        ("URL", "TEXT"),
        ("STATUS", "TEXT DEFAULT 'success'"),
        ("UPDATED_AT", "TEXT"),
        ("TITLE_STATUS", "TEXT"),
        ("TITLE_ATTEMPT_AT", "TEXT"),
    )

    def __init__(self, manager: "Manager"):
        self.name = "ExploreID.db"
        self.file = manager.root.joinpath(self.name)
        self.folder = manager.folder
        self.changed = False
        self.switch = manager.download_record
        self.database = None
        self.cursor = None

    async def _connect_database(self):
        self.database = await connect(self.file)
        self.cursor = await self.database.cursor()
        await self.database.execute(
            "CREATE TABLE IF NOT EXISTS explore_id (ID TEXT PRIMARY KEY);"
        )
        await self._migrate_columns()
        await self.database.execute(
            "UPDATE explore_id SET STATUS='success' WHERE STATUS IS NULL OR STATUS='';"
        )
        await self.database.execute(
            "UPDATE explore_id SET TITLE_STATUS = CASE "
            "WHEN TITLE IS NOT NULL AND TITLE != '' THEN 'ok' ELSE 'pending' END "
            "WHERE TITLE_STATUS IS NULL OR TITLE_STATUS = '';"
        )
        await self.database.commit()
        await self._backfill_from_data()

    async def _migrate_columns(self) -> None:
        """为旧版仅保存作品 ID 的数据库补充标题、地址和状态字段。"""

        async with self.database.execute("PRAGMA table_info(explore_id)") as cursor:
            columns = {row[1] for row in await cursor.fetchall()}
        for name, definition in self.COLUMNS:
            if name not in columns:
                await self.database.execute(
                    f"ALTER TABLE explore_id ADD COLUMN {name} {definition};"
                )

    async def _backfill_from_data(self) -> None:
        """尝试从 ExploreData.db 回填旧记录的标题和原始作品地址。"""

        source = self.folder.joinpath("ExploreData.db")
        if not source.is_file():
            return
        try:
            with sqlite_connect(source) as connection:
                rows = connection.execute(
                    "SELECT 作品ID, 作品标题, 作品链接 FROM explore_data"
                ).fetchall()
        except Exception:
            return
        if not rows:
            return
        async with self.database.execute(
            "SELECT COUNT(*) FROM explore_id WHERE TITLE IS NULL OR TITLE='' "
            "OR URL IS NULL OR URL='';"
        ) as cursor:
            if not (count := await cursor.fetchone()) or not count[0]:
                return
        await self.database.executemany(
            """UPDATE explore_id SET
                 TITLE = CASE WHEN TITLE IS NULL OR TITLE='' THEN ? ELSE TITLE END,
                 URL = CASE WHEN URL IS NULL OR URL='' THEN ? ELSE URL END
               WHERE ID = ?;""",
            [(title, url, id_) for id_, title, url in rows],
        )
        await self.database.execute(
            "UPDATE explore_id SET TITLE_STATUS='ok' "
            "WHERE TITLE IS NOT NULL AND TITLE != '';"
        )
        await self.database.commit()

    async def select(self, id_: str):
        if self.switch:
            await self.cursor.execute(
                "SELECT ID FROM explore_id WHERE ID=? AND STATUS='success';",
                (id_,),
            )
            return await self.cursor.fetchone()

    async def get(self, id_: str):
        """按作品 ID 读取记录（包含失败和跳过），用于任务队列预填标题。"""

        if not self.switch:
            return None
        async with self.database.execute(
            "SELECT ID, TITLE, URL, STATUS, UPDATED_AT, TITLE_STATUS, TITLE_ATTEMPT_AT "
            "FROM explore_id WHERE ID=?;",
            (id_,),
        ) as cursor:
            return await cursor.fetchone()

    async def add(
        self,
        id_: str,
        title: str = None,
        url: str = None,
        status: str = "success",
        *args,
        **kwargs,
    ) -> None:
        if not self.switch or not id_:
            return
        status = status if status in self.STATUS else "success"
        # 成功状态不可被之后的失败/跳过覆盖；失败后重试成功则升级为成功。
        await self.database.execute(
            """INSERT INTO explore_id (
                    ID, TITLE, URL, STATUS, UPDATED_AT, TITLE_STATUS
               )
               VALUES (?, ?, ?, ?, datetime('now', 'localtime'), ?)
               ON CONFLICT(ID) DO UPDATE SET
                 TITLE = COALESCE(NULLIF(excluded.TITLE, ''), explore_id.TITLE),
                 URL = COALESCE(NULLIF(excluded.URL, ''), explore_id.URL),
                 STATUS = CASE
                   WHEN explore_id.STATUS='success' THEN 'success'
                   WHEN excluded.STATUS='success' THEN 'success'
                   ELSE excluded.STATUS
                 END,
                 UPDATED_AT = excluded.UPDATED_AT,
                 TITLE_STATUS = CASE
                   WHEN excluded.TITLE IS NOT NULL AND excluded.TITLE != '' THEN 'ok'
                   WHEN explore_id.TITLE_STATUS IS NOT NULL
                        AND explore_id.TITLE_STATUS != '' THEN explore_id.TITLE_STATUS
                   ELSE 'pending'
                 END;""",
            (
                id_,
                title,
                url,
                status,
                "ok" if title else "pending",
            ),
        )
        await self.database.commit()

    async def set_title(
        self,
        id_: str,
        title: str | None,
        url: str | None = None,
        status: str = "failed",
    ) -> None:
        """更新历史记录的标题和标题解析状态。"""

        if not self.switch or not id_:
            return
        title_status = "ok" if title else status
        await self.database.execute(
            """UPDATE explore_id SET
                 TITLE = COALESCE(NULLIF(?, ''), TITLE),
                 URL = COALESCE(NULLIF(?, ''), URL),
                 TITLE_STATUS = ?,
                 TITLE_ATTEMPT_AT = datetime('now', 'localtime')
               WHERE ID = ?;""",
            (title or "", url or "", title_status, id_),
        )
        await self.database.commit()

    async def pending_titles(self, limit: int = 20) -> list[tuple]:
        """返回标题为空且近期未失败过的记录，用于后台补全标题。"""

        if not self.switch:
            return []
        limit = max(1, min(int(limit), 100))
        statement = """SELECT ID, URL FROM explore_id
            WHERE (TITLE IS NULL OR TITLE = '')
              AND (
                TITLE_STATUS IS NULL
                OR TITLE_STATUS != 'failed'
                OR TITLE_ATTEMPT_AT IS NULL
                OR TITLE_ATTEMPT_AT < datetime('now', 'localtime', '-1 day')
              )
            ORDER BY CASE STATUS WHEN 'success' THEN 0 ELSE 1 END, rowid DESC
            LIMIT ?;"""
        async with self.database.execute(statement, (limit,)) as cursor:
            return list(await cursor.fetchall())


    async def __delete(self, id_: str) -> None:
        if id_:
            await self.database.execute("DELETE FROM explore_id WHERE ID=?", (id_,))
            await self.database.commit()

    async def delete(self, ids: list[str]):
        if self.switch:
            [await self.__delete(i) for i in ids]

    async def all(self):
        if self.switch:
            await self.cursor.execute("SELECT ID FROM explore_id")
            return [i[0] for i in await self.cursor.fetchall()]

    async def count(self, query: str = "") -> int:
        if not self.switch:
            return 0
        statement = "SELECT COUNT(*) FROM explore_id"
        parameters = ()
        if query:
            statement += (
                " WHERE INSTR(LOWER(ID), LOWER(?)) > 0"
                " OR INSTR(LOWER(COALESCE(TITLE, '')), LOWER(?)) > 0"
            )
            parameters = (query, query)
        async with self.database.execute(statement, parameters) as cursor:
            row = await cursor.fetchone()
        return int(row[0]) if row else 0

    async def page(
        self,
        query: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> list[tuple]:
        if not self.switch:
            return []
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        statement = (
            "SELECT ID, TITLE, URL, STATUS, UPDATED_AT, TITLE_STATUS, TITLE_ATTEMPT_AT "
            "FROM explore_id"
        )
        parameters: tuple = ()
        if query:
            statement += (
                " WHERE INSTR(LOWER(ID), LOWER(?)) > 0"
                " OR INSTR(LOWER(COALESCE(TITLE, '')), LOWER(?)) > 0"
            )
            parameters = (query, query)
        statement += " ORDER BY rowid DESC LIMIT ? OFFSET ?"
        async with self.database.execute(
            statement,
            (*parameters, limit, offset),
        ) as cursor:
            return list(await cursor.fetchall())

    async def clear(self) -> int:
        if not self.switch:
            return 0
        count = await self.count()
        await self.database.execute("DELETE FROM explore_id")
        await self.database.commit()
        return count

    async def __aenter__(self):
        self.compatible()
        await self._connect_database()
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        with suppress(CancelledError):
            await self.cursor.close()
        await self.database.close()

    def compatible(
        self,
    ):
        if (
            not self.changed
            and (old := self.file.parent.parent.joinpath(self.name)).exists()
            and not self.file.exists()
        ):
            move(old, self.file)


class DataRecorder(IDRecorder):
    DATA_TABLE = (
        ("采集时间", "TEXT"),
        ("作品ID", "TEXT PRIMARY KEY"),
        ("作品类型", "TEXT"),
        ("作品标题", "TEXT"),
        ("作品描述", "TEXT"),
        ("作品标签", "TEXT"),
        ("发布时间", "TEXT"),
        ("最后更新时间", "TEXT"),
        ("收藏数量", "TEXT"),
        ("评论数量", "TEXT"),
        ("分享数量", "TEXT"),
        ("点赞数量", "TEXT"),
        ("作者昵称", "TEXT"),
        ("作者ID", "TEXT"),
        ("作者链接", "TEXT"),
        ("作品链接", "TEXT"),
        ("下载地址", "TEXT"),
        ("动图地址", "TEXT"),
    )

    def __init__(self, manager: "Manager"):
        super().__init__(manager)
        self.name = "ExploreData.db"
        self.file = manager.folder.joinpath(self.name)
        self.changed = True
        self.switch = manager.record_data

    async def _connect_database(self):
        self.database = await connect(self.file)
        self.cursor = await self.database.cursor()
        await self.database.execute(f"""CREATE TABLE IF NOT EXISTS explore_data (
        {",".join(" ".join(i) for i in self.DATA_TABLE)}
        );""")
        await self.database.commit()

    async def select(self, id_: str):
        pass

    async def add(self, **kwargs) -> None:
        if self.switch:
            await self.database.execute(
                f"""REPLACE INTO explore_data (
        {", ".join(i[0] for i in self.DATA_TABLE)}
        ) VALUES (
        {", ".join("?" for _ in kwargs)}
        );""",
                self.__generate_values(kwargs),
            )
            await self.database.commit()

    async def __delete(self, id_: str) -> None:
        pass

    async def delete(self, ids: list | tuple):
        pass

    async def all(self):
        pass

    def __generate_values(self, data: dict) -> tuple:
        return tuple(data[i] for i, _ in self.DATA_TABLE)


class MapRecorder(IDRecorder):
    def __init__(self, manager: "Manager"):
        super().__init__(manager)
        self.name = "MappingData.db"
        self.file = manager.root.joinpath(self.name)
        self.switch = manager.author_archive

    async def _connect_database(self):
        self.database = await connect(self.file)
        self.cursor = await self.database.cursor()
        await self.database.execute(
            "CREATE TABLE IF NOT EXISTS mapping_data ("
            "ID TEXT PRIMARY KEY,"
            "NAME TEXT NOT NULL"
            ");"
        )
        await self.database.commit()

    async def select(self, id_: str):
        if self.switch:
            await self.cursor.execute(
                "SELECT NAME FROM mapping_data WHERE ID=?", (id_,)
            )
            return await self.cursor.fetchone()

    async def add(self, id_: str, name: str, *args, **kwargs) -> None:
        if self.switch:
            await self.database.execute(
                "REPLACE INTO mapping_data VALUES (?, ?);",
                (
                    id_,
                    name,
                ),
            )
            await self.database.commit()

    async def __delete(self, id_: str) -> None:
        pass

    async def delete(self, ids: list[str]):
        pass

    async def all(self):
        if self.switch:
            await self.cursor.execute("SELECT ID, NAME FROM mapping_data")
            return await self.cursor.fetchall()
