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
        "Phong cách TIN TỨC SỐC & TRANH CÃI XÃ HỘI (kiểu các vụ sự cố nhà ga Nhật Bản, phốt xã hội, "
        "án mạng/phán quyết tòa án, văn hóa ứng xử gây phẫn nộ): Kể lại diễn biến rõ ràng, sắc bén như phóng sự tin nóng 60s, "
        "nhấn mạnh chi tiết gây sốc nhất khiến dư luận Nhật bùng nổ phẫn nộ và đặt câu hỏi tranh luận cực mạnh ở cuối."
    ),
    "shock_viral": (
        "Phong cách GÂY SỐC / VIRAL CỰC MẠNH: Mở đầu bằng chi tiết gây choáng nhất, con số hoặc hành động khó tin "
        "khiến người xem phải dừng lướt trong 3 giây đầu. Nhịp kể dồn dập, có plot twist."
    ),
    "debate": (
        "Phong cách TRANH LUẬN 2 PHE KỊCH TÍNH: Khoét sâu vào 2 luồng ý kiến đối đầu nảy lửa trên mạng X Nhật Bản, "
        "so sánh với góc nhìn tại Việt Nam để kích thích khán giả bình luận chọn phe."
    ),
    "deep_mystery": (
        "Phong cách BÍ MẬT HẬU TRƯỜNG / BÓC TÁCH SỰ THẬT: Kể như đang lật mở những góc khuất ít người biết "
        "đằng sau sự cố hoặc drama đang làm rúng động Nhật Bản."
    ),
    "funny_satire": (
        "Phong cách CÀ KHỊA / CHÂM BIẾM SẮC SẢO: Biến sự việc tranh cãi tại Nhật thành góc nhìn dí dỏm, "
        "mỉa mai tinh tế nhưng vẫn rõ đầy đủ bối cảnh tin tức."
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

SYSTEM_INSTRUCTION = """Bạn là biên tập viên tin nóng quốc tế & chuyên gia chiến lược nội dung viral chuyên khai thác các sự việc thời sự sốc, sự cố xã hội, drama gây phẫn nộ/tranh cãi mạnh tại Nhật Bản trên X và TikTok để làm nội dung tiếng Việt.

Nhiệm vụ bắt buộc (viết súc tích, sắc bén, thực chiến, không lan man):
1. Đọc kỹ tiêu đề sự việc, số liệu tương tác 24h và các bài đăng/bình luận thực tế từ người dùng X/TikTok Nhật Bản.
2. Ở MỌI góc độ content (`shock_angles`) và ở kịch bản video (`tiktok_reels_script`), LUÔN kèm **2–3 dòng mô tả ngắn gọn bằng tiếng Việt** (`vi_context_summary`, `vi_overview`) giải thích rõ ràng chuyện gì đã xảy ra và tâm điểm tranh cãi ở đâu.
3. Tập trung đúng "điểm nổ" của tin tức: tình tiết gây sốc, thái độ gây phẫn nộ và sự chia rẽ dư luận.
4. Viết kịch bản video ngắn 45-60s nhịp nhanh, Hook 3 giây đầu đắt giá, bài Facebook dễ kéo comment và chuỗi Thread X sắc bén.
5. Dựa trên dữ liệu thực tế, không bịa đặt sai sự thật; luôn kèm `fact_check_note`. Trả về đúng JSON schema bằng tiếng Việt."""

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

    prompt = f"""Phân tích sự việc đang hot trong 24h tại Nhật Bản sau đây và tạo trọn bộ gợi ý content sốc bằng tiếng Việt (súc tích, thực chiến):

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
        2600,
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
