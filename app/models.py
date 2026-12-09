from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class XPostItem(BaseModel):
    id: str
    author_name: str
    author_handle: str
    author_avatar: str = ""
    verified: bool = False
    text: str
    vi_translation: str = ""
    url: str
    created_at: str = ""
    hours_ago: Optional[float] = None
    views: int = 0
    views_estimated: bool = False
    likes: int = 0
    retweets: int = 0
    replies: int = 0
    quotes: int = 0
    media_urls: List[str] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)
    source: str = "x_platform"


class TrendItem(BaseModel):
    rank: int
    keyword: str
    search_query: str = ""
    vi_title: str = ""
    vi_description: str = ""
    genre: str = "X Japan"
    is_shock_news: bool = False
    shock_score: float = 0.0
    shock_tags: List[str] = Field(default_factory=list)
    tweet_volume: int = 0
    estimated_views: int = 0
    views_exact: bool = False
    total_comments: int = 0
    total_likes: int = 0
    total_retweets: int = 0
    viral_score: float = 0.0
    sources: List[str] = Field(default_factory=list)
    x_search_url: str = ""
    top_tweet_url: str = ""
    sample_post_text: str = ""
    hours_ago: Optional[float] = None
    updated_at: str = ""


class ViralTweetItem(BaseModel):
    id: str
    author_name: str = ""
    author_handle: str = ""
    text: str
    vi_description: str = ""
    is_shock_news: bool = False
    shock_tags: List[str] = Field(default_factory=list)
    url: str
    likes: int = 0
    retweets: int = 0
    replies: int = 0
    quotes: int = 0
    views: int = 0
    views_estimated: bool = False
    hours_ago: Optional[float] = None
    created_at: str = ""


class TikTokVideoItem(BaseModel):
    id: str
    author_name: str = ""
    author_handle: str = ""
    title: str
    vi_title: str = ""
    vi_description: str = ""
    url: str
    cover_url: str = ""
    region: str = "JP"
    plays: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    views_per_hour: int = 0
    hours_ago: float = 0.0
    created_at: str = ""
    is_shock_news: bool = False
    shock_score: float = 0.0
    shock_tags: List[str] = Field(default_factory=list)
    source: str = "tiktok_jp_feed"


class TodayExplosionPick(BaseModel):
    rank: int
    signal_type: str  # CROSS_PLATFORM_BOOM | X_TO_TIKTOK_GAP | TIKTOK_VELOCITY_BOOM
    signal_label: str
    explosion_score: float
    vi_title: str
    vi_description: str
    why_explode_today: str
    suggested_format: str
    x_keyword: str = ""
    x_views: int = 0
    x_comments: int = 0
    x_url: str = ""
    tiktok_title: str = ""
    tiktok_plays: int = 0
    tiktok_comments: int = 0
    tiktok_shares: int = 0
    tiktok_url: str = ""
    shock_tags: List[str] = Field(default_factory=list)
    hours_ago: Optional[float] = None
    source_text: str = ""


class ScanResult(BaseModel):
    scanned_at: str
    window_hours: int = 24
    provider_used: str
    x_api_connected: bool = False
    tiktok_connected: bool = False
    total_trends: int
    shock_news_count: int = 0
    total_views: int
    total_comments: int
    tiktok_total_videos: int = 0
    tiktok_total_plays: int = 0
    tiktok_total_comments: int = 0
    trends: List[TrendItem]
    viral_tweets: List[ViralTweetItem] = Field(default_factory=list)
    tiktok_videos: List[TikTokVideoItem] = Field(default_factory=list)
    today_picks: List[TodayExplosionPick] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class TrendDetailResponse(BaseModel):
    keyword: str
    search_query: str = ""
    provider_used: str
    x_api_connected: bool = False
    views_exact: bool = False
    stats: dict
    posts: List[XPostItem]
    top_comments: List[XPostItem] = Field(default_factory=list)
    warning: Optional[str] = None


# --- Gemini AI Structured Content Models ---

class ShockAngle(BaseModel):
    angle_title: str = Field(description="Tên góc độ khai thác content sốc/tranh cãi ngắn gọn, sắc bén bằng tiếng Việt.")
    hook_type: str = Field(description="Loại hook: vd 'Tin sốc xã hội', 'Tranh cãi nảy lửa', 'Phẫn nộ cộng đồng X', 'Cảnh báo thực tế', 'Bí mật hậu trường'.")
    viral_potential: int = Field(description="Điểm tiềm năng viral từ 1 đến 10.")
    vi_context_summary: str = Field(description="2-3 dòng tiếng Việt mô tả rõ nội dung cốt lõi của sự việc theo góc độ này.")
    explanation: str = Field(description="Giải thích vì sao góc độ này dễ kéo view và kích thích bình luận tranh luận mạnh.")


class ShortVideoScript(BaseModel):
    vi_overview: str = Field(description="2-3 dòng tiếng Việt tóm tắt nhanh nội dung clip này sẽ nói về sự việc gì.")
    hook_3s: str = Field(description="Câu mở đầu 3 giây cực sốc, giữ chân người xem ngay lập tức.")
    visual_cue: str = Field(description="Gợi ý hình ảnh / B-roll / ảnh bài X / chữ chạy trên màn hình.")
    body_script: str = Field(description="Nội dung kịch bản lời thoại 45-60 giây súc tích, nhịp nhanh, có cao trào/tình tiết gây sốc.")
    cta_comment_bait: str = Field(description="Câu kết thúc đặt vấn đề tranh luận khiến người xem phải để lại bình luận.")


class ContentSuggestionPack(BaseModel):
    topic_keyword: str = Field(description="Từ khóa/tiêu đề sự việc gốc trên X/TikTok Nhật.")
    vietnamese_summary: str = Field(description="Mô tả chi tiết, dễ hiểu bằng tiếng Việt (3-5 dòng) về sự việc đang gây bão tại Nhật.")
    why_trending_in_japan: str = Field(description="Lý do cụ thể khiến vụ việc/tin tức này gây sốc hoặc chia rẽ tranh cãi dữ dội tại Nhật Bản.")
    netizen_sentiment: str = Field(description="Phân tích luồng bình luận thực tế của người dùng X/TikTok Nhật (phe phẫn nộ, phe phản biện, bình luận nổi bật dịch sang tiếng Việt).")
    shock_angles: List[ShockAngle] = Field(description="3 góc độ khai thác content tin tức sốc / tranh cãi mạnh xoay quanh sự việc này.")
    catchy_headlines: List[str] = Field(description="5 tiêu đề giật tít mạnh, đậm chất tin nóng/drama xã hội.")
    tiktok_reels_script: ShortVideoScript = Field(description="Kịch bản video ngắn TikTok / Reels / Shorts hoàn chỉnh 45-60 giây.")
    facebook_post: str = Field(description="Bài đăng Facebook/Fanpage hoàn chỉnh có 2-3 dòng mở đầu mô tả sự việc, phân tích góc nhìn tranh cãi và câu hỏi kéo comment.")
    x_thread: List[str] = Field(description="Chuỗi 3-4 bài đăng ngắn dạng Thread trên X/Threads bằng tiếng Việt.")
    hashtags: List[str] = Field(description="8-10 hashtag tiếng Việt và tiếng Nhật phù hợp.")
    fact_check_note: str = Field(description="Lưu ý kiểm chứng thông tin để làm content tin sốc/tranh cãi nhưng chính xác, không vi phạm chính sách nền tảng.")


class DailyPickAI(BaseModel):
    rank: int = Field(description="Thứ hạng ưu tiên làm ngay hôm nay (1..5).")
    topic_vi: str = Field(description="Tên chủ đề tin sốc/tranh cãi bằng tiếng Việt cực thu hút.")
    vi_summary: str = Field(description="2-3 dòng tiếng Việt mô tả rõ nội dung vụ việc là gì.")
    cross_platform_insight: str = Field(description="Phân tích đối chiếu giữa X Nhật và TikTok Nhật: bên nào đang nổ, bên nào còn trống kèo cơ hội vàng.")
    explosion_probability: int = Field(description="Xác suất nổ view hôm nay từ 1 đến 100.")
    winning_hook_3s: str = Field(description="Câu hook 3 giây đầu mạnh nhất nên dùng ngay cho clip TikTok/Reels hôm nay.")
    best_platform_and_timing: str = Field(description="Nên đăng nền tảng nào trước (TikTok/Reels/Shorts/FB) và khung giờ/tốc độ cần ra bài.")
    competition_level: str = Field(description="Mức độ cạnh tranh hiện tại: Thấp (Cơ hội vàng) / Trung bình / Cao.")


class DailyExplosionBrief(BaseModel):
    brief_headline: str = Field(description="Tiêu đề tóm tắt cục diện content Nhật Bản nóng nhất hôm nay.")
    market_pulse: str = Field(description="2-3 câu nhận định tổng quan bức tranh X × TikTok Nhật Bản trong ngày hôm nay.")
    top_picks: List[DailyPickAI] = Field(description="Top 5 kèo content có khả năng nổ view cao nhất hôm nay xếp theo thứ tự ưu tiên làm ngay.")


class GenerateContentRequest(BaseModel):
    keyword: str
    search_query: str = ""
    vi_description: str = ""
    tone: str = "news_controversy"
    custom_angle: str = ""
    posts: List[XPostItem] = Field(default_factory=list)
    tweet_volume: int = 0
    total_views: int = 0
    total_comments: int = 0


class AppSettings(BaseModel):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    x_provider: str = "none"  # none | twitterapi_io | x_official | rapidapi | apify
    twitterapi_io_key: str = ""
    x_bearer_token: str = ""
    rapidapi_key: str = ""
    rapidapi_host: str = "twitter241.p.rapidapi.com"
    apify_api_token: str = ""


class PublicSettings(BaseModel):
    gemini_configured: bool
    gemini_key_masked: str
    gemini_model: str
    x_provider: str
    x_api_ready: bool
    twitterapi_io_configured: bool
    x_bearer_configured: bool
    rapidapi_configured: bool
    rapidapi_host: str
    apify_configured: bool
