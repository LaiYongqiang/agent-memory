"""Opt-in AM MariaDB smoke tests.

Run in a deployment verification job with AM_RUN_MARIADB_SMOKE=1 for read-only
checks. Set AM_MARIADB_WRITE=1 as well only for an isolated test database.
See README.md for the commands and required deployment configuration.
"""

import os

import pytest

from .check_mariadb import run

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("AM_RUN_MARIADB_SMOKE") != "1", reason="Set AM_RUN_MARIADB_SMOKE=1"
    ),
]
writes = pytest.mark.skipif(
    os.getenv("AM_MARIADB_WRITE") != "1",
    reason="Set AM_MARIADB_WRITE=1 for an isolated test database",
)


def check(name):
    result = run(name)
    if result is not True:
        pytest.fail(f"MariaDB {name}: {result}", pytrace=False)


def test_mariadb_smoke_001():
    """@CaseID: mariadb_smoke_001
    @Level: Level0
    @Description: 使用部署配置检查 MariaDB 三类存储。
    @Step: 禁止建表，检查三个端口、版本、768 维向量和余弦距离。
    @Result: 预建表满足 AM 约束，向量长度 3072 字节，自身距离为 0，正交距离为 1。
    """
    check("read")


@writes
def test_mariadb_smoke_002():
    """@CaseID: mariadb_smoke_002
    @Level: Level1
    @Description: 验证 KV 条件更新。
    @Step: 在独立会话中创建大小写不同的键，执行正确和过期两次条件更新。
    @Result: 旧版本更新被拒绝，两个键相互隔离，最终清理完成。
    """
    check("kv")


@writes
def test_mariadb_smoke_003():
    """@CaseID: mariadb_smoke_003
    @Level: Level1
    @Description: 验证全文索引。
    @Step: 插入测试文档后替换关键词。
    @Result: 新词命中原 ID，旧词退出，删除后点查为空。
    """
    check("fulltext")


@writes
def test_mariadb_smoke_004():
    """@CaseID: mariadb_smoke_004
    @Level: Level1
    @Description: 验证 768 维向量的排序与会话隔离。
    @Step: 使用合成向量验证插入、排序、更新、删除和另一个会话的召回。
    @Result: 初始前两名为 A、B，更新 A 后为 B、C，删除 B 后为 C、A。
             另一会话只命中 X，清理后点查为空。
    """
    check("vector")
