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
    signal_type: str  # CROSS_PLATFORM_BOOM | X_TO_TIKTOK_GAP | TIKTOK_VELOCITY_BOOM | CONTROVERSY_DEBATE | TRENDING_CULTURE_WAVE
    signal_label: str
    category: str = "Tin Sốc Xã Hội"
    content_angle: str = ""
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

class ContentSuggestionPack(BaseModel):
    topic_keyword: str = Field(description="Từ khóa/tiêu đề sự việc gốc trên X/TikTok Nhật.")
    jp_headline: str = Field(description="Tiêu đề tin tức cực sốc bằng tiếng Nhật (đã né toàn bộ từ cấm TikTok bằng từ đồng nghĩa an toàn), ngắn gọn, giật tít mạnh (vd bắt đầu bằng 【衝撃】 hoặc 【物議】).")
    jp_hook: str = Field(description="Câu hook mở đầu 1-2 câu cực sốc bằng tiếng Nhật (an toàn chính sách TikTok) khiến người xem dừng lại ngay lập tức.")
    jp_body: str = Field(description="Nội dung chính của bản tin giật tít bằng tiếng Nhật, viết cực kỳ súc tích, không lan man, ĐÃ THAY THẾ mọi từ ngữ nhạy cảm/vi phạm chính sách cộng đồng TikTok bằng từ đồng nghĩa tự nhiên (婉曲表現). Độ dài phần nội dung + tiêu đề + hook tổng đạt đúng mục tiêu (~550 ký tự tiếng Nhật).")
    jp_hashtags: List[str] = Field(description="5-6 hashtag tiếng Nhật an toàn chính sách TikTok, phù hợp trend X/TikTok Nhật.")
    vi_headline: str = Field(description="Bản dịch tiếng Việt sát nghĩa, giật tít mạnh và an toàn chính sách TikTok của jp_headline.")
    vi_hook: str = Field(description="Bản dịch tiếng Việt sát nghĩa, an toàn chính sách TikTok của jp_hook.")
    vi_body: str = Field(description="Bản dịch tiếng Việt sát nghĩa, dễ hiểu và an toàn chính sách TikTok toàn bộ nội dung jp_body bên trên.")
    tiktok_policy_safe: bool = Field(default=True, description="Xác nhận kịch bản đã được rà soát an toàn theo chính sách cộng đồng TikTok.")
    tiktok_safe_replacements: List[str] = Field(
        default_factory=list,
        description="Danh sách các từ ngữ nhạy cảm/dễ vi phạm chính sách TikTok đã được tự động thay thế bằng từ đồng nghĩa an toàn (định dạng 'từ gốc → từ thay thế').",
    )
    fact_check_note: str = Field(description="1-2 câu ngắn bằng tiếng Việt lưu ý kiểm chứng thông tin chính xác trước khi đăng.")


class DailyPickAI(BaseModel):
    rank: int = Field(description="Thứ hạng ưu tiên làm ngay hôm nay (1..8).")
    category_tag: str = Field(default="Tin Sốc Xã Hội", description="Nhóm chủ đề đa dạng: Sự cố Xã hội / Tranh luận 2 phe / Đời sống & Kinh tế Nhật / Giao thông & Đô thị / Giải trí & Văn hóa / Công nghệ & Thể thao / Xu hướng TikTok JP.")
    topic_vi: str = Field(description="Tên chủ đề bằng tiếng Việt cực thu hút và an toàn chính sách TikTok.")
    source_keyword: str = Field(default="", description="Từ khóa/tiêu đề gốc tiếng Nhật tương ứng để mở nhanh sang Gemini Studio viết kịch bản.")
    vi_summary: str = Field(description="2-3 dòng tiếng Việt mô tả rõ nội dung vụ việc/xu hướng (dùng ngôn từ an toàn chính sách TikTok).")
    content_angle: str = Field(default="", description="Góc khai thác sáng tạo khác biệt để hút view & bình luận (vd: So sánh Nhật-Việt, Bóc tách 2 phe, Góc khuất xã hội, Review nhanh 45s).")
    cross_platform_insight: str = Field(description="Phân tích đối chiếu giữa X Nhật và TikTok Nhật: bên nào đang nổ, bên nào còn trống kèo cơ hội vàng.")
    explosion_probability: int = Field(description="Xác suất nổ view hôm nay từ 1 đến 100.")
    winning_hook_3s: str = Field(description="Câu hook 3 giây đầu mạnh nhất và AN TOÀN chính sách TikTok nên dùng ngay cho clip TikTok/Reels hôm nay.")
    best_platform_and_timing: str = Field(description="Nên đăng nền tảng nào trước (TikTok/Reels/Shorts/FB) và khung giờ/tốc độ cần ra bài.")
    competition_level: str = Field(description="Mức độ cạnh tranh hiện tại: Thấp (Cơ hội vàng) / Trung bình / Cao.")


class DailyExplosionBrief(BaseModel):
    brief_headline: str = Field(description="Tiêu đề tóm tắt cục diện content Nhật Bản nóng nhất hôm nay.")
    market_pulse: str = Field(description="2-3 câu nhận định tổng quan bức tranh X × TikTok Nhật Bản trong ngày hôm nay.")
    top_picks: List[DailyPickAI] = Field(description="Top 8 kèo content ĐA DẠNG CHỦ ĐỀ có khả năng nổ view cao nhất hôm nay, KHÔNG trùng lặp sự việc.")


# --- TikTok Viral Today Forecast (Google Trends JP + Japanese Content Channels) ---

class ChannelSignalItem(BaseModel):
    id: str
    channel_group: str  # google_trends | youtube_jp | hatena_jp | gigazine_jp
    channel_name: str
    category: str
    title_jp: str
    vi_title: str = ""
    vi_description: str = ""
    url: str
    metric_label: str = ""
    metric_value: int = 0
    heat_score: float = 0.0
    hours_ago: Optional[float] = None
    published_at: str = ""
    cross_channel_hits: int = 1
    suggested_tiktok_angle: str = ""


class ViewerTasteCluster(BaseModel):
    category: str
    signal_count: int
    share_pct: float
    avg_heat: float
    top_keywords: List[str] = Field(default_factory=list)


class ViralForecastScanResult(BaseModel):
    scanned_at: str
    sources_scanned: List[str] = Field(default_factory=list)
    total_signals: int = 0
    google_trends_count: int = 0
    youtube_count: int = 0
    hatena_count: int = 0
    gigazine_count: int = 0
    taste_clusters: List[ViewerTasteCluster] = Field(default_factory=list)
    signals: List[ChannelSignalItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class TikTokViralIdeaAI(BaseModel):
    rank: int = Field(description="Thứ hạng ưu tiên (1..10).")
    niche: str = Field(description="Nhóm chủ đề: Tin nóng Xã hội / Showbiz & Idol / Đời sống & Thời tiết / Kinh tế & Tiêu dùng / Chuyện lạ & Công nghệ / Tranh luận 2 phe / Văn hóa & Ẩm thực.")
    idea_title_vi: str = Field(description="Tiêu đề ý tưởng content cực thu hút bằng tiếng Việt (an toàn chính sách TikTok).")
    source_keyword_jp: str = Field(description="Từ khóa/tiêu đề gốc tiếng Nhật tương ứng để mở nhanh sang Gemini Studio viết bài.")
    channels_backing: List[str] = Field(description="Các kênh Nhật Bản đang xác nhận độ nóng chủ đề này (vd: Google Trends JP, YouTube TBS, Hatena Xã hội, X Nhật).")
    viral_score: int = Field(description="Điểm dự báo khả năng viral TikTok hôm nay (1..100).")
    viewer_psychology: str = Field(description="1-2 câu giải thích trúng thị hiếu/tâm lý người xem hôm nay.")
    tiktok_hook_3s_vi: str = Field(description="Câu Hook 3 giây đầu cực cuốn bằng tiếng Việt (100% an toàn chính sách TikTok).")
    tiktok_hook_3s_jp: str = Field(description="Câu Hook 3 giây đầu tự nhiên bằng tiếng Nhật (100% an toàn chính sách TikTok).")
    video_blueprint: str = Field(description="Dàn ý dựng video ngắn 30-50s cực gọn theo 3 nhịp (0-3s Hook / 3-30s Nội dung / 30-45s CTA kéo bình luận).")
    best_format: str = Field(description="Định dạng video dễ lên xu hướng nhất (vd: Tin nhanh Green Screen, Kể chuyện + B-roll, So sánh Nhật-Việt, Tranh luận 2 phe).")


class TikTokViralForecast(BaseModel):
    forecast_headline: str = Field(description="Tiêu đề tổng quan bức tranh thị hiếu người xem & cơ hội viral TikTok hôm nay.")
    taste_summary_today: str = Field(description="3-4 câu đánh giá sâu thị hiếu người xem Nhật Bản hôm nay dựa trên Google Trends JP và các kênh nội dung Nhật.")
    hot_viewer_moods: List[str] = Field(description="4-5 cụm từ khóa tóm tắt tâm lý/thị hiếu đang chiếm sóng người xem hôm nay.")
    viral_ideas: List[TikTokViralIdeaAI] = Field(description="Đúng 10 gợi ý content ĐA DẠNG dễ viral nhất trên TikTok hôm nay, 100% an toàn chính sách cộng đồng TikTok.")


class GenerateContentRequest(BaseModel):
    keyword: str
    search_query: str = ""
    vi_description: str = ""
    tone: str = "news_controversy"
    target_jp_chars: int = 550
    custom_angle: str = ""
    posts: List[XPostItem] = Field(default_factory=list)
    tweet_volume: int = 0
    total_views: int = 0
    total_comments: int = 0


class AppSettings(BaseModel):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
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
    is_serverless: bool = False
    twitterapi_io_configured: bool
    x_bearer_configured: bool
    rapidapi_configured: bool
    rapidapi_host: str
    apify_configured: bool
