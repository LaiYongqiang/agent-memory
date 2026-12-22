# Claude Messages 兼容镜像

用于验证只接受 `x-api-key` 的网关。镜像以发布提交 `765e78f4` 对应的多架构镜像为基础，
保留应用、OpenJiuwen 0.1.23 和启动命令，安装 Anthropic 0.125.0 和 distro 1.9.0。
这个独立构建不会更新常规发布镜像。更换基础版本时，需核对并更新 Dockerfile 中的摘要。

在仓库根目录运行以下命令。

```sh
docker buildx build --load -t agent-memory:claude-compat deploy/claude-compat
```

构建时会执行 pip 依赖检查，并在断网环境通过 AM 和 SDK 构造请求。在 HTTP 传输层检查
路径、唯一的 `x-api-key`、协议日期 `2023-06-01` 和附加业务头，同时检查请求不含
`Authorization`。该测试不会向真实网关发送数据。

部署时使用 `agent_core` 和 `Anthropic`。密钥只通过 `llm_api_key` 提供。
`llm_headers_env` 指向的 JSON 只放业务头。先在测试环境核对网关返回值。
本镜像同时改变鉴权方式和协议日期。若需要区分二者，请核对网关的请求记录。
