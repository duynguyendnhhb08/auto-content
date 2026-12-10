from __future__ import annotations

import asyncio
import math
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import httpx
from bs4 import BeautifulSoup

from app.config import has_active_x_api
from app.models import AppSettings, TrendItem, ViralTweetItem, XPostItem
from app.services.vi_translator import translate_batch_ja_to_vi
from app.services.x_providers import X_JAPAN_SHOCK_NEWS_QUERY, search_x_with_provider

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}

# Japanese shock / controversy / incident / breaking news signals on X
SHOCK_SIGNALS: Dict[str, str] = {
    "速報": "Tin khẩn X",
    "逮捕": "Vụ án / Bắt giữ",
    "容疑": "Nghi phạm",
    "突き落とし": "Sự cố nghiêm trọng",
    "事件": "Vụ án / Sự cố",
    "事故": "Tai nạn",
    "炎上": "Bùng nổ tranh cãi",
    "謝罪": "Xin lỗi / Phốt",
    "拒否": "Gây phẫn nộ",
    "批判": "Bị chỉ trích mạnh",
    "物議": "Gây tranh cãi",
    "賛否": "Tranh luận 2 phe",
    "激怒": "Dư luận phẫn nộ",
    "問題": "Vấn đề xã hội",
    "トラブル": "Rắc rối / Drama",
    "ミサイル": "Cảnh báo an ninh",
    "地震": "Thiên tai",
    "津波": "Thiên tai",
    "障害": "Sự cố hệ thống",
    "強盗": "Tội phạm",
    "殺": "Án mạng / Bạo lực",
    "暴行": "Bạo lực",
    "判決": "Phán quyết tòa án",
    "懲役": "Án tù",
    "詐欺": "Lừa đảo",
    "不倫": "Scandal tình ái",
    "引退": "Sốc giải trí",
    "解雇": "Sa thải / Phốt",
    "処分": "Xử phạt",
    "禁止": "Tranh cãi quy định",
    "見直し": "Tranh luận chính sách",
    "値上げ": "Bức xúc giá cả",
    "駅": "Sự việc nhà ga",
    "電車": "Sự cố tàu điện",
    "外国人": "Tranh cãi xã hội",
    "極秘": "Tiết lộ gây sốc",
    "暴露": "Bóc phốt",
    "疑惑": "Nghi vấn",
    "被害": "Nạn nhân / Thiệt hại",
    "倒産": "Phá sản",
    "閉鎖": "Đóng cửa",
    "高圧的": "Gây phẫn nộ",
    "カスハラ": "Quấy rối / Ứng xử",
    "緊急": "Khẩn cấp",
    "警報": "Cảnh báo",
    "爆発": "Nổ / Hỏa hoạn",
    "火災": "Hỏa hoạn",
    "規制": "Quy định gây tranh cãi",
    "デモ": "Biểu tình / Phản đối",
    "政府": "Chính trị / Xã hội",
    "国会": "Chính trị",
    "警察": "Cảnh sát / Pháp luật",
    "死亡": "Sự cố nghiêm trọng",
    "搬送": "Sự cố khẩn cấp",
    "裏金": "Bê bối chính trị",
    "発覚": "Phát hiện gây sốc",
    "不祥事": "Scandal / Phốt",
    "停電": "Sự cố hạ tầng",
    "運転見合わせ": "Sự cố tàu điện",
    "人身事故": "Sự việc nhà ga",
    "欠航": "Sự cố hàng không",
    "辞任": "Bê bối / Từ chức",
    "更迭": "Sa thải / Phốt",
    "書類送検": "Vụ án / Pháp luật",
    "起訴": "Vụ án / Pháp luật",
    "違法": "Vi phạm pháp luật",
    "不正": "Gian lận / Phốt",
    "流出": "Rò rỉ / Scandal",
    "サーバー": "Sự cố hệ thống",
    "システム": "Sự cố hệ thống",
    "増税": "Tranh luận chính sách",
    "減税": "Tranh luận chính sách",
    "利上げ": "Bức xúc kinh tế",
    "金利": "Kinh tế nóng",
    "暴落": "Biến động mạnh",
    "訴訟": "Tranh tụng / Pháp luật",
    "自衛官": "Tin xã hội nóng",
    "自衛隊": "Tin xã hội nóng",
    "山手線": "Sự việc nhà ga",
    "有楽町線": "Sự cố tàu điện",
}

PROMO_SPAM_KEYWORDS = (
    "プレゼント",
    "キャンペーン",
    "抽選",
    "応募",
    "フォロー",
    "ほっこり",
    "投票202",
    "トレカ",
    "毎日当たる",
    "リポストで",
)


def classify_x_shock_news(text: str, from_shock_query: bool = False) -> Tuple[bool, List[str], float, str]:
    combined = text or ""
    if any(spam in combined for spam in PROMO_SPAM_KEYWORDS):
        return False, ["Quảng cáo / Minigame"], -25.0, "Quảng cáo X"

    matched_tags: List[str] = []
    for kw, label in SHOCK_SIGNALS.items():
        if kw in combined and label not in matched_tags:
            matched_tags.append(label)

    bonus = 0.0
    is_shock = False
    genre = "X Japan Trend"

    if from_shock_query:
        is_shock = True
        bonus += 22.0
        genre = "Tin Sốc X Nhật"

    if matched_tags:
        is_shock = True
        bonus += min(28.0, len(matched_tags) * 9.0)
        if any(t in matched_tags for t in ("Sự việc nhà ga", "Sự cố tàu điện", "Sự cố nghiêm trọng", "Tai nạn", "Vụ án / Sự cố", "Tội phạm", "Vụ án / Bắt giữ")):
            genre = "Sự Cố & Pháp Luật X"
        elif any(t in matched_tags for t in ("Bùng nổ tranh cãi", "Tranh luận 2 phe", "Bị chỉ trích mạnh", "Xin lỗi / Phốt", "Gây phẫn nộ", "Rắc rối / Drama")):
            genre = "Drama & Tranh Cãi X"
        elif any(t in matched_tags for t in ("Cảnh báo an ninh", "Thiên tai", "Tin khẩn X", "Sự cố hệ thống")):
            genre = "Tin Khẩn & An Ninh X"
        else:
            genre = "Tin Sốc Xã Hội X"

    if is_shock and not matched_tags:
        matched_tags.append("Tin nóng tranh cãi X")

    return is_shock, matched_tags[:3], bonus, genre


def compute_viral_score(rank: int, tweet_volume: int, views: int, comments: int) -> float:
    rank_pts = max(0.0, 30.0 - (rank - 1) * 0.6)
    vol_pts = min(24.0, math.log10(max(tweet_volume, 10)) * 5.6)
    view_pts = min(26.0, math.log10(max(views, 100)) * 3.8)
    cmt_pts = min(20.0, math.log10(max(comments, 1) + 1) * 5.2)
    return round(min(99.9, rank_pts + vol_pts + view_pts + cmt_pts), 1)


def compute_shock_score(viral_score: float, shock_bonus: float, views: int, comments: int, is_shock_news: bool) -> float:
    base = viral_score * 0.5 + max(0.0, shock_bonus)
    eng = min(22.0, math.log10(max(comments * 25 + views // 100, 1) + 1) * 4.5)
    score = base + eng
    if not is_shock_news:
        score *= 0.45
    return round(max(5.0, min(99.9, score)), 1)


async def fetch_trends24_x_japan(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """
    Fetches live X (Twitter) Japan Trending Topics from Trends24 (100% X platform trends).
    """
    resp = await client.get("https://trends24.in/japan/", headers=HEADERS)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    first_list = soup.select_one("ol.trend-card__list")
    if not first_list:
        return []

    results: List[Dict[str, Any]] = []
    seen = set()
    noise_tokens = {"http", "https", "t.co", "www", "com", "jp", "rt"}
    for li in first_list.select("li")[:45]:
        link = li.select_one("a.trend-link")
        if not link:
            continue
        keyword = link.get_text(strip=True).lstrip("\ufe0e\ufe0f").strip()
        low = keyword.lower().lstrip("#")
        if not keyword or len(low) <= 1 or low in noise_tokens or low.startswith("http") or low in seen:
            continue
        seen.add(low)

        count_el = li.select_one("span.tweet-count")
        raw_count = count_el.get("data-count", "") if count_el else ""
        try:
            tweet_vol = int(raw_count) if raw_count else 0
        except ValueError:
            tweet_vol = 0
        # Ignore corrupted/global-token counts (> 5M for a single Japan hourly trend)
        if tweet_vol > 5_000_000:
            continue

        results.append(
            {
                "rank": len(results) + 1,
                "keyword": keyword,
                "search_query": keyword,
                "tweet_volume": tweet_vol,
                "x_search_url": f"https://x.com/search?q={urllib.parse.quote(keyword)}&f=top",
                "source": "x_trends_jp",
            }
        )
    return results


async def fetch_getdaytrends_x_japan(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """
    Secondary 100% X-platform Japan Trends source (GetDayTrends X Japan) used to expand
    coverage and keep the dashboard rich even when paid X API credits run out (402).
    """
    resp = await client.get("https://getdaytrends.com/japan/", headers=HEADERS, timeout=12.0)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    results: List[Dict[str, Any]] = []
    seen = set()
    noise_tokens = {"http", "https", "t.co", "www", "com", "jp", "rt"}
    for tr in soup.select("table.trends tr")[:45]:
        a = tr.select_one("td.main a")
        if not a:
            continue
        keyword = a.get_text(strip=True).lstrip("\ufe0e\ufe0f").strip()
        low = keyword.lower().lstrip("#")
        if not keyword or len(low) <= 1 or low in noise_tokens or low.startswith("http") or low in seen:
            continue
        seen.add(low)

        desc_el = tr.select_one("td.main span.desc")
        desc_txt = desc_el.get_text(strip=True) if desc_el else ""
        tweet_vol = 0
        if desc_txt:
            m = re.search(r"([\d,.]+)\s*([KkMm])?", desc_txt)
            if m:
                try:
                    num = float(m.group(1).replace(",", ""))
                    unit = (m.group(2) or "").lower()
                    if unit == "k":
                        num *= 1_000
                    elif unit == "m":
                        num *= 1_000_000
                    if num <= 5_000_000:
                        tweet_vol = int(num)
                except ValueError:
                    pass

        results.append(
            {
                "rank": len(results) + 1,
                "keyword": keyword,
                "search_query": keyword,
                "tweet_volume": tweet_vol,
                "x_search_url": f"https://x.com/search?q={urllib.parse.quote(keyword)}&f=top",
                "source": "getdaytrends_x_jp",
            }
        )
    return results


async def scan_x_japan(
    settings: AppSettings,
    enrich_top_n: int = 8,
) -> Tuple[List[TrendItem], List[ViralTweetItem], List[str]]:
    """
    100% X (Twitter) Japan scanner:
    - Always fetches live X Japan Trends (via Trends24 X index).
    - When an X API provider (TwitterAPI.io / X API v2 / RapidAPI / Apify) is configured:
      1) Directly hunts viral shocking/controversial Japanese NEWS tweets on X (station incidents, crimes, drama, breaking news).
      2) Enriches top X trends with real X posts, exact viewCount, likes, retweets, and replies.
    - Translates every X trend and X post into 2-3 clear Vietnamese lines describing the content.
    """
    warnings: List[str] = []
    now_iso = datetime.now(timezone.utc).isoformat()
    x_ready = has_active_x_api(settings)

    trends_raw: List[Dict[str, Any]] = []
    viral_tweets: List[ViralTweetItem] = []

    async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
        # 1. Fetch X Japan Trends from Trends24 + GetDayTrends X JP in parallel (100% X platform, free)
        t24_res, gdt_res = await asyncio.gather(
            fetch_trends24_x_japan(client),
            fetch_getdaytrends_x_japan(client),
            return_exceptions=True,
        )
        seen_kw = set()
        if isinstance(t24_res, list):
            for item in t24_res:
                low = item["keyword"].lower().lstrip("#")
                if low not in seen_kw:
                    seen_kw.add(low)
                    trends_raw.append(item)
        else:
            warnings.append(f"Không tải được Trends24 X JP: {type(t24_res).__name__}")

        if isinstance(gdt_res, list):
            for item in gdt_res:
                low = item["keyword"].lower().lstrip("#")
                if low not in seen_kw:
                    seen_kw.add(low)
                    item["rank"] = len(trends_raw) + 1
                    trends_raw.append(item)

        # 2. If X API is connected, hunt live shocking/controversial news tweets directly from X
        # Uses ONE consolidated query to stay fast and respect strict API rate limits (no 429!)
        shock_posts_from_x: List[XPostItem] = []
        x_api_failed_permanently = False
        if x_ready:
            try:
                p_list, _, used_prov, warn = await search_x_with_provider(
                    client, X_JAPAN_SHOCK_NEWS_QUERY, settings, limit=20, fetch_replies=False
                )
                if warn:
                    warnings.append(warn)
                if used_prov == "x_trends_fallback":
                    x_api_failed_permanently = True
                seen_pids = set()
                for p in p_list:
                    if p.id and p.id not in seen_pids:
                        seen_pids.add(p.id)
                        shock_posts_from_x.append(p)
            except Exception as exc:
                x_api_failed_permanently = True
                warnings.append(f"Không gọi được X API ({settings.x_provider}): {type(exc).__name__} — đang dùng nguồn X Japan Trends miễn phí.")

            shock_posts_from_x.sort(
                key=lambda p: (p.views, p.replies * 20 + p.retweets * 5 + p.likes),
                reverse=True,
            )

            # Populate Viral Shock X Tweets tab directly from X!
            for p in shock_posts_from_x[:20]:
                is_sh, tags, _, _ = classify_x_shock_news(p.text, from_shock_query=True)
                viral_tweets.append(
                    ViralTweetItem(
                        id=p.id,
                        author_name=p.author_name,
                        author_handle=p.author_handle,
                        text=p.text,
                        is_shock_news=is_sh,
                        shock_tags=tags,
                        url=p.url,
                        likes=p.likes,
                        retweets=p.retweets,
                        replies=p.replies,
                        quotes=p.quotes,
                        views=p.views,
                        views_estimated=p.views_estimated,
                        hours_ago=p.hours_ago,
                        created_at=p.created_at,
                    )
                )
        else:
            warnings.append(
                "Đang chạy ở chế độ chỉ quét X Japan Trends (chưa gắn X API key). Hãy bấm '⚙ Cài đặt API' và gắn TwitterAPI.io / X API v2 / RapidAPI / Apify để quét trực tiếp bài tin sốc, lượt xem thật (viewCount) và bình luận từ nền tảng X."
            )

        # 3. Build TrendItem list from both live X shock news posts (when X API active) + X Japan Trends
        prelim_trends: List[TrendItem] = []

        # 3a. Top viral shock news posts directly from X become top rows in the main leaderboard!
        for idx, p in enumerate(shock_posts_from_x[:20], start=1):
            is_sh, tags, bonus, genre = classify_x_shock_news(p.text, from_shock_query=True)
            cmts = p.replies + p.quotes
            v_score = compute_viral_score(idx, max(p.retweets, 50), p.views, cmts)
            s_score = compute_shock_score(v_score, bonus, p.views, cmts, is_sh)
            short_kw = p.text.replace("\n", " ").strip()[:65]
            prelim_trends.append(
                TrendItem(
                    rank=idx,
                    keyword=short_kw,
                    search_query=short_kw[:24],
                    genre=genre,
                    is_shock_news=is_sh,
                    shock_score=s_score,
                    shock_tags=tags,
                    tweet_volume=p.retweets,
                    estimated_views=p.views,
                    views_exact=not p.views_estimated,
                    total_comments=cmts,
                    total_likes=p.likes,
                    total_retweets=p.retweets,
                    viral_score=v_score,
                    sources=[f"X ({settings.x_provider})"],
                    x_search_url=p.url,
                    top_tweet_url=p.url,
                    sample_post_text=p.text[:320],
                    hours_ago=p.hours_ago,
                    updated_at=now_iso,
                )
            )

        # 3b. For high-rate-limit providers (not twitterapi_io free tier), enrich top trends;
        # for twitterapi_io, avoid firing extra scan calls so we never hit 429 (detailed X posts load on demand when clicking 'Soi X')
        enriched_map: Dict[str, List[XPostItem]] = {}
        if x_ready and not x_api_failed_permanently and trends_raw and settings.x_provider != "twitterapi_io":
            sem = asyncio.Semaphore(3)

            async def _enrich_trend(kw: str):
                async with sem:
                    try:
                        p_list, _, _, _ = await search_x_with_provider(
                            client, kw, settings, limit=8, fetch_replies=False
                        )
                        return kw, p_list
                    except Exception:
                        return kw, []

            enr_res = await asyncio.gather(*[_enrich_trend(t["keyword"]) for t in trends_raw[: min(enrich_top_n, 5)]])
            for kw, p_list in enr_res:
                enriched_map[kw] = p_list

        for raw in trends_raw[:50]:
            kw = raw["keyword"]
            t_posts = enriched_map.get(kw, [])
            sample_text = t_posts[0].text[:280] if t_posts else ""
            top_url = t_posts[0].url if t_posts else ""

            tweet_vol = int(raw["tweet_volume"] or 0)
            if t_posts:
                views = sum(p.views for p in t_posts)
                views_exact = any(not p.views_estimated for p in t_posts)
                comments = sum(p.replies + p.quotes for p in t_posts)
                likes = sum(p.likes for p in t_posts)
                rts = sum(p.retweets for p in t_posts)
            else:
                views = tweet_vol * 260 if tweet_vol > 0 else 0
                views_exact = False
                comments = max(10, int(tweet_vol * 0.08)) if tweet_vol > 0 else 0
                likes = 0
                rts = 0

            is_sh, tags, bonus, genre = classify_x_shock_news(f"{kw} {sample_text}", from_shock_query=False)
            v_score = compute_viral_score(raw["rank"], tweet_vol, views, comments)
            s_score = compute_shock_score(v_score, bonus, views, comments, is_sh)

            prelim_trends.append(
                TrendItem(
                    rank=len(prelim_trends) + 1,
                    keyword=kw,
                    search_query=kw,
                    genre=genre,
                    is_shock_news=is_sh,
                    shock_score=s_score,
                    shock_tags=tags,
                    tweet_volume=tweet_vol,
                    estimated_views=views,
                    views_exact=views_exact,
                    total_comments=comments,
                    total_likes=likes,
                    total_retweets=rts,
                    viral_score=v_score,
                    sources=["X Japan Trends" + (f" + {settings.x_provider}" if t_posts else "")],
                    x_search_url=raw["x_search_url"],
                    top_tweet_url=top_url,
                    sample_post_text=sample_text,
                    hours_ago=1.0,
                    updated_at=now_iso,
                )
            )

        # Sort shock/controversy news first, then by shock_score & comments
        prelim_trends.sort(key=lambda t: (t.is_shock_news, t.shock_score, t.total_comments, t.tweet_volume), reverse=True)
        for new_rank, t in enumerate(prelim_trends, start=1):
            t.rank = new_rank

        # 4. Translate ALL X items to Vietnamese with 2-3 line clear descriptions!
        titles_jp = [t.keyword for t in prelim_trends]
        samples_jp = [t.sample_post_text[:260] for t in prelim_trends]
        vt_jp = [v.text[:280] for v in viral_tweets]

        vi_titles, vi_samples, vi_vt = await asyncio.gather(
            translate_batch_ja_to_vi(client, titles_jp, concurrency=10),
            translate_batch_ja_to_vi(client, samples_jp, concurrency=10),
            translate_batch_ja_to_vi(client, vt_jp, concurrency=8),
        )

        for idx, t in enumerate(prelim_trends):
            t.vi_title = vi_titles[idx] or t.keyword
            vi_s = vi_samples[idx]
            lines: List[str] = []
            if vi_s:
                age_str = f" (đăng {t.hours_ago}h trước)" if t.hours_ago is not None else " (trong 24h)"
                lines.append(f"Nội dung nổi bật trên X Nhật{age_str}: {vi_s}")
                if t.shock_tags:
                    lines.append(
                        f"Góc độ chú ý (24h): Nhóm {', '.join(t.shock_tags).lower()} — đạt {t.estimated_views:,} lượt xem & {t.total_comments:,} bình luận/quote trong 24h qua."
                    )
            else:
                tag_str = f" ({', '.join(t.shock_tags)})" if t.shock_tags else ""
                vol_str = f" với khoảng {t.tweet_volume:,} bài đăng" if t.tweet_volume else ""
                lines.append(f"Chủ đề \"{t.vi_title}\"{tag_str} đang lọt top xu hướng 24h trên nền tảng X tại Nhật Bản{vol_str}.")
                lines.append("Gắn X API trong '⚙ Cài đặt API' để kéo toàn bộ bài đăng X trong 24h, lượt xem thật (viewCount) và bình luận chi tiết.")
            t.vi_description = "\n".join(lines[:3])

        for idx, v in enumerate(viral_tweets):
            tr = vi_vt[idx]
            if tr:
                v.vi_description = (
                    f"{tr}\n"
                    f"Tương tác trực tiếp trên X: {v.views:,} lượt xem • {v.replies + v.quotes:,} bình luận/quote • {v.retweets:,} RT • {v.likes:,} like."
                )

    return prelim_trends, viral_tweets, warnings
