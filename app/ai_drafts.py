"""Server-side generation of reviewable enterprise knowledge drafts with DeepSeek.

This module intentionally never publishes generated text.  A manager must review it
before a separate route writes it to the local knowledge base.
"""
from __future__ import annotations

import json
import os


class AIServiceUnavailable(Exception):
    """Raised when the optional model service is not configured or cannot respond."""


def _parse_json(text: str) -> dict:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("\n", 1)[1] if "\n" in candidate else ""
        candidate = candidate.rsplit("```", 1)[0].strip()
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError as error:
        raise AIServiceUnavailable("AI 未返回可审核的结构化草稿，请稍后重试。") from error
    if not isinstance(value, dict):
        raise AIServiceUnavailable("AI 未返回可审核的结构化草稿，请稍后重试。")
    return value


def generate_knowledge_draft(question: str, citations: list[dict]) -> dict:
    """Return a constrained knowledge draft using DeepSeek's OpenAI-compatible SDK.

    The API key stays in the server process. Citations are context only, never
    represented as newly verified legal sources by the model.
    """
    if not os.getenv("DEEPSEEK_API_KEY"):
        raise AIServiceUnavailable("AI 服务尚未配置。已保留问题，请由管理员补充知识或配置服务后再生成草稿。")
    try:
        from openai import APIConnectionError, APIStatusError, AuthenticationError, OpenAI, RateLimitError
    except ImportError as error:
        raise AIServiceUnavailable("AI 服务组件尚未安装，请重新构建服务后再试。") from error

    source_context = json.dumps(citations, ensure_ascii=False)
    system = """你是企业消防安全知识草稿助手。你的输出只供安全管理员审核，不能直接作为法规结论、应急指挥或现场操作指令。
只根据用户问题和已给的企业知识片段写一份审慎、通俗、可复核的草稿。不要捏造法规条文、出处、检测结果或现场事实；资料不足必须明确写出限制。
如果问题涉及正在发生的火情、人员受困、爆炸或需要即时处置，拒绝生成日常知识草稿，提示立即执行本单位应急预案并联系紧急救援。
只返回一个 JSON 对象，字段必须为：title（不超过40字）、section（不超过20字）、keywords（3到8个短词数组）、content（100到500字）、confidence（0到1数字）、limitations（不超过160字）。"""
    prompt = f"用户问题：{question}\n\n可参考的企业知识片段（可能为空或不完整）：{source_context}"
    try:
        client = OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com", timeout=35.0, max_retries=1)
        response = client.chat.completions.create(
            model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            max_tokens=1600,
            response_format={"type": "json_object"},
            extra_body={"thinking": {"type": "disabled"}},
        )
        text = response.choices[0].message.content or ""
        if not text:
            raise AIServiceUnavailable("AI 未生成该问题的草稿，请改由安全管理员人工补充。")
        raw = _parse_json(text)
    except AIServiceUnavailable:
        raise
    except AuthenticationError as error:
        raise AIServiceUnavailable("AI 服务密钥无效，请由部署管理员检查服务器配置。") from error
    except RateLimitError as error:
        raise AIServiceUnavailable("AI 服务当前繁忙，请稍后再试。") from error
    except APIConnectionError as error:
        raise AIServiceUnavailable("暂时无法连接 AI 服务，请检查服务器网络后重试。") from error
    except APIStatusError as error:
        raise AIServiceUnavailable("AI 服务暂时不可用，请稍后再试。") from error

    title = str(raw.get("title", "")).strip()[:40]
    section = str(raw.get("section", "")).strip()[:20]
    content = str(raw.get("content", "")).strip()[:500]
    limitations = str(raw.get("limitations", "")).strip()[:160]
    keywords = [str(item).strip()[:24] for item in raw.get("keywords", []) if str(item).strip()][:8]
    try:
        confidence = max(0.0, min(1.0, float(raw.get("confidence", 0.0))))
    except (TypeError, ValueError):
        confidence = 0.0
    if len(title) < 2 or len(section) < 2 or len(content) < 20 or len(keywords) < 1:
        raise AIServiceUnavailable("AI 草稿内容不完整，请稍后再生成或人工补充。")
    return {"title": title, "section": section, "keywords": keywords, "content": content,
            "confidence": confidence, "limitations": limitations}
