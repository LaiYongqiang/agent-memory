# Embedding 网关连接冒烟

在已注册 `http_json` 的 AM 环境执行。默认读取 `/config/agent-memory.yaml`，可用 `AM_SMOKE_CONFIG` 指定其他部署文件。需要 `memory_api.embedder.default.target` 为 `http_json`，维度为 768。默认核对模型 `text-embedding-005-gcp`，其他部署可用 `AM_SMOKE_EMBEDDING_MODEL` 指定预期模型。沿用实例中已有的 HTTPS 地址、密钥、业务字段和响应映射，脚本不更改证书策略。

在仓库根目录显式启用。未设置开关时 pytest 跳过此用例。

```sh
AM_RUN_EMBEDDING_SMOKE=1 python -m pytest -q tests/integration/deploy/embedding_gateway_smoke
```

未安装 pytest 的 Pod 可只复制 `check_embedding.py`，在能导入 AM 的目录执行以下命令。直接运行会请求一次向量。

```sh
python -B check_embedding.py
```

输入为合成文本 `hi`。实际解析得到 768 个有限数值且不全为零时输出 `PASS Embedding 768`。非零退出码表示未通过。遇到 HTTP 401 时核对鉴权，收到无效向量时检查模型、维度和响应路径。测试不输出密钥、响应正文或向量，不需要数据库。
