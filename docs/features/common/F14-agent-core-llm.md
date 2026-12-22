# F14 — 通过 agent-core 接入 Anthropic Messages

## 元信息

| 项 | 值 |
|---|---|
| 日期 | 2026-12-15 |
| 影响范围 | 公共 LLM、配置和出站清单 |
| 测试基线 | tests/unit/common/test_agent_core_llm.py、tests/integration/construction/test_agent_core_messages.py |
| Refs | [#454](https://gitcode.com/openJiuwen/agent-memory/issues/454) |

## 背景

部分模型服务只接收 Anthropic Messages。使用这类服务的部署需要通过相同的文本模型接口完成提取、演进、检索和探活。已经使用 openJiuwen 的宿主还希望两边沿用同一套消息协议。

## 方案与用法

复用现有可选依赖 `pip install -e ".[agent]"`。运行环境需要含 `AnthropicModelClient` 的 agent-core 和兼容的 Anthropic SDK。未选择新入口时，无需安装 Core。下例用于已有的 AM 配置，环境变量由部署方注入。

```yaml
memory_api:
  globals:
    llm_model: ${MODEL_ID}
    llm_api_key: ${MODEL_API_KEY}
    llm_base_url: ${MODEL_BASE_URL}
    llm_max_tokens: 4096
    llm_timeout: 300
    llm_max_retries: 0
  llm:
    default:
      target: agent_core
      params:
        client_provider: Anthropic
```

模型 ID 必须与网关提供的模型一致。可将基址设为 `https://gateway.example/claude/`，Core 保留前缀并调用 `/claude/v1/messages`。直接使用官方服务可以省略整个 `llm_base_url` 字段。系统指令由 Core 转换为 Messages 的系统内容块。SDK 决定认证头和协议版本，升级 SDK 时应在目标网关重验。不同 SDK 的默认认证方式可能不同。

### 网关证书校验

默认校验 HTTPS 证书和主机名。使用私有 CA 时，设置 `llm_ssl_verify: true` 和
`llm_ssl_ca_cert`。将 `llm_ssl_verify` 设为 `false` 仍使用系统信任库。

仅在受控测试中，可在单个 `llm.<实例>.params` 中设置 YAML 布尔值
`skip_tls_verify: true`，并显式配置 HTTPS 网关。该选项跳过证书链和主机名校验，
无法确认网关身份。只使用临时测试凭据和合成数据。装配时会发出警告并拒绝非空的
`llm_ssl_ca_cert`。全局同名参数无效。地址变更时须重新装配，避免将例外带到其他网关。
测试结束后删除该参数或改为 `false`，重新装配以恢复校验。健康检查和业务请求遵循相同设置。

### 请求认证

使用当前模型实例绑定的 `llm_api_key`，由 SDK 生成单个认证头。每次调用前检查
`ANTHROPIC_CUSTOM_HEADERS`，拒绝重复注入 `Authorization` 或 `X-Api-Key`。

网关限定使用 `x-api-key` 时，可选用[独立回退镜像](../../../deploy/claude-compat/README.md)。
它保留 Core 0.1.23，使用 Anthropic 0.125.0 生成单一认证头及 `2023-06-01` 协议日期。
限制变更范围可以避免影响使用 Bearer 的部署。构建时检查请求格式，真实网关仍需单独验收。

## 取舍

- 通过注册式 `agent_core` 入口显式选择 Core，保留已有 OpenAI、DashScope 和 Echo 的装配流程。使用新模型时只需更改对应的具名实例。另有独立 SDK 适配方案 [#630](https://gitcode.com/openJiuwen/agent-memory/pull/630)，两个入口可以独立评审。
- AM 复用 Core 的消息转换、调用流程、协议兼容和响应解析。AM 自己负责同步调用、超时预算、错误归类和可用文本判断。沿用原有的配置源晚绑定，模型和凭据按请求解析。
- 关闭跨事件循环的连接共享，用请求级客户端换取隔离的配置和确定的清理时机。这会增加建连成本。未来扩展其他 Core 提供方时，在提供方选择处装配对应实现，分别定义成功结束和错误语义。
- 只处理非流式文本，不接收工具消息或多模态输入。采样参数不传给 Messages。此入口没有增加 Portal 在线编辑功能。

## 验证与限制

```sh
python -m pytest tests/unit/common/test_agent_core_llm.py
python -m pytest tests/integration/construction/test_agent_core_messages.py
```

基础单测覆盖可选依赖缺失、配置源、超时、关闭并发和出站清单。集成用例使用真实 Core 与 SDK、独立的回调框架和模拟 HTTP 传输。覆盖SDK 认证保护、网关地址变更、证书校验、网关路径、密钥轮换、截断与拒答、空输出、HTTP 错误、提取和合并。缺少可选依赖时跳过集成用例。此组测试不能证明具体网关或模型的可用性。

传输适配依赖 Core 的客户端构造与响应解析扩展点。升级 Core 时应执行上述集成测试，检查协议、重定向、停止原因和资源释放。契约见 [S07](../../specs/S07-common.md) 和 [S08](../../specs/S08-config.md)，出站边界见 [F04](F04-security-interfaces-and-encryption.md)。
