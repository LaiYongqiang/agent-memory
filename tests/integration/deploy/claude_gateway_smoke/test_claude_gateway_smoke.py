"""Opt-in Anthropic Messages gateway smoke test."""

import os

import pytest

from .check_claude import run


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("AM_RUN_CLAUDE_SMOKE") != "1", reason="Set AM_RUN_CLAUDE_SMOKE=1"
)
def test_claude_gateway_001():
    """@CaseID: claude_gateway_001
    @Level: Level0
    @Description: 使用 AM 实例配置及网关请求头验证 Claude 连接。
    @Step: 从部署配置装配 Anthropic 客户端，发送固定短提示。
    @Result: 仅返回 AM_OK，释放客户端，不输出请求头和回复原文。
    """
    error = run()
    if error:
        pytest.fail(f"Claude: {error}", pytrace=False)
