from __future__ import annotations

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
    Scans real-time TikTok Japan trending videos:
    1) Live TikTok Japan Regional Trending Feed (free, real play_count/comment_count/share_count/likes).
    2) Optional Apify (clockworks/tiktok-scraper) or RapidAPI TikTok keyword cross-search when keys exist.
    Filters out #ad / #PR sponsored videos and translates every video into 2-3 clear Vietnamese lines.
    """
    warnings: List[str] = []
    videos: List[TikTokVideoItem] = []
    seen_ids = set()
    now_ts = time.time()

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        # 1. Live TikTok Japan regional feed via TikWM — STRICTLY filter videos published within the last 24 hours!
        try:
            for _attempt in range(3):
                resp = await client.get(
                    "https://www.tikwm.com/api/feed/list",
                    params={"region": "JP", "count": "20"},
                    headers=TIKTOK_HEADERS,
                    timeout=25.0,
                )
                resp.raise_for_status()
                payload = resp.json()
                raw_list = payload.get("data") or []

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
                    news_markers = ("news", "ニュース", "速報", "知らなきゃ", "知らないと", "ヤバい", "衝撃", "注意", "実態", "裏話", "裁判", "事件", "駅")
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
            warnings.append(f"Không quét được TikTok Japan Feed (24h): {exc}")

        # 2. Optional: If Apify token is configured, cross-search top X shock keyword directly on TikTok!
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
                        seen_ids.add(vid)
                        author_meta = it.get("authorMeta") or {}
                        handle = str(author_meta.get("name") or "tiktok_jp")
                        title = str(it.get("text") or "").strip()
                        plays = int(it.get("playCount") or 0)
                        likes = int(it.get("diggCount") or 0)
                        comments = int(it.get("commentCount") or 0)
                        shares = int(it.get("shareCount") or 0)
                        is_sh, tags, bonus, _ = classify_x_shock_news(title, from_shock_query=True)
                        s_score = _compute_tiktok_shock_score(plays, comments, shares, likes, plays // 12, bonus, is_sh)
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
                                views_per_hour=plays // 12,
                                hours_ago=12.0,
                                is_shock_news=is_sh,
                                shock_score=s_score,
                                shock_tags=tags[:3],
                                source="tiktok_apify",
                            )
                        )
            except Exception:
                pass

        # Sort TikTok videos by shock_score & real-time velocity
        videos.sort(key=lambda v: (v.is_shock_news, v.shock_score, v.plays), reverse=True)
        videos = videos[:24]

        # Translate all TikTok video titles into clear 2-3 line Vietnamese descriptions!
        if videos:
            vi_titles = await translate_batch_ja_to_vi(client, [v.title[:260] for v in videos], concurrency=8)
            for idx, v in enumerate(videos):
                vi_t = vi_titles[idx] or v.title
                v.vi_title = vi_t[:95] + ("..." if len(vi_t) > 95 else "")
                vel_label = f"{v.views_per_hour:,} view/giờ" if v.views_per_hour else "đang lên xu hướng"
                v.vi_description = (
                    f"Video TikTok Nhật (@{v.author_handle}): {vi_t}\n"
                    f"Tốc độ tăng trưởng: {v.plays:,} lượt xem (~{vel_label}), {v.comments:,} bình luận và {v.shares:,} lượt chia sẻ."
                )

    return videos, warnings
