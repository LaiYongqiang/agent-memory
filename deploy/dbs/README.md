# DBS 双架构镜像发布

在个人 fork 的 Actions 中选择 **Release DBS image → Run workflow**，工作流分支选默认分支 `dbs-mem2.0`。两个原生 Runner 都使用该工作流对应的完整提交 SHA，源码、Dockerfile、MariaDB 表结构和冒烟脚本来自同一份检出。

两个 Runner 分别构建 `linux/amd64` 和 `linux/arm64`，使用真实 MariaDB 和 BGE-M3 跑 DBS 端到端冒烟。通过的 OCI 镜像由发布作业分块推送到 Docker Hub，总标签为 `laiyongqiang/agent-memory-mariadb-all:<完整提交 SHA>`，两个单架构标签分别附加 `-amd64` 和 `-arm64`。作业会回读索引并核对两个已验证的镜像配置摘要，拉取命令与索引摘要在 Actions 的 Summary 中。

发布作业使用 `dbs-dockerhub` 环境的 `DOCKERHUB_TOKEN`。请为 `laiyongqiang` 账号配置有 Docker Hub Read & Write 权限的访问令牌。发布失败时可重试失败的作业，它会继续使用本次运行通过验证且尚未过期的产物。

正式出包时可选填 `release_tag`，例如 `dbs-20261221.1`。留空时沿用提交 SHA 标签。填写后，流水线把同一个双架构镜像索引加上版本标签，并回读确认版本标签与 SHA 标签的摘要一致。SHA 及其架构后缀留给流水线自动生成。

只跑构建和冒烟时，取消勾选 **Publish to Docker Hub after both smoke jobs pass**。两个架构的已验收 OCI 镜像可在该次运行的 Artifacts 中下载。

## Claude 运行依赖

镜像安装 `agent` 可选依赖和 Anthropic SDK。构建时执行 `pip check` 并直接导入 Messages 客户端，缺包或接口不兼容会中止构建。这两项检查无需凭据，也不调用模型。

使用 Claude 时将 `memory_api.llm.default.target` 设置为 `agent_core`，将该实例的 `params.client_provider` 设置为 `Anthropic`。配置好网关后按[Claude 连接用例](../../tests/integration/deploy/claude_gateway_smoke/README.md)验证请求头和实际回复。

## Swarm 企业鉴权

镜像沿用 `/app/agent-memory/docker/jiuwenswarm-ee/start.sh`。启动方式由部署环境选择。

| 模式 | 环境变量 | 配置 |
| --- | --- | --- |
| 标准 DBS HTTP | 两个开关留空或设为 `false` | `/config/agent-memory.yaml` |
| AgentServer 共享密钥鉴权 | `JIUWEN_MEMORY_EE_INTERNAL=true` | [上游企业版配置](../../docker/jiuwenswarm-ee/config.example.yml)或挂载的 `trusted` 配置 |
| 旧租户签发 | `JIUWEN_MEMORY_ISSUE_TENANT_KEYS=true` | 下方的旧版挂载要求 |

两个 Swarm 开关互斥。使用上游企业入口时，通过部署 Secret 向 AgentServer 和 Agent Memory 注入相同的 `JIUWEN_MEMORY_API_KEY`，挂载对运行用户可写的 `/app/agent-memory/data`。如果挂载 `/tmp/agent-memory-config.yml`，非空覆盖文件必须选择 `trusted` 鉴权。未挂载或挂载空文件时使用上游本地存储、`echo` 和 64 维 `hashing` 的离线配置。目录等非普通文件会中止启动。网络和身份头约定沿用[上游企业版部署说明](../../docker/jiuwenswarm-ee/README.md#内网部署)。

在仓库根目录运行 `bash deploy/dbs/swarm-internal/smoke.sh IMAGE` 可验证新用户首次请求、Bot 和用户隔离、容器正常停止与重启复用，以及拒绝缺少密钥、同时开启两种模式和配置误挂载为目录的容器。

## 旧租户签发兼容

复用已部署的单副本企业版服务时，保留原有运行 UID、卷和挂载权限，设置 `JIUWEN_MEMORY_ISSUE_TENANT_KEYS=true`。准备以下三处挂载后再启动。

| 容器路径 | 内容 |
| --- | --- |
| `/tmp/agent-memory-config.yml` | 只读的完整企业版配置，使用 `api_key` 鉴权和 `memory` 密钥库 |
| `/app/agent-memory/data` | 原有可写数据卷 |
| `/run/memory-keys` | 原有可写密钥卷，保留 `registry`、`tenants` 和 `issuer` |

配置缺失或密钥目录不可写时启动失败。此模式沿用企业版签发和恢复逻辑，数据后端由挂载的配置决定。变更镜像不会迁移存储，也不会自动修改 Runtime 或 AgentServer 挂载。请先在测试卷上验证首次签发、重启复用和跨会话检索。切换时确认旧实例已停止，避免两台实例同时写一份密钥卷。

在仓库根目录运行 `bash deploy/dbs/swarm-compat/smoke.sh IMAGE`，使用混合镜像和一次性卷验证企业版启动。脚本使用离线数据配置，覆盖并发签发、租户隔离、跨会话检索、收到 SIGTERM 后重启复用，以及配置缺失时拒绝启动。数据库和模型连接另行通过部署冒烟用例验证。
