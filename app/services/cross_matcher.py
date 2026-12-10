from __future__ import annotations

import math
import re
from typing import List, Set, Tuple

from app.models import TikTokVideoItem, TodayExplosionPick, TrendItem


def _extract_jp_tokens(text: str) -> Set[str]:
    """
    Extracts meaningful Japanese kanji/katakana terms & alphanumeric entities for
    cross-platform X <-> TikTok matching and story deduplication.
    """
    if not text:
        return set()
    stop = {
        "ニュース", "速報", "日本", "今日", "動画", "話題", "事件", "事故", "問題", "テレビ", "ネット",
        "容疑者", "警察", "報道", "判明", "発表", "現在", "衝撃", "物議", "炎上",
        "tiktok", "https", "twitter", "news", "japan", "part", "こと", "もの", "ため", "これ", "それ",
    }
    tokens: Set[str] = set()
    for m in re.findall(r"[\u4E00-\u9FFF]{2,8}|[\u30A0-\u30FF]{3,12}|[A-Za-z0-9_]{3,16}", text):
        low = m.lower()
        if low not in stop:
            tokens.add(low)
    return tokens


def _infer_category_and_angle(text: str, genre: str = "", shock_tags: List[str] | None = None) -> Tuple[str, str]:
    """
    Classifies a pick into a clear Vietnamese content category and suggests a concrete viral angle
    so 'Nổ View Nhất Hôm Nay' stays rich and multi-dimensional.
    """
    hay = f"{text} {genre} {' '.join(shock_tags or [])}".lower()

    if any(k in hay for k in ("駅", "線", "電車", "空港", "新幹線", "nhà ga", "sân bay", "tàu", "chuyến bay")):
        return (
            "Giao thông & Đô thị Nhật",
            "Góc nhìn thực tế tại Nhật (ga tàu/sân bay) + quy tắc ứng xử công cộng gây tranh cãi",
        )
    if any(k in hay for k in ("ボーナス", "金利", "gdp", "円", "株", "物価", "税", "裏金", "thưởng", "lãi suất", "quỹ đen", "kinh tế", "chính trị")):
        return (
            "Kinh tế & Xã hội Nhật",
            "So sánh thu nhập/chính sách Nhật – Việt + góc nhìn người trẻ đang sống tại Nhật",
        )
    if any(k in hay for k in ("炎上", "物議", "批判", "賛否", "訴訟", "tranh cãi", "bị chỉ trích", "phẫn nộ", "hôn nhân")):
        return (
            "Tranh luận Dư luận",
            "Đặt trực diện 2 phe ủng hộ vs phản đối của netizen Nhật để kéo bình luận mạnh",
        )
    if any(k in hay for k in ("アニメ", "ゲーム", "映画", "akb", "アイドル", "live", "曲", "音楽", "推し", "bóng chày", "baseball", "madrid", "arsenal", "mbappe", "プロスピ")):
        return (
            "Giải trí & Thể thao Nhật",
            "Bắt trend cộng đồng fan Nhật + review nhanh 35s kèm phản ứng netizen X",
        )
    if any(k in hay for k in ("グルメ", "寿司", "タルト", "ヨーグルト", "カフェ", "ラーメン", "柴犬", "犬", "猫", "sushi", "shiba", "bánh", "món ăn")):
        return (
            "Đời sống & Văn hóa Nhật",
            "Storytelling đời sống/ẩm thực/thú cưng Nhật dễ lên xu hướng sạch, không lo bóp reach",
        )
    if any(k in hay for k in ("障害", "仕様", "ai", "アプリ", "システム", "hệ thống", "công nghệ", "tắt tiếng", "xóa")):
        return (
            "Công nghệ & Sự cố Hệ thống",
            "Giải thích nhanh nguyên nhân sự cố + tác động thực tế tới hàng triệu người dùng",
        )
    if any(k in hay for k in ("事件", "容疑", "逮捕", "事故", "vụ án", "sự cố", "pháp luật", "nghi phạm", "tai nạn")):
        return (
            "Sự cố & Pháp luật Nhật",
            "Bản tin nhanh 45s dùng ngôn từ an toàn TikTok + bài học cảnh giác/góc khuất xã hội",
        )
    return (
        "Xu hướng Đời sống Nhật",
        "Khai thác góc nhìn 'Chuyện chỉ có ở Nhật' + câu hỏi mở kích thích bình luận cuối video",
    )


def _is_promo_noise(keyword: str, genre: str) -> bool:
    hay = f"{keyword} {genre}".lower()
    return any(
        k in hay
        for k in ("キャンペーン", "プレゼント", "抽選", "応募", "quảng cáo", "minigame", "giveaway")
    )


def build_today_explosion_picks(
    x_trends: List[TrendItem],
    tiktok_videos: List[TikTokVideoItem],
    top_n: int = 18,
) -> List[TodayExplosionPick]:
    """
    Cross-references live 24h X Japan trends/shock posts with live 24h TikTok Japan videos
    to produce a rich, diverse set of high-explosion-potential content picks across 5 signal types:
      1. CROSS_PLATFORM_BOOM: Exploding simultaneously on BOTH X & TikTok.
      2. X_TO_TIKTOK_GAP: Exploding on X Japan in 24h while TikTok hasn't saturated it yet.
      3. CONTROVERSY_DEBATE: High comment/discussion density on X (ideal for comment-bait reels).
      4. TIKTOK_VELOCITY_BOOM: Fast-rising organic Japanese TikTok 24h videos.
      5. TRENDING_CULTURE_WAVE: Diverse non-crime Japanese X trends (economy, lifestyle, sports, culture, tech).
    """
    raw_picks: List[TodayExplosionPick] = []

    tt_token_sets = [(v, _extract_jp_tokens(v.title + " " + v.author_handle)) for v in tiktok_videos]
    matched_tt_ids: Set[str] = set()

    # 1. Evaluate a wider pool of X candidates (shock news + high-engagement + diverse X Japan trends)
    for idx_t, t in enumerate(x_trends[:45]):
        if _is_promo_noise(t.keyword, t.genre):
            continue

        x_tokens = _extract_jp_tokens(f"{t.keyword} {t.sample_post_text}")
        best_tt: TikTokVideoItem | None = None
        best_overlap = 0

        for v, v_tokens in tt_token_sets:
            overlap = len(x_tokens & v_tokens)
            if overlap > best_overlap:
                best_overlap = overlap
                best_tt = v

        x_power = min(
            55.0,
            math.log10(max(t.estimated_views, 1000)) * 7.0
            + math.log10(max(t.total_comments, 1) + 1) * 4.5,
        )
        category, angle = _infer_category_and_angle(
            f"{t.keyword} {t.vi_title} {t.sample_post_text}", t.genre, t.shock_tags
        )
        age_txt = f"chỉ trong {t.hours_ago}h qua" if t.hours_ago is not None else "trong 24h qua"

        if best_tt and best_overlap >= 1:
            matched_tt_ids.add(best_tt.id)
            tt_power = min(
                40.0,
                math.log10(max(best_tt.plays, 1000)) * 5.2
                + math.log10(max(best_tt.comments + best_tt.shares, 1) + 1) * 3.2,
            )
            exp_score = round(min(99.9, x_power + tt_power + 10.0), 1)
            raw_picks.append(
                TodayExplosionPick(
                    rank=0,
                    signal_type="CROSS_PLATFORM_BOOM",
                    signal_label="🔥 NỔ CẢ X + TIKTOK",
                    category=category,
                    content_angle=angle,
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
            continue

        # Detect strong debate / comment-heavy X topics
        comment_ratio = (t.total_comments / max(t.estimated_views, 1)) if t.estimated_views > 0 else 0.0
        is_debate = (
            t.total_comments >= 80
            and (comment_ratio >= 0.0012 or any(tag in " ".join(t.shock_tags) for tag in ("Tranh cãi", "Bị chỉ trích", "Xin lỗi", "Chính trị")))
        )

        if is_debate:
            exp_score = round(min(97.5, x_power * 1.12 + 16.0 + (t.shock_score * 0.18)), 1)
            raw_picks.append(
                TodayExplosionPick(
                    rank=0,
                    signal_type="CONTROVERSY_DEBATE",
                    signal_label="⚔️ TRANH LUẬN GẮT X (24H)",
                    category=category,
                    content_angle="Đặt câu hỏi 2 phe đối đầu cực gắt — tối ưu tỷ lệ comment để đẩy thuật toán TikTok",
                    explosion_score=exp_score,
                    vi_title=t.vi_title or t.keyword,
                    vi_description=t.vi_description,
                    why_explode_today=(
                        f"Tỷ lệ bình luận cực dày {age_txt} ({t.total_comments:,} bình luận / {t.estimated_views:,} views trên X Nhật). "
                        f"Chủ đề tranh luận mạnh giúp video TikTok giữ chân người xem ở phần bình luận lâu gấp 2–3 lần!"
                    ),
                    suggested_format="Video 40–55s: Trích 2 bình luận đối lập của netizen Nhật + câu hỏi chốt 'Bạn đứng về phe nào?'",
                    x_keyword=t.keyword,
                    x_views=t.estimated_views,
                    x_comments=t.total_comments,
                    x_url=t.top_tweet_url or t.x_search_url,
                    shock_tags=t.shock_tags[:3],
                    hours_ago=t.hours_ago,
                    source_text=t.sample_post_text or t.keyword,
                )
            )
        elif t.is_shock_news and (t.estimated_views >= 4_000 or t.total_comments >= 8):
            exp_score = round(min(98.5, x_power * 1.15 + 18.0 + (t.shock_score * 0.2)), 1)
            raw_picks.append(
                TodayExplosionPick(
                    rank=0,
                    signal_type="X_TO_TIKTOK_GAP",
                    signal_label="⚡ CƠ HỘI VÀNG X → TIKTOK",
                    category=category,
                    content_angle=angle,
                    explosion_score=exp_score,
                    vi_title=t.vi_title or t.keyword,
                    vi_description=t.vi_description,
                    why_explode_today=(
                        f"Bùng nổ trên X Nhật {age_txt} ({t.estimated_views:,} views, {t.total_comments:,} bình luận) "
                        f"nhưng CHƯA bão hòa trên TikTok 24h — làm video ngắn dùng ngôn từ an toàn TikTok ngay hôm nay sẽ đón đầu sóng tìm kiếm!"
                    ),
                    suggested_format="Tin nóng 45s (Hook 3s giật tít an toàn TikTok + 4 nhịp diễn biến + phản ứng netizen Nhật)",
                    x_keyword=t.keyword,
                    x_views=t.estimated_views,
                    x_comments=t.total_comments,
                    x_url=t.top_tweet_url or t.x_search_url,
                    shock_tags=t.shock_tags[:3],
                    hours_ago=t.hours_ago,
                    source_text=t.sample_post_text or t.keyword,
                )
            )
        elif t.estimated_views >= 50_000 or t.tweet_volume >= 5_000 or idx_t < 28:
            # Broaden diversity with trending Japan culture / economy / lifestyle / sports waves
            base_wave = x_power * 0.95 + (14.0 if t.estimated_views >= 500_000 else 8.0) + max(0.0, 12.0 - idx_t * 0.35)
            exp_score = round(min(92.0, max(54.0, base_wave)), 1)
            vol_note = (
                f"{t.estimated_views:,} lượt xem & {t.total_comments:,} bình luận"
                if t.estimated_views > 0
                else "đang leo top bảng xếp hạng xu hướng X Nhật"
            )
            raw_picks.append(
                TodayExplosionPick(
                    rank=0,
                    signal_type="TRENDING_CULTURE_WAVE",
                    signal_label="🌊 TREND ĐA CHỦ ĐỀ X NHẬT",
                    category=category,
                    content_angle=angle,
                    explosion_score=exp_score,
                    vi_title=t.vi_title or t.keyword,
                    vi_description=t.vi_description,
                    why_explode_today=(
                        f"Từ khóa xu hướng nổi bật trên X Nhật {age_txt} ({vol_note}). "
                        f"Nhóm chủ đề {category.lower()} cực dễ lên xu hướng sạch trên TikTok mà KHÔNG lo vi phạm chính sách!"
                    ),
                    suggested_format="Clip 30–45s giải mã nhanh trend Nhật + liên hệ thú vị cho khán giả Việt/Nhật",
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
        if v.plays < 500 and not v.is_shock_news:
            continue
        tt_score = round(
            min(
                96.5,
                v.shock_score * 0.62
                + min(26.0, math.log10(max(v.plays, 100)) * 4.0)
                + min(16.0, math.log10(max(v.comments + v.shares, 1) + 1) * 4.2),
            ),
            1,
        )
        category, angle = _infer_category_and_angle(f"{v.title} {v.vi_title}", "TikTok JP", v.shock_tags)
        raw_picks.append(
            TodayExplosionPick(
                rank=0,
                signal_type="TIKTOK_VELOCITY_BOOM",
                signal_label="📈 NỔ VIEW TIKTOK 24H",
                category=category,
                content_angle=angle,
                explosion_score=tt_score,
                vi_title=v.vi_title or v.title,
                vi_description=v.vi_description,
                why_explode_today=(
                    f"Video mới đăng {v.hours_ago}h trước đã kéo {v.plays:,} lượt xem (~{v.views_per_hour:,} view/giờ), "
                    f"{v.comments:,} bình luận và {v.shares:,} chia sẻ trên TikTok Nhật!"
                ),
                suggested_format="Việt hóa / chuyển thể cấu trúc hook TikTok Nhật (30–50s) + góc nhìn so sánh Nhật – Việt",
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

    # 3. Strict topic deduplication + balanced category/signal diversity
    raw_picks.sort(key=lambda p: p.explosion_score, reverse=True)

    unique_picks: List[TodayExplosionPick] = []
    seen_sigs: List[Set[str]] = []
    seen_titles: Set[str] = set()

    for p in raw_picks:
        norm_title = re.sub(r"\s+", " ", (p.vi_title or p.x_keyword).strip().lower())[:48]
        if norm_title and norm_title in seen_titles:
            continue
        toks = _extract_jp_tokens(f"{p.x_keyword} {p.tiktok_title} {p.source_text[:120]}")
        # Strict 1-story-1-card rule so the same incident doesn't repeat 4 times
        is_dup = any(toks and s and len(toks & s) >= 2 for s in seen_sigs)
        if is_dup:
            continue
        seen_sigs.append(toks)
        if norm_title:
            seen_titles.add(norm_title)
        unique_picks.append(p)

    # Balance signal types so the user always sees a diverse mix instead of 100% one bucket
    buckets: dict[str, List[TodayExplosionPick]] = {
        "CROSS_PLATFORM_BOOM": [],
        "X_TO_TIKTOK_GAP": [],
        "CONTROVERSY_DEBATE": [],
        "TIKTOK_VELOCITY_BOOM": [],
        "TRENDING_CULTURE_WAVE": [],
    }
    for p in unique_picks:
        buckets.setdefault(p.signal_type, []).append(p)

    selected: List[TodayExplosionPick] = []
    selected_ids: Set[int] = set()

    # Guaranteed diverse quota first (round-robin from every available bucket)
    quotas = [
        ("CROSS_PLATFORM_BOOM", 4),
        ("X_TO_TIKTOK_GAP", 5),
        ("CONTROVERSY_DEBATE", 4),
        ("TIKTOK_VELOCITY_BOOM", 4),
        ("TRENDING_CULTURE_WAVE", 5),
    ]
    for sig, limit in quotas:
        for item in buckets.get(sig, [])[:limit]:
            if id(item) not in selected_ids and len(selected) < top_n:
                selected.append(item)
                selected_ids.add(id(item))

    # Fill any remaining slots up to top_n by highest explosion_score
    for item in unique_picks:
        if len(selected) >= top_n:
            break
        if id(item) not in selected_ids:
            selected.append(item)
            selected_ids.add(id(item))

    # Final ordering: sort by explosion_score descending so the strongest ideas appear first
    selected.sort(key=lambda p: p.explosion_score, reverse=True)

    for idx, p in enumerate(selected, start=1):
        p.rank = idx

    return selected
