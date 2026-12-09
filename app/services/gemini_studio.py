from __future__ import annotations

import asyncio
from typing import Dict, List

from google import genai

from app.models import (
    AppSettings,
    ContentSuggestionPack,
    DailyExplosionBrief,
    GenerateContentRequest,
)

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
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-hydrogen",
    "gemini-4-argon",
    "gemini-4-neon",
}

# Ordered high-availability fallback chain if the preferred model returns 503/429/timeout
FALLBACK_ORDER = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-argon",
    "gemini-4-hydrogen",
]

SYSTEM_INSTRUCTION = """Bạn là biên tập viên tin nóng SNS chuyên nghiệp tại Nhật Bản, chuyên viết các bản tin cực sốc, giật tít mạnh, ngắn gọn sắc bén để đăng lên X/TikTok/Reels Nhật Bản (kèm bản dịch tiếng Việt chuẩn xác ngay bên dưới cho đội ngũ quản trị Việt Nam dễ hiểu).

QUY TẮC BẮT BUỘC (TUÂN THỦ NGHIÊM NGẶT):
1. Viết ĐÚNG 1 ĐOẠN TIN TỨC CỰC SỐC BẰNG TIẾNG NHẬT tự nhiên chuẩn người bản xứ gồm 3 phần nối mạch liền nhau:
   - `jp_headline`: Tiêu đề cực sốc bằng tiếng Nhật (30–45 ký tự Nhật, dùng nhãn mạnh như 【衝撃】【速報】【物議】【大炎上】).
   - `jp_hook`: 1–2 câu mở đầu cực gắt bằng tiếng Nhật (70–100 ký tự Nhật) kéo người xem dừng lại ngay lập tức.
   - `jp_body`: Thân bài tin tức giật tít bằng tiếng Nhật (**380–440 ký tự Nhật**, chia 2–3 đoạn ngắn rõ ràng): nêu thẳng diễn biến cốt lõi gây sốc + các chi tiết đắt giá & phản ứng phẫn nộ/tranh cãi thực tế trên X Nhật (trích 1–2 ý bình luận tiêu biểu của netizen Nhật) + 1 câu kết đặt câu hỏi kích bình luận.
   - `jp_hashtags`: 5–6 hashtag tiếng Nhật luôn bắt đầu bằng dấu `#` (vd `#速報`, `#衝撃`).
2. TỔNG ĐỘ DÀI TIẾNG NHẬT (`jp_headline` + `jp_hook` + `jp_body`) PHẢI ĐẠT KHOẢNG **480 ĐẾN 540 KÝ TỰ TIẾNG NHẬT (≈ 500 chữ tiếng Nhật)** — không quá ngắn dưới 450 chữ và không lan man dài dòng.
3. TUYỆT ĐỐI KHÔNG LAN MAN, KHÔNG vòng vo chào hỏi, KHÔNG lặp ý, mỗi câu phải có thông tin đắt giá hoặc tạo cảm xúc sốc/tranh cãi.
4. Viết bản dịch tiếng Việt đối chiếu (`vi_headline`, `vi_hook`, `vi_body`) sát nghĩa, tự nhiên, dễ hiểu ngay bên dưới để người dùng Việt đọc phát hiểu ngay từng ý của bài tiếng Nhật.
5. Dựa hoàn toàn trên dữ liệu sự việc thực tế được cung cấp, không bịa đặt chi tiết sai sự thật; ghi ngắn gọn `fact_check_note` (1–2 câu tiếng Việt).

Trả về đúng JSON theo schema yêu cầu."""

DAILY_BRIEF_SYSTEM = """Bạn là Giám đốc Nội dung Viral chuyên đối chiếu dữ liệu 24h thời gian thực giữa X (Twitter) Nhật Bản và TikTok Nhật Bản để CHỐT KÈO Top 5 chủ đề content có xác suất NỔ VIEW CAO NHẤT HÔM NAY cho nhà sáng tạo Việt Nam.

Nguyên tắc (viết cực gọn, đi thẳng vào trọng tâm):
1. Ưu tiên cao nhất cho tin tức sốc/tranh cãi đang nổ lớn trên X trong 24h nhưng TikTok chưa bão hòa (Cơ hội vàng), chủ đề nổ đồng thời cả 2 sàn, hoặc video TikTok 24h tăng tốc mạnh.
2. Mỗi kèo có 2–3 dòng mô tả tiếng Việt rõ ràng (`vi_summary`), nhận định đối chiếu X × TikTok (`cross_platform_insight`), câu Hook 3 giây (`winning_hook_3s`) và khung giờ/nền tảng đăng.
3. Dựa hoàn toàn vào dữ liệu thực tế, trả về đúng JSON schema bằng tiếng Việt."""


def _build_model_chain(preferred: str) -> List[str]:
    start = preferred if preferred in ALLOWED_MODELS else "gemini-3.5-flash-lite"
    chain = [start]
    for m in FALLBACK_ORDER:
        if m not in chain:
            chain.append(m)
    return chain


def _is_retryable_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    markers = (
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


def _call_with_fallback_sync(
    api_key: str,
    preferred_model: str,
    system_instruction: str,
    prompt: str,
    schema: dict,
    validator,
    max_tokens: int = 2600,
):
    client = genai.Client(api_key=api_key, http_options={"timeout": 28000})
    chain = _build_model_chain(preferred_model)
    last_err: Exception | None = None

    for idx, model in enumerate(chain):
        try:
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
                store=False,
            )
            raw_text = interaction.output_text
            if not raw_text:
                raise RuntimeError(f"Model {model} không trả về nội dung văn bản.")
            return validator(raw_text), model
        except Exception as exc:
            last_err = exc
            if idx < len(chain) - 1 and _is_retryable_error(exc):
                continue
            raise

    raise RuntimeError(f"Tất cả các model Gemini đều đang quá tải: {last_err}")


async def generate_shock_content(
    req: GenerateContentRequest,
    settings: AppSettings,
) -> tuple[ContentSuggestionPack, str]:
    if not settings.gemini_api_key:
        raise ValueError(
            "Chưa cấu hình GEMINI_API_KEY. Hãy bấm nút '⚙ Cài đặt API' để nhập Google Gemini API Key."
        )

    preferred = settings.gemini_model if settings.gemini_model in ALLOWED_MODELS else "gemini-3.5-flash-lite"
    tone_desc = TONE_INSTRUCTIONS.get(req.tone, TONE_INSTRUCTIONS["news_controversy"])

    posts_block_lines = []
    for idx, p in enumerate(req.posts[:8], start=1):
        vi_line = f"\n  [Dịch]: {p.vi_translation[:220]}" if p.vi_translation else ""
        posts_block_lines.append(
            f"[Bài {idx}] @{p.author_handle} (Views: {p.views:,}, Likes: {p.likes:,}, RTs: {p.retweets:,}, Cmt: {p.replies:,}):\n{p.text[:260]}{vi_line}"
        )
    posts_context = (
        "\n\n".join(posts_block_lines)
        if posts_block_lines
        else "(Chưa có bài chi tiết — hãy phân tích dựa trên tiêu đề sự việc và ngữ cảnh Nhật Bản.)"
    )

    vi_desc_str = f"\n- Mô tả tiếng Việt: {req.vi_description[:400]}" if req.vi_description.strip() else ""
    custom_angle_str = f"\n- Yêu cầu góc khai thác riêng: {req.custom_angle}" if req.custom_angle.strip() else ""

    prompt = f"""Hãy viết 1 đoạn tin tức cực sốc bằng TIẾNG NHẬT (gồm Tiêu đề, Hook, Nội dung giật tít — KHÔNG lan man, tổng độ dài khoảng 500 ký tự tiếng Nhật) kèm bản dịch TIẾNG VIỆT đầy đủ bên dưới cho sự việc 24h sau:

- Tiêu đề / Từ khóa gốc (JP): {req.keyword}
- Từ khóa tìm kiếm trên X: {req.search_query or req.keyword}{vi_desc_str}
- Thống kê 24h: {req.tweet_volume:,} tweets/RT | {req.total_views:,} lượt xem | {req.total_comments:,} bình luận/quote
- Phong cách: {tone_desc}{custom_angle_str}

=== BÀI ĐĂNG & PHẢN ỨNG NETIZEN NHẬT (24H) ===
{posts_context}
"""

    return await asyncio.to_thread(
        _call_with_fallback_sync,
        settings.gemini_api_key,
        preferred,
        SYSTEM_INSTRUCTION,
        prompt,
        ContentSuggestionPack.model_json_schema(),
        ContentSuggestionPack.model_validate_json,
        2200,
    )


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
        if settings.gemini_model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
        else "gemini-3.5-flash-lite"
    )

    x_lines = []
    for t in (scan_payload.get("trends") or [])[:10]:
        x_lines.append(
            f"- [X #{t.get('rank')}] Views={t.get('estimated_views', 0):,} | Cmt={t.get('total_comments', 0):,} | "
            f"{t.get('vi_title', '')[:95]}"
        )

    tt_lines = []
    for idx, v in enumerate((scan_payload.get("tiktok_videos") or [])[:10], start=1):
        tt_lines.append(
            f"- [TikTok #{idx}] Plays={v.get('plays', 0):,} ({v.get('views_per_hour', 0):,}/h) | "
            f"Cmt={v.get('comments', 0):,} | @{v.get('author_handle', '')} | {v.get('vi_title', '')[:95]}"
        )

    prompt = f"""Đối chiếu dữ liệu 24H THỜI GIAN THỰC hôm nay ({scan_payload.get('scanned_at', '')}) giữa X Nhật và TikTok Nhật. Chọn Top 5 kèo dễ NỔ VIEW NHẤT HÔM NAY (ngắn gọn, đi thẳng trọng tâm):

=== X NHẬT (24H) ===
{chr(10).join(x_lines) if x_lines else '(Trống)'}

=== TIKTOK NHẬT (24H) ===
{chr(10).join(tt_lines) if tt_lines else '(Trống)'}
"""

    return await asyncio.to_thread(
        _call_with_fallback_sync,
        settings.gemini_api_key,
        preferred,
        DAILY_BRIEF_SYSTEM,
        prompt,
        DailyExplosionBrief.model_json_schema(),
        DailyExplosionBrief.model_validate_json,
        2200,
    )
