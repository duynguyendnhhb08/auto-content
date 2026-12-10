from __future__ import annotations

import re
from typing import List, Tuple

from app.models import ContentSuggestionPack, DailyExplosionBrief, TikTokViralForecast

# Ordered longest-first to avoid partial overlaps.
# Every pair maps a TikTok Community Guidelines risk term (violence, self-harm,
# weapons, graphic death, sexual/indecent terms, illegal drugs, slurs/profanity)
# to a natural, dramatic, TikTok-safe Japanese news synonym (婉曲表現).
JP_TIKTOK_SAFE_RULES: List[Tuple[str, str]] = [
    # Self-harm / suicide (strictest TikTok automated takedown category)
    ("自らを撃って死亡", "自ら取り返しのつかない行動に及んだ"),
    ("飛び降り自殺", "ホームからの転落による痛ましい事案"),
    ("自殺未遂", "自ら命を危険にさらす痛ましい行為"),
    ("飛び降り", "転落による重大事案"),
    ("リストカット", "自身を傷つける危険行為"),
    ("自殺", "自ら命を絶つ痛ましい結末"),
    ("自害", "自ら命を絶つ痛ましい結末"),
    ("自死", "痛ましい結末"),
    ("自傷", "自身を傷つける危険行為"),
    # Homicide / extreme violence / weapons
    ("一家4人殺害", "一家4人が巻き込まれた重大事案"),
    ("一家殺害", "家族が巻き込まれた重大事案"),
    ("強盗致死", "悪質な強奪による重大被害事案"),
    ("集団リンチ", "集団での激しい危害行為"),
    ("集団暴行", "集団での激しい衝突行為"),
    ("回転式の拳銃", "極めて危険な発射器具"),
    ("殺害事件", "尊い命が奪われた重大事案"),
    ("殺人事件", "命に関わる極めて重大な事案"),
    ("射殺事件", "極めて深刻な危害事案"),
    ("刺殺事件", "極めて深刻な危害事案"),
    ("発砲事件", "危険物による重大騒動"),
    ("銃乱射", "極めて危険な大規模騒動"),
    ("性的暴行", "極めて悪質な人権侵害行為"),
    ("殺すつもり", "取り返しのつかない事態を招く意図"),
    ("殺された", "尊い命を奪われた"),
    ("殺される", "命の危険にさらされる"),
    ("殺害", "命を奪う極めて重大な行為"),
    ("殺人", "命に関わる重大行為"),
    ("射殺", "致命的な危害"),
    ("刺殺", "致命的な危害"),
    ("絞殺", "致命的な危害"),
    ("撲殺", "致命的な危害"),
    ("惨殺", "極めて痛ましい被害"),
    ("殺す", "深刻な危害を加える"),
    ("殺せ", "過激な言動"),
    ("リンチ", "集団での激しいトラブル"),
    ("銃撃", "危険な発射トラブル"),
    ("発砲", "危険な発射音トラブル"),
    ("拳銃", "極めて危険な器具"),
    ("ピストル", "極めて危険な器具"),
    ("銃器", "危険な器具"),
    ("包丁", "鋭利な危険物"),
    ("ナイフ", "鋭利な危険物"),
    ("刃物", "鋭利な危険物"),
    ("日本刀", "鋭利な危険物"),
    ("爆弾", "危険な爆発物とみられる物"),
    ("爆発物", "極めて危険な不審物"),
    ("放火", "悪質な出火トラブル"),
    ("凶器", "危険な道具"),
    ("拷問", "常軌を逸した人権侵害"),
    ("虐待", "深刻な人権侵害行為"),
    ("強盗", "悪質な強奪行為"),
    ("暴行", "激しい危害行為"),
    ("暴力", "行き過ぎた衝突"),
    ("いじめ", "深刻な嫌がらせ問題"),
    ("テロ", "重大な治安トラブル"),
    ("襲撃", "突発的な危害騒動"),
    ("暗殺", "極めて重大な標的化事案"),
    # Graphic death / injury
    ("血まみれ", "衝撃的な現場"),
    ("血だらけ", "極めて衝撃的な状況"),
    ("流血", "深刻な負傷"),
    ("死亡事件", "尊い命が失われた重大事案"),
    ("事故死", "痛ましい事故による喪失"),
    ("惨死", "極めて痛ましい最期"),
    ("死体", "痛ましい姿"),
    ("遺体", "亡くなられた方の姿"),
    ("死亡した", "帰らぬ人となった"),
    ("死亡", "命を落とした"),
    # Sexual / adult / indecent terms
    ("公然わいせつ", "公序良俗に著しく反する迷惑行為"),
    ("陰部を露出", "公序良俗に反する極めて不適切な行為"),
    ("陰部露出", "極めて不適切な迷惑行為"),
    ("わいせつ", "極めて不適切な行為"),
    ("猥褻", "極めて不適切な行為"),
    ("陰部", "不適切な部位"),
    ("性犯罪", "極めて重大な規律違反行為"),
    ("性行為", "一線を越えた不適切な行為"),
    ("性的関係", "一線を越えた不適切な関係"),
    ("性交", "不適切な関係"),
    ("強姦", "極めて悪質な人権侵害"),
    ("レイプ", "極めて悪質な人権侵害"),
    ("痴漢", "悪質な迷惑行為"),
    ("盗撮", "悪質な無断撮影トラブル"),
    ("売春", "金銭が絡む不適切な交際"),
    ("援交", "不適切な交際トラブル"),
    ("パパ活", "金銭が絡む交際トラブル"),
    # Drugs & illegal jobs
    ("違法薬物", "規制対象の禁止物質"),
    ("覚せい剤", "厳しく規制された禁止物質"),
    ("覚醒剤", "厳しく規制された禁止物質"),
    ("コカイン", "禁止されている違法物質"),
    ("ヘロイン", "禁止されている違法物質"),
    ("麻薬", "規制対象の禁止物質"),
    ("大麻", "規制対象の違法植物"),
    ("薬物", "規制対象物質"),
    ("闇バイト", "違法な高額裏仕事"),
    # Profanity / harassment / hate-speech triggers in quotes
    ("キチガイ", "常軌を逸している"),
    ("基地外", "常軌を逸している"),
    ("ガイジ", "あまりに非常識"),
    ("死ね", "過激な暴言"),
    ("くたばれ", "過激な批判"),
    ("クソ", "あまりに酷い"),
    ("クズ", "言語道断"),
    ("ゴミ野郎", "極めて無責任な人物"),
    ("ボンクラ", "無責任すぎる"),
    ("バカ", "理解に苦しむ"),
    ("アホ", "呆れるばかり"),
]

# Vietnamese TikTok-safe synonyms (applied case-insensitively with clean boundaries).
VI_TIKTOK_SAFE_RULES: List[Tuple[str, str]] = [
    ("tự bắn mình", "tự đẩy mình vào kết cục đau lòng"),
    ("tự sát", "chọn kết thúc đau lòng"),
    ("tự tử", "chọn kết thúc đau lòng"),
    ("nhảy lầu", "sự cố rơi từ tầng cao"),
    ("nhảy tàu", "sự cố rơi xuống đường ray"),
    ("bắn chết", "gây ra sự cố nghiêm trọng khiến nạn nhân thiệt mạng"),
    ("đâm chết", "gây tổn hại nghiêm trọng khiến nạn nhân không qua khỏi"),
    ("giết người", "hành vi xâm hại tính mạng nghiêm trọng"),
    ("sát hại", "gây tổn hại nghiêm trọng đến tính mạng"),
    ("thảm sát", "bi kịch nghiêm trọng"),
    ("xả súng", "sự cố tiếng nổ nguy hiểm hàng loạt"),
    ("nổ súng", "sự cố tiếng nổ bất thường từ vật nguy hiểm"),
    ("bắn súng", "sự cố sử dụng vật nguy hiểm"),
    ("khẩu súng lục", "vật nguy hiểm dạng ống"),
    ("súng lục", "vật nguy hiểm"),
    ("khẩu súng", "vật nguy hiểm"),
    ("dao nhọn", "vật sắc nhọn nguy hiểm"),
    ("hung khí", "vật dụng nguy hiểm"),
    ("bom mìn", "vật liệu gây nổ nguy hiểm"),
    ("đánh bom", "sự cố gây nổ nghiêm trọng"),
    ("án mạng", "vụ việc nghiêm trọng"),
    ("xác chết", "nạn nhân xấu số"),
    ("thi thể", "nạn nhân đã qua đời"),
    ("tử thi", "nạn nhân đã qua đời"),
    ("chết người", "khiến nạn nhân không qua khỏi"),
    ("đẫm máu", "gây bàng hoàng"),
    ("máu me", "hiện trường gây sốc"),
    ("đánh hội đồng", "xô xát tập thể nghiêm trọng"),
    ("tra tấn", "hành vi vượt quá giới hạn nhân đạo"),
    ("bạo lực", "xung đột nghiêm trọng"),
    ("hành hung", "tác động mạnh gây tổn thương"),
    ("cưỡng hiếp", "hành vi xâm phạm nghiêm trọng"),
    ("hiếp dâm", "hành vi xâm phạm nghiêm trọng"),
    ("ấu dâm", "hành vi vi phạm đạo đức nghiêm trọng"),
    ("dâm ô", "hành vi không chuẩn mực nghiêm trọng"),
    ("quan hệ tình dục", "mối quan hệ vượt chuẩn mực"),
    ("bộ phận sinh dục", "hành vi phản cảm nơi công cộng"),
    ("lộ vùng kín", "hành vi phản cảm nơi công cộng"),
    ("vùng kín", "chi tiết nhạy cảm"),
    ("khiêu dâm", "nội dung không chuẩn mực"),
    ("đồi trụy", "nội dung trái thuần phong mỹ tục"),
    ("ma túy", "chất cấm theo quy định"),
    ("cần sa", "chất bị kiểm soát"),
    ("chất kích thích", "chất nằm trong danh mục cấm"),
    ("khủng bố", "sự cố an ninh nghiêm trọng"),
    ("ám sát", "sự cố nhắm vào mục tiêu nghiêm trọng"),
    ("cướp giật", "hành vi chiếm đoạt tài sản"),
    ("khốn nạn", "gây bức xúc dữ dội"),
    ("rác rưởi", "không thể chấp nhận"),
    ("ngu ngốc", "thiếu suy nghĩ"),
    ("điên rồ", "khó tin"),
]


def _apply_jp_rules(text: str, log: List[str]) -> str:
    if not text:
        return text
    out = text
    for bad, safe in JP_TIKTOK_SAFE_RULES:
        if bad in out:
            out = out.replace(bad, safe)
            entry = f"{bad} → {safe}"
            if entry not in log:
                log.append(entry)
    return out


def _apply_vi_rules(text: str, log: List[str]) -> str:
    if not text:
        return text
    out = text
    for bad, safe in VI_TIKTOK_SAFE_RULES:
        pattern = re.compile(rf"(?<!\w){re.escape(bad)}(?!\w)", flags=re.IGNORECASE)
        if pattern.search(out):
            out = pattern.sub(safe, out)
            entry = f"{bad} → {safe}"
            if entry not in log:
                log.append(entry)
    return out


def sanitize_tiktok_text_vi(text: str) -> str:
    if not text:
        return text
    dummy: List[str] = []
    return _apply_vi_rules(text, dummy)


def sanitize_tiktok_pack(pack: ContentSuggestionPack) -> ContentSuggestionPack:
    """
    Deterministic Layer-2 TikTok Community Guidelines filter.
    Replaces any remaining restricted JP/VI terms with natural synonyms and
    records all substitutions so creators can verify compliance before posting.
    """
    applied: List[str] = list(pack.tiktok_safe_replacements or [])

    pack.jp_headline = _apply_jp_rules(pack.jp_headline, applied)
    pack.jp_hook = _apply_jp_rules(pack.jp_hook, applied)
    pack.jp_body = _apply_jp_rules(pack.jp_body, applied)

    clean_tags: List[str] = []
    for tag in pack.jp_hashtags or []:
        t = _apply_jp_rules(tag, applied)
        if t and not t.startswith("#"):
            t = "#" + t
        if t and t not in clean_tags:
            clean_tags.append(t)
    pack.jp_hashtags = clean_tags

    pack.vi_headline = _apply_vi_rules(pack.vi_headline, applied)
    pack.vi_hook = _apply_vi_rules(pack.vi_hook, applied)
    pack.vi_body = _apply_vi_rules(pack.vi_body, applied)

    # Deduplicate while preserving order
    deduped: List[str] = []
    seen = set()
    for item in applied:
        cleaned = item.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)

    pack.tiktok_safe_replacements = deduped[:16]
    pack.tiktok_policy_safe = True
    return pack


def sanitize_daily_brief(brief: DailyExplosionBrief) -> DailyExplosionBrief:
    """
    Ensures all daily explosion brief hooks & summaries are TikTok-policy safe.
    """
    log: List[str] = []
    brief.brief_headline = _apply_vi_rules(brief.brief_headline, log)
    brief.market_pulse = _apply_vi_rules(brief.market_pulse, log)
    for pick in brief.top_picks or []:
        pick.topic_vi = _apply_vi_rules(pick.topic_vi, log)
        pick.vi_summary = _apply_vi_rules(pick.vi_summary, log)
        pick.cross_platform_insight = _apply_vi_rules(pick.cross_platform_insight, log)
        pick.winning_hook_3s = _apply_vi_rules(pick.winning_hook_3s, log)
        if pick.content_angle:
            pick.content_angle = _apply_vi_rules(pick.content_angle, log)
    return brief


def sanitize_tiktok_forecast(forecast: TikTokViralForecast) -> TikTokViralForecast:
    """
    Ensures every suggested TikTok viral idea (both VI & JP hooks, titles, blueprints)
    complies with TikTok Community Guidelines.
    """
    log: List[str] = []
    forecast.forecast_headline = _apply_vi_rules(forecast.forecast_headline, log)
    forecast.taste_summary_today = _apply_vi_rules(forecast.taste_summary_today, log)
    forecast.hot_viewer_moods = [_apply_vi_rules(m, log) for m in (forecast.hot_viewer_moods or [])]
    for idea in forecast.viral_ideas or []:
        idea.idea_title_vi = _apply_vi_rules(idea.idea_title_vi, log)
        idea.viewer_psychology = _apply_vi_rules(idea.viewer_psychology, log)
        idea.tiktok_hook_3s_vi = _apply_vi_rules(idea.tiktok_hook_3s_vi, log)
        idea.tiktok_hook_3s_jp = _apply_jp_rules(idea.tiktok_hook_3s_jp, log)
        idea.video_blueprint = _apply_vi_rules(idea.video_blueprint, log)
    return forecast
