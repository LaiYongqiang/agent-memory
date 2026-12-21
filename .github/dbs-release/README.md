# DBS 双架构镜像发布

在个人 fork 的 Actions 中选择 **Release DBS image → Run workflow**，工作流分支选默认分支 `mem2.0`。工作流启动时解析 `dbs-mem2.0` 的完整提交 SHA，然后将同一个提交交给两个原生 Runner。

两个 Runner 分别构建 `linux/amd64` 和 `linux/arm64`，使用真实 MariaDB 和 BGE-M3 跑 DBS 端到端冒烟。通过的 OCI 镜像由发布作业分块推送到 Docker Hub，总标签为 `laiyongqiang/agent-memory-mariadb-all:<完整提交 SHA>`，两个单架构标签分别附加 `-amd64` 和 `-arm64`。作业会回读索引并核对两个已验证的镜像配置摘要，拉取命令与索引摘要在 Actions 的 Summary 中。

发布作业使用 `dbs-dockerhub` 环境的 `DOCKERHUB_TOKEN`。请为 `laiyongqiang` 账号配置有 Docker Hub Read & Write 权限的访问令牌。发布失败时可重试失败的作业，它会继续使用本次运行通过验证且尚未过期的产物。

构建和冒烟脚本来自旧 DBS 交付提交 `2f59f822ddccdbebe24be50385485aa7b88a493e` 的 `deploy/dbs`，随这份工作流保存在 GitHub。工作流使用 `dbs-mem2.0` 中的应用源码和 MariaDB 表结构脚本。
