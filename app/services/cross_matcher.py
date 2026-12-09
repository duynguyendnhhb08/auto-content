from __future__ import annotations

import math
import re
from typing import List, Set

from app.models import TikTokVideoItem, TodayExplosionPick, TrendItem


def _extract_jp_tokens(text: str) -> Set[str]:
    """
    Extracts meaningful Japanese kanji/katakana terms & alphanumeric entities for cross-platform X <-> TikTok matching.
    """
    if not text:
        return set()
    stop = {
        "ニュース", "速報", "日本", "今日", "動画", "話題", "事件", "事故", "問題", "テレビ", "ネット",
        "tiktok", "https", "twitter", "news", "japan", "part", "こと", "もの", "ため", "これ", "それ",
    }
    tokens: Set[str] = set()
    # Kanji compounds (2+ chars), Katakana words (3+ chars), Latin words (3+ chars)
    for m in re.findall(r"[\u4E00-\u9FFF]{2,8}|[\u30A0-\u30FF]{3,12}|[A-Za-z0-9_]{3,16}", text):
        low = m.lower()
        if low not in stop:
            tokens.add(low)
    return tokens


def build_today_explosion_picks(
    x_trends: List[TrendItem],
    tiktok_videos: List[TikTokVideoItem],
    top_n: int = 8,
) -> List[TodayExplosionPick]:
    """
    Cross-references live X Japan trends/shock posts with live TikTok Japan trending videos
    to identify the content topics with the HIGHEST view-explosion potential TODAY (real-time):
      1. CROSS_PLATFORM_BOOM: Already exploding on BOTH X & TikTok simultaneously (proven mass viral demand).
      2. X_TO_TIKTOK_GAP: Exploding massively on X Japan today (millions of views / thousands of comments)
         while TikTok Japan feed hasn't saturated it yet -> First-mover goldmine for TikTok/Reels/Shorts!
      3. TIKTOK_VELOCITY_BOOM: Rapidly surging organic Japanese TikTok news/shock/curiosity videos ready to adapt to Vietnamese.
    """
    picks: List[TodayExplosionPick] = []

    tt_token_sets = [(v, _extract_jp_tokens(v.title + " " + v.author_handle)) for v in tiktok_videos]
    matched_tt_ids = set()

    # 1. Evaluate top X shock/viral items against TikTok Japan videos
    x_candidates = [t for t in x_trends if t.is_shock_news or t.estimated_views >= 500_000][:18]
    for t in x_candidates:
        x_tokens = _extract_jp_tokens(f"{t.keyword} {t.sample_post_text}")
        best_tt: TikTokVideoItem | None = None
        best_overlap = 0

        for v, v_tokens in tt_token_sets:
            overlap = len(x_tokens & v_tokens)
            if overlap > best_overlap:
                best_overlap = overlap
                best_tt = v

        x_power = min(55.0, math.log10(max(t.estimated_views, 1000)) * 7.2 + math.log10(max(t.total_comments, 1) + 1) * 4.5)

        if best_tt and best_overlap >= 1:
            # Exploding on BOTH X and TikTok right now!
            matched_tt_ids.add(best_tt.id)
            tt_power = min(40.0, math.log10(max(best_tt.plays, 1000)) * 5.2 + math.log10(max(best_tt.comments + best_tt.shares, 1) + 1) * 3.2)
            exp_score = round(min(99.9, x_power + tt_power + 10.0), 1)
            picks.append(
                TodayExplosionPick(
                    rank=0,
                    signal_type="CROSS_PLATFORM_BOOM",
                    signal_label="🔥 NỔ CẢ X + TIKTOK",
                    explosion_score=exp_score,
                    vi_title=t.vi_title or t.keyword,
                    vi_description=t.vi_description or best_tt.vi_description,
                    why_explode_today=(
                        f"Chủ đề đang đồng loạt bùng nổ trên CẢ X ({t.estimated_views:,} views, {t.total_comments:,} bình luận) "
                        f"và TikTok Nhật ({best_tt.plays:,} plays, {best_tt.comments:,} cmt). Đã được thuật toán cả 2 sàn xác nhận độ nóng hôm nay!"
                    ),
                    suggested_format="Video ngắn 45–60s (TikTok / Reels / Shorts) ghép ảnh X + clip phản ứng + CTA tranh luận",
                    x_keyword=t.keyword,
                    x_views=t.estimated_views,
                    x_comments=t.total_comments,
                    x_url=t.top_tweet_url or t.x_search_url,
                    tiktok_title=best_tt.vi_title or best_tt.title,
                    tiktok_plays=best_tt.plays,
                    tiktok_comments=best_tt.comments,
                    tiktok_shares=best_tt.shares,
                    tiktok_url=best_tt.url,
                    shock_tags=list(dict.fromkeys((t.shock_tags or []) + (best_tt.shock_tags or [])))[:3],
                    hours_ago=t.hours_ago,
                    source_text=f"{t.sample_post_text or t.keyword}\n\n[TikTok]: {best_tt.title}",
                )
            )
        elif t.estimated_views >= 25_000 or t.total_comments >= 30:
            # Hot on X in the last 24h, NOT saturated on TikTok Japan yet -> First-mover gap!
            gap_bonus = 18.0 if t.is_shock_news else 8.0
            exp_score = round(min(98.5, x_power * 1.15 + gap_bonus + (t.shock_score * 0.2)), 1)
            age_txt = f"chỉ trong {t.hours_ago}h qua" if t.hours_ago is not None else "trong 24h qua"
            picks.append(
                TodayExplosionPick(
                    rank=0,
                    signal_type="X_TO_TIKTOK_GAP",
                    signal_label="⚡ CƠ HỘI VÀNG X → TIKTOK (24H)",
                    explosion_score=exp_score,
                    vi_title=t.vi_title or t.keyword,
                    vi_description=t.vi_description,
                    why_explode_today=(
                        f"Bùng nổ mạnh trên X Nhật {age_txt} ({t.estimated_views:,} views, {t.total_comments:,} bình luận) "
                        f"nhưng CHƯA bão hòa trên TikTok 24h — làm video ngắn ngay hôm nay sẽ đón đầu sóng tìm kiếm!"
                    ),
                    suggested_format="Tin nóng 45s (Hook 3s cực sốc từ bài X 24h + phân tích bình luận netizen Nhật)",
                    x_keyword=t.keyword,
                    x_views=t.estimated_views,
                    x_comments=t.total_comments,
                    x_url=t.top_tweet_url or t.x_search_url,
                    shock_tags=t.shock_tags[:3],
                    hours_ago=t.hours_ago,
                    source_text=t.sample_post_text or t.keyword,
                )
            )

    # 2. High-velocity organic TikTok Japan 24h videos not already paired
    for v in tiktok_videos:
        if v.id in matched_tt_ids:
            continue
        if v.plays < 5_000 and not v.is_shock_news:
            continue
        tt_score = round(
            min(
                96.0,
                v.shock_score * 0.65
                + min(25.0, math.log10(max(v.plays, 100)) * 3.8)
                + min(15.0, math.log10(max(v.comments + v.shares, 1) + 1) * 4.0),
            ),
            1,
        )
        picks.append(
            TodayExplosionPick(
                rank=0,
                signal_type="TIKTOK_VELOCITY_BOOM",
                signal_label="📈 NỔ VIEW TIKTOK 24H",
                explosion_score=tt_score,
                vi_title=v.vi_title or v.title,
                vi_description=v.vi_description,
                why_explode_today=(
                    f"Video mới đăng {v.hours_ago}h trước đã kéo {v.plays:,} lượt xem (~{v.views_per_hour:,} view/giờ), "
                    f"{v.comments:,} bình luận và {v.shares:,} chia sẻ trên TikTok Nhật!"
                ),
                suggested_format="Việt hóa cấu trúc hook TikTok Nhật (30–50s) + góc nhìn so sánh Nhật – Việt",
                tiktok_title=v.vi_title or v.title,
                tiktok_plays=v.plays,
                tiktok_comments=v.comments,
                tiktok_shares=v.shares,
                tiktok_url=v.url,
                shock_tags=v.shock_tags[:3],
                hours_ago=v.hours_ago,
                source_text=v.title,
            )
        )

    # Deduplicate near-identical picks (e.g. multiple X posts about the exact same incident)
    picks.sort(key=lambda p: p.explosion_score, reverse=True)
    deduped: List[TodayExplosionPick] = []
    seen_sigs: List[Set[str]] = []
    for p in picks:
        toks = _extract_jp_tokens(p.x_keyword + " " + p.tiktok_title)
        # Allow at most 2 distinct angles of the same mega-event, avoid 5 identical tweets
        dup_count = sum(1 for s in seen_sigs if toks and s and len(toks & s) >= 2)
        if dup_count >= 2:
            continue
        seen_sigs.append(toks)
        deduped.append(p)
        if len(deduped) >= top_n:
            break

    for idx, p in enumerate(deduped, start=1):
        p.rank = idx

    return deduped
