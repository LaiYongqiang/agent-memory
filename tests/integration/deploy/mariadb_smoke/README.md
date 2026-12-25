# MariaDB 存储冒烟

使用已注册 MariaDB KV、全文和向量存储的 AM 版本，需要 PyMySQL 和部署使用的分词器。默认读取 `/config/agent-memory.yaml`，可用 `AM_SMOKE_CONFIG` 指向其他部署文件。三个存储的 `default.target` 都须为 `mariadb`，各自的 `params.dsn` 从部署环境注入，可以分库。维度为 768，使用 COSINE。不会调用外部模型。

## 只读检查

在仓库根目录运行。未设 `AM_RUN_MARIADB_SMOKE=1` 时全部跳过。只开启此开关时仅执行 001，可使用只读账号。

```sh
AM_RUN_MARIADB_SMOKE=1 python -m pytest -q tests/integration/deploy/mariadb_smoke
```

001 禁止自动建库建表，调用 AM 三类存储的健康检查，校验预建表、数据库类型及向量函数。使用两条非单位正交向量，检查长度为 3072 字节，自身余弦距离接近 0，正交余弦距离接近 1。

## 可选读写

仅在独立测试库中启用。以下命令包含 001 和 3 个读写用例。

```sh
AM_RUN_MARIADB_SMOKE=1 AM_MARIADB_WRITE=1 python -m pytest -q tests/integration/deploy/mariadb_smoke
```

| 编号 | 覆盖范围 | 通过标准 |
|---|---|---|
| 002 | KV | 键区分大小写，正确旧值可更新，过期旧值不能覆盖 |
| 003 | 全文 | 替换关键词后新词命中原 ID，旧词退出 |
| 004 | 向量 | 两个随机会话相互隔离，更新及删除后排名符合预期 |

读写仅使用合成数据和新生成的随机会话。每项在退出时按本轮会话及键或 ID 删除，并回读验证。强制终止进程或数据库失联可能中断清理，请在隔离测试库核查 `am-smoke` 测试范围，勿对业务表执行整表清理。

## Pod 单独执行

未安装 pytest 时只需复制 `check_mariadb.py` 到可导入 AM 的环境。第一行只读，后三行会向测试库写入数据，可按需单独执行。

```sh
python -B check_mariadb.py
AM_MARIADB_WRITE=1 python -B check_mariadb.py kv
AM_MARIADB_WRITE=1 python -B check_mariadb.py fulltext
AM_MARIADB_WRITE=1 python -B check_mariadb.py vector
```

输出 `PASS MariaDB` 和对应检查名且退出码为零表示通过。
