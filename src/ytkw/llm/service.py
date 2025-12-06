from __future__ import annotations
import hashlib
import requests
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from ytkw.models import KeywordLLMCache, Keyword
from ytkw.config import Settings

class LLMError(Exception):
    pass

def _hash_prompt(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def get_or_generate_keyword_explain(
    db: Session,
    settings: Settings,
    keyword_id: int,
    term: str,
    context_lines: list[str],
) -> str:
    provider = settings.LLM_PROVIDER
    if provider == "none":
        raise LLMError("LLM_PROVIDER=none. Set LLM_PROVIDER=openai or gemini and provide API key.")

    prompt = _build_prompt(term, context_lines)
    ph = _hash_prompt(f"{provider}:{settings.OPENAI_MODEL}:{settings.GEMINI_MODEL}:{prompt}")

    now = datetime.utcnow()
    stmt = select(KeywordLLMCache).where(
        KeywordLLMCache.keyword_id == keyword_id,
        KeywordLLMCache.provider == provider,
        KeywordLLMCache.prompt_hash == ph,
        KeywordLLMCache.expires_at > now,
    ).order_by(KeywordLLMCache.created_at.desc()).limit(1)
    hit = db.execute(stmt).scalars().first()
    if hit:
        return hit.content

    if provider == "openai":
        content = _call_openai(settings, prompt)
        model = settings.OPENAI_MODEL
    elif provider == "gemini":
        content = _call_gemini(settings, prompt)
        model = settings.GEMINI_MODEL
    else:
        raise LLMError(f"Unsupported LLM_PROVIDER={provider}")

    ttl = timedelta(hours=int(settings.LLM_CACHE_TTL_HOURS))
    cache = KeywordLLMCache(
        keyword_id=keyword_id,
        provider=provider,
        model=model,
        prompt_hash=ph,
        content=content,
        created_at=now,
        expires_at=now + ttl,
    )
    db.add(cache)
    db.commit()
    return content

def _build_prompt(term: str, context_lines: list[str]) -> str:
    ctx = "\n".join(f"- {x}" for x in context_lines[:8])
    return (
        "Bạn là trợ lý phân tích xu hướng bình luận YouTube (tiếng Việt).\n"
        f"Hãy giải thích ngắn gọn và hữu ích về từ/cụm từ khóa: \"{term}\".\n"
        "Yêu cầu:\n"
        "1) Diễn giải nghĩa/ý định phổ biến trong ngữ cảnh MXH.\n"
        "2) Nếu có thể, đoán chủ đề liên quan (tin tức/giải trí/thể thao...).\n"
        "3) Trả về 5–8 gạch đầu dòng, mỗi gạch 1–2 câu.\n"
        "Ngữ cảnh (mẫu bình luận đã làm sạch):\n"
        f"{ctx}\n"
    )

def _call_openai(settings: Settings, prompt: str) -> str:
    if not settings.OPENAI_API_KEY:
        raise LLMError("Missing OPENAI_API_KEY")
    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    # Prefer Responses API, fallback to chat.completions if needed
    url_resp = "https://api.openai.com/v1/responses"
    payload_resp = {
        "model": settings.OPENAI_MODEL,
        "input": prompt,
    }
    r = requests.post(url_resp, headers=headers, json=payload_resp, timeout=30)
    if r.status_code == 200:
        j = r.json()
        # best-effort parse text
        txt = _extract_openai_text(j)
        if txt.strip():
            return txt.strip()

    url_chat = "https://api.openai.com/v1/chat/completions"
    payload_chat = {
        "model": settings.OPENAI_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.4,
    }
    r2 = requests.post(url_chat, headers=headers, json=payload_chat, timeout=30)
    if r2.status_code != 200:
        raise LLMError(f"OpenAI error {r2.status_code}: {r2.text[:500]}")
    j2 = r2.json()
    try:
        return (j2["choices"][0]["message"]["content"] or "").strip()
    except Exception:
        raise LLMError("OpenAI response parse failed")

def _extract_openai_text(j: dict) -> str:
    # Responses API can return output as array; try common shapes safely
    if isinstance(j, dict):
        if "output_text" in j and isinstance(j["output_text"], str):
            return j["output_text"]
        out = j.get("output")
        if isinstance(out, list):
            parts = []
            for item in out:
                content = item.get("content") if isinstance(item, dict) else None
                if isinstance(content, list):
                    for c in content:
                        if isinstance(c, dict) and c.get("type") in ("output_text", "text") and isinstance(c.get("text"), str):
                            parts.append(c["text"])
            return "\n".join(parts)
    return ""

def _call_gemini(settings: Settings, prompt: str) -> str:
    if not settings.GEMINI_API_KEY:
        raise LLMError("Missing GEMINI_API_KEY")
    if not settings.GEMINI_MODEL.startswith("models/"):
        raise LLMError("GEMINI_MODEL must start with 'models/' (e.g., models/gemini-1.5-flash)")

    url = f"https://generativelanguage.googleapis.com/v1beta/{settings.GEMINI_MODEL}:generateContent"
    params = {"key": settings.GEMINI_API_KEY}
    payload = {
        "contents": [
            {"role": "user", "parts": [{"text": prompt}]}
        ]
    }
    r = requests.post(url, params=params, json=payload, timeout=30)
    if r.status_code != 200:
        raise LLMError(f"Gemini error {r.status_code}: {r.text[:500]}")
    j = r.json()
    try:
        cand = j["candidates"][0]
        parts = cand["content"]["parts"]
        texts = [p.get("text","") for p in parts if isinstance(p, dict)]
        return "\n".join(texts).strip()
    except Exception:
        raise LLMError("Gemini response parse failed")
