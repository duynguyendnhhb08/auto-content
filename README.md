# X-JP Radar × TikTok — Quét Tin Sốc 24h & Gợi Ý Content Nổ View (Nhật Bản)

Công cụ chạy local giúp quét **chỉ trong 24 giờ gần nhất** trên cả **X (Twitter) Nhật Bản** và **TikTok Nhật Bản**, đối chiếu tìm ra các kèo content có xác suất **nổ view cao nhất hôm nay**, tự động dịch **2–3 dòng mô tả tiếng Việt** và gợi ý trọn bộ kịch bản sốc bằng **Google Gemini AI**.

## Tính năng nổi bật
- **100% X (Twitter) + TikTok Nhật Bản (chỉ thống kê view hot trong 24h gần nhất)**:
  - Hỗ trợ 4 cổng X API: **TwitterAPI.io**, **X API v2 chính thức**, **RapidAPI**, **Apify** (kèm giãn cách rate limit tự động chống lỗi `429`).
  - Quét video **TikTok Nhật Bản ≤ 24h** (tự lọc `#ad/#PR`, tính tốc độ view/giờ).
- **Đối chiếu X × TikTok (Tab 🎯 Nổ View Nhất Hôm Nay)**:
  - Phát hiện **🔥 Nổ cả X + TikTok**, **⚡ Cơ hội vàng X → TikTok (24h)** và **📈 Nổ view TikTok 24h**.
  - **🧠 Gemini AI Chốt Kèo Hôm Nay**: xuất Top 5 kèo chắc chắn dễ nổ view nhất kèm Hook 3 giây đầu.
- **Tự động cập nhật khi có Release mới**:
  - App tự kiểm tra phiên bản mới nhất tại `https://github.com/duynguyendnhhb08/auto-content/releases`.
  - Bấm **⬇ Tự động cập nhật ngay** để tải bản mới, tự thay thế file và khởi động lại (giữ nguyên toàn bộ `data/settings.json` và lịch sử).

## Cách chạy nhanh
- **Windows (không cần Python):** Tải `X-JP-Radar-Windows-Portable.zip` ở mục [Releases](https://github.com/duynguyendnhhb08/auto-content/releases), giải nén và nhấn đúp `X-JP-Radar.exe`.
- **macOS / Linux:** Chạy `./start.sh`
- **Docker:** Chạy `docker compose up -d --build`

## Cách phát hành phiên bản mới (Tự động build & Release)
1. Tăng phiên bản trong `app/version.py` (ví dụ `APP_VERSION = "1.0.1"`).
2. Commit và đẩy tag mới lên GitHub:
   ```bash
   git add -A
   git commit -m "Release v1.0.1"
   git tag v1.0.1
   git push origin main --tags
   ```
3. **GitHub Actions** sẽ tự động build `X-JP-Radar-Windows-Portable.zip` và tạo bản Release mới — mọi máy đang chạy bản cũ sẽ tự hiện thanh thông báo cập nhật 1-click!
