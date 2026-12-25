# Claude 网关连接冒烟

使用部署中的 AM 客户端发送一条合成提示。运行环境需要已安装支持 Anthropic Messages 的 agent-core 和 Anthropic SDK。
默认读取 `/config/agent-memory.yaml`，可通过 `AM_SMOKE_CONFIG` 选择已挂载的配置文件。

- `memory_api.llm.default.target` 设为 `agent_core`，`params.client_provider` 为 `Anthropic`（默认值）。
- 在实例参数或 `globals` 中提供 `llm_base_url`（HTTPS）、`llm_model` 和 `llm_api_key`。
- `params.llm_headers_env` 指向环境变量名。该变量应为非空 JSON 对象，包含测试网关要求的附加请求头。认证由客户端处理，附加头禁止包含 `Authorization` 或 `X-Api-Key`。
- 运行时沿用已配置的超时和证书策略。详见[模型配置](../../../../docs/features/common/F14-agent-core-llm.md)和[附加请求头](../../../../docs/features/common/F15-llm-gateway-headers.md)。

在仓库根目录显式启用。未设置开关时 pytest 跳过此用例。

```sh
AM_RUN_CLAUDE_SMOKE=1 python -m pytest -q tests/integration/deploy/claude_gateway_smoke
```

未安装 pytest 的 Pod 可只复制 `check_claude.py`，在能导入 AM 的目录执行以下命令。直接运行会发送请求。

```sh
python -B check_claude.py
```

仅发送合成短提示。收到完整的 `AM_OK` 并关闭客户端后输出 `PASS Claude AM_OK`。若返回 401，核对凭据有效期和自定义头。若返回其他文本，检查网关响应或模型是否遵循提示。退出码非零表示未通过。无需数据库，脚本不更改证书策略。
