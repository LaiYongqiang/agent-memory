"""Opt-in HTTPS embedding gateway smoke test."""

import os

import pytest

from .check_embedding import run


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("AM_RUN_EMBEDDING_SMOKE") != "1", reason="Set AM_RUN_EMBEDDING_SMOKE=1"
)
def test_embedding_gateway_001():
    """@CaseID: embedding_gateway_001
    @Level: Level0
    @Description: 使用部署配置验证指定向量模型的连接及响应解析。
    @Step: 通过 AM 的 http_json 客户端对合成文本 hi 请求一次向量。
    @Result: 维度和配置均为 768，向量元素均为有限数值且不全为零。
    """
    error = run()
    if error:
        pytest.fail(f"Embedding: {error}", pytrace=False)
