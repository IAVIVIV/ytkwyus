from dataclasses import dataclass
from typing import Any, Optional
import requests

@dataclass
class YouTubeAPIError(Exception):
    http_status: int
    reason: str
    message: str
    payload: dict[str, Any] | None = None

    def __str__(self) -> str:
        return f"YouTubeAPIError({self.http_status}, {self.reason}): {self.message}"

class YouTubeClient:
    def __init__(self, api_key: str, timeout_seconds: int = 20):
        self.api_key = api_key
        self.timeout = timeout_seconds
        self.base = "https://www.googleapis.com/youtube/v3"

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        params = dict(params)
        params["key"] = self.api_key
        r = requests.get(f"{self.base}{path}", params=params, timeout=self.timeout)
        if r.status_code == 200:
            return r.json()

        try:
            j = r.json()
            err = j.get("error", {})
            message = err.get("message", r.text)
            reason = ""
            errors = err.get("errors") or []
            if errors and isinstance(errors, list):
                reason = errors[0].get("reason", "") or ""
            raise YouTubeAPIError(r.status_code, reason or "httpError", message, payload=j)
        except ValueError:
            raise YouTubeAPIError(r.status_code, "httpError", r.text, payload=None)

    def list_most_popular(self, region_code: str, max_results: int) -> list[dict[str, Any]]:
        data = self._get(
            "/videos",
            {
                "part": "snippet,statistics",
                "chart": "mostPopular",
                "regionCode": region_code,
                "maxResults": max_results,
            },
        )
        return data.get("items", []) or []

    def list_comments(
        self,
        video_id: str,
        page_size: int,
        max_pages: int,
        stop_when_older_than: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], Optional[str]]:
        """
        Returns (comments, comments_status)
        comments: list of dict with keys:
          comment_id, author, published_at, like_count, text
        comments_status: None| "disabled" if commentsDisabled
        """
        all_comments: list[dict[str, Any]] = []
        page_token: Optional[str] = None

        for _ in range(max_pages):
            try:
                data = self._get(
                    "/commentThreads",
                    {
                        "part": "snippet",
                        "videoId": video_id,
                        "maxResults": page_size,
                        "order": "time",        # newest first (default is time)
                        "textFormat": "plainText",
                        **({"pageToken": page_token} if page_token else {}),
                    },
                )
            except YouTubeAPIError as e:
                if e.http_status == 403 and e.reason == "commentsDisabled":
                    return [], "disabled"
                raise

            items = data.get("items", []) or []
            for it in items:
                sn = (it.get("snippet") or {}).get("topLevelComment") or {}
                cid = sn.get("id")
                cs = (sn.get("snippet") or {})
                published_at = cs.get("publishedAt")
                if stop_when_older_than and published_at and published_at <= stop_when_older_than:
                    return all_comments, None

                all_comments.append(
                    {
                        "comment_id": cid,
                        "author": cs.get("authorDisplayName", ""),
                        "published_at": published_at,
                        "like_count": cs.get("likeCount"),
                        "text": cs.get("textOriginal") or cs.get("textDisplay") or "",
                    }
                )

            page_token = data.get("nextPageToken")
            if not page_token:
                break

        return all_comments, None
