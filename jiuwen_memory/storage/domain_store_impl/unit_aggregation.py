# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""召回命中 → unit 粒度归并（chunk→unit 的 MaxP 聚合）。

各通道索引的记录 id 粒度不一：向量索引按 chunk 建（id 为 chunk 复合 id），全文索引
按 unit 建（id 即 unit.id）。但构建层在每条记录的 ``metadata['unit_id']`` 都写了所属
unit 的 id（见 construction 的 IndexBuilder）。本模块据此把命中**统一到 unit 粒度**：
同一 unit 的多个 chunk 命中折叠为一条，取最高分（MaxP）。

这样向量通道回传的就是 ``unit.id``（而非 chunk 复合 id）——UnitReader 才能点读真源、
Fuser 才能跨通道合并同一 unit。``metadata`` 缺 ``unit_id`` 时回退到记录 id（兼容直接
按 unit.id 建索引、未写 metadata 的简化场景）。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from jiuwen_memory.common.type_def import RecallChannel, ScoredUnit
from jiuwen_memory.common.type_def.scope import ScopedUnitKey, scoped_unit_key
from jiuwen_memory.storage.types import ScoredHit, ScoredID


def aggregate_to_units(
    hits: Sequence[ScoredID | ScoredHit],
    records: Sequence[Any] | None,  # VectorRecord / Document：任意带 .id 与 .metadata 的记录
    channel: RecallChannel,
) -> list[ScoredUnit]:
    """把命中按 ``metadata['unit_id']`` 归并到 unit 粒度，同 unit 取 MaxP，按分降序。"""
    # recall 已携带逐行 metadata；只有 search + get 才需要关联点读结果。
    meta_by_id = {r.id: r.metadata for r in records} if records is not None else None
    best: dict[ScopedUnitKey | str, ScoredUnit] = {}
    for hit in hits:
        metadata = hit.metadata if meta_by_id is None else meta_by_id.get(hit.id)
        uid = (metadata or {}).get("unit_id") or hit.id
        key = scoped_unit_key(hit.scope, uid) if hit.scope is not None else uid
        if key not in best or hit.score > best[key].score:
            best[key] = ScoredUnit(unit_id=uid, score=hit.score, channel=channel, scope=hit.scope)
    return sorted(best.values(), key=lambda unit: unit.score, reverse=True)
