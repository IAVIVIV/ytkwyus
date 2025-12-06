from __future__ import annotations
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import select
from collections import Counter, defaultdict
import json

from ytkw.models import Comment, Keyword, KeywordStat
from ytkw.scoring import tfidf as tfidf_fn, burst as burst_fn, final_score
from ytkw.config import Settings

from sqlalchemy.dialects.mysql import insert as mysql_insert
from ytkw.models import Keyword

def floor_to_bucket(dt: datetime, bucket_hours: int) -> datetime:
    ts = int(dt.timestamp())
    size = bucket_hours * 3600
    floored = (ts // size) * size
    return datetime.utcfromtimestamp(floored)

def compute_stats(settings: Settings, db: Session) -> None:
    now = datetime.utcnow()
    allowed_pos = {x.strip() for x in settings.KEYWORD_ALLOWED_POS.split(",") if x.strip()}

    for h in settings.bucket_hours_list():
        cur_bucket = floor_to_bucket(now, h)
        for i in range(settings.STATS_RECALC_BUCKETS):
            bstart = cur_bucket - timedelta(hours=h * i)
            bend = bstart + timedelta(hours=h)
            _compute_bucket(settings, db, bucket_hours=h, bucket_start=bstart, bucket_end=bend)

    db.commit()

def _compute_bucket(settings: Settings, db: Session, bucket_hours: int, bucket_start: datetime, bucket_end: datetime) -> None:
    stmt = select(Comment.comment_id, Comment.video_id, Comment.terms_json, Comment.like_count, Comment.text_clean).where(
        Comment.published_at >= bucket_start,
        Comment.published_at < bucket_end,
    )
    rows = db.execute(stmt).all()
    n_docs = len(rows)
    if n_docs == 0:
        return

    tf = Counter()
    df = Counter()
    video_sets: dict[str, set[str]] = defaultdict(set)
    per_term_video_tf: dict[str, Counter] = defaultdict(Counter)
    sample_comments: dict[str, list[tuple[int, str]]] = defaultdict(list)  # term -> [(like, comment_id)]

    for cid, vid, terms_json, like_count, text_clean in rows:
        try:
            terms = json.loads(terms_json or "[]")
            if not isinstance(terms, list):
                terms = []
        except Exception:
            terms = []

        # tf counts duplicates
        tf.update(terms)

        uniq = set(terms)
        for t in uniq:
            df[t] += 1
            video_sets[t].add(vid)
            sample_comments[t].append((int(like_count or 0), cid))

        # per video tf
        c = Counter(terms)
        for t, cnt in c.items():
            per_term_video_tf[t][vid] += cnt

    # filter by min freq
    min_freq = int(settings.MIN_KEYWORD_FREQ)
    terms_kept = [t for t, cnt in tf.items() if cnt >= min_freq]
    if not terms_kept:
        return

    # ensure keywords exist
    _ensure_keywords(db, terms_kept)
    kid_map = {term: kid for kid, term in db.execute(select(Keyword.keyword_id, Keyword.term).where(Keyword.term.in_(terms_kept))).all()}

    # prev bucket for burst
    prev_bucket_start = bucket_start - timedelta(hours=bucket_hours)
    prev_rows = db.execute(
        select(KeywordStat.keyword_id, KeywordStat.freq).where(
            KeywordStat.bucket_hours == bucket_hours,
            KeywordStat.bucket_start == prev_bucket_start,
            KeywordStat.keyword_id.in_(list(kid_map.values()))
        )
    ).all()
    prev_tf = {kid: int(freq) for kid, freq in prev_rows}

    a, b, ccoef = float(settings.KEYWORD_SCORE_A), float(settings.KEYWORD_SCORE_B), float(settings.KEYWORD_SCORE_C)

    for term in terms_kept:
        kid = kid_map.get(term)
        if not kid:
            continue

        freq = int(tf[term])
        dc = int(df[term])
        vc = int(len(video_sets[term]))

        tfidf_v = tfidf_fn(freq, dc, n_docs)
        burst_v = burst_fn(freq, int(prev_tf.get(kid, 0)))
        score_v = final_score(tfidf_v, burst_v, vc, a=a, b=b, c=ccoef)

        top_video_id = None
        if per_term_video_tf[term]:
            top_video_id = per_term_video_tf[term].most_common(1)[0][0]

        # sample comments: take top 8 by like
        samples = sorted(sample_comments[term], key=lambda x: (-x[0], x[1]))[:8]
        sample_ids = [cid for _, cid in samples]

        # upsert
        existing = db.get(KeywordStat, {"keyword_id": kid, "bucket_start": bucket_start, "bucket_hours": bucket_hours})
        if existing:
            existing.freq = freq
            existing.doc_count = dc
            existing.video_count = vc
            existing.tfidf = float(tfidf_v)
            existing.burst = float(burst_v)
            existing.score = float(score_v)
            existing.top_video_id = top_video_id
            existing.sample_comment_ids_json = json.dumps(sample_ids, ensure_ascii=False)
        else:
            db.add(
                KeywordStat(
                    keyword_id=kid,
                    bucket_start=bucket_start,
                    bucket_hours=bucket_hours,
                    freq=freq,
                    doc_count=dc,
                    video_count=vc,
                    tfidf=float(tfidf_v),
                    burst=float(burst_v),
                    score=float(score_v),
                    top_video_id=top_video_id,
                    sample_comment_ids_json=json.dumps(sample_ids, ensure_ascii=False),
                )
            )

def _ensure_keywords(db: Session, terms: list[str]) -> None:
    unique_terms = sorted(set(t.strip() for t in terms if t and t.strip()))
    if not unique_terms:
        return

    rows = [{"term": t} for t in unique_terms]

    stmt = mysql_insert(Keyword.__table__).values(rows).prefix_with("IGNORE")
    db.execute(stmt)
    db.flush()