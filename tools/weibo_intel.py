"""weibo_intel — 调自家情报接口拿微博智搜总结。

契约（与后端对齐）：
    POST {INTEL_API_URL}
    Authorization: Bearer {INTEL_API_KEY}        # 可空
    { "query": "...", "star_name": "...", "event": "..." }

    200 → { "summary": str (必填),
            "hot_posts": list[str] | None,
            "sentiment": "negative"|"neutral"|"positive" | None,
            "hot_rank": str | None,
            "fetched_at": str | None }

行为约定：
- INTEL_API_URL 为空 → mock 模式，返回标注 [模拟数据] 的样例，让 crew 在后端未上线时也能端到端跑通
- 接口超时/非 200/缺 summary → 返回标注 [情报接口异常: 原因] 的串，**不抛异常**，下游 agent 据此降级研判
- 工具结果是一段**纯文本块**，直接喂给下游 LLM
"""

# 注意：不要写 `from __future__ import annotations` —— 那会让 Pydantic 把
# `args_schema: type[BaseModel] = WeiboIntelInput` 的值当成 string 注解，
# 触发 "WeiboIntelTool is not fully defined"。本文件所有注解必须 eager 求值。

import json
import os
from typing import Any, ClassVar

import httpx
from pydantic import BaseModel, Field

from crewai.tools import BaseTool


# -------- args_schema：定义 LLM 调用工具时的入参形状 --------
class WeiboIntelInput(BaseModel):
    query: str = Field(..., description="微博热搜话题词 / 智搜查询词，例如：等退休是巨大的骗局")
    star_name: str = Field("", description="当事明星名（可空，话题里没明显指向时用空串）")
    event: str = Field("", description="事件简述（可空，给接口补充上下文）")


class WeiboIntelTool(BaseTool):
    name: str = "weibo_intel"
    description: str = (
        "调用微博智搜情报接口，拿到话题的 AI 总结、热门微博、情绪倾向与热搜位。"
        "输入 query（必填，热搜话题词）、star_name（可空）、event（可空）。"
        "返回一段结构化中文文本块，直接作为下游研判的事实底座。"
    )
    args_schema: type[BaseModel] = WeiboIntelInput

    # 超时秒数（允许 .env 覆盖）
    DEFAULT_TIMEOUT: ClassVar[float] = 30.0

    # ---- mock 样例 ----
    _MOCK_TEMPLATE: ClassVar[str] = (
        "【微博智搜情报 · 模拟数据】\n"
        "话题：{query}\n"
        "采集时间：2026-07-08T10:00:00+08:00\n"
        "（情报接口 INTEL_API_URL 未配置，当前为 mock 数据，后端上线后会自动切真）\n\n"
        "智搜总结：\n"
        "{query} 近期在微博平台持续发酵，主要话题集中在职场倦怠、退休预期与年龄歧视三条线。"
        "目前热度集中在职场博主与中年用户圈层，尚未明显出圈至官媒或大众议程。"
        "情绪以「自嘲+焦虑」为主，暂无攻击性对立阵营。\n\n"
        "高赞内容（mock）：\n"
        "- 网友A：#等退休是巨大的骗局# 这个话题戳中太多人了，转发破万\n"
        "- 网友B：35 岁危机 + 延迟退休 = 双重暴击\n"
        "- 网友C：公司开始清退 35+，能不焦虑吗\n\n"
        "情绪倾向：neutral | 热搜位：#15 | 采集时间：2026-07-08T10:00:00+08:00"
    )

    def _run(
        self,
        query: str,
        star_name: str = "",
        event: str = "",
    ) -> str:
        # 从环境读最新值（每次调用都重读，方便热切 mock/真实模式）
        url = os.environ.get("INTEL_API_URL", "").strip()
        api_key = os.environ.get("INTEL_API_KEY", "").strip()
        try:
            timeout = float(os.environ.get("INTEL_TIMEOUT", "").strip() or self.DEFAULT_TIMEOUT)
        except ValueError:
            timeout = self.DEFAULT_TIMEOUT

        # ---- mock 模式 ----
        if not url:
            return self._MOCK_TEMPLATE.format(query=query or "（未提供话题）")

        # ---- 真实模式 ----
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload: dict[str, Any] = {"query": query}
        if star_name:
            payload["star_name"] = star_name
        if event:
            payload["event"] = event

        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        except httpx.TimeoutException:
            return f"【微博智搜情报 · 情报接口异常】\n话题：{query}\n原因：请求超时（{timeout:.0f}s）\n建议：检查 INTEL_API_URL 是否可达，或调大 INTEL_TIMEOUT。"
        except httpx.RequestError as e:
            return f"【微博智搜情报 · 情报接口异常】\n话题：{query}\n原因：网络错误 {type(e).__name__}: {e}\n建议：检查 INTEL_API_URL 与网络。"

        if resp.status_code != 200:
            return (
                f"【微博智搜情报 · 情报接口异常】\n话题：{query}\n"
                f"原因：HTTP {resp.status_code}，响应前 200 字：{resp.text[:200]!r}\n"
                f"建议：检查后端状态、鉴权（INTEL_API_KEY）与契约版本。"
            )

        try:
            data = resp.json()
        except json.JSONDecodeError as e:
            return (
                f"【微博智搜情报 · 情报接口异常】\n话题：{query}\n"
                f"原因：响应非 JSON（{e}），前 200 字：{resp.text[:200]!r}"
            )

        if not isinstance(data, dict):
            return f"【微博智搜情报 · 情报接口异常】\n话题：{query}\n原因：响应顶层不是 JSON 对象"

        summary = (data.get("summary") or "").strip()
        if not summary:
            return (
                f"【微博智搜情报 · 情报接口异常】\n话题：{query}\n"
                f"原因：响应缺少必填字段 summary，原始键：{list(data.keys())}"
            )

        return self._format_real(query, data)

    def _format_real(self, query: str, data: dict[str, Any]) -> str:
        hot_posts = data.get("hot_posts") or []
        sentiment = data.get("sentiment") or "-"
        hot_rank = data.get("hot_rank") or "-"
        fetched_at = data.get("fetched_at") or "-"

        lines: list[str] = [
            "【微博智搜情报】",
            f"话题：{query}",
            "",
            "智搜总结：",
            data["summary"].strip(),
        ]

        if hot_posts:
            lines.append("")
            lines.append("高赞内容：")
            for p in hot_posts[:10]:  # 上限 10 条，避免爆 token
                lines.append(f"- {p}")

        lines.append("")
        lines.append(f"情绪倾向：{sentiment} | 热搜位：{hot_rank} | 采集时间：{fetched_at}")
        return "\n".join(lines)
