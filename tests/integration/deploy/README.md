# 部署基线用例

以下六个用例使用 `AM_SMOKE_CONFIG` 指定的 AM 配置，默认路径为 `/config/agent-memory.yaml`。
各组分别装配需要的组件，无需启动 HTTP 服务。只在授权的测试环境中设置对应开关。
常规 pytest 运行默认跳过这六项。单独执行检查脚本时会连接已配置的服务。

| 用例 | 覆盖范围 | 启用方式 |
|---|---|---|
| [claude_gateway_001](claude_gateway_smoke/README.md) | Claude 消息、附加请求头与固定回复 | `AM_RUN_CLAUDE_SMOKE=1` |
| [embedding_gateway_001](embedding_gateway_smoke/README.md) | HTTP JSON 映射与 768 维有效向量 | `AM_RUN_EMBEDDING_SMOKE=1` |
| [mariadb_smoke_001](mariadb_smoke/README.md) | 表结构、数据库类型与余弦距离，只读 | `AM_RUN_MARIADB_SMOKE=1` |
| [mariadb_smoke_002 至 004](mariadb_smoke/README.md) | KV 条件更新、全文替换、向量排序与会话隔离 | 另需 `AM_MARIADB_WRITE=1`，仅限独立测试库 |

在仓库根目录验证三项连接。此命令会发起两次模型调用，数据库仅做只读检查。

```sh
AM_RUN_CLAUDE_SMOKE=1 AM_RUN_EMBEDDING_SMOKE=1 AM_RUN_MARIADB_SMOKE=1 AM_MARIADB_WRITE=0 \
  python -m pytest -q tests/integration/deploy/*_smoke
```

仅在隔离测试库中将上面命令的 `AM_MARIADB_WRITE` 改为 `1`，即可覆盖六个用例。
结果摘要只包含检查项与状态。部署配置及凭据留在运行环境中。
