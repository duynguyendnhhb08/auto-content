from __future__ import annotations

import asyncio
import math
import time
from datetime import datetime, timezone
from typing import List, Tuple

import httpx

from app.models import AppSettings, TikTokVideoItem
from app.services.japan_trends import classify_x_shock_news
from app.services.vi_translator import translate_batch_ja_to_vi

TIKTOK_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

AD_MARKERS = ("#ad", "#pr", "#プロモーション", "#広告", "ディズニープラス", "sponsored")

# In-memory cache of last good 24h TikTok videos (15 min TTL) if TikWM has a brief outage
_LAST_GOOD_TIKTOK: Tuple[float, List[TikTokVideoItem]] = (0.0, [])
_CACHE_TTL_SEC = 900.0


def _has_japanese(text: str) -> bool:
    for ch in text or "":
        code = ord(ch)
        if (0x3040 <= code <= 0x30FF) or (0x4E00 <= code <= 0x9FFF):
            return True
    return False


def _is_ad_or_promo(title: str, author_handle: str, item: dict) -> bool:
    low = (title or "").lower()
    if item.get("is_ad"):
        return True
    if (author_handle or "").lower() in ("tiktok", "tiktok_japan", "tiktokjapan"):
        return True
    return any(m in low for m in AD_MARKERS)


def _compute_tiktok_shock_score(
    plays: int, comments: int, shares: int, likes: int, views_per_hour: int, shock_bonus: float, is_shock: bool
) -> float:
    play_pts = min(30.0, math.log10(max(plays, 100)) * 4.5)
    vel_pts = min(25.0, math.log10(max(views_per_hour, 10)) * 4.8)
    debate_ratio = ((comments * 14 + shares * 10) / max(plays, 1)) * 1000.0
    debate_pts = min(20.0, debate_ratio * 2.5 + math.log10(max(comments + shares, 1) + 1) * 4.0)
    score = play_pts + vel_pts + debate_pts + max(0.0, shock_bonus * 0.8)
    if not is_shock:
        score *= 0.72
    return round(max(10.0, min(99.9, score)), 1)


async def fetch_tiktok_japan_videos(
    settings: AppSettings,
    top_x_keywords: List[str] | None = None,
) -> Tuple[List[TikTokVideoItem], List[str]]:
    """
    Scans real-time TikTok Japan trending videos strictly within the last 24 hours:
    - Uses per-attempt retry + 16s timeout so a momentary TikWM ReadTimeout never aborts the scan.
    - Respects 1.2s spacing between passes to avoid rate-limit stalls.
    - Filters out #ad/#PR and any video older than 24h.
    - Translates every video into 2-3 clear Vietnamese lines.
    """
    global _LAST_GOOD_TIKTOK
    warnings: List[str] = []
    videos: List[TikTokVideoItem] = []
    seen_ids = set()
    now_ts = time.time()
    last_err = ""
    success_passes = 0

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(connect=10.0, read=16.0, write=10.0, pool=10.0),
        follow_redirects=True,
    ) as client:
        # Up to 3 resilient attempts (retries automatically on ReadTimeout/5xx)
        for attempt in range(3):
            if attempt > 0:
                await asyncio.sleep(1.3)
            try:
                resp = await client.get(
                    "https://www.tikwm.com/api/feed/list",
                    params={"region": "JP", "count": "20"},
                    headers=TIKTOK_HEADERS,
                )
                resp.raise_for_status()
                payload = resp.json()
                if payload.get("code") not in (0, None):
                    last_err = f"TikWM code={payload.get('code')} ({payload.get('msg') or 'rate limit'})"
                    continue
                raw_list = payload.get("data") or []
                if not raw_list:
                    last_err = "TikWM trả về danh sách trống"
                    continue

                success_passes += 1
                for it in raw_list:
                    vid = str(it.get("video_id") or "")
                    if not vid or vid in seen_ids:
                        continue
                    author = it.get("author") or {}
                    handle = str(author.get("unique_id") or "tiktok_jp")
                    title = " ".join((it.get("title") or "").split()).strip()
                    region = str(it.get("region") or "JP")

                    if _is_ad_or_promo(title, handle, it):
                        continue
                    if region != "JP" and not _has_japanese(title):
                        continue

                    ct = int(it.get("create_time") or 0)
                    if ct <= 0:
                        continue
                    hours_ago = (now_ts - ct) / 3600.0
                    # Strict 24-hour window filter!
                    if hours_ago > 24.0 or hours_ago < 0:
                        continue
                    hours_ago = max(0.1, hours_ago)

                    seen_ids.add(vid)
                    plays = int(it.get("play_count") or 0)
                    likes = int(it.get("digg_count") or 0)
                    comments = int(it.get("comment_count") or 0)
                    shares = int(it.get("share_count") or 0)
                    created_str = datetime.fromtimestamp(ct, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                    vph = int(plays / max(hours_ago, 0.5)) if plays > 0 else 0

                    is_sh, tags, bonus, _ = classify_x_shock_news(f"{title} {handle}", from_shock_query=False)
                    news_markers = (
                        "news", "ニュース", "速報", "知らなきゃ", "知らないと", "ヤバい",
                        "衝撃", "注意", "実態", "裏話", "裁判", "事件", "駅",
                    )
                    if any(m in (title + " " + handle).lower() for m in news_markers):
                        is_sh = True
                        bonus = max(bonus, 18.0)
                        if not tags:
                            tags = ["Tin nóng / Gây chú ý TikTok"]

                    s_score = _compute_tiktok_shock_score(plays, comments, shares, likes, vph, bonus, is_sh)

                    videos.append(
                        TikTokVideoItem(
                            id=vid,
                            author_name=str(author.get("nickname") or handle),
                            author_handle=handle,
                            title=title or f"Video TikTok Nhật @{handle}",
                            url=f"https://www.tiktok.com/@{handle}/video/{vid}",
                            cover_url=str(it.get("cover") or ""),
                            region=region,
                            plays=plays,
                            likes=likes,
                            comments=comments,
                            shares=shares,
                            views_per_hour=vph,
                            hours_ago=round(hours_ago, 1),
                            created_at=created_str,
                            is_shock_news=is_sh,
                            shock_score=s_score,
                            shock_tags=tags[:3],
                            source="tiktok_jp_feed_24h",
                        )
                    )

                if len(videos) >= 8:
                    break
            except Exception as exc:
                err_detail = str(exc).strip() or type(exc).__name__
                last_err = f"{type(exc).__name__}: {err_detail}" if type(exc).__name__ not in err_detail else err_detail
                continue

        # Optional: If Apify token is configured, cross-search top X shock keyword directly on TikTok!
        if settings.apify_api_token and top_x_keywords:
            try:
                kw = top_x_keywords[0]
                ap_resp = await client.post(
                    "https://api.apify.com/v2/acts/clockworks~tiktok-scraper/run-sync-get-dataset-items",
                    params={"token": settings.apify_api_token},
                    json={"searchQueries": [kw], "resultsPerPage": 8},
                    timeout=35.0,
                )
                if ap_resp.status_code == 200:
                    for it in (ap_resp.json() or [])[:8]:
                        vid = str(it.get("id") or "")
                        if not vid or vid in seen_ids:
                            continue
                        ct = int(it.get("createTime") or 0)
                        if ct > 0 and ((now_ts - ct) / 3600.0) > 24.0:
                            continue
                        seen_ids.add(vid)
                        author_meta = it.get("authorMeta") or {}
                        handle = str(author_meta.get("name") or "tiktok_jp")
                        title = str(it.get("text") or "").strip()
                        plays = int(it.get("playCount") or 0)
                        likes = int(it.get("diggCount") or 0)
                        comments = int(it.get("commentCount") or 0)
                        shares = int(it.get("shareCount") or 0)
                        hrs = max(0.5, (now_ts - ct) / 3600.0) if ct > 0 else 12.0
                        is_sh, tags, bonus, _ = classify_x_shock_news(title, from_shock_query=True)
                        s_score = _compute_tiktok_shock_score(plays, comments, shares, likes, int(plays / hrs), bonus, is_sh)
                        videos.append(
                            TikTokVideoItem(
                                id=vid,
                                author_name=str(author_meta.get("nickName") or handle),
                                author_handle=handle,
                                title=title or f"Video TikTok @{handle}",
                                url=str(it.get("webVideoUrl") or f"https://www.tiktok.com/@{handle}/video/{vid}"),
                                cover_url=str((it.get("videoMeta") or {}).get("coverUrl") or ""),
                                region="JP",
                                plays=plays,
                                likes=likes,
                                comments=comments,
                                shares=shares,
                                views_per_hour=int(plays / hrs),
                                hours_ago=round(hrs, 1),
                                is_shock_news=is_sh,
                                shock_score=s_score,
                                shock_tags=tags[:3],
                                source="tiktok_apify_24h",
                            )
                        )
            except Exception:
                pass

        # Translate all TikTok video titles into clear 2-3 line Vietnamese descriptions!
        if videos:
            videos.sort(key=lambda v: (v.is_shock_news, v.shock_score, v.plays), reverse=True)
            videos = videos[:20]
            vi_titles = await translate_batch_ja_to_vi(client, [v.title[:260] for v in videos], concurrency=8)
            for idx, v in enumerate(videos):
                vi_t = vi_titles[idx] or v.title
                v.vi_title = vi_t[:95] + ("..." if len(vi_t) > 95 else "")
                vel_label = f"{v.views_per_hour:,} view/giờ" if v.views_per_hour else "đang lên xu hướng"
                v.vi_description = (
                    f"Video TikTok Nhật (@{v.author_handle}, đăng {v.hours_ago}h trước): {vi_t}\n"
                    f"Tốc độ 24h: {v.plays:,} lượt xem (~{vel_label}), {v.comments:,} bình luận và {v.shares:,} lượt chia sẻ."
                )
            _LAST_GOOD_TIKTOK = (now_ts, videos)
        else:
            # Fallback to recent 15-minute cache if TikWM had a transient outage
            cache_ts, cached_vids = _LAST_GOOD_TIKTOK
            if cached_vids and (now_ts - cache_ts) <= _CACHE_TTL_SEC:
                videos = [v for v in cached_vids if v.hours_ago <= 24.0]
            elif success_passes == 0 and last_err:
                warnings.append(
                    f"TikTok Japan Feed (24h) tạm nghẽn sau 3 lần thử ({last_err}). Hãy bấm Quét lại sau vài giây."
                )

    return videos, warnings
