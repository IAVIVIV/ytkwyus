from __future__ import annotations
from flask import Blueprint, current_app, render_template, request, jsonify, abort
from sqlalchemy import select, func, desc
from datetime import datetime
import json

from ytkw.models import Video, Comment, Keyword, KeywordStat, IngestRun, IngestErrorCompact
from ytkw.rate_limit import SlidingWindowLimiter
from ytkw.llm.service import get_or_generate_keyword_explain, LLMError

bp = Blueprint("web", __name__)

_limiter = SlidingWindowLimiter(limit_per_minute=10)

def _db():
    SessionLocal = current_app.extensions["ytkw_sessionmaker"]
    return SessionLocal()

def _settings():
    return current_app.extensions["ytkw_settings"]

def _client_ip() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()

@bp.get("/")
def dashboard():
    with _db() as db:
        total_videos = db.execute(select(func.count()).select_from(Video)).scalar_one()
        total_comments = db.execute(select(func.count()).select_from(Comment)).scalar_one()

        last_run = db.execute(select(IngestRun).order_by(IngestRun.run_id.desc()).limit(1)).scalars().first()
        recent_errors = db.execute(select(IngestErrorCompact).order_by(IngestErrorCompact.error_id.desc()).limit(10)).scalars().all()

    return render_template(
        "dashboard.html",
        total_videos=total_videos,
        total_comments=total_comments,
        last_run=last_run,
        recent_errors=recent_errors,
        buckets=_settings().bucket_hours_list(),
    )

@bp.get("/status")
def status():
    with _db() as db:
        runs = db.execute(select(IngestRun).order_by(IngestRun.run_id.desc()).limit(30)).scalars().all()
        errs = db.execute(select(IngestErrorCompact).order_by(IngestErrorCompact.error_id.desc()).limit(50)).scalars().all()
    return render_template("status.html", runs=runs, errs=errs)

@bp.get("/keywords")
def keywords():
    bucket = int(request.args.get("bucket", "12"))
    q = (request.args.get("q") or "").strip().lower()
    sort = (request.args.get("sort") or "score").strip().lower()

    with _db() as db:
        latest_bucket = db.execute(
            select(func.max(KeywordStat.bucket_start)).where(KeywordStat.bucket_hours == bucket)
        ).scalar_one()
        if not latest_bucket:
            return render_template("keywords.html", rows=[], bucket=bucket, q=q, sort=sort, latest_bucket=None)

        stmt = (
            select(
                Keyword.keyword_id,
                Keyword.term,
                KeywordStat.freq,
                KeywordStat.doc_count,
                KeywordStat.video_count,
                KeywordStat.tfidf,
                KeywordStat.burst,
                KeywordStat.score,
                KeywordStat.bucket_start,
            )
            .join(Keyword, Keyword.keyword_id == KeywordStat.keyword_id)
            .where(KeywordStat.bucket_hours == bucket, KeywordStat.bucket_start == latest_bucket)
        )

        if q:
            stmt = stmt.where(Keyword.term.like(f"%{q}%"))

        order_map = {
            "score": desc(KeywordStat.score),
            "freq": desc(KeywordStat.freq),
            "burst": desc(KeywordStat.burst),
            "tfidf": desc(KeywordStat.tfidf),
            "videos": desc(KeywordStat.video_count),
        }
        stmt = stmt.order_by(order_map.get(sort, desc(KeywordStat.score))).limit(200)
        rows = db.execute(stmt).all()

    return render_template("keywords.html", rows=rows, bucket=bucket, q=q, sort=sort, latest_bucket=latest_bucket)

@bp.get("/keywords/<int:keyword_id>")
def keyword_detail(keyword_id: int):
    bucket = int(request.args.get("bucket", "12"))
    with _db() as db:
        kw = db.get(Keyword, keyword_id)
        if not kw:
            abort(404)

        stats = db.execute(
            select(KeywordStat)
            .where(KeywordStat.keyword_id == keyword_id, KeywordStat.bucket_hours == bucket)
            .order_by(KeywordStat.bucket_start.asc())
            .limit(200)
        ).scalars().all()

        latest = stats[-1] if stats else None
        sample_comments = []
        top_video = None

        if latest:
            try:
                sample_ids = json.loads(latest.sample_comment_ids_json or "[]")
            except Exception:
                sample_ids = []

            if sample_ids:
                sample_comments = db.execute(
                    select(Comment).where(Comment.comment_id.in_(sample_ids))
                ).scalars().all()

            if latest.top_video_id:
                top_video = db.get(Video, latest.top_video_id)

    return render_template(
        "keyword_detail.html",
        kw=kw,
        bucket=bucket,
        stats=stats,
        latest=latest,
        sample_comments=sample_comments,
        top_video=top_video,
        llm_provider=_settings().LLM_PROVIDER,
    )

@bp.post("/api/keywords/<int:keyword_id>/llm")
def keyword_llm(keyword_id: int):
    settings = _settings()

    ip = _client_ip()
    _limiter.limit_per_minute = int(settings.LLM_RATE_LIMIT_PER_MINUTE)
    if not _limiter.allow(f"llm:{ip}"):
        return jsonify({"error": "rate_limited", "message": "Too many requests. Please wait ~60s."}), 429

    bucket = int(request.args.get("bucket", "12"))

    with _db() as db:
        kw = db.get(Keyword, keyword_id)
        if not kw:
            return jsonify({"error": "not_found"}), 404

        latest = db.execute(
            select(KeywordStat)
            .where(KeywordStat.keyword_id == keyword_id, KeywordStat.bucket_hours == bucket)
            .order_by(KeywordStat.bucket_start.desc())
            .limit(1)
        ).scalars().first()

        context_lines = []
        if latest:
            try:
                sample_ids = json.loads(latest.sample_comment_ids_json or "[]")
            except Exception:
                sample_ids = []
            if sample_ids:
                rows = db.execute(select(Comment.text_clean).where(Comment.comment_id.in_(sample_ids))).all()
                context_lines = [r[0] for r in rows if r and r[0]]

        try:
            content = get_or_generate_keyword_explain(db, settings, keyword_id=keyword_id, term=kw.term, context_lines=context_lines)
            return jsonify({"content": content})
        except LLMError as e:
            return jsonify({"error": "llm_error", "message": str(e)}), 400
        except Exception as e:
            return jsonify({"error": "server_error", "message": str(e)}), 500

@bp.get("/videos/<video_id>")
def video_detail(video_id: str):
    page = max(1, int(request.args.get("page", "1")))
    per_page = 30
    offset = (page - 1) * per_page

    with _db() as db:
        v = db.get(Video, video_id)
        if not v:
            abort(404)

        total = db.execute(select(func.count()).select_from(Comment).where(Comment.video_id == video_id)).scalar_one()
        comments = db.execute(
            select(Comment)
            .where(Comment.video_id == video_id)
            .order_by(Comment.published_at.desc())
            .offset(offset)
            .limit(per_page)
        ).scalars().all()

    pages = max(1, (total + per_page - 1) // per_page)
    return render_template("video_detail.html", v=v, comments=comments, page=page, pages=pages)
