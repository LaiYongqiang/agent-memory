# DBS 双架构镜像发布

在个人 fork 的 Actions 中选择 **Release DBS image → Run workflow**，工作流分支选默认分支 `dbs-mem2.0`。两个原生 Runner 都使用该工作流对应的完整提交 SHA，源码、Dockerfile、MariaDB 表结构和冒烟脚本来自同一份检出。

两个 Runner 分别构建 `linux/amd64` 和 `linux/arm64`，使用真实 MariaDB 和 BGE-M3 跑 DBS 端到端冒烟。通过的 OCI 镜像由发布作业分块推送到 Docker Hub，总标签为 `laiyongqiang/agent-memory-mariadb-all:<完整提交 SHA>`，两个单架构标签分别附加 `-amd64` 和 `-arm64`。作业会回读索引并核对两个已验证的镜像配置摘要，拉取命令与索引摘要在 Actions 的 Summary 中。

发布作业使用 `dbs-dockerhub` 环境的 `DOCKERHUB_TOKEN`。请为 `laiyongqiang` 账号配置有 Docker Hub Read & Write 权限的访问令牌。发布失败时可重试失败的作业，它会继续使用本次运行通过验证且尚未过期的产物。

正式出包时可选填 `release_tag`，例如 `dbs-20261221.1`。留空时沿用提交 SHA 标签。填写后，流水线把同一个双架构镜像索引加上版本标签，并回读确认版本标签与 SHA 标签的摘要一致。SHA 及其架构后缀留给流水线自动生成。

只跑构建和冒烟时，取消勾选 **Publish to Docker Hub after both smoke jobs pass**。两个架构的已验收 OCI 镜像可在该次运行的 Artifacts 中下载。

## Claude 运行依赖

镜像安装 `agent` 可选依赖和 Anthropic SDK。构建时执行 `pip check` 并直接导入 Messages 客户端，缺包或接口不兼容会中止构建。这两项检查无需凭据，也不调用模型。

使用 Claude 时将 `memory_api.llm.default.target` 设置为 `agent_core`，将该实例的 `params.client_provider` 设置为 `Anthropic`。配置好网关后按[Claude 连接用例](../../tests/integration/deploy/claude_gateway_smoke/README.md)验证请求头和实际回复。
