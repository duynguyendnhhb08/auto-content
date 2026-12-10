const state = {
  scanData: null,
  forecastData: null,
  forecastAiIdeas: [],
  forecastChannelFilter: "ALL",
  settings: null,
  chart: null,
  activeTrend: null,
  activeDetail: null,
  selectedTone: "news_controversy",
  shockFilterMode: "shock_only", // shock_only | all
  todaySignalFilter: "ALL",
  todayCategoryFilter: "ALL",
  dailyAiPicks: [],
  historyItems: [],
};

// --- Helpers ---
function fmtNum(n) {
  const num = Number(n || 0);
  if (num >= 1_000_000_000) return (num / 1_000_000_000).toFixed(1).replace(/\.0$/, "") + "B";
  if (num >= 1_000_000) return (num / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";
  if (num >= 1_000) return (num / 1_000).toFixed(1).replace(/\.0$/, "") + "K";
  return num.toLocaleString("vi-VN");
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    showToast("Đã copy vào clipboard!");
  } catch {
    showToast("Không thể copy tự động, hãy bôi đen để copy.");
  }
}

function formatTime(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString("vi-VN");
  } catch {
    return iso;
  }
}

// --- Client-side config storage (ensures keys persist seamlessly on Vercel serverless) ---
const LOCAL_CFG_KEY = "xjp_radar_user_cfg_v1";

function loadLocalCfg() {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_CFG_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveLocalCfg(payload) {
  try {
    const cur = loadLocalCfg();
    const merged = { ...cur };
    for (const [k, v] of Object.entries(payload || {})) {
      if (v === "__CLEAR__") {
        delete merged[k];
      } else if (v !== undefined && v !== null && String(v).trim() !== "") {
        merged[k] = String(v).trim();
      }
    }
    localStorage.setItem(LOCAL_CFG_KEY, JSON.stringify(merged));
  } catch {}
}

function getCfgHeaders() {
  const c = loadLocalCfg();
  const h = {};
  if (c.gemini_api_key) h["x-cfg-gemini-key"] = c.gemini_api_key;
  if (c.gemini_model) h["x-cfg-gemini-model"] = c.gemini_model;
  if (c.x_provider) h["x-cfg-x-provider"] = c.x_provider;
  if (c.twitterapi_io_key) h["x-cfg-twitterapi-key"] = c.twitterapi_io_key;
  if (c.x_bearer_token) h["x-cfg-x-bearer"] = c.x_bearer_token;
  if (c.rapidapi_key) h["x-cfg-rapidapi-key"] = c.rapidapi_key;
  if (c.rapidapi_host) h["x-cfg-rapidapi-host"] = c.rapidapi_host;
  if (c.apify_api_token) h["x-cfg-apify-token"] = c.apify_api_token;
  return h;
}

function apiFetch(url, options = {}) {
  const headers = { ...getCfgHeaders(), ...(options.headers || {}) };
  return fetch(url, { ...options, headers });
}

// --- API Calls ---
async function fetchSettings() {
  const res = await apiFetch("/api/settings");
  const data = await res.json();
  state.settings = data;
  if (data.is_serverless) {
    document.getElementById("checkUpdateBtn")?.classList.add("hidden");
  }
  renderSettingsStatus();
}

let __lastUpdateInfo = null;
let __updatePollTimer = null;

async function checkForAppUpdate(openModal = false) {
  const modal = document.getElementById("updateModal");
  if (openModal) {
    modal.classList.remove("hidden");
    document.getElementById("updLatestVer").textContent = "Đang kiểm tra...";
    document.getElementById("updStatusMsg").textContent = "Đang kết nối GitHub Releases...";
    document.getElementById("updErrorBox").classList.add("hidden");
  }

  try {
    const res = await fetch("/api/update/check");
    const info = await res.json();
    __lastUpdateInfo = info;

    if (info.current_version) {
      const vPill = document.getElementById("appVersionPill");
      if (vPill) vPill.textContent = "v" + info.current_version;
      document.getElementById("updCurrentVer").textContent = "v" + info.current_version;
    }

    const banner = document.getElementById("updateBanner");
    const checkBtn = document.getElementById("checkUpdateBtn");
    const startBtn = document.getElementById("startUpdateModalBtn");
    const notesWrap = document.getElementById("updNotesWrap");

    if (info.ok && info.update_available) {
      const sizeMb = info.asset_size ? ` (${(info.asset_size / (1024 * 1024)).toFixed(1)} MB)` : "";
      const textEl = document.getElementById("updateBannerText");
      textEl.innerHTML = `🚀 <strong>Đã có phiên bản mới v${escapeHtml(info.latest_version)}</strong> (hiện tại v${escapeHtml(info.current_version)})${sizeMb} — Bấm để tự động tải và cập nhật (giữ nguyên toàn bộ API key)!`;
      document.getElementById("updateReleaseLink").href = info.release_url || "#";
      banner.classList.remove("hidden");

      checkBtn.classList.add("btn-update-ready");
      checkBtn.textContent = `🔄 Có bản v${info.latest_version}`;

      document.getElementById("updLatestVer").textContent = "v" + info.latest_version;
      document.getElementById("updStatusMsg").textContent = `Sẵn sàng tải gói ${info.asset_name || "cập nhật"}${sizeMb} và tự động cài đặt.`;
      document.getElementById("updManualLink").href = info.release_url || "https://github.com/duynguyendnhhb08/auto-content/releases";
      startBtn.classList.remove("hidden");
      startBtn.disabled = false;
      startBtn.textContent = `⬇ Tải & Cập Nhật Lên v${info.latest_version}`;

      if (info.release_notes) {
        document.getElementById("updNotesText").textContent = info.release_notes;
        notesWrap.classList.remove("hidden");
      } else {
        notesWrap.classList.add("hidden");
      }
    } else {
      banner.classList.add("hidden");
      checkBtn.classList.remove("btn-update-ready");
      checkBtn.textContent = "🔄 Cập nhật";
      startBtn.classList.add("hidden");
      notesWrap.classList.add("hidden");
      document.getElementById("updLatestVer").textContent = info.latest_version ? "v" + info.latest_version : "--";
      document.getElementById("updStatusMsg").textContent = info.message || info.error || "Bạn đang dùng phiên bản mới nhất!";
      if (!info.ok && info.error && openModal) {
        const eb = document.getElementById("updErrorBox");
        eb.textContent = "⚠ " + info.error;
        eb.classList.remove("hidden");
      }
    }
  } catch (err) {
    if (openModal) {
      const eb = document.getElementById("updErrorBox");
      eb.textContent = "⚠ Không kiểm tra được cập nhật: " + err.message;
      eb.classList.remove("hidden");
    }
  }
}

function waitForRestartAndReload(targetVersion) {
  const lbl = document.getElementById("updProgressLabel");
  const pct = document.getElementById("updProgressPct");
  const fill = document.getElementById("updProgressFill");
  lbl.textContent = `Đang khởi động lại ứng dụng v${targetVersion}... (trình duyệt sẽ tự tải lại)`;
  pct.textContent = "99%";
  fill.style.width = "99%";

  let attempts = 0;
  const checkBack = setInterval(async () => {
    attempts++;
    try {
      const r = await fetch("/api/health", { cache: "no-store" });
      if (r.ok) {
        const h = await r.json();
        if (!targetVersion || h.version === targetVersion || attempts >= 5) {
          clearInterval(checkBack);
          pct.textContent = "100%";
          fill.style.width = "100%";
          lbl.textContent = `🎉 Đã cập nhật thành công lên v${h.version || targetVersion}! Đang tải lại trang...`;
          setTimeout(() => window.location.reload(), 900);
        }
      }
    } catch {
      // Server is restarting — keep polling cleanly
    }
    if (attempts > 45) {
      clearInterval(checkBack);
      lbl.textContent = "Ứng dụng đã cập nhật xong — hãy bấm F5 để tải lại trang!";
    }
  }, 1200);
}

async function triggerAutoUpdate() {
  const modal = document.getElementById("updateModal");
  modal.classList.remove("hidden");

  const bannerBtn = document.getElementById("applyUpdateBtn");
  const modalBtn = document.getElementById("startUpdateModalBtn");
  const progWrap = document.getElementById("updProgressWrap");
  const errBox = document.getElementById("updErrorBox");
  errBox.classList.add("hidden");
  progWrap.classList.remove("hidden");

  bannerBtn.disabled = true;
  modalBtn.disabled = true;
  modalBtn.textContent = "⏳ Đang tự động cập nhật...";

  try {
    const res = await fetch("/api/update/apply", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Không thể bắt đầu cập nhật.");

    if (data.status === "up_to_date") {
      showToast(data.message);
      progWrap.classList.add("hidden");
      bannerBtn.disabled = false;
      modalBtn.disabled = false;
      return;
    }

    const targetVer = data.new_version || __lastUpdateInfo?.latest_version || "";

    // Poll /api/update/status every 500ms for real-time progress bar
    clearInterval(__updatePollTimer);
    __updatePollTimer = setInterval(async () => {
      try {
        const sr = await fetch("/api/update/status", { cache: "no-store" });
        const st = await sr.json();
        document.getElementById("updProgressLabel").textContent = st.message || "Đang xử lý...";
        document.getElementById("updProgressPct").textContent = `${st.percent || 0}%`;
        document.getElementById("updProgressFill").style.width = `${st.percent || 0}%`;

        if (st.phase === "restarting") {
          clearInterval(__updatePollTimer);
          waitForRestartAndReload(targetVer);
        } else if (st.phase === "done") {
          clearInterval(__updatePollTimer);
          document.getElementById("updProgressPct").textContent = "100%";
          document.getElementById("updProgressFill").style.width = "100%";
          showToast(st.message || "Đã cập nhật xong!");
        } else if (st.phase === "error") {
          clearInterval(__updatePollTimer);
          errBox.textContent = "⚠ " + (st.error || st.message || "Lỗi cập nhật.");
          errBox.classList.remove("hidden");
          bannerBtn.disabled = false;
          modalBtn.disabled = false;
          modalBtn.textContent = "⬇ Thử Cập Nhật Lại";
        }
      } catch {
        // Server exited to apply update -> switch straight to reconnect waiter!
        clearInterval(__updatePollTimer);
        waitForRestartAndReload(targetVer);
      }
    }, 500);
  } catch (err) {
    errBox.textContent = "⚠ " + err.message;
    errBox.classList.remove("hidden");
    bannerBtn.disabled = false;
    modalBtn.disabled = false;
    modalBtn.textContent = "⬇ Tải & Tự Động Cập Nhật Ngay";
  }
}

async function loadLatestScan() {
  const res = await fetch("/api/scan/latest");
  const json = await res.json();
  // Auto-rescan if cached scan predates strict 24h window schema
  const has24hSchema =
    json.has_data &&
    json.data &&
    json.data.window_hours === 24 &&
    Array.isArray(json.data.tiktok_videos) &&
    Array.isArray(json.data.today_picks) &&
    (json.data.today_picks.length === 0 || Boolean(json.data.today_picks[0].category));

  if (has24hSchema) {
    state.scanData = json.data;
    renderDashboard();
  } else {
    await runLiveScan();
  }
}

async function runLiveScan() {
  const btn = document.getElementById("scanNowBtn");
  const txt = document.getElementById("scanBtnText");
  btn.classList.add("loading");
  btn.disabled = true;
  txt.textContent = "Đang quét X × TikTok Nhật...";

  try {
    const res = await apiFetch("/api/scan?enrich_top=8", { method: "POST" });
    if (!res.ok) throw new Error(await res.text());
    state.scanData = await res.json();
    renderDashboard();
    showToast(
      `Đã đối chiếu ${state.scanData.total_trends} chủ đề X × ${state.scanData.tiktok_total_videos || 0} video TikTok — tìm thấy ${(state.scanData.today_picks || []).length} kèo dễ nổ view nhất hôm nay!`
    );
  } catch (err) {
    showToast("Lỗi khi quét X + TikTok: " + err.message);
  } finally {
    btn.classList.remove("loading");
    btn.disabled = false;
    txt.textContent = "⚡ Quét X + TikTok";
  }
}

async function loadHistory() {
  const res = await fetch("/api/ai/history");
  const json = await res.json();
  state.historyItems = json.items || [];
  document.getElementById("tabHistoryCount").textContent = state.historyItems.length;
  renderHistory();
}

// --- Rendering ---
function renderSettingsStatus() {
  const s = state.settings;
  if (!s) return;

  const pPill = document.getElementById("providerPill");
  const providerLabels = {
    twitterapi_io: "X API: TwitterAPI.io ✓",
    x_official: "X API: X Official v2 ✓",
    rapidapi: "X API: RapidAPI X ✓",
    apify: "X API: Apify X ✓",
  };
  if (s.x_api_ready) {
    pPill.textContent = providerLabels[s.x_provider] || `X API: ${s.x_provider} ✓`;
    pPill.className = "pill pill-ok";
  } else {
    pPill.textContent = "X API: Chưa gắn key (chỉ X Trends)";
    pPill.className = "pill pill-warn";
  }

  const gPill = document.getElementById("geminiPill");
  if (s.gemini_configured) {
    gPill.textContent = `Gemini: ${s.gemini_model} ✓`;
    gPill.className = "pill pill-ok";
  } else {
    gPill.textContent = "Gemini: Chưa gắn API key";
    gPill.className = "pill pill-warn";
  }
}

function renderDashboard() {
  const d = state.scanData;
  if (!d) return;

  const wb = document.getElementById("warningBanner");
  if (d.warnings && d.warnings.length > 0) {
    wb.textContent = "⚠ " + d.warnings.join(" | ");
    wb.classList.remove("hidden");
  } else {
    wb.classList.add("hidden");
  }

  const shockCount = d.trends.filter((t) => t.is_shock_news).length;
  const picks = d.today_picks || [];
  document.getElementById("kpiTotalTrends").textContent = `${picks.length} kèo (${shockCount} tin sốc)`;
  document.getElementById("kpiLastScan").textContent = "Cập nhật: " + formatTime(d.scanned_at);
  document.getElementById("kpiTotalViews").textContent = (d.x_api_connected ? "" : "~") + fmtNum(d.total_views);
  document.getElementById("kpiViewsNote").textContent = `${fmtNum(d.total_comments)} bình luận trên X Nhật`;
  document.getElementById("kpiTikTokPlays").textContent = fmtNum(d.tiktok_total_plays || 0);
  document.getElementById("kpiTikTokMeta").textContent = `${d.tiktok_total_videos || 0} video • ${fmtNum(d.tiktok_total_comments || 0)} cmt TikTok JP`;

  const topPick = picks[0] || d.trends[0];
  document.getElementById("kpiTopKeyword").textContent = topPick ? topPick.vi_title || topPick.keyword : "--";
  document.getElementById("kpiTopKeyword").title = topPick ? topPick.vi_title || topPick.keyword : "";
  document.getElementById("kpiTopScore").textContent = picks[0]
    ? `${picks[0].signal_label} • Điểm nổ ${picks[0].explosion_score}/100`
    : topPick
    ? `Độ Sốc ${topPick.shock_score}/100`
    : "Điểm Nổ View: --";

  document.getElementById("tabTodayCount").textContent = picks.length;
  document.getElementById("tabTrendsCount").textContent = d.trends.length;
  document.getElementById("tabTiktokCount").textContent = (d.tiktok_videos || []).length;
  document.getElementById("tabViralCount").textContent = d.viral_tweets?.length || 0;

  const genreSelect = document.getElementById("genreFilter");
  const prevGenre = genreSelect.value;
  const genres = Array.from(new Set(d.trends.map((t) => t.genre))).sort();
  genreSelect.innerHTML = `<option value="ALL">Tất cả chủ đề (${d.trends.length})</option>`;
  genres.forEach((g) => {
    const opt = document.createElement("option");
    opt.value = g;
    opt.textContent = g;
    genreSelect.appendChild(opt);
  });
  if (genres.includes(prevGenre)) genreSelect.value = prevGenre;

  // Populate Today Picks diverse category filter
  const catSelect = document.getElementById("todayCategoryFilter");
  if (catSelect) {
    const prevCat = catSelect.value;
    const cats = Array.from(new Set(picks.map((p) => p.category || "Tin Sốc Xã Hội"))).sort();
    catSelect.innerHTML = `<option value="ALL">Tất cả lĩnh vực (${picks.length})</option>`;
    cats.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c;
      opt.textContent = c;
      catSelect.appendChild(opt);
    });
    if (cats.includes(prevCat)) {
      catSelect.value = prevCat;
    } else {
      state.todayCategoryFilter = "ALL";
    }
  }

  const chartPool =
    state.shockFilterMode === "shock_only"
      ? d.trends.filter((t) => t.is_shock_news).slice(0, 10)
      : d.trends.slice(0, 10);
  renderChart(chartPool.length ? chartPool : d.trends.slice(0, 10));
  renderTodayPicks();
  renderTable();
  renderTikTokTab();
  renderViralTab();
}

function renderTodayPicks() {
  const grid = document.getElementById("todayPicksGrid");
  const allPicks = state.scanData?.today_picks || [];
  const countInfo = document.getElementById("todayPicksCountInfo");

  const picks = allPicks.filter((p) => {
    if (state.todaySignalFilter !== "ALL" && p.signal_type !== state.todaySignalFilter) return false;
    if (state.todayCategoryFilter !== "ALL" && (p.category || "Tin Sốc Xã Hội") !== state.todayCategoryFilter) return false;
    return true;
  });

  if (countInfo) {
    countInfo.textContent = `Hiển thị ${picks.length} / ${allPicks.length} gợi ý đa dạng`;
  }

  if (!allPicks.length) {
    grid.innerHTML = `<div class="viral-card muted">Chưa có kèo đối chiếu nào. Hãy bấm <strong>⚡ Quét X + TikTok</strong> ở góc trên phải!</div>`;
    return;
  }

  if (!picks.length) {
    grid.innerHTML = `<div class="viral-card muted">Không có gợi ý nào khớp bộ lọc đang chọn. Hãy bấm <strong>🌐 Tất cả</strong> để xem toàn bộ ${allPicks.length} gợi ý hôm nay.</div>`;
    return;
  }

  grid.innerHTML = picks
    .map(
      (p) => `
    <article class="pick-card">
      <div class="pick-head">
        <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
          <span class="rank-badge ${p.rank <= 3 ? "rank-" + p.rank : ""}">#${p.rank}</span>
          <span class="signal-badge sig-${escapeHtml(p.signal_type)}">${escapeHtml(p.signal_label)}</span>
          ${p.category ? `<span class="pill pill-cyan">${escapeHtml(p.category)}</span>` : ""}
          ${p.hours_ago != null ? `<span class="pill pill-muted">⏱ ${p.hours_ago}h trước</span>` : `<span class="pill pill-muted">⏱ 24h</span>`}
        </div>
        <span class="pick-score">Nổ View: ${p.explosion_score}/100</span>
      </div>

      <h3 style="font-size:1rem; line-height:1.4; color:#fff;">${escapeHtml(p.vi_title)}</h3>

      ${p.vi_description ? `<div class="vi-desc-box shock-highlight" style="margin-top:0; max-width:none;">${escapeHtml(p.vi_description)}</div>` : ""}

      <div class="pick-compare-strip">
        <div class="compare-box">
          <span class="muted">𝕏 Tín hiệu trên X Nhật</span>
          <strong>${p.x_views ? fmtNum(p.x_views) + " views • " + fmtNum(p.x_comments) + " cmt" : p.x_keyword ? "Top Trend X 24h" : "Chưa nổi bật trên X"}</strong>
        </div>
        <div class="compare-box">
          <span class="muted">🎵 Tín hiệu trên TikTok Nhật</span>
          <strong>${p.tiktok_plays ? fmtNum(p.tiktok_plays) + " plays • " + fmtNum(p.tiktok_comments) + " cmt" : "Chưa bão hòa (Cơ hội đầu sóng!)"}</strong>
        </div>
      </div>

      <div class="why-box">
        <strong>🎯 Vì sao dễ nổ view hôm nay:</strong> ${escapeHtml(p.why_explode_today)}<br/>
        ${p.content_angle ? `<span style="color:#fde68a;"><strong>💡 Góc khai thác:</strong> ${escapeHtml(p.content_angle)}</span><br/>` : ""}
        <span class="muted" style="color:#a7f3d0;"><strong>Định dạng đề xuất:</strong> ${escapeHtml(p.suggested_format)}</span>
      </div>

      <div class="viral-card-footer" style="margin-top:auto; padding-top:4px;">
        <div class="action-cell">
          ${p.x_url ? `<a class="btn btn-secondary btn-sm" href="${escapeHtml(p.x_url)}" target="_blank" rel="noopener">Mở X ↗</a>` : ""}
          ${p.tiktok_url ? `<a class="btn btn-secondary btn-sm" href="${escapeHtml(p.tiktok_url)}" target="_blank" rel="noopener">Mở TikTok ↗</a>` : ""}
        </div>
        <button class="btn btn-primary btn-sm" data-pick-studio="${p.rank}">⚡ Viết Kịch Bản An Toàn TikTok</button>
      </div>
    </article>
  `
    )
    .join("");
}

function renderTikTokTab() {
  const grid = document.getElementById("tiktokVideosGrid");
  const vids = state.scanData?.tiktok_videos || [];
  if (!vids.length) {
    grid.innerHTML = `<div class="viral-card muted">Chưa có video TikTok Nhật nào trong lần quét này.</div>`;
    return;
  }

  grid.innerHTML = vids
    .map(
      (v) => `
    <article class="tt-card">
      <div class="tt-top">
        ${v.cover_url ? `<img class="tt-cover" src="${escapeHtml(v.cover_url)}" alt="" loading="lazy" />` : ""}
        <div style="flex:1; min-width:0;">
          <div style="display:flex; justify-content:space-between; gap:6px; align-items:center; flex-wrap:wrap; margin-bottom:5px;">
            <strong style="font-size:0.86rem;">@${escapeHtml(v.author_handle)}</strong>
            <div style="display:flex; gap:5px; align-items:center;">
              <span class="pill pill-muted">⏱ ${v.hours_ago}h trước</span>
              <span class="pill ${v.is_shock_news ? "pill-rose" : "pill-cyan"}">Độ nóng: ${v.shock_score}</span>
            </div>
          </div>
          <div style="font-weight:700; font-size:0.92rem; color:#fff; margin-bottom:4px;">${escapeHtml(v.vi_title || v.title)}</div>
          <div class="jp-orig-line" style="margin-top:0;">🎵 ${escapeHtml(v.title.slice(0, 120))}</div>
        </div>
      </div>

      ${v.vi_description ? `<div class="vi-desc-box" style="margin-top:0; max-width:none;">🇻🇳 ${escapeHtml(v.vi_description)}</div>` : ""}

      <div class="viral-card-footer" style="margin-top:auto;">
        <div class="metrics-inline">
          <span>▶ <strong>${fmtNum(v.plays)}</strong></span>
          <span>⚡ <strong>${fmtNum(v.views_per_hour)}/h</strong></span>
          <span>💬 <strong>${fmtNum(v.comments)}</strong></span>
          <span>↗ <strong>${fmtNum(v.shares)}</strong></span>
        </div>
        <div class="action-cell">
          <a class="btn btn-secondary btn-sm" href="${escapeHtml(v.url)}" target="_blank" rel="noopener">Xem ↗</a>
          <button class="btn btn-primary btn-sm" data-tiktok-studio="${escapeHtml(v.id)}">⚡ Kịch bản</button>
        </div>
      </div>
    </article>
  `
    )
    .join("");
}

async function runGeminiDailyPicks() {
  const btn = document.getElementById("runDailyAiBtn");
  const txt = document.getElementById("dailyAiBtnText");
  const errBox = document.getElementById("dailyAiError");
  const box = document.getElementById("dailyAiBox");
  errBox.classList.add("hidden");

  btn.classList.add("loading");
  btn.disabled = true;
  txt.textContent = "Gemini đang đối chiếu X × TikTok...";

  try {
    const res = await apiFetch("/api/ai/daily-picks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.scanData || {}),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Không thể phân tích kèo hôm nay.");

    const b = data.brief || {};
    state.dailyAiPicks = b.top_picks || [];
    box.innerHTML = `
      <div class="ai-block-head" style="margin-bottom:8px; flex-wrap:wrap;">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          <h3>🧠 ${escapeHtml(b.brief_headline || "Báo Cáo Chốt Top 8 Kèo Nổ View Đa Dạng Hôm Nay")}</h3>
          <span class="pill pill-ok">🛡 Hook An Toàn TikTok</span>
        </div>
        <span class="pill pill-ok">${escapeHtml(data.model_used || "")}</span>
      </div>
      <p class="small" style="color:#dbeafe; margin-bottom:10px;">${escapeHtml(b.market_pulse || "")}</p>
      ${state.dailyAiPicks
        .map(
          (item, idx) => `
        <div class="daily-ai-pick">
          <div class="pick-head" style="margin-bottom:6px;">
            <strong style="font-size:0.96rem; color:#fff;">#${item.rank}. ${escapeHtml(item.topic_vi)}</strong>
            <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
              ${item.category_tag ? `<span class="pill pill-ok">${escapeHtml(item.category_tag)}</span>` : ""}
              <span class="pill pill-rose">Xác suất nổ: ${item.explosion_probability}%</span>
              <span class="pill pill-cyan">Cạnh tranh: ${escapeHtml(item.competition_level)}</span>
            </div>
          </div>
          <div class="vi-desc-box shock-highlight" style="margin-top:0; max-width:none;">🇻🇳 ${escapeHtml(item.vi_summary)}</div>
          ${item.content_angle ? `<p class="small" style="margin-top:7px; color:#c4b5fd;"><strong>💡 Góc khai thác sáng tạo:</strong> ${escapeHtml(item.content_angle)}</p>` : ""}
          <p class="small muted" style="margin-top:6px;"><strong>Đối chiếu X × TikTok:</strong> ${escapeHtml(item.cross_platform_insight)}</p>
          <p class="small" style="margin-top:6px; color:#fde68a;"><strong>🔥 Hook 3 giây an toàn TikTok:</strong> "${escapeHtml(item.winning_hook_3s)}"</p>
          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px; flex-wrap:wrap; gap:8px;">
            <span class="small" style="color:#6ee7b7;">⏰ ${escapeHtml(item.best_platform_and_timing)}</span>
            <div class="action-cell">
              <button class="btn btn-ghost-sm" data-copy-text="${escapeHtml(item.winning_hook_3s)}">Copy Hook 3s</button>
              <button class="btn btn-primary btn-sm" data-daily-ai-studio="${idx}">⚡ Viết Kịch Bản JP/VI</button>
            </div>
          </div>
        </div>
      `
        )
        .join("")}
    `;
    box.classList.remove("hidden");
    showToast(`Gemini đã chốt xong Top ${state.dailyAiPicks.length} kèo đa dạng dễ nổ view nhất hôm nay!`);
  } catch (err) {
    errBox.textContent = "⚠ " + err.message;
    errBox.classList.remove("hidden");
  } finally {
    btn.classList.remove("loading");
    btn.disabled = false;
    txt.textContent = "🧠 Gemini AI Chốt Top 8 Kèo Đa Dạng";
  }
}

// --- TikTok Viral Today Forecast (Google Trends JP + Japanese Channels) ---
async function runViralForecastScan() {
  const btn = document.getElementById("scanForecastBtn");
  const txt = document.getElementById("forecastScanBtnText");
  const warnBox = document.getElementById("forecastWarning");
  warnBox.classList.add("hidden");

  btn.classList.add("loading");
  btn.disabled = true;
  txt.textContent = "Đang quét GG Trends + 9 kênh Nhật...";

  try {
    const res = await apiFetch("/api/viral-forecast/scan", { method: "POST" });
    if (!res.ok) throw new Error(await res.text());
    state.forecastData = await res.json();
    renderViralForecast();
    showToast(
      `Đã quét ${state.forecastData.total_signals} tín hiệu từ ${(state.forecastData.sources_scanned || []).length} kênh Nhật Bản (GG Trends + YouTube + Hatena + GIGAZINE)!`
    );
  } catch (err) {
    warnBox.textContent = "⚠ Lỗi quét kênh Nhật Bản: " + err.message;
    warnBox.classList.remove("hidden");
  } finally {
    btn.classList.remove("loading");
    btn.disabled = false;
    txt.textContent = "🔍 Quét GG Trends & Kênh Nhật";
  }
}

function renderViralForecast() {
  const d = state.forecastData;
  if (!d) return;

  const countBadge = document.getElementById("tabForecastCount");
  if (countBadge) countBadge.textContent = d.total_signals || 0;

  const warnBox = document.getElementById("forecastWarning");
  if (d.warnings && d.warnings.length > 0) {
    warnBox.textContent = "⚠ " + d.warnings.join(" | ");
    warnBox.classList.remove("hidden");
  } else {
    warnBox.classList.add("hidden");
  }

  // Render Viewer Taste Clusters
  const clusters = d.taste_clusters || [];
  const tasteWrap = document.getElementById("tasteClustersWrap");
  const tasteGrid = document.getElementById("tasteClustersGrid");
  const metaEl = document.getElementById("forecastSourcesMeta");
  if (clusters.length > 0) {
    tasteWrap.classList.remove("hidden");
    metaEl.textContent = `Đã quét ${(d.sources_scanned || []).length} kênh lúc ${formatTime(d.scanned_at)}: GG Trends (${d.google_trends_count}) • YouTube JP (${d.youtube_count}) • Hatena (${d.hatena_count}) • GIGAZINE (${d.gigazine_count})`;
    tasteGrid.innerHTML = clusters
      .map(
        (c) => `
      <div class="taste-card">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
          <strong style="font-size:0.86rem; color:#fff;">${escapeHtml(c.category)}</strong>
          <span class="pill pill-ok" style="font-size:0.72rem;">${c.share_pct}%</span>
        </div>
        <div class="taste-bar"><div class="taste-bar-fill" style="width:${Math.min(100, Math.max(8, c.share_pct * 2.2))}%"></div></div>
        <div class="muted small">${c.signal_count} tín hiệu • Độ nóng TB: ${c.avg_heat}/100</div>
        <div class="small" style="color:#cbd5e1; font-size:0.75rem;">${escapeHtml((c.top_keywords || []).slice(0, 2).join(" • "))}</div>
      </div>
    `
      )
      .join("");
  }

  // Render Channel Signals with filter
  const allSigs = d.signals || [];
  const filtered = allSigs.filter(
    (s) => state.forecastChannelFilter === "ALL" || s.channel_group === state.forecastChannelFilter
  );
  const infoEl = document.getElementById("forecastSignalsCountInfo");
  if (infoEl) infoEl.textContent = `Hiển thị ${filtered.length} / ${allSigs.length} tín hiệu đa kênh Nhật`;

  const grid = document.getElementById("forecastSignalsGrid");
  if (!filtered.length) {
    grid.innerHTML = `<div class="viral-card muted">Không có tín hiệu nào trong kênh đang chọn. Hãy bấm <strong>🌐 Tất cả kênh</strong>.</div>`;
    return;
  }

  grid.innerHTML = filtered
    .map(
      (s, idx) => `
    <article class="pick-card">
      <div class="pick-head">
        <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
          <span class="rank-badge ${idx < 3 ? "rank-" + (idx + 1) : ""}">#${idx + 1}</span>
          <span class="ch-badge ch-${escapeHtml(s.channel_group)}">${escapeHtml(s.channel_name)}</span>
          <span class="pill pill-cyan">${escapeHtml(s.category)}</span>
          ${s.cross_channel_hits >= 2 ? `<span class="pill pill-rose">🔥 ${s.cross_channel_hits} kênh cùng đẩy</span>` : ""}
          ${s.hours_ago != null ? `<span class="pill pill-muted">⏱ ${s.hours_ago}h trước</span>` : ""}
        </div>
        <span class="pick-score">Độ nóng: ${s.heat_score}/100</span>
      </div>

      <h3 style="font-size:0.98rem; line-height:1.4; color:#fff;">${escapeHtml(s.vi_title || s.title_jp)}</h3>
      <div class="jp-orig-line" style="margin-top:0;">🇯🇵 ${escapeHtml(s.title_jp)}</div>

      ${s.vi_description ? `<div class="vi-desc-box shock-highlight" style="margin-top:0; max-width:none;">${escapeHtml(s.vi_description)}</div>` : ""}

      <div class="why-box">
        <strong>📊 Tín hiệu thực tế:</strong> ${escapeHtml(s.metric_label)}<br/>
        <span style="color:#fde68a;"><strong>💡 Gợi ý TikTok:</strong> ${escapeHtml(s.suggested_tiktok_angle)}</span>
      </div>

      <div class="viral-card-footer" style="margin-top:auto; padding-top:4px;">
        <a class="btn btn-secondary btn-sm" href="${escapeHtml(s.url)}" target="_blank" rel="noopener">Mở nguồn ↗</a>
        <button class="btn btn-primary btn-sm" data-forecast-signal-studio="${escapeHtml(s.id)}">⚡ Viết Kịch Bản An Toàn TikTok</button>
      </div>
    </article>
  `
    )
    .join("");
}

async function runGeminiViralForecast() {
  const btn = document.getElementById("runForecastAiBtn");
  const txt = document.getElementById("forecastAiBtnText");
  const errBox = document.getElementById("forecastAiError");
  const box = document.getElementById("forecastAiBox");
  errBox.classList.add("hidden");

  btn.classList.add("loading");
  btn.disabled = true;
  txt.textContent = "Gemini đang phân tích thị hiếu & 10 kênh Nhật...";

  try {
    if (!state.forecastData) {
      await runViralForecastScan();
    }

    const res = await apiFetch("/api/viral-forecast/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        forecast_scan: state.forecastData || null,
        main_scan: state.scanData || null,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Không thể gọi Gemini dự báo viral TikTok.");

    if (data.forecast_scan && !state.forecastData) {
      state.forecastData = data.forecast_scan;
      renderViralForecast();
    }

    const f = data.forecast || {};
    state.forecastAiIdeas = f.viral_ideas || [];

    box.innerHTML = `
      <div class="ai-block-head" style="margin-bottom:8px; flex-wrap:wrap;">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          <h3>🚀 ${escapeHtml(f.forecast_headline || "Dự Báo 10 Content Dễ Viral Nhất Trên TikTok Hôm Nay")}</h3>
          <span class="pill pill-ok">🛡 100% An Toàn Chính Sách TikTok</span>
        </div>
        <span class="pill pill-ok">${escapeHtml(data.model_used || "")}</span>
      </div>

      <p class="small" style="color:#dbeafe; margin-bottom:10px; line-height:1.6;">
        <strong>📊 Đánh giá thị hiếu người xem hôm nay:</strong> ${escapeHtml(f.taste_summary_today || "")}
      </p>

      ${
        (f.hot_viewer_moods || []).length
          ? `<div class="mood-pills">${f.hot_viewer_moods.map((m) => `<span class="mood-pill">🔥 ${escapeHtml(m)}</span>`).join("")}</div>`
          : ""
      }

      ${state.forecastAiIdeas
        .map(
          (idea, idx) => `
        <div class="daily-ai-pick">
          <div class="pick-head" style="margin-bottom:6px;">
            <strong style="font-size:0.97rem; color:#fff;">#${idea.rank}. ${escapeHtml(idea.idea_title_vi)}</strong>
            <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
              <span class="pill pill-ok">${escapeHtml(idea.niche)}</span>
              <span class="pill pill-rose">Viral Score: ${idea.viral_score}/100</span>
            </div>
          </div>

          <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:7px;">
            ${(idea.channels_backing || []).map((ch) => `<span class="pill pill-cyan">📡 ${escapeHtml(ch)}</span>`).join("")}
            <span class="pill pill-muted">🎬 ${escapeHtml(idea.best_format)}</span>
          </div>

          <p class="small" style="color:#cbd5e1; margin-bottom:6px;"><strong>🧠 Trúng thị hiếu hôm nay:</strong> ${escapeHtml(idea.viewer_psychology)}</p>
          <p class="small" style="color:#fde68a; margin-bottom:4px;"><strong>🔥 Hook 3s (Tiếng Việt — An toàn TikTok):</strong> "${escapeHtml(idea.tiktok_hook_3s_vi)}"</p>
          <p class="small" style="color:#a7f3d0; margin-bottom:4px;"><strong>🇯🇵 Hook 3s (Tiếng Nhật — An toàn TikTok):</strong> 「${escapeHtml(idea.tiktok_hook_3s_jp)}」</p>

          <div class="blueprint-box">
            <strong>📋 Dàn ý dựng clip 30–50s:</strong> ${escapeHtml(idea.video_blueprint)}
          </div>

          <div style="display:flex; justify-content:flex-end; align-items:center; margin-top:9px; flex-wrap:wrap; gap:8px;">
            <button class="btn btn-ghost-sm" data-copy-text="${escapeHtml(idea.tiktok_hook_3s_vi)}">Copy Hook VI</button>
            <button class="btn btn-ghost-sm" data-copy-text="${escapeHtml(idea.tiktok_hook_3s_jp)}">Copy Hook JP</button>
            <button class="btn btn-primary btn-sm" data-forecast-ai-studio="${idx}">⚡ Viết Kịch Bản ~550 Chữ JP/VI</button>
          </div>
        </div>
      `
        )
        .join("")}
    `;
    box.classList.remove("hidden");
    showToast(`Gemini đã phân tích thị hiếu & gợi ý xong ${state.forecastAiIdeas.length} content dễ viral TikTok hôm nay!`);
  } catch (err) {
    errBox.textContent = "⚠ " + err.message;
    errBox.classList.remove("hidden");
  } finally {
    btn.classList.remove("loading");
    btn.disabled = false;
    txt.textContent = "🧠 Gemini Gợi Ý 10 Content Viral";
  }
}

function renderChart(topTrends) {
  const ctx = document.getElementById("trendsChart").getContext("2d");
  if (state.chart) state.chart.destroy();

  const labels = topTrends.map((t) => {
    const lbl = t.vi_title || t.keyword;
    return lbl.length > 20 ? lbl.slice(0, 20) + "…" : lbl;
  });
  const viewsData = topTrends.map((t) => Math.round(t.estimated_views / 1000));
  const commentsData = topTrends.map((t) => t.total_comments);

  state.chart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Lượt Xem trên X (Nghìn Views)",
          data: viewsData,
          backgroundColor: "rgba(56, 189, 248, 0.72)",
          borderColor: "#38bdf8",
          borderWidth: 1,
          borderRadius: 6,
          yAxisID: "y",
        },
        {
          label: "Bình Luận & Quote trên X",
          data: commentsData,
          backgroundColor: "rgba(255, 51, 102, 0.82)",
          borderColor: "#ff3366",
          borderWidth: 1,
          borderRadius: 6,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          labels: { color: "#cbd5e1", font: { family: "Inter, Noto Sans JP" } },
        },
      },
      scales: {
        x: {
          ticks: { color: "#94a3b8", font: { size: 11 } },
          grid: { color: "rgba(35, 45, 66, 0.35)" },
        },
        y: {
          type: "linear",
          position: "left",
          title: { display: true, text: "Views (K)", color: "#38bdf8" },
          ticks: { color: "#7dd3fc" },
          grid: { color: "rgba(35, 45, 66, 0.45)" },
        },
        y1: {
          type: "linear",
          position: "right",
          title: { display: true, text: "Comments", color: "#ff6b8f" },
          ticks: { color: "#fda4af" },
          grid: { drawOnChartArea: false },
        },
      },
    },
  });
}

function renderTable() {
  const tbody = document.getElementById("trendsTableBody");
  if (!state.scanData || !state.scanData.trends) return;

  const q = document.getElementById("filterInput").value.trim().toLowerCase();
  const genre = document.getElementById("genreFilter").value;
  const sortBy = document.getElementById("sortBy").value;

  let list = state.scanData.trends.filter((t) => {
    if (state.shockFilterMode === "shock_only" && !t.is_shock_news) return false;
    if (genre !== "ALL" && t.genre !== genre) return false;
    if (q) {
      const hay = [t.keyword, t.vi_title, t.vi_description, t.genre, ...(t.shock_tags || [])]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  list.sort((a, b) => {
    if (sortBy === "rank") return a.rank - b.rank;
    return (b[sortBy] || 0) - (a[sortBy] || 0);
  });

  document.getElementById("tableCountInfo").textContent = `Hiển thị ${list.length} / ${state.scanData.trends.length} chủ đề X`;

  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">Chưa có chủ đề tin sốc nào khớp bộ lọc. Hãy gắn <strong>X API Key</strong> trong <strong>⚙ Cài đặt API</strong> để quét trực tiếp hàng chục bài tin sốc trên X, hoặc chuyển sang <strong>🌐 Tất cả Trend Nhật</strong>.</td></tr>`;
    return;
  }

  tbody.innerHTML = list
    .map((t, idx) => {
      const displayRank = idx + 1;
      const rankClass = displayRank <= 3 ? `rank-${displayRank}` : "";
      const shockTagHtml = (t.shock_tags || [])
        .map((tag) => `<span class="shock-tag">🔥 ${escapeHtml(tag)}</span>`)
        .join("");

      const viTitle = t.vi_title || t.keyword;
      const viDescHtml = t.vi_description
        ? `<div class="vi-desc-box ${t.is_shock_news ? "shock-highlight" : ""}">${escapeHtml(t.vi_description)}</div>`
        : "";

      return `
        <tr>
          <td><span class="rank-badge ${rankClass}">${displayRank}</span></td>
          <td>
            <div class="kw-main" data-open-idx="${t.rank}">${escapeHtml(viTitle)}</div>
            ${viDescHtml}
            <div class="jp-orig-line">𝕏 Gốc: ${escapeHtml(t.keyword)}</div>
            ${shockTagHtml ? `<div class="kw-chips">${shockTagHtml}</div>` : ""}
          </td>
          <td>
            <span class="pill ${t.is_shock_news ? "pill-rose" : "pill-muted"}">${escapeHtml(t.genre)}</span>
            <span class="metric-sub" style="margin-top:4px;">${escapeHtml((t.sources || []).join(" + "))}</span>
            ${t.hours_ago != null ? `<span class="metric-sub" style="color:#6ee7b7;">⏱ ${t.hours_ago}h trước</span>` : ""}
          </td>
          <td>
            <div class="viral-bar-wrap">
              <div class="viral-bar"><div class="viral-bar-fill" style="width:${Math.min(100, t.shock_score)}%"></div></div>
              <strong style="font-size:0.84rem; color:#ff6b8f;">${t.shock_score}</strong>
            </div>
            <span class="metric-sub">Viral: ${t.viral_score}</span>
          </td>
          <td>
            <span class="metric-strong" style="color:#7dd3fc;">${t.views_exact ? "" : "~"}${fmtNum(t.estimated_views)}</span>
            <span class="metric-sub">${t.views_exact ? "View thật X" : "Ước tính X"}</span>
          </td>
          <td>
            <span class="metric-strong" style="color:#fda4af;">${fmtNum(t.total_comments)}</span>
            <span class="metric-sub">reply + quote</span>
          </td>
          <td>
            <div class="action-cell">
              <button class="btn btn-secondary btn-sm" data-open-idx="${t.rank}">Soi X</button>
              <button class="btn btn-primary btn-sm" data-studio-idx="${t.rank}">⚡ Content sốc</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderViralTab() {
  const d = state.scanData;
  if (!d) return;

  const vtGrid = document.getElementById("viralTweetsGrid");
  if (!d.viral_tweets || d.viral_tweets.length === 0) {
    vtGrid.innerHTML = `
      <div class="viral-card">
        <h3 style="margin-bottom:6px;">Cần kết nối X API để quét trực tiếp bài đăng Tin Sốc trên X</h3>
        <p class="muted small" style="margin-bottom:12px;">
          Công cụ đã gỡ bỏ hoàn toàn Yahoo và chỉ lấy dữ liệu trực tiếp từ nền tảng X (Twitter). Hãy bấm nút bên dưới để nhập key <strong>TwitterAPI.io</strong>, <strong>X API v2 Bearer Token</strong>, <strong>RapidAPI</strong> hoặc <strong>Apify</strong> — ngay sau khi lưu và bấm Quét, tab này sẽ tự động kéo hàng loạt bài tin sốc/tranh cãi đang bùng nổ trên X Nhật kèm lượt view thật, bình luận và 2–3 dòng mô tả tiếng Việt.
        </p>
        <button class="btn btn-primary btn-sm" id="openSettingsFromViralBtn">⚙ Mở Cài Đặt X API</button>
      </div>
    `;
    document.getElementById("openSettingsFromViralBtn")?.addEventListener("click", openSettingsModal);
    return;
  }

  vtGrid.innerHTML = d.viral_tweets
    .map(
      (v) => `
    <div class="viral-card">
      <div style="display:flex; justify-content:space-between; gap:8px; margin-bottom:8px; align-items:center; flex-wrap:wrap;">
        <div>
          <strong>${escapeHtml(v.author_name || "X User")}</strong>
          <span class="muted small">@${escapeHtml(v.author_handle || "x_jp")} ${v.created_at ? "• " + escapeHtml(v.created_at) : ""}</span>
        </div>
        <div class="kw-chips" style="margin-top:0;">
          ${(v.shock_tags || []).map((t) => `<span class="shock-tag">🔥 ${escapeHtml(t)}</span>`).join("")}
        </div>
      </div>
      ${
        v.vi_description
          ? `<div class="vi-desc-box shock-highlight" style="margin-top:0; margin-bottom:9px; max-width:none;">🇻🇳 ${escapeHtml(v.vi_description)}</div>`
          : ""
      }
      <div class="jp-orig-line" style="margin-bottom:10px;">𝕏 ${escapeHtml(v.text)}</div>
      <div class="viral-card-footer">
        <div class="metrics-inline">
          <span>👁 <strong>${v.views_estimated ? "~" : ""}${fmtNum(v.views)}</strong> views</span>
          <span>💬 <strong>${fmtNum(v.replies + v.quotes)}</strong> bình luận</span>
          <span>🔁 <strong>${fmtNum(v.retweets)}</strong> RT</span>
          <span>❤️ <strong>${fmtNum(v.likes)}</strong> like</span>
        </div>
        <div class="action-cell">
          <a class="btn btn-secondary btn-sm" href="${escapeHtml(v.url)}" target="_blank" rel="noopener">Mở X ↗</a>
          <button class="btn btn-primary btn-sm" data-viral-studio="${escapeHtml(v.id)}">⚡ Tạo Content Sốc</button>
        </div>
      </div>
    </div>
  `
    )
    .join("");
}

function renderHistory() {
  const wrap = document.getElementById("historyList");
  if (!state.historyItems.length) {
    wrap.innerHTML = `<div class="viral-card muted">Chưa có content AI nào được lưu. Hãy chọn một tin sốc trên X Nhật và bấm "⚡ Content sốc"!</div>`;
    return;
  }

  wrap.innerHTML = state.historyItems
    .map((item) => {
      const c = item.content || {};
      const titleLine =
        c.vi_headline ||
        c.jp_headline ||
        (c.catchy_headlines && c.catchy_headlines[0]) ||
        c.topic_keyword ||
        item.keyword;
      const previewLine = c.vi_body || c.jp_body || c.vietnamese_summary || "";
      return `
      <div class="history-card">
        <div style="display:flex; justify-content:space-between; gap:8px; align-items:center;">
          <span class="pill pill-rose">${escapeHtml((item.keyword || "").slice(0, 32))}</span>
          <span class="muted small">${formatTime(item.created_at)}</span>
        </div>
        <h3>${escapeHtml(titleLine)}</h3>
        ${c.jp_headline ? `<div class="jp-orig-line" style="margin-top:0;">🇯🇵 ${escapeHtml(c.jp_headline)}</div>` : ""}
        <div class="vi-desc-box" style="margin-top:0; max-width:none;">${escapeHtml(previewLine.slice(0, 200))}${previewLine.length > 200 ? "..." : ""}</div>
        <div style="display:flex; justify-content:space-between; align-items:center; margin-top:auto; padding-top:6px;">
          <span class="pill pill-muted">${escapeHtml(item.model_used)}</span>
          <div class="action-cell">
            <button class="btn btn-secondary btn-sm" data-view-history="${item.id}">Xem đầy đủ</button>
            <button class="btn btn-ghost-sm" data-delete-history="${item.id}">Xóa</button>
          </div>
        </div>
      </div>
    `;
    })
    .join("");
}

// --- Drawer & Detail ---
function openDrawerBase(keyword, openStudio = false, trendObj = null) {
  state.activeTrend = trendObj || {
    keyword,
    search_query: keyword,
    vi_title: keyword,
    vi_description: "",
    genre: "Tìm kiếm X Nhật",
    tweet_volume: 0,
    estimated_views: 0,
    total_comments: 0,
    x_search_url: `https://x.com/search?q=${encodeURIComponent(keyword)}&f=top`,
  };
  state.activeDetail = null;

  document.getElementById("drawerTitle").textContent = state.activeTrend.vi_title || keyword;
  document.getElementById("drawerGenre").textContent = state.activeTrend.genre || "X Japan";

  const viDescEl = document.getElementById("drawerViDesc");
  if (state.activeTrend.vi_description) {
    viDescEl.textContent = state.activeTrend.vi_description;
    viDescEl.classList.remove("hidden");
  } else {
    viDescEl.classList.add("hidden");
  }

  const sq = state.activeTrend.search_query || keyword;
  document.getElementById("drawerXLink").href =
    state.activeTrend.top_tweet_url ||
    state.activeTrend.x_search_url ||
    `https://x.com/search?q=${encodeURIComponent(sq)}&f=top`;

  document.getElementById("drawerWarning").classList.add("hidden");
  document.getElementById("aiErrorBox").classList.add("hidden");
  document.getElementById("aiOutputArea").innerHTML = `
    <div class="empty-studio">
      <div class="empty-icon">⚡</div>
      <h3>Sẵn sàng viết Bản Tin Cực Sốc Tiếng Nhật (~500 chữ)</h3>
      <p class="muted">Gemini AI sẽ đọc bài đăng & bình luận 24h rồi viết gọn thành <strong>1 đoạn tin tức tiếng Nhật cực sốc (~500 chữ, không lan man)</strong> gồm Tiêu đề, Hook, Nội dung giật tít — kèm <strong>bản dịch tiếng Việt đối chiếu ngay bên dưới</strong>.</p>
    </div>
  `;

  document.getElementById("drawerBackdrop").classList.remove("hidden");
  document.getElementById("detailDrawer").classList.remove("hidden");
  switchDrawerTab(openStudio ? "studio" : "posts");
}

function closeDrawer() {
  document.getElementById("drawerBackdrop").classList.add("hidden");
  document.getElementById("detailDrawer").classList.add("hidden");
}

function switchDrawerTab(tabName) {
  document.querySelectorAll(".dtab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.dtab === tabName);
  });
  document.querySelectorAll(".dtab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `dtab-${tabName}`);
  });
}

async function openTrendDrawerByObj(trendObj, openStudio = false) {
  openDrawerBase(trendObj.keyword, openStudio, trendObj);

  const loadingEl = document.getElementById("drawerPostsLoading");
  const listEl = document.getElementById("drawerPostsList");
  loadingEl.classList.remove("hidden");
  listEl.innerHTML = "";
  ["dsViews", "dsComments", "dsLikes", "dsRetweets", "dsEngRate"].forEach(
    (id) => (document.getElementById(id).textContent = "...")
  );

  try {
    const params = new URLSearchParams({
      keyword: trendObj.keyword,
      search_query: trendObj.search_query || "",
      limit: "20",
    });
    const res = await apiFetch(`/api/trend/detail?${params.toString()}`);
    const detail = await res.json();
    state.activeDetail = detail;

    const st = detail.stats || {};
    document.getElementById("drawerProvider").textContent = detail.x_api_connected
      ? `X API: ${detail.provider_used}${detail.views_exact ? " (View thật)" : ""}`
      : "Chưa gắn X API Key";
    document.getElementById("dsViews").textContent = (detail.views_exact ? "" : "~") + fmtNum(st.total_views);
    document.getElementById("dsComments").textContent = fmtNum(st.total_comments);
    document.getElementById("dsLikes").textContent = fmtNum(st.total_likes);
    document.getElementById("dsRetweets").textContent = fmtNum(st.total_retweets);
    document.getElementById("dsEngRate").textContent = (st.avg_engagement_rate || 0) + "%";

    if (detail.warning) {
      const dw = document.getElementById("drawerWarning");
      dw.textContent = "⚠ " + detail.warning;
      dw.classList.remove("hidden");
    }

    renderPostsList(detail.posts || [], detail.top_comments || []);
  } catch (err) {
    listEl.innerHTML = `<div class="banner banner-error">Lỗi tải bài đăng X: ${escapeHtml(err.message)}</div>`;
  } finally {
    loadingEl.classList.add("hidden");
  }
}

function renderPostsList(posts, comments = []) {
  const listEl = document.getElementById("drawerPostsList");
  if (!posts.length) {
    listEl.innerHTML = `
      <div class="post-card">
        <p class="muted small" style="margin-bottom:10px;">Chưa tải được bài đăng & bình luận chi tiết từ X vì chưa kết nối X API Key.</p>
        <button class="btn btn-primary btn-sm" id="openSettingsFromDrawerBtn">⚙ Gắn X API Key Ngay</button>
      </div>
    `;
    document.getElementById("openSettingsFromDrawerBtn")?.addEventListener("click", openSettingsModal);
    return;
  }

  const renderCard = (p, isReply = false) => `
    <article class="post-card" style="${isReply ? "border-left: 3px solid var(--amber);" : ""}">
      <div class="post-head">
        <div class="post-author">
          ${p.author_avatar ? `<img class="post-avatar" src="${escapeHtml(p.author_avatar)}" alt="" loading="lazy" />` : `<div class="post-avatar"></div>`}
          <div>
            <div class="post-name">${isReply ? "💬 Bình luận • " : ""}${escapeHtml(p.author_name)} ${p.verified ? "✓" : ""}</div>
            <div class="post-handle">@${escapeHtml(p.author_handle)} ${p.created_at ? "• " + escapeHtml(p.created_at) : ""}</div>
          </div>
        </div>
        <a class="small" href="${escapeHtml(p.url)}" target="_blank" rel="noopener">Mở X ↗</a>
      </div>
      ${p.vi_translation ? `<div class="post-vi-box">🇻🇳 ${escapeHtml(p.vi_translation)}</div>` : ""}
      <div class="post-jp-orig">𝕏 ${escapeHtml(p.text)}</div>
      <div class="metrics-inline">
        <span>👁 <strong>${p.views_estimated ? "~" : ""}${fmtNum(p.views)}</strong> views</span>
        <span>💬 <strong>${fmtNum(p.replies)}</strong> reply</span>
        <span>🗨 <strong>${fmtNum(p.quotes)}</strong> quote</span>
        <span>🔁 <strong>${fmtNum(p.retweets)}</strong> RT</span>
        <span>❤️ <strong>${fmtNum(p.likes)}</strong> like</span>
      </div>
    </article>
  `;

  let html = posts.map((p) => renderCard(p, false)).join("");
  if (comments && comments.length > 0 && comments[0].source === "twitterapi_io_reply") {
    html += `<h3 style="margin: 14px 0 4px; font-size:0.94rem;">💬 Bình Luận (Replies) Trực Tiếp Trên X</h3>`;
    html += comments.map((c) => renderCard(c, true)).join("");
  }
  listEl.innerHTML = html;
}

// --- Gemini AI Generation ---
async function triggerGeminiGeneration() {
  if (!state.activeTrend) return;
  const btn = document.getElementById("generateAiBtn");
  const txt = document.getElementById("aiBtnText");
  const errBox = document.getElementById("aiErrorBox");
  errBox.classList.add("hidden");

  btn.classList.add("loading");
  btn.disabled = true;
  txt.textContent = "Gemini đang viết bản tin sốc tiếng Nhật (~500 chữ)...";

  try {
    const payload = {
      keyword: state.activeTrend.keyword,
      search_query: state.activeTrend.search_query || "",
      vi_description: state.activeTrend.vi_description || "",
      tone: state.selectedTone,
      target_jp_chars: Number(document.getElementById("targetJpCharsSelect")?.value || 550),
      custom_angle: document.getElementById("customAngleInput").value.trim(),
      posts: state.activeDetail?.posts || [],
      tweet_volume: state.activeTrend.tweet_volume || 0,
      total_views: state.activeDetail?.stats?.total_views || state.activeTrend.estimated_views || 0,
      total_comments: state.activeDetail?.stats?.total_comments || state.activeTrend.total_comments || 0,
    };

    const controller = new AbortController();
    const abortTimer = setTimeout(() => controller.abort(), 50000);
    let res;
    try {
      res = await apiFetch("/api/ai/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
    } finally {
      clearTimeout(abortTimer);
    }

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Không thể gọi Gemini API.");
    }

    renderAiPack(data.content, data.model_used);
    loadHistory();
    showToast("Đã viết xong bản tin sốc tiếng Nhật (~550 chữ) + dịch Việt!");
  } catch (err) {
    const msg = err.name === "AbortError" ? "Quá thời gian chờ (50s). Hãy thử bấm lại!" : err.message;
    errBox.textContent = "⚠ " + msg;
    errBox.classList.remove("hidden");
  } finally {
    btn.classList.remove("loading");
    btn.disabled = false;
    txt.textContent = "⚡ Viết Tin Sốc Tiếng Nhật (~500 chữ) + Dịch Việt";
  }
}

function renderAiPack(c, modelUsed = "") {
  const area = document.getElementById("aiOutputArea");

  // New focused Japanese ~500-char shock news + Vietnamese translation format
  if (c.jp_headline || c.jp_body) {
    const jpHeadline = c.jp_headline || "";
    const jpHook = c.jp_hook || "";
    const jpBody = c.jp_body || "";
    const jpTags = (c.jp_hashtags || []).join(" ");
    const jpFullCore = `${jpHeadline}\n\n${jpHook}\n\n${jpBody}`.trim();
    const jpFullWithTags = jpTags ? `${jpFullCore}\n\n${jpTags}` : jpFullCore;
    const jpCharCount = (jpHeadline + jpHook + jpBody).replace(/\s+/g, "").length;

    const viHeadline = c.vi_headline || "";
    const viHook = c.vi_hook || "";
    const viBody = c.vi_body || "";
    const viFull = `${viHeadline}\n\n${viHook}\n\n${viBody}`.trim();
    const safeReplacements = Array.isArray(c.tiktok_safe_replacements) ? c.tiktok_safe_replacements : [];

    area.innerHTML = `
      <div class="safety-box">
        <strong>🛡 Đã rà soát chuẩn Chính Sách Cộng Đồng TikTok:</strong>
        ${
          safeReplacements.length > 0
            ? `Đã tự động thay thế <strong>${safeReplacements.length} từ/cụm từ nhạy cảm</strong> bằng từ đồng nghĩa an toàn để tránh vi phạm & bóp tương tác:`
            : `Toàn bộ kịch bản tiếng Nhật & bản dịch tiếng Việt đã sử dụng ngôn từ an toàn, không chứa từ khóa nhạy cảm bị TikTok hạn chế.`
        }
        ${
          safeReplacements.length > 0
            ? `<div class="safety-chips">${safeReplacements.map((r) => `<span class="safety-chip">${escapeHtml(r)}</span>`).join("")}</div>`
            : ""
        }
      </div>

      <div class="ai-block" style="border-color: rgba(255, 51, 102, 0.45);">
        <div class="ai-block-head" style="flex-wrap:wrap;">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <h3>🇯🇵 Bản Tin Cực Sốc (Tiếng Nhật)</h3>
            <span class="pill pill-rose">~${jpCharCount} chữ JP</span>
            <span class="pill pill-ok">🛡 An toàn TikTok ✓</span>
            ${modelUsed ? `<span class="pill pill-ok">${escapeHtml(modelUsed)}</span>` : ""}
          </div>
          <button class="btn btn-primary btn-sm" id="copyJpAllBtn">📋 Copy Bản Tiếng Nhật</button>
        </div>

        <div class="script-part">
          <span class="script-tag">Tiêu đề (Headline)</span>
          <p class="pre-wrap" style="font-size:1.02rem; font-weight:800; color:#fff;">${escapeHtml(jpHeadline)}</p>
        </div>

        <div class="script-part">
          <span class="script-tag">Hook mở đầu</span>
          <div class="vi-desc-box shock-highlight" style="margin-top:2px; max-width:none; font-weight:600;">${escapeHtml(jpHook)}</div>
        </div>

        <div class="script-part">
          <span class="script-tag">Nội dung giật tít (không lan man)</span>
          <div class="pre-wrap" style="background:var(--surface-2); padding:12px 14px; border-radius:10px; border:1px solid var(--border); font-size:0.93rem; line-height:1.75; color:#f8fafc;">${escapeHtml(jpBody)}</div>
        </div>

        ${
          jpTags
            ? `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-top:8px; flex-wrap:wrap;">
                <span class="small" style="color:#7dd3fc;">${escapeHtml(jpTags)}</span>
                <button class="btn btn-ghost-sm" id="copyJpTagsBtn">Copy tags</button>
               </div>`
            : ""
        }
      </div>

      <div class="ai-block" style="border-color: rgba(56, 189, 248, 0.38);">
        <div class="ai-block-head" style="flex-wrap:wrap;">
          <h3>🇻🇳 Bản Dịch Tiếng Việt (Đối Chiếu Dễ Hiểu)</h3>
          <button class="btn btn-secondary btn-sm" id="copyViAllBtn">📋 Copy Bản Tiếng Việt</button>
        </div>

        <div class="script-part">
          <span class="script-tag" style="background:var(--cyan-soft); color:#7dd3fc;">Tiêu đề (Tiếng Việt)</span>
          <p class="pre-wrap" style="font-size:0.98rem; font-weight:700; color:#e0f2fe;">${escapeHtml(viHeadline)}</p>
        </div>

        <div class="script-part">
          <span class="script-tag" style="background:var(--cyan-soft); color:#7dd3fc;">Hook mở đầu (Tiếng Việt)</span>
          <div class="post-vi-box" style="margin-bottom:0; font-weight:600;">${escapeHtml(viHook)}</div>
        </div>

        <div class="script-part" style="margin-bottom:0;">
          <span class="script-tag" style="background:var(--cyan-soft); color:#7dd3fc;">Nội dung chi tiết (Tiếng Việt)</span>
          <div class="pre-wrap" style="background:var(--surface-2); padding:12px 14px; border-radius:10px; border:1px solid var(--border); color:#dbeafe; line-height:1.68;">${escapeHtml(viBody)}</div>
        </div>
      </div>

      ${
        c.fact_check_note
          ? `<div class="fact-box"><strong>🛡 Lưu ý kiểm chứng:</strong> ${escapeHtml(c.fact_check_note)}</div>`
          : ""
      }
    `;

    document.getElementById("copyJpAllBtn")?.addEventListener("click", () => copyText(jpFullWithTags));
    document.getElementById("copyJpTagsBtn")?.addEventListener("click", () => copyText(jpTags));
    document.getElementById("copyViAllBtn")?.addEventListener("click", () => copyText(viFull));
    return;
  }

  // Backward-compatible rendering for older saved history items
  const script = c.tiktok_reels_script || {};
  const fullVideoScript = `[MÔ TẢ NỘI DUNG]\n${script.vi_overview || ""}\n\n[HOOK 3 GIÂY]\n${script.hook_3s || ""}\n\n[LỜI THOẠI]\n${script.body_script || ""}`;
  area.innerHTML = `
    <div class="ai-block">
      <div class="ai-block-head">
        <h3>🇻🇳 Bản Cũ Đã Lưu</h3>
        ${modelUsed ? `<span class="pill pill-ok">${escapeHtml(modelUsed)}</span>` : ""}
      </div>
      <div class="vi-desc-box shock-highlight" style="margin-top:0; max-width:none;">${escapeHtml(c.vietnamese_summary || "")}</div>
      <p class="pre-wrap" style="margin-top:10px;">${escapeHtml(fullVideoScript)}</p>
    </div>
  `;
}

// --- Settings Modal ---
function toggleProviderFields() {
  const val = document.getElementById("setXProvider").value;
  document.getElementById("providerFieldTwitterApi").classList.toggle("hidden", val !== "twitterapi_io");
  document.getElementById("providerFieldXOfficial").classList.toggle("hidden", val !== "x_official");
  document.getElementById("providerFieldRapidApi").classList.toggle("hidden", val !== "rapidapi");
  document.getElementById("providerFieldApify").classList.toggle("hidden", val !== "apify");
}

function openSettingsModal() {
  const s = state.settings;
  if (s) {
    document.getElementById("setGeminiKey").value = "";
    document.getElementById("setGeminiKey").placeholder = s.gemini_configured
      ? `Đã lưu (${s.gemini_key_masked}) — để trống để giữ nguyên`
      : "Nhập AIza... từ Google AI Studio";
    document.getElementById("setGeminiModel").value =
      s.gemini_model && s.gemini_model !== "gemini-4-argon" ? s.gemini_model : "gemini-3.1-flash-lite";
    document.getElementById("setXProvider").value = s.x_provider && s.x_provider !== "none" ? s.x_provider : "twitterapi_io";
    document.getElementById("setTwitterApiKey").value = "";
    document.getElementById("setTwitterApiKey").placeholder = s.twitterapi_io_configured
      ? "Đã lưu key — để trống để giữ nguyên"
      : "Nhập X-API-Key từ twitterapi.io";
    document.getElementById("setXBearerToken").value = "";
    document.getElementById("setXBearerToken").placeholder = s.x_bearer_configured
      ? "Đã lưu Bearer Token — để trống để giữ nguyên"
      : "Nhập Bearer Token (AAAA...) từ developer.x.com";
    document.getElementById("setRapidApiKey").value = "";
    document.getElementById("setRapidApiHost").value = s.rapidapi_host || "twitter241.p.rapidapi.com";
    document.getElementById("setApifyToken").value = "";
    toggleProviderFields();
  }
  document.getElementById("settingsModal").classList.remove("hidden");
}

function closeSettingsModal() {
  document.getElementById("settingsModal").classList.add("hidden");
}

async function saveSettingsForm(e) {
  e.preventDefault();
  const payload = {
    gemini_api_key: document.getElementById("setGeminiKey").value.trim(),
    gemini_model: document.getElementById("setGeminiModel").value,
    x_provider: document.getElementById("setXProvider").value,
    twitterapi_io_key: document.getElementById("setTwitterApiKey").value.trim(),
    x_bearer_token: document.getElementById("setXBearerToken").value.trim(),
    rapidapi_key: document.getElementById("setRapidApiKey").value.trim(),
    rapidapi_host: document.getElementById("setRapidApiHost").value.trim() || "twitter241.p.rapidapi.com",
    apify_api_token: document.getElementById("setApifyToken").value.trim(),
  };

  saveLocalCfg(payload);
  const res = await apiFetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  state.settings = await res.json();
  renderSettingsStatus();
  closeSettingsModal();
  showToast("Đã lưu cài đặt API! Bấm '⚡ Quét Trend Nhật' để quét trực tiếp từ X.");
}

// --- Event Wiring ---
function initEvents() {
  document.getElementById("scanNowBtn").addEventListener("click", runLiveScan);
  document.getElementById("checkUpdateBtn").addEventListener("click", () => checkForAppUpdate(true));
  document.getElementById("recheckUpdateBtn").addEventListener("click", () => checkForAppUpdate(true));
  document.getElementById("closeUpdateModalBtn").addEventListener("click", () => {
    document.getElementById("updateModal").classList.add("hidden");
  });
  document.getElementById("applyUpdateBtn").addEventListener("click", triggerAutoUpdate);
  document.getElementById("startUpdateModalBtn").addEventListener("click", triggerAutoUpdate);
  document.getElementById("runDailyAiBtn").addEventListener("click", runGeminiDailyPicks);
  document.getElementById("scanForecastBtn")?.addEventListener("click", runViralForecastScan);
  document.getElementById("runForecastAiBtn")?.addEventListener("click", runGeminiViralForecast);
  document.getElementById("exportCsvBtn").addEventListener("click", () => {
    window.location.href = "/api/export/csv";
  });
  document.getElementById("openSettingsBtn").addEventListener("click", openSettingsModal);
  document.getElementById("closeSettingsBtn").addEventListener("click", closeSettingsModal);
  document.getElementById("cancelSettingsBtn").addEventListener("click", closeSettingsModal);
  document.getElementById("setXProvider").addEventListener("change", toggleProviderFields);
  document.getElementById("settingsForm").addEventListener("submit", saveSettingsForm);

  document.getElementById("closeDrawerBtn").addEventListener("click", closeDrawer);
  document.getElementById("drawerBackdrop").addEventListener("click", closeDrawer);
  document.getElementById("generateAiBtn").addEventListener("click", triggerGeminiGeneration);
  document.getElementById("refreshHistoryBtn").addEventListener("click", loadHistory);

  document.getElementById("customSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const kw = document.getElementById("customKeywordInput").value.trim();
    if (!kw) return;
    openTrendDrawerByObj(
      {
        keyword: kw,
        search_query: kw,
        vi_title: kw,
        vi_description: "",
        genre: "Tìm kiếm X Nhật",
        tweet_volume: 0,
        estimated_views: 0,
        total_comments: 0,
      },
      false
    );
  });

  document.querySelectorAll("#shockModeToggle .mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#shockModeToggle .mode-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.shockFilterMode = btn.dataset.mode;
      renderDashboard();
    });
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "viral-forecast" && !state.forecastData) {
        runViralForecastScan();
      }
    });
  });

  document.querySelectorAll("#forecastChannelFilter .filter-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#forecastChannelFilter .filter-pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.forecastChannelFilter = btn.dataset.channel || "ALL";
      renderViralForecast();
    });
  });

  document.querySelectorAll(".dtab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchDrawerTab(btn.dataset.dtab));
  });

  document.querySelectorAll(".tone-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tone-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.selectedTone = btn.dataset.tone;
    });
  });

  document.getElementById("filterInput").addEventListener("input", renderTable);
  document.getElementById("genreFilter").addEventListener("change", renderTable);
  document.getElementById("sortBy").addEventListener("change", renderTable);

  document.querySelectorAll("#todaySignalFilter .filter-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#todaySignalFilter .filter-pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.todaySignalFilter = btn.dataset.signal || "ALL";
      renderTodayPicks();
    });
  });

  document.getElementById("todayCategoryFilter")?.addEventListener("change", (e) => {
    state.todayCategoryFilter = e.target.value || "ALL";
    renderTodayPicks();
  });

  document.body.addEventListener("click", async (e) => {
    const openIdxEl = e.target.closest("[data-open-idx]");
    if (openIdxEl && state.scanData) {
      const rankNum = Number(openIdxEl.dataset.openIdx);
      const t = state.scanData.trends.find((x) => x.rank === rankNum);
      if (t) openTrendDrawerByObj(t, false);
      return;
    }

    const studioIdxEl = e.target.closest("[data-studio-idx]");
    if (studioIdxEl && state.scanData) {
      const rankNum = Number(studioIdxEl.dataset.studioIdx);
      const t = state.scanData.trends.find((x) => x.rank === rankNum);
      if (t) openTrendDrawerByObj(t, true);
      return;
    }

    const pickStudioBtn = e.target.closest("[data-pick-studio]");
    if (pickStudioBtn && state.scanData) {
      const pRank = Number(pickStudioBtn.dataset.pickStudio);
      const pk = (state.scanData.today_picks || []).find((x) => x.rank === pRank);
      if (pk) {
        const kw = pk.x_keyword || pk.tiktok_title || pk.vi_title;
        openDrawerBase(kw, true, {
          keyword: kw,
          search_query: kw.slice(0, 26),
          vi_title: pk.vi_title,
          vi_description: `${pk.vi_description}\n\n[Đối chiếu hôm nay] ${pk.why_explode_today}`,
          genre: pk.signal_label,
          tweet_volume: 0,
          estimated_views: pk.x_views || pk.tiktok_plays,
          total_comments: pk.x_comments + pk.tiktok_comments,
          top_tweet_url: pk.x_url || pk.tiktok_url,
          x_search_url: pk.x_url || pk.tiktok_url,
        });
        state.activeDetail = {
          stats: {
            total_views: pk.x_views + pk.tiktok_plays,
            total_comments: pk.x_comments + pk.tiktok_comments,
            total_likes: 0,
            total_retweets: pk.tiktok_shares,
            avg_engagement_rate: 0,
          },
          posts: [
            {
              id: "pick-" + pk.rank,
              author_name: pk.signal_label,
              author_handle: "x_tiktok_radar",
              text: pk.source_text || kw,
              vi_translation: pk.vi_description,
              url: pk.x_url || pk.tiktok_url || "https://x.com",
              views: pk.x_views || pk.tiktok_plays,
              views_estimated: false,
              likes: 0,
              retweets: pk.tiktok_shares,
              replies: pk.x_comments + pk.tiktok_comments,
              quotes: 0,
            },
          ],
        };
        document.getElementById("dsViews").textContent = fmtNum(pk.x_views + pk.tiktok_plays);
        document.getElementById("dsComments").textContent = fmtNum(pk.x_comments + pk.tiktok_comments);
        document.getElementById("dsLikes").textContent = "—";
        document.getElementById("dsRetweets").textContent = fmtNum(pk.tiktok_shares);
        document.getElementById("dsEngRate").textContent = pk.explosion_score + "đ";
        renderPostsList(state.activeDetail.posts);
      }
      return;
    }

    const ttStudioBtn = e.target.closest("[data-tiktok-studio]");
    if (ttStudioBtn && state.scanData) {
      const v = (state.scanData.tiktok_videos || []).find((x) => x.id === ttStudioBtn.dataset.tiktokStudio);
      if (v) {
        openDrawerBase(v.title, true, {
          keyword: v.title,
          search_query: v.title.slice(0, 26),
          vi_title: v.vi_title || v.title,
          vi_description: v.vi_description,
          genre: "TikTok Nhật Bản",
          tweet_volume: v.shares,
          estimated_views: v.plays,
          total_comments: v.comments,
          top_tweet_url: v.url,
          x_search_url: v.url,
        });
        state.activeDetail = {
          stats: {
            total_views: v.plays,
            total_comments: v.comments,
            total_likes: v.likes,
            total_retweets: v.shares,
            avg_engagement_rate: v.plays ? Number((((v.likes + v.comments + v.shares) / v.plays) * 100).toFixed(2)) : 0,
          },
          posts: [
            {
              id: v.id,
              author_name: v.author_name || v.author_handle,
              author_handle: v.author_handle,
              text: v.title,
              vi_translation: v.vi_description,
              url: v.url,
              views: v.plays,
              views_estimated: false,
              likes: v.likes,
              retweets: v.shares,
              replies: v.comments,
              quotes: 0,
            },
          ],
        };
        document.getElementById("dsViews").textContent = fmtNum(v.plays);
        document.getElementById("dsComments").textContent = fmtNum(v.comments);
        document.getElementById("dsLikes").textContent = fmtNum(v.likes);
        document.getElementById("dsRetweets").textContent = fmtNum(v.shares);
        document.getElementById("dsEngRate").textContent = state.activeDetail.stats.avg_engagement_rate + "%";
        renderPostsList(state.activeDetail.posts);
      }
      return;
    }

    const viralStudioBtn = e.target.closest("[data-viral-studio]");
    if (viralStudioBtn && state.scanData) {
      const vt = state.scanData.viral_tweets.find((x) => x.id === viralStudioBtn.dataset.viralStudio);
      if (vt) {
        const kw = vt.text.slice(0, 48) + "...";
        openDrawerBase(kw, true, {
          keyword: kw,
          search_query: kw,
          vi_title: (vt.vi_description || kw).split("\n")[0].slice(0, 80),
          vi_description: vt.vi_description || "",
          genre: "Bài X Tin Sốc Nhật",
          tweet_volume: vt.retweets,
          estimated_views: vt.views,
          total_comments: vt.replies + vt.quotes,
          top_tweet_url: vt.url,
          x_search_url: vt.url,
        });
        state.activeDetail = {
          stats: {
            total_views: vt.views,
            total_comments: vt.replies + vt.quotes,
            total_likes: vt.likes,
            total_retweets: vt.retweets,
            avg_engagement_rate: vt.views
              ? Number((((vt.likes + vt.retweets + vt.replies + vt.quotes) / vt.views) * 100).toFixed(2))
              : 0,
          },
          posts: [
            {
              id: vt.id,
              author_name: vt.author_name || "X User",
              author_handle: vt.author_handle || "x_jp",
              text: vt.text,
              vi_translation: vt.vi_description || "",
              url: vt.url,
              views: vt.views,
              views_estimated: vt.views_estimated,
              likes: vt.likes,
              retweets: vt.retweets,
              replies: vt.replies,
              quotes: vt.quotes,
            },
          ],
        };
        document.getElementById("dsViews").textContent = (vt.views_estimated ? "~" : "") + fmtNum(vt.views);
        document.getElementById("dsComments").textContent = fmtNum(vt.replies + vt.quotes);
        document.getElementById("dsLikes").textContent = fmtNum(vt.likes);
        document.getElementById("dsRetweets").textContent = fmtNum(vt.retweets);
        document.getElementById("dsEngRate").textContent = state.activeDetail.stats.avg_engagement_rate + "%";
        renderPostsList(state.activeDetail.posts);
      }
      return;
    }

    const copyBtn = e.target.closest("[data-copy-text]");
    if (copyBtn) {
      copyText(copyBtn.dataset.copyText);
      return;
    }

    const dailyAiStudioBtn = e.target.closest("[data-daily-ai-studio]");
    if (dailyAiStudioBtn) {
      const idx = Number(dailyAiStudioBtn.dataset.dailyAiStudio);
      const item = (state.dailyAiPicks || [])[idx];
      if (item) {
        const kw = item.source_keyword || item.topic_vi;
        openDrawerBase(kw, true, {
          keyword: kw,
          search_query: kw.slice(0, 26),
          vi_title: item.topic_vi,
          vi_description: `${item.vi_summary}\n\n[Góc khai thác] ${item.content_angle || ""}\n[Đối chiếu X × TikTok] ${item.cross_platform_insight || ""}`,
          genre: item.category_tag || "Gemini Top 8 Hôm Nay",
          tweet_volume: 0,
          estimated_views: 0,
          total_comments: 0,
          x_search_url: `https://x.com/search?q=${encodeURIComponent(kw.slice(0, 32))}&f=top`,
        });
        document.getElementById("customAngleInput").value = item.content_angle || "";
        document.getElementById("dsViews").textContent = item.explosion_probability + "%";
        document.getElementById("dsComments").textContent = "Top #" + item.rank;
        document.getElementById("dsLikes").textContent = "—";
        document.getElementById("dsRetweets").textContent = "—";
        document.getElementById("dsEngRate").textContent = item.competition_level || "—";
      }
      return;
    }

    const forecastSigBtn = e.target.closest("[data-forecast-signal-studio]");
    if (forecastSigBtn && state.forecastData) {
      const sig = (state.forecastData.signals || []).find((x) => x.id === forecastSigBtn.dataset.forecastSignalStudio);
      if (sig) {
        openDrawerBase(sig.title_jp, true, {
          keyword: sig.title_jp,
          search_query: sig.title_jp.slice(0, 26),
          vi_title: sig.vi_title || sig.title_jp,
          vi_description: sig.vi_description || "",
          genre: `${sig.channel_name} • ${sig.category}`,
          tweet_volume: 0,
          estimated_views: sig.metric_value || 0,
          total_comments: 0,
          top_tweet_url: sig.url,
          x_search_url: sig.url,
        });
        document.getElementById("customAngleInput").value = sig.suggested_tiktok_angle || "";
        document.getElementById("dsViews").textContent = fmtNum(sig.metric_value || 0);
        document.getElementById("dsComments").textContent = sig.cross_channel_hits + " kênh";
        document.getElementById("dsLikes").textContent = "—";
        document.getElementById("dsRetweets").textContent = "—";
        document.getElementById("dsEngRate").textContent = sig.heat_score + "đ";
      }
      return;
    }

    const forecastAiBtn = e.target.closest("[data-forecast-ai-studio]");
    if (forecastAiBtn) {
      const idx = Number(forecastAiBtn.dataset.forecastAiStudio);
      const idea = (state.forecastAiIdeas || [])[idx];
      if (idea) {
        const kw = idea.source_keyword_jp || idea.idea_title_vi;
        openDrawerBase(kw, true, {
          keyword: kw,
          search_query: kw.slice(0, 26),
          vi_title: idea.idea_title_vi,
          vi_description: `[Thị hiếu hôm nay] ${idea.viewer_psychology}\n[Hook VI] ${idea.tiktok_hook_3s_vi}\n[Dàn ý 30-50s] ${idea.video_blueprint}`,
          genre: idea.niche || "Dự Báo Viral TikTok",
          tweet_volume: 0,
          estimated_views: 0,
          total_comments: 0,
          x_search_url: `https://x.com/search?q=${encodeURIComponent(kw.slice(0, 32))}&f=top`,
        });
        document.getElementById("customAngleInput").value = idea.best_format || "";
        document.getElementById("dsViews").textContent = idea.viral_score + "/100";
        document.getElementById("dsComments").textContent = "Top #" + idea.rank;
        document.getElementById("dsLikes").textContent = "—";
        document.getElementById("dsRetweets").textContent = "—";
        document.getElementById("dsEngRate").textContent = (idea.channels_backing || []).length + " kênh";
      }
      return;
    }

    const viewHist = e.target.closest("[data-view-history]");
    if (viewHist) {
      const item = state.historyItems.find((x) => String(x.id) === viewHist.dataset.viewHistory);
      if (item) {
        openDrawerBase(item.keyword, true);
        renderAiPack(item.content, item.model_used);
      }
      return;
    }

    const delHist = e.target.closest("[data-delete-history]");
    if (delHist) {
      const id = delHist.dataset.deleteHistory;
      await fetch(`/api/ai/history/${id}`, { method: "DELETE" });
      showToast("Đã xóa mục lịch sử.");
      loadHistory();
    }
  });
}

// --- Boot ---
(async function boot() {
  initEvents();
  await fetchSettings();
  if (!state.settings?.is_serverless) {
    checkForAppUpdate(false);
  }
  await Promise.all([loadLatestScan(), loadHistory()]);
})();
