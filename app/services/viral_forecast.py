from __future__ import annotations

import asyncio
import hashlib
import math
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Set, Tuple
from xml.etree import ElementTree as ET

import httpx

from app.models import ChannelSignalItem, ViewerTasteCluster, ViralForecastScanResult
from app.services.tiktok_safety import sanitize_tiktok_text_vi
from app.services.vi_translator import translate_batch_ja_to_vi

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}

YOUTUBE_JP_CHANNELS: List[Tuple[str, str, str]] = [
    ("ANNnewsCH (TV Asahi)", "UCGCZAYq5Xxojl_tSXcVJhiQ", "Tin Nóng & Xã Hội Nhật"),
    ("TBS NEWS DIG", "UC6AG81pAkf6Lbi_1VC5NmPA", "Tin Nóng & Xã Hội Nhật"),
    ("日テレNEWS (NTV)", "UCuTAXTexrhetbOe3zgskJBQ", "Tin Nóng & Xã Hội Nhật"),
    ("テレ東BIZ (TV Tokyo)", "UCkKVQ_GNjd8FbAuT6xDcWgg", "Kinh Tế & Tiêu Dùng Nhật"),
]

HATENA_JP_FEEDS: List[Tuple[str, str, str]] = [
    ("Hatena Xã Hội", "https://b.hatena.ne.jp/hotentry/social.rss", "Tin Nóng & Xã Hội Nhật"),
    ("Hatena Giải Trí", "https://b.hatena.ne.jp/hotentry/entertainment.rss", "Giải Trí & Showbiz Nhật"),
    ("Hatena Đời Sống", "https://b.hatena.ne.jp/hotentry/life.rss", "Đời Sống & Mẹo Hay Nhật"),
    ("Hatena Chuyện Lạ / Viral", "https://b.hatena.ne.jp/hotentry/fun.rss", "Chuyện Lạ & Viral Nhật"),
]


def _make_id(prefix: str, key: str) -> str:
    return f"{prefix}_{hashlib.md5(key.encode('utf-8', errors='ignore')).hexdigest()[:10]}"


def _parse_hours_ago(dt_str: str) -> Optional[float]:
    if not dt_str:
        return None
    now = datetime.now(timezone.utc)
    try:
        dt = parsedate_to_datetime(dt_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.05, round((now - dt.astimezone(timezone.utc)).total_seconds() / 3600.0, 1))
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.05, round((now - dt.astimezone(timezone.utc)).total_seconds() / 3600.0, 1))
    except Exception:
        return None


def _parse_traffic_num(raw: str) -> int:
    if not raw:
        return 0
    m = re.search(r"([\d,]+)\s*([KkMm])?", raw)
    if not m:
        return 0
    try:
        val = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").lower()
        if unit == "k":
            val *= 1_000
        elif unit == "m":
            val *= 1_000_000
        return int(val)
    except ValueError:
        return 0


def _infer_taste_category(text: str, default_cat: str) -> Tuple[str, str]:
    hay = (text or "").lower()
    if any(k in hay for k in ("天気", "天候", "暖冬", "雪", "台風", "地震", "気温", "気象", "寒波")):
        return (
            "Thời Tiết & Đời Sống Nhật",
            "Video cảnh báo/mẹo chuẩn bị thời tiết cuối năm tại Nhật — cực dễ được lưu & chia sẻ",
        )
    if any(k in hay for k in ("株", "円", "ボーナス", "金利", "物価", "値上げ", "税", "市場", "経済", "年収", "給料", "企業", "決算")):
        return (
            "Kinh Tế & Tiêu Dùng Nhật",
            "So sánh giá cả / thu nhập / chính sách Nhật – Việt đánh trúng tâm lý người trẻ",
        )
    if any(k in hay for k in ("アニメ", "映画", "ゲーム", "steam", "ライブ", "アイドル", "俳優", "女優", "歌手", "ミセス", "ドラマ", "漫画", "紅白", "葬儀", "結婚", "引退")):
        return (
            "Giải Trí & Showbiz Nhật",
            "Tin nhanh 30s kèm ảnh/clip reaction — bắt sóng tìm kiếm fan Nhật & cộng đồng yêu văn hóa Nhật",
        )
    if any(k in hay for k in ("ai", "アプリ", "iphone", "google", "aws", "サーバー", "技術", "ロボット", "宇宙", "シミュレータ", "ガジェット", "システム")):
        return (
            "Công Nghệ & Xu Hướng Lạ",
            "Review nhanh món đồ/công nghệ/game độc lạ Nhật — giữ chân người xem nhờ yếu tố tò mò 3 giây đầu",
        )
    if any(k in hay for k in ("料理", "グルメ", "菓子", "ラーメン", "寿司", "京都", "旅行", "ホテル", "ダイエット", "健康", "睡眠", "レシピ", "カフェ")):
        return (
            "Đời Sống & Ẩm Thực Nhật",
            "Content sạch 100% — gợi ý ăn uống/du lịch/mẹo sống kiểu Nhật cực dễ ăn đề xuất TikTok",
        )
    if any(k in hay for k in ("事件", "容疑", "逮捕", "事故", "ミサイル", "自衛隊", "裁判", "訴訟", "問題", "炎上", "批判", "駅", "電車", "空港", "病院")):
        return (
            "Tin Nóng & Xã Hội Nhật",
            "Bản tin nhanh 45s (đã thay từ nhạy cảm bằng từ đồng nghĩa an toàn TikTok) + câu hỏi tranh luận cuối clip",
        )
    return (
        default_cat,
        "Khai thác theo góc nhìn 'Người Nhật hôm nay đang phát sốt vì điều gì?' + CTA kéo bình luận",
    )


def _extract_tokens(text: str) -> Set[str]:
    stop = {"ニュース", "速報", "日本", "今日", "動画", "話題", "発表", "最新", "説明", "ライブ"}
    out: Set[str] = set()
    for m in re.findall(r"[\u4E00-\u9FFF]{2,8}|[\u30A0-\u30FF]{3,12}|[A-Za-z0-9]{3,16}", text or ""):
        low = m.lower()
        if low not in stop:
            out.add(low)
    return out


async def fetch_google_trends_jp(client: httpx.AsyncClient) -> List[ChannelSignalItem]:
    resp = await client.get("https://trends.google.com/trending/rss?geo=JP", headers=HEADERS, timeout=10.0)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"ht": "https://trends.google.com/trending/rss"}

    signals: List[ChannelSignalItem] = []
    for idx, item in enumerate(root.findall(".//item")[:15], start=1):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        traffic_str = (item.findtext("ht:approx_traffic", namespaces=ns) or "").strip()
        traffic_val = _parse_traffic_num(traffic_str)
        pub = (item.findtext("pubDate") or "").strip()
        hrs = _parse_hours_ago(pub)

        news_titles = [
            (el.text or "").strip()
            for el in item.findall(".//ht:news_item_title", namespaces=ns)
            if (el.text or "").strip()
        ]
        news_url = (item.findtext(".//ht:news_item_url", namespaces=ns) or "").strip()
        link = news_url or f"https://trends.google.com/trending?geo=JP"
        context_jp = f"{title} — {news_titles[0]}" if news_titles else title

        cat, angle = _infer_taste_category(context_jp, "Xu Hướng Tìm Kiếm Google JP")
        rank_bonus = max(0.0, 20.0 - (idx - 1) * 1.4)
        heat = round(min(99.0, 56.0 + rank_bonus + min(22.0, math.log10(max(traffic_val, 100)) * 4.5)), 1)

        signals.append(
            ChannelSignalItem(
                id=_make_id("ggjp", title),
                channel_group="google_trends",
                channel_name="Google Trends JP",
                category=cat,
                title_jp=context_jp[:180],
                url=link,
                metric_label=f"{traffic_str or 'Đang tăng vọt'} lượt tìm",
                metric_value=traffic_val,
                heat_score=heat,
                hours_ago=hrs,
                published_at=pub[:25],
                suggested_tiktok_angle=angle,
            )
        )
    return signals


async def fetch_youtube_jp_channel(
    client: httpx.AsyncClient, ch_name: str, ch_id: str, default_cat: str
) -> List[ChannelSignalItem]:
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch_id}"
    resp = await client.get(url, headers=HEADERS, timeout=10.0)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/"}

    items: List[ChannelSignalItem] = []
    for entry in root.findall("a:entry", ns)[:12]:
        title = (entry.findtext("a:title", namespaces=ns) or "").strip()
        if not title:
            continue
        pub = (entry.findtext("a:published", namespaces=ns) or "").strip()
        hrs = _parse_hours_ago(pub)
        # Keep fresh videos (within 36h, prioritizing <=24h)
        if hrs is not None and hrs > 36.0:
            continue
        link_el = entry.find("a:link", ns)
        link = link_el.attrib.get("href", "") if link_el is not None else ""
        stat = entry.find(".//m:statistics", ns)
        views = int(stat.attrib.get("views", "0")) if stat is not None else 0
        vph = int(views / max(hrs or 1.0, 0.4))

        cat, angle = _infer_taste_category(title, default_cat)
        heat = round(
            min(
                98.0,
                42.0
                + min(30.0, math.log10(max(views, 10)) * 6.2)
                + min(24.0, math.log10(max(vph, 10)) * 5.2),
            ),
            1,
        )
        items.append(
            ChannelSignalItem(
                id=_make_id("ytjp", link or title),
                channel_group="youtube_jp",
                channel_name=f"YouTube • {ch_name}",
                category=cat,
                title_jp=title[:180],
                url=link,
                metric_label=f"{views:,} views ({vph:,}/h)",
                metric_value=views,
                heat_score=heat,
                hours_ago=hrs,
                published_at=pub[:16].replace("T", " ") + " UTC" if pub else "",
                suggested_tiktok_angle=angle,
            )
        )
    # Return top 5 fastest/highest-view videos per channel
    items.sort(key=lambda x: (x.heat_score, x.metric_value), reverse=True)
    return items[:5]


async def fetch_hatena_jp_feed(
    client: httpx.AsyncClient, feed_name: str, feed_url: str, default_cat: str
) -> List[ChannelSignalItem]:
    resp = await client.get(feed_url, headers=HEADERS, timeout=10.0)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)

    items: List[ChannelSignalItem] = []
    for el in root.iter():
        if not el.tag.endswith("item"):
            continue
        title = ""
        link = ""
        pub = ""
        bm = 0
        for ch in el:
            tag = ch.tag.split("}")[-1].lower()
            if tag == "title" and ch.text:
                title = ch.text.strip()
            elif tag == "link" and ch.text:
                link = ch.text.strip()
            elif tag == "date" and ch.text:
                pub = ch.text.strip()
            elif tag == "bookmarkcount" and ch.text:
                try:
                    bm = int(ch.text.strip())
                except ValueError:
                    bm = 0
        if not title or bm < 15:
            continue
        # Exclude Yahoo domains per strict user rule
        if "yahoo.co.jp" in link.lower():
            continue
        hrs = _parse_hours_ago(pub)
        if hrs is not None and hrs > 36.0:
            continue

        cat, angle = _infer_taste_category(title, default_cat)
        heat = round(min(97.0, 46.0 + min(42.0, math.log10(max(bm, 10)) * 16.5)), 1)
        items.append(
            ChannelSignalItem(
                id=_make_id("htn", link or title),
                channel_group="hatena_jp",
                channel_name=feed_name,
                category=cat,
                title_jp=title[:180],
                url=link,
                metric_label=f"{bm:,} lượt lưu & bàn luận",
                metric_value=bm,
                heat_score=heat,
                hours_ago=hrs,
                published_at=pub[:16].replace("T", " ") if pub else "",
                suggested_tiktok_angle=angle,
            )
        )
    items.sort(key=lambda x: x.metric_value, reverse=True)
    return items[:6]


async def fetch_gigazine_jp(client: httpx.AsyncClient) -> List[ChannelSignalItem]:
    resp = await client.get("https://gigazine.net/news/rss_2.0/", headers=HEADERS, timeout=10.0)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)

    items: List[ChannelSignalItem] = []
    for idx, it in enumerate(root.findall(".//item")[:8], start=1):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = (it.findtext("pubDate") or "").strip()
        if not title:
            continue
        hrs = _parse_hours_ago(pub)
        if hrs is not None and hrs > 30.0:
            continue
        cat, angle = _infer_taste_category(title, "Công Nghệ & Xu Hướng Lạ")
        heat = round(max(58.0, 78.0 - (idx - 1) * 2.2), 1)
        items.append(
            ChannelSignalItem(
                id=_make_id("ggz", link or title),
                channel_group="gigazine_jp",
                channel_name="GIGAZINE Japan",
                category=cat,
                title_jp=title[:180],
                url=link,
                metric_label="Tin công nghệ/độc lạ mới",
                metric_value=max(1, 100 - idx * 8),
                heat_score=heat,
                hours_ago=hrs,
                published_at=pub[:22],
                suggested_tiktok_angle=angle,
            )
        )
    return items[:6]


async def scan_viral_forecast_channels() -> ViralForecastScanResult:
    """
    Scans Google Trends Japan + 4 major Japanese YouTube video channels +
    4 Hatena HotEntry Japanese reader-taste channels + GIGAZINE Japan in parallel (~2-4s).
    Zero Yahoo sources, zero paid API keys required.
    """
    warnings: List[str] = []
    sources_ok: List[str] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
        tasks = [fetch_google_trends_jp(client)]
        task_labels = ["Google Trends JP"]

        for ch_name, ch_id, cat in YOUTUBE_JP_CHANNELS:
            tasks.append(fetch_youtube_jp_channel(client, ch_name, ch_id, cat))
            task_labels.append(f"YouTube {ch_name}")

        for f_name, f_url, cat in HATENA_JP_FEEDS:
            tasks.append(fetch_hatena_jp_feed(client, f_name, f_url, cat))
            task_labels.append(f_name)

        tasks.append(fetch_gigazine_jp(client))
        task_labels.append("GIGAZINE Japan")

        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_signals: List[ChannelSignalItem] = []
        for label, res in zip(task_labels, results):
            if isinstance(res, list):
                if res:
                    sources_ok.append(label)
                    all_signals.extend(res)
            else:
                warnings.append(f"Tạm không tải được {label} ({type(res).__name__})")

        # Cross-channel overlap boost: if a topic appears on Google Trends + YouTube + Hatena, boost its heat!
        token_list = [(s, _extract_tokens(s.title_jp)) for s in all_signals]
        for idx_a, (sig_a, toks_a) in enumerate(token_list):
            if not toks_a:
                continue
            matched_groups = {sig_a.channel_group}
            for idx_b, (sig_b, toks_b) in enumerate(token_list):
                if idx_a == idx_b or sig_b.channel_group in matched_groups:
                    continue
                if len(toks_a & toks_b) >= 2:
                    matched_groups.add(sig_b.channel_group)
            sig_a.cross_channel_hits = len(matched_groups)
            if sig_a.cross_channel_hits >= 2:
                sig_a.heat_score = round(min(99.9, sig_a.heat_score + (sig_a.cross_channel_hits - 1) * 7.5), 1)

        # Deduplicate exact/near-duplicate URLs or titles while preserving balanced channel mix
        all_signals.sort(key=lambda s: (s.cross_channel_hits, s.heat_score), reverse=True)
        deduped: List[ChannelSignalItem] = []
        seen_urls: Set[str] = set()
        seen_keys: Set[str] = set()
        for s in all_signals:
            key = re.sub(r"\s+", "", s.title_jp.lower())[:36]
            if (s.url and s.url in seen_urls) or (key and key in seen_keys):
                continue
            if s.url:
                seen_urls.add(s.url)
            if key:
                seen_keys.add(key)
            deduped.append(s)

        # Keep a balanced mix across all 4 Japanese channel groups (up to 42 total)
        by_group: Dict[str, List[ChannelSignalItem]] = {
            "google_trends": [],
            "youtube_jp": [],
            "hatena_jp": [],
            "gigazine_jp": [],
        }
        for s in deduped:
            by_group.setdefault(s.channel_group, []).append(s)

        top_signals: List[ChannelSignalItem] = []
        picked_ids: Set[str] = set()
        for grp, quota in (("google_trends", 10), ("youtube_jp", 14), ("hatena_jp", 14), ("gigazine_jp", 5)):
            for s in by_group.get(grp, [])[:quota]:
                if s.id not in picked_ids:
                    top_signals.append(s)
                    picked_ids.add(s.id)
        for s in deduped:
            if len(top_signals) >= 42:
                break
            if s.id not in picked_ids:
                top_signals.append(s)
                picked_ids.add(s.id)
        top_signals.sort(key=lambda s: (s.cross_channel_hits, s.heat_score), reverse=True)

        # Batch translate JP titles to Vietnamese
        vi_titles = await translate_batch_ja_to_vi(
            client, [s.title_jp for s in top_signals], concurrency=10
        )
        for idx, s in enumerate(top_signals):
            vi_clean = sanitize_tiktok_text_vi(vi_titles[idx] or s.title_jp)
            s.vi_title = vi_clean
            age_txt = f"đăng {s.hours_ago}h trước" if s.hours_ago is not None else "trong 24h qua"
            cross_txt = (
                f" • Đang phủ sóng đồng thời {s.cross_channel_hits} nhóm kênh Nhật!"
                if s.cross_channel_hits >= 2
                else ""
            )
            s.vi_description = (
                f"[{s.channel_name} • {age_txt}] {vi_clean}\n"
                f"Sức nóng: {s.metric_label}{cross_txt} — Gợi ý: {s.suggested_tiktok_angle}."
            )

    # Compute Viewer Taste Clusters across all scanned signals
    cat_map: Dict[str, List[ChannelSignalItem]] = {}
    for s in top_signals:
        cat_map.setdefault(s.category, []).append(s)

    total_n = max(len(top_signals), 1)
    taste_clusters: List[ViewerTasteCluster] = []
    for cat, items in cat_map.items():
        avg_h = round(sum(i.heat_score for i in items) / len(items), 1)
        share = round((len(items) / total_n) * 100.0, 1)
        kws = [i.vi_title[:42] for i in items[:3]]
        taste_clusters.append(
            ViewerTasteCluster(
                category=cat,
                signal_count=len(items),
                share_pct=share,
                avg_heat=avg_h,
                top_keywords=kws,
            )
        )
    taste_clusters.sort(key=lambda c: (c.signal_count, c.avg_heat), reverse=True)

    return ViralForecastScanResult(
        scanned_at=now_iso,
        sources_scanned=sources_ok,
        total_signals=len(top_signals),
        google_trends_count=sum(1 for s in top_signals if s.channel_group == "google_trends"),
        youtube_count=sum(1 for s in top_signals if s.channel_group == "youtube_jp"),
        hatena_count=sum(1 for s in top_signals if s.channel_group == "hatena_jp"),
        gigazine_count=sum(1 for s in top_signals if s.channel_group == "gigazine_jp"),
        taste_clusters=taste_clusters,
        signals=top_signals,
        warnings=warnings,
    )
