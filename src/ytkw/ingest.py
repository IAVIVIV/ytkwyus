from __future__ import annotations
from datetime import datetime
from dateutil import parser as dtparser
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert
import logging

from ytkw.config import Settings
from ytkw.youtube_client import YouTubeClient, YouTubeAPIError
from ytkw.models import Video, Comment, IngestRun, IngestErrorCompact
from ytkw.preprocess import clean_text
from ytkw.keywords import extract_terms_as_json

logger = logging.getLogger(__name__)

def parse_yt_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = dtparser.isoparse(s)
        # normalize to naive UTC
        if dt.tzinfo:
            dt = dt.astimezone(tz=None).replace(tzinfo=None)
        return dt
    except Exception:
        return None

def run_pipeline(settings: Settings, SessionLocal) -> None:
    with SessionLocal() as db:
        run = IngestRun(status="running")
        db.add(run)
        db.commit()
        try:
            v_f, v_u, c_f, c_u = ingest_once(settings, db)
            from ytkw.stats_job import compute_stats
            compute_stats(settings, db)

            run.videos_fetched = v_f
            run.videos_upserted = v_u
            run.comments_fetched = c_f
            run.comments_upserted = c_u
            run.status = "ok"
            run.message = "ok"
            run.finished_at = datetime.utcnow()
            db.commit()
        except Exception as e:
            db.rollback()  # IMPORTANT: session must be rolled back after flush error :contentReference[oaicite:3]{index=3}
            run.status = "failed"
            run.message = str(e)[:2000]
            run.finished_at = datetime.utcnow()
            db.commit()
            raise

def ingest_once(settings: Settings, db: Session) -> tuple[int, int, int, int]:
    yt = YouTubeClient(settings.YT_API_KEY, timeout_seconds=settings.REQUEST_TIMEOUT_SECONDS)

    videos = yt.list_most_popular(settings.YT_REGION_CODE, settings.YT_MAX_VIDEOS)
    v_rows = []
    now = datetime.utcnow()

    for it in videos:
        vid = it.get("id")
        sn = it.get("snippet") or {}
        st = it.get("statistics") or {}
        v_rows.append(
            {
                "video_id": vid,
                "title": sn.get("title", "")[:512],
                "channel_id": sn.get("channelId", "")[:64],
                "published_at": parse_yt_dt(sn.get("publishedAt")),
                "view_count": _to_int(st.get("viewCount")),
                "like_count": _to_int(st.get("likeCount")),
                "comment_count": _to_int(st.get("commentCount")),
                "last_crawled_at": now,
                "updated_at": now,
            }
        )

    v_upserted = _upsert_videos(db, v_rows)

    comments_fetched = 0
    comments_upserted = 0

    allowed_pos = {x.strip() for x in settings.KEYWORD_ALLOWED_POS.split(",") if x.strip()}

    for v in v_rows:
        video_id = v["video_id"]
        if not video_id:
            continue

        video_obj = db.get(Video, video_id)
        if not video_obj:
            continue

        if video_obj.comments_status == "disabled":
            continue

        stop_iso = None
        if video_obj.last_comment_seen_at:
            stop_iso = video_obj.last_comment_seen_at.isoformat() + "Z"

        try:
            cmts, status = yt.list_comments(
                video_id=video_id,
                page_size=settings.YT_COMMENT_PAGE_SIZE,
                max_pages=settings.YT_MAX_COMMENT_PAGES,
                stop_when_older_than=stop_iso,
            )
        except YouTubeAPIError as e:
            _record_error(db, video_id, e.http_status, e.reason, e.message)
            continue

        if status == "disabled":
            video_obj.comments_status = "disabled"
            db.commit()
            _record_error(db, video_id, 403, "commentsDisabled", "Video has disabled comments")
            continue

        if not cmts:
            video_obj.comments_status = "ok"
            db.commit()
            continue

        c_rows = []
        newest_seen = video_obj.last_comment_seen_at
        for c in cmts:
            if not c.get("comment_id"):
                continue
            raw = c.get("text") or ""
            cleaned = clean_text(raw)
            terms_json = extract_terms_as_json(
                cleaned,
                allowed_pos=allowed_pos,
                min_len=settings.KEYWORD_MIN_TOKEN_LEN,
                max_ngram=settings.KEYWORD_MAX_NGRAM,
            )
            pub = parse_yt_dt(c.get("published_at"))
            if pub and (newest_seen is None or pub > newest_seen):
                newest_seen = pub

            c_rows.append(
                {
                    "comment_id": c["comment_id"],
                    "video_id": video_id,
                    "author": (c.get("author") or "")[:255],
                    "published_at": pub,
                    "like_count": _to_int(c.get("like_count")),
                    "text_raw": raw,
                    "text_clean": cleaned,
                    "terms_json": terms_json,
                    "updated_at": now,
                }
            )

        comments_fetched += len(c_rows)
        comments_upserted += _upsert_comments(db, c_rows)

        video_obj.comments_status = "ok"
        video_obj.last_comment_seen_at = newest_seen
        video_obj.last_crawled_at = now
        db.commit()

    return len(videos), v_upserted, comments_fetched, comments_upserted

def _to_int(x) -> int | None:
    try:
        if x is None:
            return None
        return int(x)
    except Exception:
        return None

def _upsert_videos(db: Session, rows: list[dict]) -> int:
    if not rows:
        return 0
    stmt = mysql_insert(Video.__table__).values(rows)
    upd = {
        "title": stmt.inserted.title,
        "channel_id": stmt.inserted.channel_id,
        "published_at": stmt.inserted.published_at,
        "view_count": stmt.inserted.view_count,
        "like_count": stmt.inserted.like_count,
        "comment_count": stmt.inserted.comment_count,
        "last_crawled_at": stmt.inserted.last_crawled_at,
        "updated_at": stmt.inserted.updated_at,
    }
    stmt = stmt.on_duplicate_key_update(**upd)
    res = db.execute(stmt)
    db.commit()
    return int(res.rowcount or 0)

def _upsert_comments(db: Session, rows: list[dict]) -> int:
    if not rows:
        return 0
    total = 0
    chunk = 400
    for i in range(0, len(rows), chunk):
        part = rows[i:i+chunk]
        stmt = mysql_insert(Comment.__table__).values(part)
        upd = {
            "author": stmt.inserted.author,
            "published_at": stmt.inserted.published_at,
            "like_count": stmt.inserted.like_count,
            "text_raw": stmt.inserted.text_raw,
            "text_clean": stmt.inserted.text_clean,
            "terms_json": stmt.inserted.terms_json,
            "updated_at": stmt.inserted.updated_at,
        }
        stmt = stmt.on_duplicate_key_update(**upd)
        res = db.execute(stmt)
        db.commit()
        total += int(res.rowcount or 0)
    return total

def _record_error(db: Session, video_id: str | None, http_status: int | None, reason: str, message: str) -> None:
    db.add(
        IngestErrorCompact(
            video_id=video_id,
            http_status=http_status,
            reason=(reason or "")[:128],
            message=(message or "")[:2000],
        )
    )
    db.commit()
