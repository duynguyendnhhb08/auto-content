from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import List, Optional, Tuple

import httpx

from app.config import has_active_x_api
from app.models import AppSettings, TrendDetailResponse, XPostItem
from app.services.vi_translator import translate_batch_ja_to_vi

# Strictly last 24h high-yield X (Twitter) Japan shock/controversy news query
X_JAPAN_SHOCK_NEWS_QUERY = (
    "(速報 OR 事件 OR 逮捕 OR 容疑 OR 突き落とし OR 事故 OR 炎上 OR 物議 OR 賛否 OR 批判 OR 謝罪 OR トラブル OR 駅 OR 強盗 OR 判決) "
    "lang:ja -is:retweet within_time:24h"
)


def _parse_hours_ago(created_at: str) -> Optional[float]:
    if not created_at:
        return None
    now = datetime.now(timezone.utc)
    try:
        dt = parsedate_to_datetime(created_at)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.05, round((now - dt.astimezone(timezone.utc)).total_seconds() / 3600.0, 1))
    except Exception:
        pass
    try:
        iso = created_at.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.05, round((now - dt.astimezone(timezone.utc)).total_seconds() / 3600.0, 1))
    except Exception:
        return None


def _ensure_24h_query(query: str) -> str:
    q = query if "lang:" in query else f"{query} lang:ja"
    if "within_time:" not in q and "since:" not in q and "since_time:" not in q:
        q = f"{q} within_time:24h"
    return q


def _filter_posts_24h(posts: List[XPostItem]) -> List[XPostItem]:
    fresh: List[XPostItem] = []
    for p in posts:
        hrs = _parse_hours_ago(p.created_at)
        p.hours_ago = hrs
        if hrs is None or hrs <= 24.0:
            fresh.append(p)
    return fresh

# Rate limiter for TwitterAPI.io free/starter tier (1 request per 5.2s)
_TWITTERAPI_LOCK = asyncio.Lock()
_TWITTERAPI_LAST_CALL = 0.0
_TWITTERAPI_MIN_INTERVAL = 5.3


async def _twitterapi_get_with_retry(
    client: httpx.AsyncClient, url: str, headers: dict, params: dict, timeout: float = 20.0
) -> httpx.Response:
    global _TWITTERAPI_LAST_CALL
    max_attempts = 3
    for attempt in range(max_attempts):
        async with _TWITTERAPI_LOCK:
            now = time.monotonic()
            wait_sec = _TWITTERAPI_MIN_INTERVAL - (now - _TWITTERAPI_LAST_CALL)
            if wait_sec > 0:
                await asyncio.sleep(wait_sec)
            resp = await client.get(url, headers=headers, params=params, timeout=timeout)
            _TWITTERAPI_LAST_CALL = time.monotonic()

        if resp.status_code != 429:
            return resp

        if attempt < max_attempts - 1:
            retry_after_raw = resp.headers.get("Retry-After", "")
            try:
                backoff = max(5.5, float(retry_after_raw))
            except ValueError:
                backoff = 5.8 * (attempt + 1)
            await asyncio.sleep(min(backoff, 15.0))
        else:
            return resp
    return resp


def _estimate_views_if_missing(likes: int, rts: int, replies: int, quotes: int) -> int:
    base = likes * 48 + rts * 175 + replies * 210 + quotes * 165
    return int(base) if base > 0 else 0


async def fetch_posts_twitterapi_io(
    client: httpx.AsyncClient, query: str, api_key: str, limit: int = 20, fetch_replies: bool = True
) -> Tuple[List[XPostItem], List[XPostItem]]:
    headers = {"X-API-Key": api_key}
    full_q = _ensure_24h_query(query)
    resp = await _twitterapi_get_with_retry(
        client,
        "https://api.twitterapi.io/twitter/tweet/advanced_search",
        headers=headers,
        params={"query": full_q, "queryType": "Top"},
        timeout=20.0,
    )
    resp.raise_for_status()
    payload = resp.json()
    raw_tweets = payload.get("tweets") or []

    posts: List[XPostItem] = []
    for t in raw_tweets[:limit]:
        author = t.get("author") or {}
        tid = str(t.get("id") or "")
        views = int(t.get("viewCount") or 0)
        likes = int(t.get("likeCount") or 0)
        rts = int(t.get("retweetCount") or 0)
        replies = int(t.get("replyCount") or 0)
        quotes = int(t.get("quoteCount") or 0)
        posts.append(
            XPostItem(
                id=tid,
                author_name=author.get("name") or author.get("userName") or "User",
                author_handle=author.get("userName") or "unknown",
                author_avatar=author.get("profilePicture") or "",
                verified=bool(author.get("isBlueVerified") or author.get("isVerified")),
                text=t.get("text") or "",
                url=t.get("url") or f"https://x.com/i/web/status/{tid}",
                created_at=str(t.get("createdAt") or ""),
                views=views if views > 0 else _estimate_views_if_missing(likes, rts, replies, quotes),
                views_estimated=(views <= 0),
                likes=likes,
                retweets=rts,
                replies=replies,
                quotes=quotes,
                source="twitterapi_io",
            )
        )

    comments: List[XPostItem] = []
    if fetch_replies and posts:
        try:
            rep_resp = await _twitterapi_get_with_retry(
                client,
                "https://api.twitterapi.io/twitter/tweet/replies",
                headers=headers,
                params={"tweetId": posts[0].id},
                timeout=15.0,
            )
            if rep_resp.status_code == 200:
                for r in (rep_resp.json().get("tweets") or [])[:12]:
                    author = r.get("author") or {}
                    rid = str(r.get("id") or "")
                    r_views = int(r.get("viewCount") or 0)
                    comments.append(
                        XPostItem(
                            id=rid,
                            author_name=author.get("name") or "User",
                            author_handle=author.get("userName") or "unknown",
                            author_avatar=author.get("profilePicture") or "",
                            verified=bool(author.get("isBlueVerified")),
                            text=r.get("text") or "",
                            url=r.get("url") or f"https://x.com/i/web/status/{rid}",
                            created_at=str(r.get("createdAt") or ""),
                            views=r_views,
                            views_estimated=(r_views <= 0),
                            likes=int(r.get("likeCount") or 0),
                            retweets=int(r.get("retweetCount") or 0),
                            replies=int(r.get("replyCount") or 0),
                            quotes=int(r.get("quoteCount") or 0),
                            source="twitterapi_io_reply",
                        )
                    )
        except Exception:
            pass

    posts = _filter_posts_24h(posts)
    comments = _filter_posts_24h(comments)
    return posts, comments


async def fetch_posts_x_official(
    client: httpx.AsyncClient, query: str, bearer_token: str, limit: int = 20
) -> Tuple[List[XPostItem], List[XPostItem]]:
    headers = {"Authorization": f"Bearer {bearer_token}"}
    clean_q = query.replace("within_time:24h", "").strip()
    full_q = clean_q if "lang:" in clean_q else f"{clean_q} lang:ja -is:retweet"
    start_time_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    max_res = max(10, min(100, limit))
    resp = await client.get(
        "https://api.x.com/2/tweets/search/recent",
        headers=headers,
        params={
            "query": full_q,
            "start_time": start_time_24h,
            "max_results": str(max_res),
            "sort_order": "relevancy",
            "tweet.fields": "created_at,public_metrics,lang,author_id",
            "expansions": "author_id",
            "user.fields": "name,username,profile_image_url,verified",
        },
        timeout=20.0,
    )
    resp.raise_for_status()
    data = resp.json()

    users_map = {
        u["id"]: u for u in (data.get("includes", {}).get("users") or []) if "id" in u
    }

    posts: List[XPostItem] = []
    for t in (data.get("data") or [])[:limit]:
        tid = str(t.get("id") or "")
        pm = t.get("public_metrics") or {}
        u = users_map.get(t.get("author_id"), {})
        handle = u.get("username") or "i"
        views = int(pm.get("impression_count") or 0)
        likes = int(pm.get("like_count") or 0)
        rts = int(pm.get("retweet_count") or 0)
        replies = int(pm.get("reply_count") or 0)
        quotes = int(pm.get("quote_count") or 0)
        posts.append(
            XPostItem(
                id=tid,
                author_name=u.get("name") or handle,
                author_handle=handle,
                author_avatar=u.get("profile_image_url") or "",
                verified=bool(u.get("verified")),
                text=t.get("text") or "",
                url=f"https://x.com/{handle}/status/{tid}",
                created_at=str(t.get("created_at") or ""),
                views=views if views > 0 else _estimate_views_if_missing(likes, rts, replies, quotes),
                views_estimated=(views <= 0),
                likes=likes,
                retweets=rts,
                replies=replies,
                quotes=quotes,
                source="x_official",
            )
        )

    posts = _filter_posts_24h(posts)
    posts.sort(key=lambda p: (p.views, p.likes + p.replies * 4), reverse=True)
    return posts, posts[2:12]


async def fetch_posts_rapidapi(
    client: httpx.AsyncClient, query: str, api_key: str, host: str, limit: int = 20
) -> Tuple[List[XPostItem], List[XPostItem]]:
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": host,
    }
    full_q = _ensure_24h_query(query)
    if "twitter154" in host:
        url = f"https://{host}/search/search"
        params = {"query": full_q, "section": "top", "limit": str(limit), "language": "ja"}
    else:
        url = f"https://{host}/search-v2"
        params = {"type": "Top", "count": str(limit), "query": full_q}

    resp = await client.get(url, headers=headers, params=params, timeout=20.0)
    resp.raise_for_status()
    data = resp.json()

    posts: List[XPostItem] = []

    if isinstance(data.get("results"), list):
        for t in data["results"][:limit]:
            user = t.get("user") or {}
            views = int(t.get("views") or 0)
            likes = int(t.get("favorite_count") or 0)
            rts = int(t.get("retweet_count") or 0)
            replies = int(t.get("reply_count") or 0)
            quotes = int(t.get("quote_count") or 0)
            tid = str(t.get("tweet_id") or "")
            posts.append(
                XPostItem(
                    id=tid,
                    author_name=user.get("name") or "User",
                    author_handle=user.get("username") or "unknown",
                    author_avatar=user.get("profile_pic_url") or "",
                    verified=bool(user.get("is_blue_verified")),
                    text=t.get("text") or "",
                    url=f"https://x.com/{user.get('username', 'i')}/status/{tid}",
                    created_at=str(t.get("creation_date") or ""),
                    views=views if views > 0 else _estimate_views_if_missing(likes, rts, replies, quotes),
                    views_estimated=(views <= 0),
                    likes=likes,
                    retweets=rts,
                    replies=replies,
                    quotes=quotes,
                    source="rapidapi",
                )
            )
    else:
        instructions = data.get("result", {}).get("timeline", {}).get("instructions", [])
        for inst in instructions:
            for entry in inst.get("entries", []):
                content = entry.get("content", {})
                tweet_res = content.get("itemContent", {}).get("tweet_results", {}).get("result", {})
                if tweet_res.get("__typename") == "TweetWithVisibilityResults":
                    tweet_res = tweet_res.get("tweet", {})
                legacy = tweet_res.get("legacy") or {}
                if not legacy:
                    continue
                user_legacy = (
                    tweet_res.get("core", {}).get("user_results", {}).get("result", {}).get("legacy", {})
                )
                views_raw = (tweet_res.get("views") or {}).get("count")
                views = int(views_raw) if views_raw and str(views_raw).isdigit() else 0
                likes = int(legacy.get("favorite_count") or 0)
                rts = int(legacy.get("retweet_count") or 0)
                replies = int(legacy.get("reply_count") or 0)
                quotes = int(legacy.get("quote_count") or 0)
                tid = str(legacy.get("id_str") or tweet_res.get("rest_id") or "")
                handle = user_legacy.get("screen_name") or "unknown"
                posts.append(
                    XPostItem(
                        id=tid,
                        author_name=user_legacy.get("name") or handle,
                        author_handle=handle,
                        author_avatar=user_legacy.get("profile_image_url_https") or "",
                        verified=bool(user_legacy.get("verified")),
                        text=legacy.get("full_text") or "",
                        url=f"https://x.com/{handle}/status/{tid}",
                        created_at=str(legacy.get("created_at") or ""),
                        views=views if views > 0 else _estimate_views_if_missing(likes, rts, replies, quotes),
                        views_estimated=(views <= 0),
                        likes=likes,
                        retweets=rts,
                        replies=replies,
                        quotes=quotes,
                        source="rapidapi",
                    )
                )

    posts = _filter_posts_24h(posts)
    return posts[:limit], posts[2:12]


async def fetch_posts_apify(
    client: httpx.AsyncClient, query: str, token: str, limit: int = 20
) -> Tuple[List[XPostItem], List[XPostItem]]:
    full_q = _ensure_24h_query(query)
    resp = await client.post(
        "https://api.apify.com/v2/acts/apidojo~tweet-scraper/run-sync-get-dataset-items",
        params={"token": token},
        json={"searchTerms": [full_q], "maxItems": limit, "sort": "Top"},
        timeout=45.0,
    )
    resp.raise_for_status()
    items = resp.json()
    posts: List[XPostItem] = []
    if isinstance(items, list):
        for t in items[:limit]:
            author = t.get("author") or {}
            tid = str(t.get("id") or "")
            views = int(t.get("viewCount") or 0)
            likes = int(t.get("likeCount") or 0)
            rts = int(t.get("retweetCount") or 0)
            replies = int(t.get("replyCount") or 0)
            quotes = int(t.get("quoteCount") or 0)
            posts.append(
                XPostItem(
                    id=tid,
                    author_name=author.get("name") or "User",
                    author_handle=author.get("userName") or "unknown",
                    author_avatar=author.get("profilePicture") or "",
                    verified=bool(author.get("isBlueVerified")),
                    text=t.get("text") or "",
                    url=t.get("url") or f"https://x.com/i/web/status/{tid}",
                    created_at=str(t.get("createdAt") or ""),
                    views=views if views > 0 else _estimate_views_if_missing(likes, rts, replies, quotes),
                    views_estimated=(views <= 0),
                    likes=likes,
                    retweets=rts,
                    replies=replies,
                    quotes=quotes,
                    source="apify",
                )
            )
    posts = _filter_posts_24h(posts)
    return posts, posts[2:12]


def format_x_provider_error(provider: str, exc: Exception) -> str:
    msg = str(exc)
    low = msg.lower()
    if "402" in low or "payment required" in low or "insufficient" in low or "credit" in low:
        return (
            f"Tài khoản X API ({provider}) đã hết credit (402 Payment Required) — hệ thống tự động chuyển sang "
            f"nguồn X Japan Trends miễn phí (Trends24 + GetDayTrends X JP). Hãy nạp thêm credit hoặc đổi Key khác trong '⚙ Cài đặt API' để kéo lại bài X & view thật."
        )
    if "401" in low or "403" in low or "unauthorized" in low or "forbidden" in low:
        return (
            f"X API Key ({provider}) không hợp lệ hoặc hết hạn (401/403) — đang dùng nguồn X Japan Trends miễn phí. "
            f"Kiểm tra lại Key trong '⚙ Cài đặt API'."
        )
    if "429" in low or "too many requests" in low:
        return (
            f"X API ({provider}) tạm giới hạn tốc độ (429) — đang hiển thị nguồn X Japan Trends miễn phí. "
            f"Thử bấm quét lại sau 5–10 giây."
        )
    return f"Không gọi được X API ({provider}): {type(exc).__name__} — đang dùng nguồn X Japan Trends miễn phí."


async def search_x_with_provider(
    client: httpx.AsyncClient,
    query: str,
    settings: AppSettings,
    limit: int = 20,
    fetch_replies: bool = True,
) -> Tuple[List[XPostItem], List[XPostItem], str, Optional[str]]:
    provider = settings.x_provider
    try:
        if provider == "twitterapi_io" and settings.twitterapi_io_key:
            posts, comments = await fetch_posts_twitterapi_io(
                client, query, settings.twitterapi_io_key, limit=limit, fetch_replies=fetch_replies
            )
            return posts, comments, "twitterapi_io", None

        if provider == "x_official" and settings.x_bearer_token:
            posts, comments = await fetch_posts_x_official(
                client, query, settings.x_bearer_token, limit=limit
            )
            return posts, comments, "x_official", None

        if provider == "rapidapi" and settings.rapidapi_key:
            posts, comments = await fetch_posts_rapidapi(
                client, query, settings.rapidapi_key, settings.rapidapi_host, limit=limit
            )
            return posts, comments, "rapidapi", None

        if provider == "apify" and settings.apify_api_token:
            posts, comments = await fetch_posts_apify(
                client, query, settings.apify_api_token, limit=limit
            )
            return posts, comments, "apify", None
    except Exception as exc:
        return [], [], "x_trends_fallback", format_x_provider_error(provider, exc)

    return (
        [],
        [],
        "x_trends_only",
        "Chưa kết nối X API (TwitterAPI.io / X API v2 / RapidAPI / Apify). Đang quét từ nguồn X Japan Trends miễn phí — gắn Key trong '⚙ Cài đặt API' để xem bài X & viewCount thật.",
    )


async def get_trend_posts_and_comments(
    keyword: str, settings: AppSettings, limit: int = 20, search_query: str = ""
) -> TrendDetailResponse:
    effective_query = (search_query or "").strip() or keyword
    x_ready = has_active_x_api(settings)
    posts: List[XPostItem] = []
    comments: List[XPostItem] = []
    used_provider = settings.x_provider if x_ready else "x_trends_only"
    warning: Optional[str] = None

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        try:
            posts, comments, used_provider, warning = await search_x_with_provider(
                client, effective_query, settings, limit=limit, fetch_replies=True
            )
        except Exception as exc:
            warning = format_x_provider_error(used_provider, exc)

        # Translate top 12 Japanese X posts & top 8 replies to Vietnamese
        if posts:
            vi_posts = await translate_batch_ja_to_vi(client, [p.text[:320] for p in posts[:12]], concurrency=8)
            for idx, tr in enumerate(vi_posts):
                posts[idx].vi_translation = tr

        if comments:
            vi_cmts = await translate_batch_ja_to_vi(client, [c.text[:260] for c in comments[:8]], concurrency=8)
            for idx, tr in enumerate(vi_cmts):
                comments[idx].vi_translation = tr

    total_views = sum(p.views for p in posts)
    total_likes = sum(p.likes for p in posts)
    total_retweets = sum(p.retweets for p in posts)
    total_replies = sum(p.replies for p in posts)
    total_quotes = sum(p.quotes for p in posts)
    views_exact = bool(posts) and any(not p.views_estimated for p in posts)

    stats = {
        "post_count": len(posts),
        "total_views": total_views,
        "total_comments": total_replies + total_quotes,
        "total_replies": total_replies,
        "total_quotes": total_quotes,
        "total_likes": total_likes,
        "total_retweets": total_retweets,
        "avg_engagement_rate": round(
            ((total_likes + total_retweets + total_replies + total_quotes) / max(total_views, 1)) * 100,
            2,
        ),
    }

    return TrendDetailResponse(
        keyword=keyword,
        search_query=effective_query,
        provider_used=used_provider,
        x_api_connected=x_ready,
        views_exact=views_exact,
        stats=stats,
        posts=posts,
        top_comments=comments,
        warning=warning,
    )
