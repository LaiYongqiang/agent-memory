# F15 — 按模型实例配置网关附加请求头

## 元信息

| 项 | 值 |
|---|---|
| 日期 | 2026-12-21 |
| 影响范围 | 公共 LLM、配置和出站请求 |
| 测试基线 | tests/unit/common/test_agent_core_llm.py、tests/integration/construction/test_agent_core_messages.py |
| Refs | [#455](https://gitcode.com/openJiuwen/agent-memory/issues/455) |

## 背景

多个团队可以共用一个模型网关。网关通过租户、路由或会话字段区分调用方。
为避免把一组请求头发送给另一个实例，附加字段只绑定到指定的模型实例和网关。
本次覆盖 [Core 模型入口](F14-agent-core-llm.md) 的 Anthropic Messages 客户端。

## 按实例配置

在需要转发租户或会话信息的实例中，给 `params` 增加一项。保留原有的模型、API Key 和 HTTPS 网关地址。

```yaml
memory_api:
  llm:
    default:
      target: agent_core
      params:
        client_provider: Anthropic
        llm_headers_env: MODEL_GATEWAY_HEADERS
```

`MODEL_GATEWAY_HEADERS` 是由部署环境注入的变量名。它的值是一个 JSON 对象，例如
`{"X-Tenant":"team-a","session_token":"example-session"}`。实际值通过凭据管理系统注入。
AM 只从对应实例的 `params` 读取变量名，在装配时解析一次。轮换附加头后需重新装配实例。
健康检查、提取和演进使用同一组头。实例未指定变量时沿用原有行为，不继承全局同名配置。

认证只使用当前请求绑定的 `llm_api_key`，由 SDK 生成单个认证头。
客户端显式传入 `api_key`，SDK 不再从 `ANTHROPIC_AUTH_TOKEN` 获取认证令牌。
集成测试在宿主设置该变量时逐项核对探活与业务请求发出的认证头及其值。
实例附加头若含 `Authorization` 或 `X-Api-Key`，装配时即报错，字段名不区分大小写。
即使密钥通过配置源延迟绑定，也执行相同检查。SDK 还会读取进程级
`ANTHROPIC_CUSTOM_HEADERS`，每次请求前都会检查其中的认证字段并拒绝冲突配置。
协议版本及传输控制字段由客户端管理。
变量缺失、JSON 格式错误、重复字段名或非法字段会让装配失败。请求头和启动时的
`llm_base_url` 绑定，运行时切换主机或路径会在发送前报错。网关迁移需同时更新地址和头配置。

## 取舍

环境变量将部署凭据和配置文件分开。实例装配后保持同一份请求头，调用参数不能覆盖它。
Core 通过 `ModelClientConfig.custom_headers` 过滤并合并字段，适配器把它们传给请求专属
SDK 客户端的默认头，避免将会话信息放入 SDK 调试日志记录的请求参数。禁止跟随重定向。
实例仍可轮换密钥。改变网关主机或路径时需重新装配，防止误发给其他地址。

## 验证

```sh
python -m pytest tests/unit/common/test_agent_core_llm.py tests/integration/construction/test_agent_core_messages.py
```

通过真实 Core、Anthropic SDK 和模拟 HTTP 传输验证多实例隔离、健康检查、提取、演进、
认证冲突拦截、换址拦截和调试日志。未使用真实网关或部署凭据。
