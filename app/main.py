from __future__ import annotations

import asyncio
import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import (
    IS_SERVERLESS,
    STATIC_DIR,
    has_active_x_api,
    load_settings,
    save_settings,
    to_public_settings,
)
from app.database import (
    delete_generated_content,
    get_latest_scan,
    init_db,
    list_generated_contents,
    save_generated_content,
    save_scan,
)
from app.models import (
    AppSettings,
    GenerateContentRequest,
    PublicSettings,
    ScanResult,
    TrendDetailResponse,
    ViralForecastScanResult,
)
from app.services.cross_matcher import build_today_explosion_picks
from app.services.gemini_studio import (
    generate_daily_explosion_brief,
    generate_shock_content,
    generate_tiktok_viral_forecast,
)
from app.services.japan_trends import scan_x_japan
from app.services.tiktok_scanner import fetch_tiktok_japan_videos
from app.services.updater import apply_update, check_for_updates, get_update_status
from app.services.viral_forecast import scan_viral_forecast_channels
from app.services.x_providers import get_trend_posts_and_comments
from app.version import APP_VERSION

# Initialize SQLite safely at import time as well (required for Vercel serverless runtimes)
init_db()

app = FastAPI(
    title="X-JP Radar — Quét Tin Sốc Trên X & TikTok Nhật Bản",
    version=APP_VERSION,
    redirect_slashes=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _resolve_static_dir():
    for cand in (
        STATIC_DIR,
        STATIC_DIR.parent / "static",
        __import__("pathlib").Path(__file__).resolve().parent.parent / "static",
        __import__("pathlib").Path.cwd() / "static",
    ):
        if cand.exists() and (cand / "index.html").exists():
            return cand
    return STATIC_DIR


RESOLVED_STATIC_DIR = _resolve_static_dir()


@app.on_event("startup")
def on_startup() -> None:
    init_db()


if RESOLVED_STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(RESOLVED_STATIC_DIR)), name="static")


def _read_index_html() -> str:
    idx_file = RESOLVED_STATIC_DIR / "index.html"
    if idx_file.exists():
        return idx_file.read_text(encoding="utf-8")
    return "<h1>X-JP Radar</h1><p>static/index.html not found.</p>"


@app.get("/", response_class=HTMLResponse)
@app.get("/index.html", response_class=HTMLResponse)
@app.get("/app/main.py", response_class=HTMLResponse)
async def serve_index() -> HTMLResponse:
    return HTMLResponse(content=_read_index_html())


@app.get("/favicon.ico")
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/health")
async def health_check() -> dict:
    return {
        "status": "ok",
        "version": APP_VERSION,
        "serverless": IS_SERVERLESS,
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/update/check")
async def api_check_update() -> dict:
    return await check_for_updates()


@app.get("/api/update/status")
async def api_update_status() -> dict:
    return get_update_status()


@app.post("/api/update/apply")
async def api_apply_update() -> dict:
    if IS_SERVERLESS:
        return {
            "status": "up_to_date",
            "message": "Bản web trên Vercel tự động cập nhật mỗi khi GitHub có bản mới.",
        }
    try:
        return await apply_update()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/settings", response_model=PublicSettings)
async def api_get_settings(request: Request) -> PublicSettings:
    return to_public_settings(load_settings(request.headers))


@app.post("/api/settings", response_model=PublicSettings)
async def api_update_settings(payload: AppSettings, request: Request) -> PublicSettings:
    updated = save_settings(payload)
    # On serverless, merge any header values with the saved object for immediate response
    effective = load_settings(request.headers)
    if updated.gemini_api_key:
        effective = updated
    return to_public_settings(effective)


@app.get("/api/scan/latest")
async def api_latest_scan() -> dict:
    latest = get_latest_scan()
    if not latest:
        return {"has_data": False, "data": None}
    return {"has_data": True, "data": latest}


@app.post("/api/scan", response_model=ScanResult)
async def api_run_scan(request: Request, enrich_top: int = Query(default=8, ge=3, le=20)) -> ScanResult:
    settings = load_settings(request.headers)
    x_ready = has_active_x_api(settings)

    x_res, tt_res = await asyncio.gather(
        scan_x_japan(settings=settings, enrich_top_n=enrich_top),
        fetch_tiktok_japan_videos(settings=settings),
    )
    trends, viral_tweets, x_warnings = x_res
    tiktok_videos, tt_warnings = tt_res
    warnings = x_warnings + tt_warnings

    today_picks = build_today_explosion_picks(trends, tiktok_videos, top_n=18)

    now_iso = datetime.now(timezone.utc).isoformat()
    provider_label = (
        f"X ({settings.x_provider}) × TikTok JP (Realtime)"
        if x_ready
        else "X Trends × TikTok JP (Realtime)"
    )

    result = ScanResult(
        scanned_at=now_iso,
        window_hours=24,
        provider_used=provider_label,
        x_api_connected=x_ready,
        tiktok_connected=len(tiktok_videos) > 0,
        total_trends=len(trends),
        shock_news_count=sum(1 for t in trends if t.is_shock_news),
        total_views=sum(t.estimated_views for t in trends),
        total_comments=sum(t.total_comments for t in trends),
        tiktok_total_videos=len(tiktok_videos),
        tiktok_total_plays=sum(v.plays for v in tiktok_videos),
        tiktok_total_comments=sum(v.comments for v in tiktok_videos),
        trends=trends,
        viral_tweets=viral_tweets,
        tiktok_videos=tiktok_videos,
        today_picks=today_picks,
        warnings=warnings,
    )
    try:
        save_scan(now_iso, provider_label, result.model_dump())
    except Exception:
        pass
    return result


@app.post("/api/ai/daily-picks")
async def api_ai_daily_picks(
    request: Request,
    scan_data: Optional[Dict[str, Any]] = Body(default=None),
) -> dict:
    settings = load_settings(request.headers)
    latest = scan_data if (isinstance(scan_data, dict) and scan_data.get("trends")) else get_latest_scan()
    if not latest:
        raise HTTPException(
            status_code=400,
            detail="Chưa có dữ liệu quét X & TikTok. Hãy bấm '⚡ Quét X + TikTok' trước.",
        )
    try:
        brief, model_used = await generate_daily_explosion_brief(latest, settings)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi gọi Gemini API: {exc}")

    return {
        "model_used": model_used,
        "scanned_at": latest.get("scanned_at", ""),
        "brief": brief.model_dump(),
    }


_LAST_VIRAL_FORECAST_SCAN: Optional[dict] = None


@app.get("/api/viral-forecast/latest")
async def api_viral_forecast_latest() -> dict:
    if not _LAST_VIRAL_FORECAST_SCAN:
        return {"has_data": False, "data": None}
    return {"has_data": True, "data": _LAST_VIRAL_FORECAST_SCAN}


@app.post("/api/viral-forecast/scan", response_model=ViralForecastScanResult)
async def api_viral_forecast_scan() -> ViralForecastScanResult:
    global _LAST_VIRAL_FORECAST_SCAN
    result = await scan_viral_forecast_channels()
    _LAST_VIRAL_FORECAST_SCAN = result.model_dump()
    return result


@app.post("/api/viral-forecast/ai")
async def api_viral_forecast_ai(
    request: Request,
    payload: Optional[Dict[str, Any]] = Body(default=None),
) -> dict:
    global _LAST_VIRAL_FORECAST_SCAN
    settings = load_settings(request.headers)
    body = payload if isinstance(payload, dict) else {}

    forecast_scan = body.get("forecast_scan")
    if not isinstance(forecast_scan, dict) or not forecast_scan.get("signals"):
        if _LAST_VIRAL_FORECAST_SCAN:
            forecast_scan = _LAST_VIRAL_FORECAST_SCAN
        else:
            scanned = await scan_viral_forecast_channels()
            forecast_scan = scanned.model_dump()
            _LAST_VIRAL_FORECAST_SCAN = forecast_scan

    main_scan = body.get("main_scan")
    if not isinstance(main_scan, dict) or not main_scan.get("trends"):
        main_scan = get_latest_scan()

    try:
        forecast, model_used = await generate_tiktok_viral_forecast(forecast_scan, main_scan, settings)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi gọi Gemini API: {exc}")

    return {
        "model_used": model_used,
        "scanned_at": forecast_scan.get("scanned_at", ""),
        "forecast_scan": forecast_scan,
        "forecast": forecast.model_dump(),
    }


@app.get("/api/trend/detail", response_model=TrendDetailResponse)
async def api_trend_detail(
    request: Request,
    keyword: str = Query(..., min_length=1),
    search_query: str = Query(default=""),
    limit: int = Query(default=20, ge=5, le=40),
) -> TrendDetailResponse:
    settings = load_settings(request.headers)
    return await get_trend_posts_and_comments(
        keyword=keyword, settings=settings, limit=limit, search_query=search_query
    )


@app.post("/api/ai/generate")
async def api_generate_content(req: GenerateContentRequest, request: Request) -> dict:
    settings = load_settings(request.headers)

    posts = req.posts
    total_views = req.total_views
    total_comments = req.total_comments
    if not posts and not req.vi_description.strip() and has_active_x_api(settings):
        try:
            detail = await asyncio.wait_for(
                get_trend_posts_and_comments(
                    req.keyword, settings, limit=10, search_query=req.search_query
                ),
                timeout=8.0,
            )
            posts = detail.posts
            total_views = total_views or int(detail.stats.get("total_views", 0))
            total_comments = total_comments or int(detail.stats.get("total_comments", 0))
        except Exception:
            pass

    enriched_req = req.model_copy(
        update={
            "posts": posts,
            "total_views": total_views,
            "total_comments": total_comments,
        }
    )

    try:
        pack, model_used = await generate_shock_content(enriched_req, settings)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi gọi Gemini API: {exc}")

    record_id = 0
    try:
        record_id = save_generated_content(
            keyword=req.keyword,
            tone=req.tone,
            model_used=model_used,
            content=pack.model_dump(),
        )
    except Exception:
        pass
    return {
        "id": record_id,
        "model_used": model_used,
        "tone": req.tone,
        "content": pack.model_dump(),
    }


@app.get("/api/ai/history")
async def api_ai_history(limit: int = Query(default=30, ge=1, le=100)) -> dict:
    return {"items": list_generated_contents(limit=limit)}


@app.delete("/api/ai/history/{item_id}")
async def api_delete_ai_history(item_id: int) -> dict:
    ok = delete_generated_content(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục cần xóa.")
    return {"deleted": True, "id": item_id}


@app.get("/api/export/csv")
async def api_export_csv() -> StreamingResponse:
    latest = get_latest_scan()
    if not latest:
        raise HTTPException(status_code=404, detail="Chưa có dữ liệu quét để xuất CSV.")

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(
        [
            "Hạng",
            "Nhóm Tin Sốc X",
            "Điểm Sốc/Tranh Cãi",
            "Tiêu đề Tiếng Việt",
            "Mô tả Tiếng Việt",
            "Nội dung / Từ khóa gốc trên X (JP)",
            "Chủ đề",
            "Điểm Viral",
            "Số Tweet / RT (24h)",
            "Lượt Xem trên X (24h)",
            "Bình luận & Quote (24h)",
            "Đăng cách đây (giờ)",
            "Nguồn X",
            "Link X.com",
        ]
    )

    for t in latest.get("trends", []):
        writer.writerow(
            [
                t.get("rank", ""),
                "Tin Sốc/Tranh Cãi" if t.get("is_shock_news") else "Trend X thường",
                t.get("shock_score", 0),
                t.get("vi_title", ""),
                (t.get("vi_description", "") or "").replace("\n", " | "),
                t.get("keyword", ""),
                t.get("genre", ""),
                t.get("viral_score", ""),
                t.get("tweet_volume", 0),
                t.get("estimated_views", 0),
                t.get("total_comments", 0),
                t.get("hours_ago", ""),
                " + ".join(t.get("sources", [])),
                t.get("top_tweet_url") or t.get("x_search_url", ""),
            ]
        )

    output.seek(0)
    filename = f"x_japan_shock_trends_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
