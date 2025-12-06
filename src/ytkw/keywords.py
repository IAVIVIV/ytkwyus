from __future__ import annotations
from typing import Iterable
import json
from underthesea import pos_tag
from ytkw.preprocess import VI_STOPWORDS

def filter_tokens_by_pos(text_clean: str, allowed_pos: set[str], min_len: int) -> list[str]:
    if not text_clean:
        return []
    tagged = pos_tag(text_clean)
    out: list[str] = []
    for w, t in tagged:
        w2 = (w or "").strip().lower()
        if not w2:
            continue
        if t not in allowed_pos:
            continue
        if len(w2) < min_len:
            continue
        if w2.isnumeric():
            continue
        if w2 in VI_STOPWORDS:
            continue
        out.append(w2)
    return out

def build_ngrams(tokens: list[str], max_n: int) -> list[str]:
    terms: list[str] = []
    m = len(tokens)
    if m == 0:
        return terms
    for n in range(1, max_n + 1):
        if m < n:
            break
        for i in range(0, m - n + 1):
            ng = " ".join(tokens[i:i+n]).strip()
            if not ng:
                continue
            # Filter ngram having only stopwords (rare here) or too short overall
            if ng in VI_STOPWORDS:
                continue
            terms.append(ng)
    return terms

def extract_terms_as_json(text_clean: str, allowed_pos: set[str], min_len: int, max_ngram: int) -> str:
    tokens = filter_tokens_by_pos(text_clean, allowed_pos=allowed_pos, min_len=min_len)
    terms = build_ngrams(tokens, max_n=max_ngram)
    return json.dumps(terms, ensure_ascii=False)
