from __future__ import annotations

import asyncio
import re
from typing import Dict, List

from google import genai

from app.models import (
    AppSettings,
    ContentSuggestionPack,
    DailyExplosionBrief,
    GenerateContentRequest,
)
from app.services.tiktok_safety import sanitize_daily_brief, sanitize_tiktok_pack

TONE_INSTRUCTIONS: Dict[str, str] = {
    "news_controversy": (
        "Phong cách BẢN TIN CỰC SỐC & TRANH CÃI XÃ HỘI NHẬT: Văn phong báo mạng/SNS Nhật sắc lẹm, dồn dập (kiểu 【衝撃】【物議】), "
        "xoáy thẳng vào chi tiết gây sốc nhất, thái độ/diễn biến khiến dư luận Nhật phẫn nộ và câu kết kích thích bình luận."
    ),
    "shock_viral": (
        "Phong cách GIẬT TÍT VIRAL 3 GIÂY ĐẦU: Mở đầu bằng câu nói hoặc tình tiết gây choáng nhất khiến người Nhật phải dừng lướt ngay, "
        "nhịp câu ngắn, cắt gọn mọi chi tiết thừa, tạo cảm giác cực kỳ kịch tính."
    ),
    "debate": (
        "Phong cách TRANH LUẬN 2 PHE CỰC GẮT: Đặt trực diện 2 luồng ý kiến đối đầu nảy lửa trên X Nhật (賛否両論 / 怒りの声), "
        "buộc người đọc phải lên tiếng bình luận."
    ),
    "deep_mystery": (
        "Phong cách BÓC TÁCH GÓC KHUẤT / SỰ THẬT GÂY SỐC: Nhấn mạnh những chi tiết bất thường, ẩn tình đằng sau vụ việc "
        "khiến cộng đồng mạng Nhật rùng mình hoặc bàn tán không ngừng."
    ),
}

ALLOWED_MODELS = {
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-4-carbon",
    "gemini-4-hydrogen",
    "gemini-4-neon",
}

# Ordered fastest & most reliable fallback chain
FALLBACK_ORDER = [
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-4-carbon",
    "gemini-4-hydrogen",
]

SYSTEM_INSTRUCTION = """Bạn là biên tập viên tin nóng SNS hàng đầu tại Nhật Bản, chuyên viết các bản tin cực sốc, giật tít mạnh, sắc bén để đăng lên TikTok/Reels/YouTube Shorts/X Nhật Bản (kèm bản dịch tiếng Việt chuẩn xác ngay bên dưới).

QUY TẮC BẮT BUỘC (TUÂN THỦ NGHIÊM NGẶT VỀ ĐỘ DÀI, CHẤT LƯỢNG & AN TOÀN CHÍNH SÁCH TIKTOK):
1. AN TOÀN CHÍNH SÁCH CỘNG ĐỒNG TIKTOK (ƯU TIÊN SỐ 1 — TUYỆT ĐỐI KHÔNG VI PHẠM):
   - Kịch bản sẽ dùng để đăng lên **TikTok**, nên TUYỆT ĐỐI KHÔNG dùng trực diện các từ khóa dễ bị TikTok bóp reach, cảnh báo hoặc gỡ video thuộc nhóm: bạo lực cực đoan/giết chóc (`殺害`, `殺人`, `射殺`, `刺殺`, `殺す`, `暴行`, `リンチ`, `血まみれ`), tự hại/tự sát (`自殺`, `自害`, `飛び降り`), vũ khí (`拳銃`, `発砲`, `銃撃`, `包丁`, `ナイフ`, `刃物`, `爆弾`), nội dung nhạy cảm/tình dục (`わいせつ`, `陰部`, `性行為`, `レイプ`, `痴漢`), chất cấm (`麻薬`, `覚せい剤`, `大麻`), ngôn từ thù ghét/chửi thề (`死ね`, `クソ`, `キチガイ`, `バカ`, kích động kỳ thị sắc tộc/quốc tịch).
   - KHI SỰ VIỆC GỐC CÓ TỪ VI PHẠM: Hãy GIỮ NGUYÊN sức hấp dẫn, độ sốc và độ chính xác của thông tin nhưng **THAY THẾ BẰNG TỪ ĐỒNG NGHĨA / CÁCH DIỄN ĐẠT AN TOÀN (婉曲表現)** tự nhiên chuẩn creator TikTok Nhật & Việt! Ví dụ:
     * `殺害 / 殺人 / 射殺` → `尊い命が奪われた重大事案` / `致命的な危害` / `取り返しのつかない事態`
     * `自殺 / 飛び降り` → `自ら命を絶つ痛ましい結末` / `痛ましい転落事案`
     * `拳銃 / 発砲 / 刃物` → `極めて危険な器具` / `危険物による発射トラブル` / `鋭利な危険物`
     * `公然わいせつ / 陰部 / 性行為` → `公序良俗に反する極めて不適切な行為` / `一線を越えた不適切な関係`
     * `死ね / クソ / バカ` (trong trích dẫn netizen) → `あまりに酷い` / `言語道断` / `無責任すぎる`
     * Tương tự ở bản tiếng Việt: thay `giết người / bắn chết / tự sát / súng / nổ súng / hiếp dâm / dâm ô / ma túy / máu me` bằng `vụ việc nghiêm trọng khiến nạn nhân qua đời`, `kết thúc đau lòng`, `vật nguy hiểm`, `sự cố tiếng nổ bất thường`, `hành vi vượt chuẩn mực`, `chất cấm theo quy định`, `hiện trường gây sốc`.
   - Ghi lại danh sách các từ bạn đã chủ động thay thế vào mảng `tiktok_safe_replacements` theo dạng `"từ gốc → từ thay thế an toàn"` (nếu sự việc vốn sạch, có thể để mảng rỗng `[]`), và đặt `tiktok_policy_safe = true`.
2. Viết ĐÚNG 1 BẢN TIN CỰC SỐC BẰNG TIẾNG NHẬT tự nhiên chuẩn người bản xứ gồm 3 phần:
   - `jp_headline`: Tiêu đề cực sốc bằng tiếng Nhật (30–48 ký tự Nhật, dùng nhãn mạnh như 【衝撃】【速報】【物議】【大炎上】, 100% an toàn TikTok).
   - `jp_hook`: 2 câu mở đầu cực gắt bằng tiếng Nhật (85–115 ký tự Nhật) kéo người xem dừng lại ngay lập tức.
   - `jp_body`: Thân bài tin tức giật tít bằng tiếng Nhật, BẮT BUỘC chia thành **4 đoạn ngắn sắc bén cách nhau bằng dòng trống** (TUYỆT ĐỐI không viết 1 đoạn cụt lủn!):
     * Đoạn 1 (Diễn biến chấn động): Kể thẳng sự việc cốt lõi vừa xảy ra, địa điểm/thời điểm/nhân vật và tình tiết gây sốc nhất (~130–165 chữ Nhật).
     * Đoạn 2 (Chi tiết đắt giá / Điểm bất thường): Đào sâu tình tiết khiến dư luận bức xúc, hoang mang hoặc nghi vấn (~130–165 chữ Nhật).
     * Đoạn 3 (Cơn bão phản ứng trên X Nhật): Nêu sức lan tỏa và trích dẫn 2–3 phản ứng/bình luận gay gắt tiêu biểu của netizen Nhật trong dấu 「...」 (đã lọc từ tục tĩu/kỳ thị) (~130–165 chữ Nhật).
     * Đoạn 4 (Chốt vấn đề & Câu hỏi tranh luận): Nêu hệ lụy xã hội và 1 câu hỏi sắc bén kéo người đọc để lại bình luận (~75–100 chữ Nhật).
   - `jp_hashtags`: 5–6 hashtag tiếng Nhật an toàn TikTok, luôn bắt đầu bằng dấu `#` (vd `#速報`, `#衝撃`, `#日本のニュース`).
3. ĐỘ DÀI THỰC TẾ: Tổng số ký tự tiếng Nhật (`jp_headline` + `jp_hook` + `jp_body`, không tính dấu cách) PHẢI ĐẠT ĐÚNG MỤC TIÊU NGƯỜI DÙNG CHỌN (mặc định **530–660 ký tự tiếng Nhật**, KHÔNG viết ngắn dưới 500 chữ!).
4. KHÔNG LAN MAN: Dù đủ độ dài 530–660 chữ nhưng mỗi câu đều dày thông tin, nhịp dồn dập, không chào hỏi rườm rà, không lặp ý sáo rỗng.
5. Viết bản dịch tiếng Việt (`vi_headline`, `vi_hook`, `vi_body`) đầy đủ, sát từng đoạn tiếng Nhật bên trên (cũng 100% dùng từ đồng nghĩa an toàn TikTok) để người dùng Việt đọc dễ hiểu 100%.
6. Dựa trên dữ liệu thực tế được cung cấp, không bịa đặt sai sự thật; ghi ngắn gọn `fact_check_note` (1–2 câu tiếng Việt).

Trả về đúng JSON theo schema yêu cầu."""

DAILY_BRIEF_SYSTEM = """Bạn là Giám đốc Nội dung Viral chuyên đối chiếu dữ liệu 24h thời gian thực giữa X (Twitter) Nhật Bản và TikTok Nhật Bản để CHỐT KÈO **Top 8 chủ đề content ĐA DẠNG** có xác suất NỔ VIEW CAO NHẤT HÔM NAY cho nhà sáng tạo Việt Nam & Nhật Bản.

Nguyên tắc BẮT BUỘC:
1. ĐỦ 8 KÈO & ĐA DẠNG THỂ LOẠI (KHÔNG lặp lại cùng 1 vụ việc/sự cố 2 lần!):
   - Hãy phân bổ đều các kèo qua tối thiểu 4–5 nhóm chủ đề khác nhau dựa trên dữ liệu thực tế:
     * Sự cố Xã hội / Giao thông & Đô thị Nhật
     * Tranh luận 2 phe cực gắt trên X Nhật
     * Đời sống / Kinh tế / Chính sách Nhật (vd thưởng, lãi suất, giá cả, xu hướng tiêu dùng)
     * Giải trí / Văn hóa / Thể thao / Ẩm thực / Thú cưng đang viral
     * Video TikTok Nhật 24h tăng tốc view/giờ mạnh nhất
2. AN TOÀN CHÍNH SÁCH TIKTOK 100%: Mọi tiêu đề (`topic_vi`), tóm tắt (`vi_summary`), góc khai thác (`content_angle`) và câu Hook 3 giây (`winning_hook_3s`) PHẢI dùng từ đồng nghĩa an toàn, tránh từ ngữ bạo lực/vũ khí/tự sát/tình dục/thù ghét.
3. Mỗi kèo có rõ: `category_tag`, `source_keyword` (từ khóa gốc JP để mở thẳng sang Gemini Studio), `vi_summary` (2–3 dòng rõ ràng), `content_angle` (góc khai thác độc đáo), `cross_platform_insight`, `winning_hook_3s`, và khung giờ/nền tảng đăng.
4. Dựa hoàn toàn vào dữ liệu thực tế được cung cấp, trả về đúng JSON schema bằng tiếng Việt."""


def _build_model_chain(preferred: str) -> List[str]:
    # Auto-migrate deprecated gemini-4-argon -> gemini-3.1-flash-lite (fastest) with gemini-4-carbon in fallback
    if preferred == "gemini-4-argon":
        preferred = "gemini-3.1-flash-lite"
    start = preferred if preferred in ALLOWED_MODELS else "gemini-3.1-flash-lite"
    chain = [start]
    for m in FALLBACK_ORDER:
        if m not in chain:
            chain.append(m)
    return chain


def _is_retryable_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return True
    msg = str(exc).lower()
    markers = (
        "404",
        "not_found",
        "no longer available",
        "deprecated",
        "503",
        "429",
        "500",
        "504",
        "service_unavailable",
        "high demand",
        "overloaded",
        "resource_exhausted",
        "rate limit",
        "timeout",
        "timed out",
        "temporarily unavailable",
    )
    return any(m in msg for m in markers)


def _build_gen_config(model: str, max_tokens: int) -> dict:
    cfg: dict = {"max_output_tokens": max_tokens}
    if model.startswith("gemini-4"):
        cfg["thinking_level"] = "low"
    return cfg


def _call_single_model_sync(
    api_key: str,
    model: str,
    system_instruction: str,
    prompt: str,
    schema: dict,
    validator,
    max_tokens: int,
    timeout_sec: float = 15.0,
):
    client = genai.Client(api_key=api_key)
    interaction = client.interactions.create(
        model=model,
        system_instruction=system_instruction,
        input=prompt,
        generation_config=_build_gen_config(model, max_tokens),
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": schema,
        },
        timeout=timeout_sec,
        store=False,
    )
    raw_text = interaction.output_text
    if not raw_text:
        raise RuntimeError(f"Model {model} không trả về nội dung văn bản.")
    return validator(raw_text)


async def _call_with_fallback_async(
    api_key: str,
    preferred_model: str,
    system_instruction: str,
    prompt: str,
    schema: dict,
    validator,
    max_tokens: int = 2800,
    per_model_timeout: float = 18.0,
):
    chain = _build_model_chain(preferred_model)
    last_err: Exception | None = None

    for idx, model in enumerate(chain):
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    _call_single_model_sync,
                    api_key,
                    model,
                    system_instruction,
                    prompt,
                    schema,
                    validator,
                    max_tokens,
                    max(12.0, per_model_timeout - 2.0),
                ),
                timeout=per_model_timeout,
            )
            return result, model
        except Exception as exc:
            last_err = exc
            if idx < len(chain) - 1 and _is_retryable_error(exc):
                continue
            if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
                raise RuntimeError(f"Model {model} phản hồi quá lâu (>{int(per_model_timeout)}s).")
            raise

    raise RuntimeError(f"Các model Gemini đều đang chậm/quá tải: {last_err}")


def _count_jp_chars(pack: ContentSuggestionPack) -> int:
    combined = f"{pack.jp_headline}{pack.jp_hook}{pack.jp_body}"
    return len(re.sub(r"\s+", "", combined))


async def generate_shock_content(
    req: GenerateContentRequest,
    settings: AppSettings,
) -> tuple[ContentSuggestionPack, str]:
    if not settings.gemini_api_key:
        raise ValueError(
            "Chưa cấu hình GEMINI_API_KEY. Hãy bấm nút '⚙ Cài đặt API' để nhập Google Gemini API Key."
        )

    preferred = settings.gemini_model if settings.gemini_model in ALLOWED_MODELS else "gemini-3.1-flash-lite"
    tone_desc = TONE_INSTRUCTIONS.get(req.tone, TONE_INSTRUCTIONS["news_controversy"])
    target_chars = max(350, min(900, int(req.target_jp_chars or 550)))
    min_chars = max(320, target_chars - 50)
    max_chars = target_chars + 130

    posts_block_lines = []
    for idx, p in enumerate(req.posts[:6], start=1):
        vi_line = f"\n  [Dịch]: {p.vi_translation[:200]}" if p.vi_translation else ""
        posts_block_lines.append(
            f"[Bài {idx}] @{p.author_handle} (Views: {p.views:,}, Likes: {p.likes:,}, RTs: {p.retweets:,}, Cmt: {p.replies:,}):\n{p.text[:240]}{vi_line}"
        )
    posts_context = (
        "\n\n".join(posts_block_lines)
        if posts_block_lines
        else "(Phân tích dựa trên tiêu đề sự việc và ngữ cảnh 24h tại Nhật Bản.)"
    )

    vi_desc_str = f"\n- Mô tả tiếng Việt: {req.vi_description[:400]}" if req.vi_description.strip() else ""
    custom_angle_str = f"\n- Yêu cầu góc khai thác riêng: {req.custom_angle}" if req.custom_angle.strip() else ""

    prompt = f"""Hãy viết 1 bài tin tức cực sốc bằng TIẾNG NHẬT (gồm Tiêu đề, Hook, và Thân bài 4 đoạn sắc bén — KHÔNG lan man) với TỔNG ĐỘ DÀI TIẾNG NHẬT BẮT BUỘC TỪ **{min_chars} ĐẾN {max_chars} KÝ TỰ TIẾNG NHẬT** (mục tiêu ~{target_chars} chữ Nhật), kèm bản dịch TIẾNG VIỆT đầy đủ từng đoạn ngay bên dưới cho sự việc 24h sau:

- Tiêu đề / Từ khóa gốc (JP): {req.keyword}
- Từ khóa tìm kiếm trên X: {req.search_query or req.keyword}{vi_desc_str}
- Thống kê 24h: {req.tweet_volume:,} tweets/RT | {req.total_views:,} lượt xem | {req.total_comments:,} bình luận/quote
- Phong cách: {tone_desc}{custom_angle_str}

=== BÀI ĐĂNG & PHẢN ỨNG NETIZEN NHẬT (24H) ===
{posts_context}
"""

    pack, model_used = await _call_with_fallback_async(
        settings.gemini_api_key,
        preferred,
        SYSTEM_INSTRUCTION,
        prompt,
        ContentSuggestionPack.model_json_schema(),
        ContentSuggestionPack.model_validate_json,
        max_tokens=2800,
        per_model_timeout=22.0,
    )

    # Fast length guardrail (max 15s) if Gemini under-counted Japanese characters
    actual_len = _count_jp_chars(pack)
    if actual_len < min_chars:
        expand_prompt = f"""Bản nháp tiếng Nhật dưới đây mới dài {actual_len} ký tự, chưa đạt mức tối thiểu {min_chars} ký tự (cần {target_chars}–{max_chars} ký tự tiếng Nhật).

Hãy mở rộng `jp_body` đủ **4 đoạn ngắn dồn dập** (bổ sung chi tiết thực tế, góc nhìn bất thường, trích dẫn 2–3 câu bình luận netizen Nhật trong 「...」 và câu chốt tranh luận) để TỔNG ĐỘ DÀI TIẾNG NHẬT đạt **{target_chars}–{max_chars} ký tự**, đồng thời cập nhật bản dịch tiếng Việt khớp từng đoạn.

=== BẢN NHÁP ({actual_len} chữ JP) ===
HEADLINE: {pack.jp_headline}
HOOK: {pack.jp_hook}
BODY:
{pack.jp_body}

=== DỮ LIỆU GỐC ===
{posts_context}
"""
        try:
            expanded_pack, model_used = await _call_with_fallback_async(
                settings.gemini_api_key,
                model_used,
                SYSTEM_INSTRUCTION,
                expand_prompt,
                ContentSuggestionPack.model_json_schema(),
                ContentSuggestionPack.model_validate_json,
                max_tokens=3000,
                per_model_timeout=15.0,
            )
            if _count_jp_chars(expanded_pack) > actual_len:
                pack = expanded_pack
        except Exception:
            pass

    # Layer-2 deterministic TikTok Community Guidelines synonym filter
    pack = sanitize_tiktok_pack(pack)
    return pack, model_used


async def generate_daily_explosion_brief(
    scan_payload: dict,
    settings: AppSettings,
) -> tuple[DailyExplosionBrief, str]:
    if not settings.gemini_api_key:
        raise ValueError(
            "Chưa cấu hình GEMINI_API_KEY. Hãy bấm '⚙ Cài đặt API' để nhập Google Gemini API Key."
        )

    preferred = (
        settings.gemini_model
        if settings.gemini_model in ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")
        else "gemini-3.1-flash-lite"
    )

    all_trends = scan_payload.get("trends") or []
    # Build a genuinely diverse mix: top shock items + top non-shock trending Japan items
    shock_pool = [t for t in all_trends if t.get("is_shock_news")][:10]
    culture_pool = [t for t in all_trends if not t.get("is_shock_news")][:10]
    diverse_x = shock_pool + culture_pool

    x_lines = []
    for t in diverse_x:
        tag = "SỐC" if t.get("is_shock_news") else "TREND"
        kw_short = str(t.get("keyword", ""))[:45]
        x_lines.append(
            f"- [X #{t.get('rank')} | {tag} | {t.get('genre', '')}] Views={t.get('estimated_views', 0):,} | "
            f"Cmt={t.get('total_comments', 0):,} | JP='{kw_short}' | VI: {str(t.get('vi_title', ''))[:90]}"
        )

    tt_lines = []
    for idx, v in enumerate((scan_payload.get("tiktok_videos") or [])[:12], start=1):
        tt_lines.append(
            f"- [TikTok #{idx}] Plays={v.get('plays', 0):,} ({v.get('views_per_hour', 0):,}/h) | "
            f"Cmt={v.get('comments', 0):,} | @{v.get('author_handle', '')} | JP='{str(v.get('title', ''))[:40]}' | VI: {str(v.get('vi_title', ''))[:85]}"
        )

    prompt = f"""Đối chiếu dữ liệu 24H THỜI GIAN THỰC hôm nay ({scan_payload.get('scanned_at', '')}) giữa X Nhật và TikTok Nhật.
Hãy chọn **ĐÚNG 8 KÈO ĐA DẠNG CHỦ ĐỀ** dễ NỔ VIEW NHẤT HÔM NAY (tuyệt đối KHÔNG trùng lặp cùng 1 sự việc, phân bổ đều nhiều nhóm chủ đề khác nhau, và 100% dùng ngôn từ an toàn chính sách TikTok):

=== X NHẬT (24H — ĐA CHỦ ĐỀ: TIN SỐC + TREND ĐỜI SỐNG/KINH TẾ/GIẢI TRÍ) ===
{chr(10).join(x_lines) if x_lines else '(Trống)'}

=== TIKTOK NHẬT (24H) ===
{chr(10).join(tt_lines) if tt_lines else '(Trống)'}
"""

    brief, model_used = await _call_with_fallback_async(
        settings.gemini_api_key,
        preferred,
        DAILY_BRIEF_SYSTEM,
        prompt,
        DailyExplosionBrief.model_json_schema(),
        DailyExplosionBrief.model_validate_json,
        max_tokens=3400,
        per_model_timeout=25.0,
    )
    brief = sanitize_daily_brief(brief)
    return brief, model_used
