from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import String, Text, DateTime, Integer, Float, ForeignKey, UniqueConstraint, Index
from datetime import datetime

class Base(DeclarativeBase):
    pass

def utcnow() -> datetime:
    return datetime.utcnow()

class Video(Base):
    __tablename__ = "videos"

    video_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(512), default="")
    channel_id: Mapped[str] = mapped_column(String(64), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    view_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    like_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    comments_status: Mapped[str] = mapped_column(String(32), default="unknown")  # ok|disabled|unknown
    last_crawled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_comment_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    comments = relationship("Comment", back_populates="video")

class Comment(Base):
    __tablename__ = "comments"

    comment_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.video_id"), index=True)

    author: Mapped[str] = mapped_column(String(255), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    like_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text_raw: Mapped[str] = mapped_column(Text, default="")
    text_clean: Mapped[str] = mapped_column(Text, default="")
    terms_json: Mapped[str] = mapped_column(Text, default="[]")  # JSON-encoded list[str] (with duplicates)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    video = relationship("Video", back_populates="comments")

class Keyword(Base):
    __tablename__ = "keywords"

    keyword_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    term: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class KeywordStat(Base):
    __tablename__ = "keyword_stats"

    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.keyword_id"), primary_key=True)
    bucket_start: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    bucket_hours: Mapped[int] = mapped_column(Integer, primary_key=True)

    freq: Mapped[int] = mapped_column(Integer, default=0)
    doc_count: Mapped[int] = mapped_column(Integer, default=0)
    video_count: Mapped[int] = mapped_column(Integer, default=0)

    tfidf: Mapped[float] = mapped_column(Float, default=0.0)
    burst: Mapped[float] = mapped_column(Float, default=0.0)
    score: Mapped[float] = mapped_column(Float, default=0.0)

    top_video_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sample_comment_ids_json: Mapped[str] = mapped_column(Text, default="[]")  # JSON list[str]

    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        Index("ix_kwstats_bucket", "bucket_hours", "bucket_start"),
    )

class KeywordLLMCache(Base):
    __tablename__ = "keyword_llm_cache"

    cache_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.keyword_id"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(128))
    prompt_hash: Mapped[str] = mapped_column(String(64), index=True)

    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    __table_args__ = (
        UniqueConstraint("keyword_id", "provider", "model", "prompt_hash", name="uq_llmcache_key"),
    )

class IngestRun(Base):
    __tablename__ = "ingest_runs"

    run_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    videos_fetched: Mapped[int] = mapped_column(Integer, default=0)
    videos_upserted: Mapped[int] = mapped_column(Integer, default=0)
    comments_fetched: Mapped[int] = mapped_column(Integer, default=0)
    comments_upserted: Mapped[int] = mapped_column(Integer, default=0)

    status: Mapped[str] = mapped_column(String(32), default="running")  # running|ok|partial|failed
    message: Mapped[str] = mapped_column(Text, default="")

class IngestErrorCompact(Base):
    __tablename__ = "ingest_errors_compact"

    error_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    video_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(128), default="")
    message: Mapped[str] = mapped_column(Text, default="")
