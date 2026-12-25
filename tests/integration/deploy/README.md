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

## 镜像发布前检查

在镜像部署目录启动 Compose 服务后执行 `bash deploy.sh smoke`。发布流水线在上传镜像产物前自动执行此命令。任一用例失败都会返回非零状态，阻止上传和发布。

- 脚本从运行中的容器取得实际镜像 ID，使用隔离网络和一次性 MariaDB 实例执行四个存储用例。仅为该实例将向量表设为 768 维。结束时删除临时容器。
- 两个模型用例通过本机 HTTPS 服务验证实际客户端、附加请求头、请求映射和响应解析，日志标注 `local HTTPS`。这一步无需网关凭据。镜像需已包含 Claude 运行依赖。
- 原有 1024 维 BGE-M3 验证、重启和持久化检查继续执行。

## 可选的真实环境检查

需要验证真实网关时，在已获授权的测试环境中为运行中的 AM 容器挂载专用的 768 维配置并注入所需变量。以下命令中的路径是容器内路径。此模式只执行指定基线，不重启容器。

```sh
AM_SMOKE_CONFIG=/config/test.yaml bash deploy.sh smoke --live
```

默认执行数据库只读检查和两次真实模型请求。仅在配置指向隔离测试库时增加 `AM_MARIADB_WRITE=1`，即可执行全部六项。脚本从检出目录传入检查代码，镜像内无需安装 pytest。
