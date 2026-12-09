from __future__ import annotations

import asyncio
from typing import Dict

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
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-4-argon",
    "gemini-3.5-flash-lite",
}

SYSTEM_INSTRUCTION = """Bạn là biên tập viên tin nóng quốc tế & chuyên gia chiến lược nội dung viral (Viral News & Controversy Strategist) chuyên khai thác các sự việc thời sự sốc, sự cố xã hội, drama gây phẫn nộ/tranh cãi mạnh tại Nhật Bản (ví dụ: các vụ xô xát/đẩy người tại nhà ga Nhật, phốt văn hóa ứng xử, phán quyết tội phạm, tranh cãi chính sách, scandal gây chấn động dư luận) để làm nội dung tiếng Việt trên TikTok, Reels, YouTube Shorts, Facebook và X/Threads.

Nhiệm vụ bắt buộc:
1. Đọc kỹ tiêu đề tin tức/trend tiếng Nhật, bản mô tả tóm tắt, số liệu bình luận/lượt xem và các bài đăng/bình luận thực tế từ netizen X Nhật Bản.
2. Ở MỌI góc độ content (`shock_angles`) và ở kịch bản video (`tiktok_reels_script`), LUÔN kèm **2–3 dòng mô tả ngắn gọn bằng tiếng Việt** (`vi_context_summary`, `vi_overview`) giải thích rõ ràng sự việc là gì, chuyện gì đã xảy ra và tâm điểm tranh cãi ở đâu — để người xem hoặc biên tập viên nhìn qua là hiểu ngay nội dung.
3. Tập trung khai thác đúng "điểm nổ" của tin tức: tình tiết gây sốc, thái độ gây phẫn nộ (như từ chối xin lỗi, hành xử bất thường, phán quyết gây tranh cãi), và sự chia rẽ trong cộng đồng mạng Nhật.
4. Viết kịch bản video ngắn 45-60 giây thực chiến, nhịp tin nhanh, mở đầu 3 giây đắt giá, bài Facebook giàu tính thảo luận và chuỗi Thread X sắc bén.
5. Nguyên tắc quan trọng: Giật gân, sắc bén DỰA TRÊN DỮ LIỆU THỰC TẾ — tuyệt đối không bịa đặt tình tiết sai sự thật hay vu khống. Luôn ghi rõ mục `fact_check_note` để nhắc người làm nội dung kiểm chứng.

Trả về đúng định dạng JSON theo schema yêu cầu bằng tiếng Việt tự nhiên."""


def _build_gen_config(model: str) -> dict | None:
    if model.startswith("gemini-4"):
        return {"thinking_level": "low", "max_output_tokens": 4096}
    return {"max_output_tokens": 4096}


def _call_gemini_sync(
    api_key: str,
    model: str,
    prompt: str,
) -> ContentSuggestionPack:
    client = genai.Client(api_key=api_key)
    kwargs = {
        "model": model,
        "system_instruction": SYSTEM_INSTRUCTION,
        "input": prompt,
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": ContentSuggestionPack.model_json_schema(),
        },
        "store": False,
    }
    gen_cfg = _build_gen_config(model)
    if gen_cfg:
        kwargs["generation_config"] = gen_cfg
    interaction = client.interactions.create(**kwargs)
    raw_text = interaction.output_text
    if not raw_text:
        raise RuntimeError("Gemini không trả về nội dung văn bản.")
    return ContentSuggestionPack.model_validate_json(raw_text)


async def generate_shock_content(
    req: GenerateContentRequest,
    settings: AppSettings,
) -> tuple[ContentSuggestionPack, str]:
    if not settings.gemini_api_key:
        raise ValueError(
            "Chưa cấu hình GEMINI_API_KEY. Hãy bấm nút 'Cài đặt API' ở góc trên phải để nhập Google Gemini API Key (lấy miễn phí tại Google AI Studio)."
        )

    model = settings.gemini_model if settings.gemini_model in ALLOWED_MODELS else "gemini-4-hydrogen"
    tone_desc = TONE_INSTRUCTIONS.get(req.tone, TONE_INSTRUCTIONS["news_controversy"])

    posts_block_lines = []
    for idx, p in enumerate(req.posts[:12], start=1):
        vi_line = f"\n  [Dịch sơ bộ]: {p.vi_translation}" if p.vi_translation else ""
        posts_block_lines.append(
            f"[Bài {idx}] @{p.author_handle} (Views: {p.views:,}, Likes: {p.likes:,}, RTs: {p.retweets:,}, Comments/Replies: {p.replies:,}, Quotes: {p.quotes:,}):\n{p.text}{vi_line}"
        )
    posts_context = (
        "\n\n".join(posts_block_lines)
        if posts_block_lines
        else "(Chưa có bài X chi tiết — hãy phân tích dựa trên tiêu đề sự việc và ngữ cảnh Nhật Bản.)"
    )

    vi_desc_str = f"\n- Mô tả tiếng Việt sơ bộ: {req.vi_description}" if req.vi_description.strip() else ""
    custom_angle_str = f"\n- Yêu cầu góc khai thác riêng từ người dùng: {req.custom_angle}" if req.custom_angle.strip() else ""

    prompt = f"""Hãy phân tích sự việc/tin tức đang gây bão trên nền tảng X (Twitter) tại Nhật Bản sau đây và tạo trọn bộ gợi ý content sốc/tranh cãi bằng tiếng Việt:

- Tiêu đề / Từ khóa gốc trên X (JP): {req.keyword}
- Từ khóa tìm kiếm trên X: {req.search_query or req.keyword}{vi_desc_str}
- Thống kê trên X: {req.tweet_volume:,} tweets/RT | {req.total_views:,} lượt xem | {req.total_comments:,} bình luận/quote
- Phong cách mong muốn: {tone_desc}{custom_angle_str}

=== CÁC BÀI ĐĂNG & BÌNH LUẬN THỰC TẾ TỪ NGƯỜI DÙNG X NHẬT BẢN ===
{posts_context}
"""

    pack = await asyncio.to_thread(_call_gemini_sync, settings.gemini_api_key, model, prompt)
    return pack, model


DAILY_BRIEF_SYSTEM = """Bạn là Giám đốc Nội dung Viral (Chief Viral Strategist) chuyên đối chiếu dữ liệu thời gian thực giữa nền tảng X (Twitter) Nhật Bản và TikTok Nhật Bản để CHỐT KÈO các chủ đề content có xác suất NỔ VIEW CAO NHẤT TRONG NGÀY HÔM NAY cho nhà sáng tạo Việt Nam.

Nguyên tắc đối chiếu sắc bén:
1. Ưu tiên cao nhất cho:
   - Các sự việc tin tức sốc / tranh cãi mạnh (sự cố nhà ga, án mạng/phán quyết, scandal xã hội, cảnh báo đời sống, drama gây phẫn nộ) đang nổ triệu view trên X hôm nay nhưng TikTok chưa bão hòa (Cơ hội vàng đón sóng đầu!).
   - Các chủ đề đang đồng thời nóng trên cả X và TikTok.
   - Các video tin tức/cảnh báo/sốc đang có tốc độ view/giờ cực cao trên TikTok Nhật dễ Việt hóa.
2. Ở MỖI kèo trong Top 5, LUÔN viết rõ 2–3 dòng mô tả tiếng Việt dễ hiểu (`vi_summary`), phân tích đối chiếu X vs TikTok (`cross_platform_insight`), câu hook 3 giây đắt giá nhất (`winning_hook_3s`) và gợi ý nền tảng + thời điểm ra bài ngay hôm nay.
3. Dựa hoàn toàn trên dữ liệu thực tế được cung cấp, không bịa đặt sự kiện. Trả về đúng JSON schema."""


def _call_gemini_daily_sync(api_key: str, model: str, prompt: str) -> DailyExplosionBrief:
    client = genai.Client(api_key=api_key)
    gen_cfg = {"max_output_tokens": 2400}
    if model.startswith("gemini-4"):
        gen_cfg["thinking_level"] = "low"
    interaction = client.interactions.create(
        model=model,
        system_instruction=DAILY_BRIEF_SYSTEM,
        input=prompt,
        generation_config=gen_cfg,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": DailyExplosionBrief.model_json_schema(),
        },
        store=False,
    )
    raw_text = interaction.output_text
    if not raw_text:
        raise RuntimeError("Gemini không trả về dữ liệu phân tích.")
    return DailyExplosionBrief.model_validate_json(raw_text)


async def generate_daily_explosion_brief(
    scan_payload: dict,
    settings: AppSettings,
) -> tuple[DailyExplosionBrief, str]:
    if not settings.gemini_api_key:
        raise ValueError(
            "Chưa cấu hình GEMINI_API_KEY. Hãy bấm '⚙ Cài đặt API' để nhập Google Gemini API Key."
        )

    model = (
        settings.gemini_model
        if settings.gemini_model in ("gemini-3.5-flash-lite", "gemini-4-neon", "gemini-4-argon")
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

    prompt = f"""Đối chiếu dữ liệu THỜI GIAN THỰC hôm nay ({scan_payload.get('scanned_at', '')}) giữa X Nhật và TikTok Nhật. Chọn Top 5 kèo dễ NỔ VIEW NHẤT HÔM NAY (viết ngắn gọn, sắc bén, đi thẳng trọng tâm):

=== X NHẬT ===
{chr(10).join(x_lines) if x_lines else '(Trống)'}

=== TIKTOK NHẬT ===
{chr(10).join(tt_lines) if tt_lines else '(Trống)'}
"""

    brief = await asyncio.to_thread(_call_gemini_daily_sync, settings.gemini_api_key, model, prompt)
    return brief, model
