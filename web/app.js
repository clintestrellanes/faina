/* FAINA — fAInancial Tracker Dashboard Controller */

const state = {
  tab: "overview",
  scopeYear: "",
  scopeMonth: "",
  filters: { search: "", category: "", type_mode: "", payment_method: "", day_of_week: "", date: "" },
  auditFilters: { search: "", action: "" },
  data: null,
  audit: [],
  toastTimer: null,
};

const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const TAB_TITLES = {
  overview: "OVERVIEW",
  inbox: "QUICK LIST",
  expenses: "EXPENSE LEDGER",
  sets: "YEARS & MONTHS",
  audit: "AUDIT LOG",
};

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const ct = res.headers.get("Content-Type") || "";
  const body = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    throw new Error((body && body.error) || `Request failed (${res.status})`);
  }
  return body;
}

function fmtMoney(val, sym = "₱") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  return `${sym}${Number(val).toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function computeDayName(dateStr) {
  if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return "";
  const [y, m, d] = dateStr.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return DAYS[dt.getDay()] || "";
}

function showToast(message, actionLabel = null, actionFn = null) {
  const el = document.getElementById("toast");
  clearTimeout(state.toastTimer);
  el.innerHTML = `<span>${esc(message)}</span>`;
  if (actionLabel && actionFn) {
    const btn = document.createElement("button");
    btn.textContent = actionLabel;
    btn.onclick = () => {
      el.classList.add("hidden");
      actionFn();
    };
    el.appendChild(btn);
  }
  el.classList.remove("hidden");
  state.toastTimer = setTimeout(() => el.classList.add("hidden"), 4800);
}

function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}
function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

let activeConfirmResolver = null;

function resolveConfirm(result) {
  if (!activeConfirmResolver) return;
  const finish = activeConfirmResolver;
  activeConfirmResolver = null;
  closeModal("modal-confirm");
  finish(Boolean(result));
}

function confirmAction({ eyebrow = "CONFIRM ACTION", title = "Confirm changes?", message = "", details = [], confirmLabel = "Confirm" } = {}) {
  if (activeConfirmResolver) {
    resolveConfirm(false);
  }
  document.getElementById("confirm-eyebrow").textContent = eyebrow;
  document.getElementById("confirm-title").textContent = title;
  document.getElementById("confirm-message").textContent = message;
  document.getElementById("confirm-ok-label").textContent = confirmLabel;

  const detailsEl = document.getElementById("confirm-details");
  const validDetails = (details || []).filter((pair) => pair && pair[1] !== undefined && pair[1] !== null && String(pair[1]).trim() !== "");
  if (validDetails.length) {
    detailsEl.innerHTML = validDetails.map(([k, v]) => `
      <div class="confirm-row">
        <span class="confirm-row-key">${esc(k)}</span>
        <span class="confirm-row-val">${esc(v)}</span>
      </div>
    `).join("");
    detailsEl.classList.remove("hidden");
  } else {
    detailsEl.innerHTML = "";
    detailsEl.classList.add("hidden");
  }

  openModal("modal-confirm");
  const okBtn = document.getElementById("btn-confirm-ok");
  setTimeout(() => okBtn.focus(), 0);

  return new Promise((resolve) => {
    activeConfirmResolver = resolve;
  });
}

const SIDEBAR_STORAGE_KEY = "faina.sidebarCollapsed";

function isMobileViewport() {
  return window.innerWidth <= 920;
}

function updateSidebarToggleA11y() {
  const btn = document.getElementById("btn-open-sidebar");
  const layout = document.getElementById("dashboard-layout");
  const sidebar = document.getElementById("sidebar");
  if (!btn || !layout || !sidebar) return;
  const isOpen = isMobileViewport()
    ? sidebar.classList.contains("open")
    : !layout.classList.contains("sidebar-collapsed");
  btn.setAttribute("aria-expanded", String(isOpen));
  btn.setAttribute("aria-label", isOpen ? "Collapse sidebar" : "Expand sidebar");
  btn.title = isOpen ? "Hide sidebar" : "Show sidebar";
}

function setDesktopSidebarCollapsed(collapsed, persist = true) {
  const layout = document.getElementById("dashboard-layout");
  layout.classList.toggle("sidebar-collapsed", Boolean(collapsed));
  if (persist) {
    try {
      localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? "1" : "0");
    } catch (_) {}
  }
  updateSidebarToggleA11y();
}

function openSidebar() {
  if (!isMobileViewport()) {
    setDesktopSidebarCollapsed(false);
    return;
  }
  document.getElementById("sidebar").classList.add("open");
  document.getElementById("drawer-backdrop").classList.remove("hidden");
  updateSidebarToggleA11y();
}
function closeSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("drawer-backdrop").classList.add("hidden");
  updateSidebarToggleA11y();
}
function toggleSidebar() {
  if (isMobileViewport()) {
    const isOpen = document.getElementById("sidebar").classList.contains("open");
    if (isOpen) closeSidebar();
    else openSidebar();
  } else {
    const layout = document.getElementById("dashboard-layout");
    setDesktopSidebarCollapsed(!layout.classList.contains("sidebar-collapsed"));
  }
}

function buildStateUrl() {
  const qs = new URLSearchParams();
  if (state.scopeYear) qs.set("year", state.scopeYear);
  if (state.scopeMonth) qs.set("month", state.scopeMonth);
  for (const [k, v] of Object.entries(state.filters)) {
    if (v) qs.set(k, v);
  }
  const s = qs.toString();
  return s ? `/api/state?${s}` : "/api/state";
}

async function refreshAll() {
  try {
    state.data = await api(buildStateUrl());
    renderChromeAndSidebar();
    renderScopeControls();
    renderOverview();
    renderInbox();
    renderExpensesTimeline();
    renderExpensesTable();
    renderSets();
    if (state.tab === "audit") {
      await refreshAudit();
    }
  } catch (err) {
    showToast(err.message);
  }
}

async function refreshAudit() {
  try {
    const qs = new URLSearchParams({ limit: "100" });
    if (state.auditFilters.search) qs.set("search", state.auditFilters.search);
    if (state.auditFilters.action) qs.set("action", state.auditFilters.action);
    const res = await api(`/api/audit?${qs.toString()}`);
    state.audit = res.entries || [];
    renderAuditLog();
  } catch (err) {
    showToast(err.message);
  }
}

function renderChromeAndSidebar() {
  const d = state.data;
  const sym = d.currency_symbol || "₱";
  const dev = d.device || {};
  document.getElementById("device-meta").textContent = `${dev.device_id || "local"} · ${dev.platform || "linux"}`;

  const git = d.git || {};
  const gitPill = document.getElementById("git-status-pill");
  const dot = document.getElementById("sync-status-dot");
  dot.classList.toggle("dirty", Boolean(git.dirty || git.ahead || git.behind));

  if (!git.is_git_repo) {
    gitPill.textContent = "GIT: NOT INITIALIZED";
  } else if (!git.has_origin) {
    gitPill.textContent = `${git.branch} · LOCAL ONLY${git.dirty ? " · UNSAVED" : ""}`;
  } else {
    const flags = [];
    if (git.dirty) flags.push("MODIFIED");
    if (git.ahead) flags.push(`↑${git.ahead}`);
    if (git.behind) flags.push(`↓${git.behind}`);
    gitPill.textContent = `${git.branch}${flags.length ? " · " + flags.join(" ") : " · SYNCED"}`;
  }

  const scopeLabel = state.scopeMonth || state.scopeYear || "ALL-TIME";
  document.getElementById("active-breadcrumb").textContent = `${TAB_TITLES[state.tab] || "FAINA"} · ${scopeLabel}`;

  const inboxCount = (d.inbox || []).length;
  const badge = document.getElementById("nav-inbox-badge");
  badge.textContent = String(inboxCount);
  badge.classList.toggle("hidden", inboxCount === 0);

  // Render Sidebar Period Tree (Years + nested Months)
  const tree = document.getElementById("sidebar-period-tree");
  const years = d.years || [];
  const months = [...(d.months || [])].reverse();
  if (!years.length) {
    tree.innerHTML = `<div style="padding:8px 10px;font-size:12px;color:var(--color-fog)">No period sets yet.</div>`;
    return;
  }

  tree.innerHTML = years.map((y) => {
    const yActive = String(state.scopeYear) === String(y.year) && !state.scopeMonth;
    const yMonths = months.filter((m) => Number(m.year) === Number(y.year));
    const monthsHtml = yMonths.map((m) => {
      const mActive = state.scopeMonth === m.key;
      const shortName = m.label.split(" ")[0].slice(0, 3);
      return `
        <button class="period-month-btn ${mActive ? "active" : ""}" data-sidebar-month="${esc(m.key)}">
          <span>${esc(shortName)} ${m.year}</span>
          <span class="period-amt">${fmtMoney(m.total, sym)}</span>
        </button>
      `;
    }).join("");

    return `
      <button class="period-year-btn ${yActive ? "active" : ""}" data-sidebar-year="${y.year}">
        <span>${y.year}</span>
        <span class="period-amt">${fmtMoney(y.total, sym)}</span>
      </button>
      ${monthsHtml}
    `;
  }).join("");
}

function renderScopeControls() {
  const d = state.data;
  const allChip = document.querySelector('.scope-pill[data-scope="all"]');
  allChip.classList.toggle("active", !state.scopeYear && !state.scopeMonth);

  const yearSel = document.getElementById("scope-year");
  const curYear = state.scopeYear;
  yearSel.innerHTML = `<option value="">All Years</option>` +
    (d.years || []).map((y) => `<option value="${y.year}" ${String(y.year) === String(curYear) ? "selected" : ""}>${y.year}</option>`).join("");

  const monthSel = document.getElementById("scope-month");
  const filteredMonths = (d.months || []).filter((m) => !state.scopeYear || String(m.year) === String(state.scopeYear));
  monthSel.innerHTML = `<option value="">All Months</option>` +
    filteredMonths.map((m) => `<option value="${m.key}" ${m.key === state.scopeMonth ? "selected" : ""}>${esc(m.label)} (${m.key})</option>`).join("");

  const meta = d.metadata || {};
  populateSelect("filter-category", meta.categories || [], "All Categories", state.filters.category);
  populateSelect("filter-type", meta.types_modes || [], "All Types / Modes", state.filters.type_mode);
  populateSelect("filter-payment", meta.payment_methods || [], "All Payments", state.filters.payment_method);

  populateDatalist("dl-categories", meta.categories || []);
  populateDatalist("dl-types", meta.types_modes || []);
  populateDatalist("dl-payments", meta.payment_methods || []);
}

function populateSelect(id, options, placeholder, selected) {
  const el = document.getElementById(id);
  el.innerHTML = `<option value="">${esc(placeholder)}</option>` +
    options.map((o) => `<option value="${esc(o)}" ${o === selected ? "selected" : ""}>${esc(o)}</option>`).join("");
}

function populateDatalist(id, options) {
  document.getElementById(id).innerHTML = options.map((o) => `<option value="${esc(o)}"></option>`).join("");
}

function renderOverview() {
  const d = state.data;
  const s = d.summary;
  const sym = d.currency_symbol || "₱";
  const inboxCount = (d.inbox || []).length;

  // Hero Band
  const scopeLabel = state.scopeMonth || state.scopeYear || "All-Time";
  document.getElementById("hero-scope-pill").textContent = `${scopeLabel.toUpperCase()} · ${d.currency || "PHP"}`;
  if (state.scopeMonth) {
    const mObj = (d.months || []).find((m) => m.key === state.scopeMonth);
    const labelParts = (mObj ? mObj.label : state.scopeMonth).split(" ");
    document.getElementById("hero-headline").innerHTML = `<em>${esc(labelParts[0])}</em> ${esc(labelParts[1] || "")}.`;
    document.getElementById("hero-subhead").textContent = `Focused ledger and spending signals for ${mObj ? mObj.label : state.scopeMonth}.`;
  } else if (state.scopeYear) {
    document.getElementById("hero-headline").innerHTML = `<em>Year</em> ${esc(state.scopeYear)}.`;
    document.getElementById("hero-subhead").textContent = `Annual summary across all tracked months in ${state.scopeYear}.`;
  } else {
    document.getElementById("hero-headline").innerHTML = `<em>Quiet</em> clarity.`;
    document.getElementById("hero-subhead").textContent = `Your unified balance across every tracked year, month, and category.`;
  }

  document.getElementById("hero-total-amount").textContent = fmtMoney(s.total_amount, sym);
  const track = document.getElementById("hero-budget-track");
  if (s.budget_limit !== null) {
    const pct = Math.min(100, s.budget_percent || 0);
    const statusText = s.budget_remaining < 0
      ? `OVER BY ${fmtMoney(Math.abs(s.budget_remaining), sym)}`
      : `${fmtMoney(s.budget_remaining, sym)} REMAINING`;
    document.getElementById("hero-budget-line").textContent =
      `BUDGET ${fmtMoney(s.budget_limit, sym)} · ${statusText} (${s.budget_percent}%)`;
    track.classList.remove("hidden");
    document.getElementById("hero-budget-fill").style.width = `${pct}%`;
  } else {
    document.getElementById("hero-budget-line").textContent =
      `${s.count} TRANSACTIONS · ${s.active_days} ACTIVE DAY(S)`;
    track.classList.add("hidden");
  }

  // Peak Day of the Week
  const peakDay = [...(s.by_day_of_week || [])].sort((a, b) => b.total - a.total)[0];
  const peakText = peakDay && peakDay.total > 0 ? `Peak: ${peakDay.label} (${fmtMoney(peakDay.total, sym)})` : "No weekday trend yet";

  // 4 Chromatic Gallery Tiles (Iris Gleam, Silver Inverted, Orchid Bloom, Periwinkle)
  const budgetTileValue = s.budget_limit !== null
    ? fmtMoney(s.budget_remaining, sym)
    : `${(d.months || []).length} Set${(d.months || []).length === 1 ? "" : "s"}`;
  const budgetTileDesc = s.budget_limit !== null
    ? `${s.budget_percent}% of ${fmtMoney(s.budget_limit, sym)} budget used`
    : `${(d.years || []).length} year(s) configured — manage limits`;

  document.getElementById("kpi-grid").innerHTML = `
    <button class="chroma-tile iris" data-tile-tab="inbox">
      <span class="chroma-eyebrow">QUICK EXPENSE LIST</span>
      <div class="chroma-value">${inboxCount} Pending</div>
      <div class="chroma-desc">${inboxCount ? "Ready for Antigravity to digest & clear." : "Drop raw notes while on the go."}</div>
    </button>

    <button class="chroma-tile silver" data-tile-tab="sets">
      <span class="chroma-eyebrow">${s.budget_limit !== null ? "BUDGET REMAINING" : "PERIOD SETS"}</span>
      <div class="chroma-value">${esc(budgetTileValue)}</div>
      <div class="chroma-desc">${esc(budgetTileDesc)}</div>
    </button>

    <button class="chroma-tile orchid" data-tile-tab="expenses">
      <span class="chroma-eyebrow">TOP CATEGORY</span>
      <div class="chroma-value">${esc(s.top_category ? s.top_category.label : "No Spend")}</div>
      <div class="chroma-desc">${s.top_category ? `${fmtMoney(s.top_category.total, sym)} · ${s.top_category.percent}% of scope` : "Add your first entry to analyze"}</div>
    </button>

    <button class="chroma-tile periwinkle" data-tile-tab="expenses">
      <span class="chroma-eyebrow">DAILY AVERAGE</span>
      <div class="chroma-value">${fmtMoney(s.average_per_day, sym)}</div>
      <div class="chroma-desc">${esc(peakText)}</div>
    </button>
  `;

  // Spending Trajectory (Cyan Signal Line + Area SVG Chart)
  if (state.scopeMonth) {
    document.getElementById("trend-chart-title").textContent = `Daily spend · ${state.scopeMonth}`;
    document.getElementById("trend-chart-meta").textContent = `${s.by_date.length} ACTIVE DAY(S)`;
    renderCyanLineChart(
      "chart-trend",
      s.by_date.map((r) => ({ key: r.date, label: r.date.slice(8), full: r.date, value: r.total, count: r.count })),
      sym,
      {
        selectedKey: state.filters.date,
        hintText: "TAP POINT",
        activeHintText: "FILTERED IN LEDGER",
        readoutActionLabel: "Filter in Ledger →",
        onReadoutAction: (pt) => {
          state.filters.date = pt.key;
          switchTab("expenses");
          refreshAll();
        },
      }
    );
  } else {
    document.getElementById("trend-chart-title").textContent = state.scopeYear ? `Monthly trajectory · ${state.scopeYear}` : "Monthly trajectory";
    document.getElementById("trend-chart-meta").textContent = `${s.by_month.length} MONTH(S)`;
    renderCyanLineChart(
      "chart-trend",
      s.by_month.map((r) => ({ key: r.key, label: r.key.slice(2), full: r.label, value: r.total, count: r.count })),
      sym,
      {
        hintText: "TAP POINT",
        readoutActionLabel: "Open in Ledger →",
        onReadoutAction: (pt) => {
          state.scopeMonth = pt.key;
          state.scopeYear = pt.key.slice(0, 4);
          state.filters.date = "";
          switchTab("expenses");
          refreshAll();
        },
      }
    );
  }

  renderCyanBarChart(
    "chart-weekdays",
    (s.by_day_of_week || []).map((r) => ({ label: r.short, full: r.label, value: r.total, count: r.count })),
    sym
  );
  renderSignalBars("chart-categories", s.by_category, sym);
  renderSignalBars("chart-payments", s.by_payment_method, sym);
  renderSignalBars("chart-types", s.by_type_mode, sym);

  // Recent Activity Table
  const recent = (d.expenses || []).slice(0, 8);
  const tbody = document.getElementById("recent-expenses-body");
  if (!recent.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No expenses in this period yet. Click <strong>Add Expense →</strong> or capture in Quick List.</td></tr>`;
  } else {
    tbody.innerHTML = recent.map((e) => `
      <tr>
        <td style="white-space:nowrap">${esc(e.date)}</td>
        <td><div class="item-title">${esc(e.item)}</div></td>
        <td><span class="tag-chip">${esc(e.category)}</span></td>
        <td><span class="tag-chip">${esc(e.type_mode)}</span></td>
        <td>${esc(e.payment_method)}</td>
        <td>${esc(e.day_of_week)}</td>
        <td class="num amount-cell">${fmtMoney(e.amount, sym)}</td>
      </tr>
    `).join("");
  }
}

/* Cyan Signal (#00b3dd) Interactive Line + Dot Trajectory Chart (Pressable on Mobile + Filterable) */
function renderCyanLineChart(containerId, items, sym, options = {}) {
  const el = document.getElementById(containerId);
  if (!items || !items.length || items.every((i) => i.value === 0)) {
    el.innerHTML = `<div class="empty-state">No timeline data yet.</div>`;
    return;
  }
  const {
    selectedKey = "",
    hintText = "TAP POINT",
    activeHintText = "FILTERED · TAP AGAIN TO CLEAR",
    hoverHintText = "",
    onPointClick = null,
    readoutActionLabel = "",
    onReadoutAction = null,
  } = options;

  const w = Math.max(480, items.length * 64);
  const h = 196;
  const padL = 22;
  const padR = 22;
  const padT = 24;
  const padB = 30;
  const chartW = w - padL - padR;
  const chartH = h - padT - padB;
  const maxVal = Math.max(...items.map((i) => i.value), 1);

  const pts = items.map((item, idx) => {
    const x = items.length === 1 ? padL + chartW / 2 : padL + (idx / (items.length - 1)) * chartW;
    const y = padT + chartH - (item.value / maxVal) * chartH;
    return { ...item, idx, x, y };
  });

  const pinnedIdx = selectedKey ? pts.findIndex((p) => p.key === selectedKey) : -1;
  const defaultIdx = pinnedIdx >= 0 ? pinnedIdx : pts.length - 1;
  let currentIdx = defaultIdx;
  const initPt = pts[defaultIdx];
  const linePath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const baselineY = padT + chartH;
  const areaPath = pts.length > 1
    ? `${linePath} L${pts[pts.length - 1].x.toFixed(1)},${baselineY} L${pts[0].x.toFixed(1)},${baselineY} Z`
    : "";

  const gridLines = [0.25, 0.5, 0.75, 1].map((frac) => {
    const gy = padT + chartH * (1 - frac);
    return `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${w - padR}" y2="${gy.toFixed(1)}" stroke="rgba(255,255,255,0.06)" stroke-width="1" />`;
  }).join("");

  const dots = pts.map((p) => {
    const isPinned = pinnedIdx >= 0 && p.idx === pinnedIdx;
    const isFocused = p.idx === defaultIdx;
    return `
    <g class="chart-point" data-idx="${p.idx}" tabindex="0" role="button" aria-pressed="${isPinned ? "true" : "false"}" aria-label="${esc(p.full)}: ${fmtMoney(p.value, sym)}">
      <title>${esc(p.full)}: ${fmtMoney(p.value, sym)}</title>
      <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="20" fill="transparent" />
      <circle class="chart-dot" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${isPinned ? "6.5" : isFocused ? "6" : "4.5"}" fill="${isPinned || isFocused ? "#ffffff" : "#00b3dd"}" stroke="${isPinned || isFocused ? "#00b3dd" : "#2e2e2e"}" stroke-width="${isPinned ? "2.6" : "2.2"}" />
      <text class="chart-x-label" x="${p.x.toFixed(1)}" y="${h - 10}" text-anchor="middle" font-family="Roboto Mono, monospace" font-size="10" fill="${isPinned || isFocused ? "#ffffff" : "#9f9fa0"}">${esc(p.label)}</text>
    </g>
  `;
  }).join("");

  const countText = (pt) => (pt.count !== undefined ? `${pt.count} txn${pt.count === 1 ? "" : "s"}` : "");

  el.innerHTML = `
    <div class="chart-readout ${pinnedIdx >= 0 ? "is-filtered" : ""}" data-ro-bar>
      <div class="chart-readout-main">
        <span class="chart-readout-dot"></span>
        <span class="chart-readout-date" data-ro-date>${esc(initPt.full)}</span>
        <span class="chart-readout-val" data-ro-val>${fmtMoney(initPt.value, sym)}</span>
        <span class="chart-readout-count" data-ro-count>${esc(countText(initPt))}</span>
      </div>
      <div class="chart-readout-side">
        ${readoutActionLabel ? `<button type="button" class="chart-readout-action" data-ro-action>${esc(readoutActionLabel)}</button>` : ""}
        <span class="chart-readout-hint" data-ro-hint>${esc(pinnedIdx >= 0 ? activeHintText : hintText)}</span>
      </div>
    </div>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:204px;display:block;touch-action:manipulation">
      ${gridLines}
      <line x1="${padL}" y1="${baselineY}" x2="${w - padR}" y2="${baselineY}" stroke="rgba(255,255,255,0.14)" stroke-width="1" />
      <line class="chart-guide" x1="${initPt.x.toFixed(1)}" y1="${padT}" x2="${initPt.x.toFixed(1)}" y2="${baselineY}" stroke="rgba(0,179,221,0.45)" stroke-width="1" stroke-dasharray="3 3" />
      ${areaPath ? `<path d="${areaPath}" fill="rgba(0,179,221,0.12)" />` : ""}
      ${pts.length > 1 ? `<path d="${linePath}" fill="none" stroke="#00b3dd" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round" />` : ""}
      <circle class="chart-active-ring" cx="${initPt.x.toFixed(1)}" cy="${initPt.y.toFixed(1)}" r="10.5" fill="rgba(0,179,221,0.22)" pointer-events="none" />
      ${dots}
    </svg>
  `;

  const roBar = el.querySelector("[data-ro-bar]");
  const roDate = el.querySelector("[data-ro-date]");
  const roVal = el.querySelector("[data-ro-val]");
  const roCount = el.querySelector("[data-ro-count]");
  const roHint = el.querySelector("[data-ro-hint]");
  const roAction = el.querySelector("[data-ro-action]");
  const svgEl = el.querySelector("svg");
  const guide = el.querySelector(".chart-guide");
  const ring = el.querySelector(".chart-active-ring");
  const pointEls = el.querySelectorAll(".chart-point");

  const applyVisualState = (idx, isPreview = false) => {
    const pt = pts[idx];
    if (!pt) return;
    roDate.textContent = pt.full;
    roVal.textContent = fmtMoney(pt.value, sym);
    roCount.textContent = countText(pt);

    const isShowingPinned = pinnedIdx >= 0 && idx === pinnedIdx;
    roBar.classList.toggle("is-filtered", isShowingPinned);
    if (isShowingPinned) {
      roHint.textContent = activeHintText;
    } else if (isPreview && hoverHintText) {
      roHint.textContent = hoverHintText;
    } else {
      roHint.textContent = hintText;
    }

    guide.setAttribute("x1", pt.x.toFixed(1));
    guide.setAttribute("x2", pt.x.toFixed(1));
    ring.setAttribute("cx", pt.x.toFixed(1));
    ring.setAttribute("cy", pt.y.toFixed(1));
    pointEls.forEach((g) => {
      const gIdx = Number(g.dataset.idx);
      const isPinned = pinnedIdx >= 0 && gIdx === pinnedIdx;
      const isFocused = gIdx === idx;
      const active = isPinned || isFocused;
      const dot = g.querySelector(".chart-dot");
      const lbl = g.querySelector(".chart-x-label");
      dot.setAttribute("r", isPinned ? "6.5" : isFocused ? "6" : "4.5");
      dot.setAttribute("fill", active ? "#ffffff" : "#00b3dd");
      dot.setAttribute("stroke", active ? "#00b3dd" : "#2e2e2e");
      dot.setAttribute("stroke-width", isPinned ? "2.6" : "2.2");
      lbl.setAttribute("fill", active ? "#ffffff" : "#9f9fa0");
    });
  };

  pointEls.forEach((g) => {
    const idx = Number(g.dataset.idx);
    g.addEventListener("pointerenter", (e) => {
      if (e.pointerType !== "mouse") return;
      if (!onPointClick) currentIdx = idx;
      applyVisualState(idx, Boolean(onPointClick));
    });
    g.addEventListener("click", () => {
      if (onPointClick) {
        onPointClick(pts[idx]);
      } else {
        currentIdx = idx;
        applyVisualState(idx, false);
      }
    });
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        if (onPointClick) {
          onPointClick(pts[idx]);
        } else {
          currentIdx = idx;
          applyVisualState(idx, false);
        }
      }
    });
  });

  if (onPointClick && svgEl) {
    svgEl.addEventListener("mouseleave", () => {
      applyVisualState(defaultIdx, false);
    });
  }

  if (roAction && onReadoutAction) {
    roAction.addEventListener("click", () => {
      const pt = pts[currentIdx];
      if (pt) onReadoutAction(pt);
    });
  }
}

/* Cyan Signal (#00b3dd) Interactive Vertical Bar Chart for Day of the Week (Pressable on Mobile) */
function renderCyanBarChart(containerId, items, sym) {
  const el = document.getElementById(containerId);
  if (!items || !items.length || items.every((i) => i.value === 0)) {
    el.innerHTML = `<div class="empty-state">No weekday pattern yet.</div>`;
    return;
  }
  const w = 420;
  const h = 186;
  const padT = 18;
  const padB = 28;
  const chartH = h - padT - padB;
  const maxVal = Math.max(...items.map((i) => i.value), 1);
  const step = (w - 24) / items.length;
  const barW = Math.min(30, step - 12);
  const peakIdx = Math.max(0, items.findIndex((i) => i.value === maxVal));
  const initItem = items[peakIdx];
  const countText = (it) => (it.count !== undefined ? `${it.count} txn${it.count === 1 ? "" : "s"}` : "");

  const bars = items.map((item, idx) => {
    const bh = item.value > 0 ? Math.max(4, (item.value / maxVal) * chartH) : 2;
    const x = 12 + idx * step + (step - barW) / 2;
    const y = padT + (chartH - bh);
    const hitX = 12 + idx * step;
    const isSel = idx === peakIdx;
    const fill = isSel ? "#00b3dd" : "rgba(255,255,255,0.22)";
    return `
      <g class="chart-bar-group" data-idx="${idx}" tabindex="0" role="button" aria-label="${esc(item.full)}: ${fmtMoney(item.value, sym)}">
        <title>${esc(item.full)}: ${fmtMoney(item.value, sym)}</title>
        <rect x="${hitX.toFixed(1)}" y="0" width="${step.toFixed(1)}" height="${h}" fill="transparent" />
        <rect class="chart-bar-rect" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="6" fill="${fill}" />
        <text class="chart-bar-label" x="${(x + barW / 2).toFixed(1)}" y="${h - 8}" text-anchor="middle" font-family="Roboto Mono, monospace" font-size="10" fill="${isSel ? "#ffffff" : "#9f9fa0"}">${esc(item.label.toUpperCase())}</text>
      </g>
    `;
  }).join("");

  el.innerHTML = `
    <div class="chart-readout">
      <div class="chart-readout-main">
        <span class="chart-readout-dot"></span>
        <span class="chart-readout-date" data-ro-date>${esc(initItem.full)}</span>
        <span class="chart-readout-val" data-ro-val>${fmtMoney(initItem.value, sym)}</span>
        <span class="chart-readout-count" data-ro-count>${esc(countText(initItem))}</span>
      </div>
      <span class="chart-readout-hint">TAP BAR</span>
    </div>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:196px;display:block;touch-action:manipulation">
      <line x1="10" y1="${padT + chartH}" x2="${w - 10}" y2="${padT + chartH}" stroke="rgba(255,255,255,0.12)" stroke-width="1" />
      ${bars}
    </svg>
  `;

  const roDate = el.querySelector("[data-ro-date]");
  const roVal = el.querySelector("[data-ro-val]");
  const roCount = el.querySelector("[data-ro-count]");
  const barEls = el.querySelectorAll(".chart-bar-group");

  const selectBar = (idx) => {
    const it = items[idx];
    if (!it) return;
    roDate.textContent = it.full;
    roVal.textContent = fmtMoney(it.value, sym);
    roCount.textContent = countText(it);
    barEls.forEach((g) => {
      const active = Number(g.dataset.idx) === idx;
      g.querySelector(".chart-bar-rect").setAttribute("fill", active ? "#00b3dd" : "rgba(255,255,255,0.22)");
      g.querySelector(".chart-bar-label").setAttribute("fill", active ? "#ffffff" : "#9f9fa0");
    });
  };

  barEls.forEach((g) => {
    const idx = Number(g.dataset.idx);
    g.addEventListener("pointerdown", () => selectBar(idx));
    g.addEventListener("click", () => selectBar(idx));
    g.addEventListener("mouseenter", () => selectBar(idx));
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectBar(idx);
      }
    });
  });
}

function renderSignalBars(containerId, rows, sym) {
  const el = document.getElementById(containerId);
  if (!rows || !rows.length) {
    el.innerHTML = `<div class="empty-state">No entries yet.</div>`;
    return;
  }
  el.innerHTML = rows.slice(0, 7).map((r) => `
    <div>
      <div class="bar-row-head">
        <span class="bar-row-label">${esc(r.label)}<span class="bar-row-count">(${r.count})</span></span>
        <span class="bar-row-val">${fmtMoney(r.total, sym)} · ${r.percent}%</span>
      </div>
      <div class="signal-track">
        <div class="signal-fill" style="width:${Math.max(2, r.percent)}%"></div>
      </div>
    </div>
  `).join("");
}

function renderInbox() {
  const items = state.data.inbox || [];
  const aiMsg = (state.data.inbox_ai_message && state.data.inbox_ai_message.text) || "";
  document.getElementById("inbox-list-heading").textContent = `Pending items (${items.length})`;
  document.getElementById("inbox-ready-banner").classList.toggle("hidden", items.length === 0 && !aiMsg);

  const msgBanner = document.getElementById("inbox-ai-message-banner");
  msgBanner.classList.toggle("hidden", !aiMsg);
  document.getElementById("inbox-ai-message-text").textContent = aiMsg;

  const container = document.getElementById("inbox-items-container");
  if (!items.length) {
    container.innerHTML = `<div class="empty-state">Quick Expense List is clear. Save raw expenses above, push via Update, then ask Antigravity to check &amp; digest the list.</div>`;
    return;
  }

  container.innerHTML = items.map((item) => {
    const isQueue = item.storage !== "txt_file";
    const ts = item.created_at ? item.created_at.slice(0, 16).replace("T", " ") : "TXT FILE";
    const ctxHtml = item.context
      ? `<div class="inbox-context-tag">AI CONTEXT: ${esc(item.context)}</div>`
      : "";
    return `
      <div class="inbox-card">
        <div>
          <div class="inbox-text">${esc(item.text)}</div>
          ${ctxHtml}
          <div class="inbox-meta">${esc(item.device || "unknown")} · ${esc(ts)} · ${esc(item.id)}</div>
        </div>
        <div class="row-actions">
          ${isQueue ? `<button class="ghost-btn-sm" data-convert-inbox="${esc(item.id)}">Convert →</button>` : ""}
          ${isQueue ? `<button class="ghost-btn-sm" data-edit-inbox="${esc(item.id)}">Edit</button>` : ""}
          ${isQueue ? `<button class="ghost-btn-sm" data-delete-inbox="${esc(item.id)}">Delete</button>` : ""}
        </div>
      </div>
    `;
  }).join("");
}

function renderExpensesTimeline() {
  const d = state.data;
  const s = d.summary;
  const sym = d.currency_symbol || "₱";
  const activeDate = state.filters.date;

  const datePill = document.getElementById("expenses-date-filter-pill");
  const clearBtn = document.getElementById("btn-clear-date-filter");
  if (activeDate) {
    datePill.textContent = `DATE: ${activeDate}`;
    datePill.classList.remove("hidden");
    clearBtn.classList.remove("hidden");
  } else {
    datePill.classList.add("hidden");
    clearBtn.classList.add("hidden");
  }

  if (state.scopeMonth) {
    document.getElementById("expenses-trend-chart-title").textContent = `Daily spend · ${state.scopeMonth}`;
    document.getElementById("expenses-trend-chart-meta").textContent = `${s.by_date.length} ACTIVE DAY(S)`;
    renderCyanLineChart(
      "chart-expenses-trend",
      s.by_date.map((r) => ({ key: r.date, label: r.date.slice(8), full: r.date, value: r.total, count: r.count })),
      sym,
      {
        selectedKey: activeDate,
        hintText: "TAP POINT TO FILTER",
        activeHintText: "FILTERED · TAP AGAIN TO CLEAR",
        hoverHintText: "CLICK TO FILTER DATE",
        onPointClick: (pt) => {
          state.filters.date = state.filters.date === pt.key ? "" : pt.key;
          refreshAll();
        },
      }
    );
  } else {
    document.getElementById("expenses-trend-chart-title").textContent =
      state.scopeYear ? `Monthly trajectory · ${state.scopeYear}` : "Monthly trajectory";
    document.getElementById("expenses-trend-chart-meta").textContent = `${s.by_month.length} MONTH(S)`;
    renderCyanLineChart(
      "chart-expenses-trend",
      s.by_month.map((r) => ({ key: r.key, label: r.key.slice(2), full: r.label, value: r.total, count: r.count })),
      sym,
      {
        hintText: "TAP MONTH TO DRILL DOWN",
        hoverHintText: "CLICK TO OPEN MONTH",
        onPointClick: (pt) => {
          state.scopeMonth = pt.key;
          state.scopeYear = pt.key.slice(0, 4);
          state.filters.date = "";
          refreshAll();
        },
      }
    );
  }
}

function renderExpensesTable() {
  const d = state.data;
  const sym = d.currency_symbol || "₱";
  const expenses = d.expenses || [];
  const tbody = document.getElementById("expenses-table-body");

  const activeDate = state.filters.date;
  const dateBanner = document.getElementById("expenses-active-date-banner");
  if (activeDate) {
    const dayName = computeDayName(activeDate);
    const dayTotal = expenses.reduce((acc, e) => acc + Number(e.amount || 0), 0);
    document.getElementById("expenses-active-date-text").textContent =
      `${activeDate}${dayName ? ` (${dayName})` : ""} · ${expenses.length} expense${expenses.length === 1 ? "" : "s"} · ${fmtMoney(dayTotal, sym)}`;
    dateBanner.classList.remove("hidden");
  } else {
    dateBanner.classList.add("hidden");
  }

  if (!expenses.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No matching expenses found.</td></tr>`;
    return;
  }

  tbody.innerHTML = expenses.map((e) => `
    <tr>
      <td style="white-space:nowrap">${esc(e.date)}</td>
      <td>
        <div class="item-title">${esc(e.item)}</div>
        ${e.notes ? `<div class="item-notes">${esc(e.notes)}</div>` : ""}
      </td>
      <td><span class="tag-chip">${esc(e.category)}</span></td>
      <td><span class="tag-chip">${esc(e.type_mode)}</span></td>
      <td>${esc(e.payment_method)}</td>
      <td>${esc(e.day_of_week)}</td>
      <td class="num amount-cell">${fmtMoney(e.amount, sym)}</td>
      <td class="num">
        <div class="row-actions">
          <button class="ghost-btn-sm" data-edit-exp="${esc(e.id)}">Edit</button>
          <button class="ghost-btn-sm" data-delete-exp="${esc(e.id)}">Delete</button>
        </div>
      </td>
    </tr>
  `).join("");
}

function renderSets() {
  const d = state.data;
  const sym = d.currency_symbol || "₱";

  const yearsGrid = document.getElementById("years-sets-grid");
  const years = d.years || [];
  if (!years.length) {
    yearsGrid.innerHTML = `<div class="empty-state">No year sets yet. Click <strong>+ New Year</strong>.</div>`;
  } else {
    yearsGrid.innerHTML = years.map((y) => `
      <div class="set-card">
        <div class="set-card-top">
          <span class="set-card-title">${y.year}</span>
          <span class="mono-pill">${y.count} TXNS</span>
        </div>
        <div class="set-card-amount">${fmtMoney(y.total, sym)}</div>
        <div class="set-card-sub">${y.annual_budget !== null ? "Budget: " + fmtMoney(y.annual_budget, sym) : "No annual budget"}</div>
        ${y.budget_percent !== null ? `<div class="signal-track"><div class="signal-fill" style="width:${Math.min(100, y.budget_percent)}%"></div></div>` : ""}
        ${y.notes ? `<div class="item-notes">${esc(y.notes)}</div>` : ""}
        <div class="set-card-actions">
          <button class="ghost-btn-sm" data-jump-year="${y.year}">Open →</button>
          <button class="ghost-btn-sm" data-edit-year="${y.year}">Edit</button>
          <button class="ghost-btn-sm" data-delete-year="${y.year}">Delete</button>
        </div>
      </div>
    `).join("");
  }

  const monthsGrid = document.getElementById("months-sets-grid");
  const months = [...(d.months || [])].reverse();
  if (!months.length) {
    monthsGrid.innerHTML = `<div class="empty-state">No month sets yet. Click <strong>New Month Set →</strong>.</div>`;
  } else {
    monthsGrid.innerHTML = months.map((m) => `
      <div class="set-card">
        <div class="set-card-top">
          <span class="set-card-title">${esc(m.label)}</span>
          <span class="mono-pill">${m.count} TXNS</span>
        </div>
        <div class="set-card-amount">${fmtMoney(m.total, sym)}</div>
        <div class="set-card-sub">${m.budget_limit !== null ? "Budget: " + fmtMoney(m.budget_limit, sym) + " (" + m.budget_percent + "%)" : "No monthly budget"}</div>
        ${m.budget_percent !== null ? `<div class="signal-track"><div class="signal-fill" style="width:${Math.min(100, m.budget_percent)}%"></div></div>` : ""}
        ${m.notes ? `<div class="item-notes">${esc(m.notes)}</div>` : ""}
        <div class="set-card-actions">
          <button class="ghost-btn-sm" data-jump-month="${esc(m.key)}">Open →</button>
          <button class="ghost-btn-sm" data-edit-month="${esc(m.key)}">Edit</button>
          <button class="ghost-btn-sm" data-delete-month="${esc(m.key)}">Delete</button>
        </div>
      </div>
    `).join("");
  }

  const meta = d.metadata || {};
  const sections = [
    { key: "categories", title: "CATEGORIES" },
    { key: "types_modes", title: "TYPES / MODES" },
    { key: "payment_methods", title: "PAYMENT METHODS" },
  ];
  document.getElementById("taxonomy-manager").innerHTML = sections.map((sec) => `
    <div class="tax-col">
      <span class="mono-label">${sec.title}</span>
      <div class="tax-chips">
        ${(meta[sec.key] || []).map((val) => `
          <span class="tax-chip">
            ${esc(val)}
            <button data-remove-meta-field="${sec.key}" data-remove-meta-val="${esc(val)}" title="Remove">✕</button>
          </span>
        `).join("")}
      </div>
      <form class="tax-add-row" data-add-meta-field="${sec.key}">
        <input type="text" class="void-input" placeholder="Add custom…" required />
        <button type="submit" class="ghost-btn-sm">Add</button>
      </form>
    </div>
  `).join("");
}

function renderAuditLog() {
  const list = document.getElementById("audit-list");
  if (!state.audit.length) {
    list.innerHTML = `<div class="empty-state">No audit events match your filter.</div>`;
    return;
  }
  list.innerHTML = state.audit.map((evt) => {
    const isDelete = evt.action === "EXPENSE_DELETE" || evt.action === "YEAR_DELETE" || evt.action === "MONTH_DELETE";
    const payload = JSON.stringify({ before: evt.before, after: evt.after }, null, 2);
    return `
      <div class="audit-row">
        <div class="audit-row-top">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="mono-pill">${esc(evt.action)}</span>
            <span class="tag-chip">${esc(evt.actor)}@${esc(evt.device)}</span>
            <span class="audit-meta">${esc(evt.timestamp.slice(0, 19).replace("T", " "))} UTC</span>
          </div>
          ${isDelete ? `<button class="primary-cta" style="padding:6px 12px;font-size:12px" data-restore-type="${esc(evt.target_type)}" data-restore-id="${esc(evt.target_id)}">Restore →</button>` : ""}
        </div>
        <div class="audit-summary">${esc(evt.summary)}</div>
        <details class="audit-details">
          <summary>INSPECT SNAPSHOT (${esc(evt.target_id)})</summary>
          <pre class="audit-pre">${esc(payload)}</pre>
        </details>
      </div>
    `;
  }).join("");
}

/* Modal Helpers */
function openAddExpenseModal(prefill = {}) {
  document.getElementById("modal-expense-title").textContent = prefill.id
    ? "Edit expense"
    : prefill.convertInboxId
      ? "Convert list item"
      : "Add expense";
  document.getElementById("exp-id").value = prefill.id || "";
  document.getElementById("exp-convert-inbox-id").value = prefill.convertInboxId || "";
  const dateVal = prefill.date || (state.data && state.data.today) || new Date().toISOString().slice(0, 10);
  document.getElementById("exp-date").value = dateVal;
  document.getElementById("exp-day-preview").value = computeDayName(dateVal);
  document.getElementById("exp-item").value = prefill.item || "";
  document.getElementById("exp-amount").value = prefill.amount !== undefined ? prefill.amount : "";
  document.getElementById("exp-category").value = prefill.category || "";
  document.getElementById("exp-type").value = prefill.type_mode || "Need";
  document.getElementById("exp-payment").value = prefill.payment_method || "Cash";
  document.getElementById("exp-notes").value = prefill.notes || "";
  openModal("modal-expense");
  document.getElementById("exp-item").focus();
}

function openYearModal(existing = null) {
  document.getElementById("modal-year-title").textContent = existing ? `Edit year ${existing.year}` : "Create year set";
  document.getElementById("year-edit-mode").value = existing ? String(existing.year) : "";
  const yInput = document.getElementById("year-input");
  yInput.value = existing ? existing.year : Number((state.data?.today || "2026").slice(0, 4));
  yInput.disabled = Boolean(existing);
  document.getElementById("year-budget-input").value = existing && existing.annual_budget !== null ? existing.annual_budget : "";
  document.getElementById("year-notes-input").value = existing ? existing.notes || "" : "";
  openModal("modal-year");
}

function openMonthModal(existing = null) {
  document.getElementById("modal-month-title").textContent = existing ? `Edit ${existing.label}` : "Create month set";
  document.getElementById("month-edit-key").value = existing ? existing.key : "";
  document.getElementById("month-create-fields").classList.toggle("hidden", Boolean(existing));
  const today = state.data?.today || "2026-12-10";
  document.getElementById("month-year-input").value = existing ? existing.year : Number(today.slice(0, 4));
  document.getElementById("month-num-input").value = existing ? existing.month : Number(today.slice(5, 7));
  document.getElementById("month-budget-input").value = existing && existing.budget_limit !== null ? existing.budget_limit : "";
  document.getElementById("month-notes-input").value = existing ? existing.notes || "" : "";
  openModal("modal-month");
}

function setMobileControlsOpen(open) {
  const bar = document.getElementById("control-bar");
  const toggleBtn = document.getElementById("btn-toggle-controls");
  bar.classList.toggle("controls-open", open);
  toggleBtn.setAttribute("aria-expanded", String(open));
  toggleBtn.innerHTML = open ? "<span>▴ Period</span>" : "<span>▾ Period</span>";
}

function switchTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".side-nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  const hideScope = tab === "inbox" || tab === "sets" || tab === "audit";
  document.getElementById("scope-bar").classList.toggle("hidden", hideScope);
  document.getElementById("btn-toggle-controls").classList.toggle("hidden", hideScope);
  if (hideScope) setMobileControlsOpen(false);
  document.getElementById("control-bar").classList.remove("header-hidden");
  const scopeLabel = state.scopeMonth || state.scopeYear || "ALL-TIME";
  document.getElementById("active-breadcrumb").textContent = `${TAB_TITLES[tab] || "FAINA"} · ${scopeLabel}`;
  closeSidebar();
  if (tab === "audit") refreshAudit();
}

async function triggerSyncStartup() {
  try {
    showToast("Syncing with GitHub…");
    const res = await api("/api/sync/startup", { method: "POST" });
    showToast(res.message || "Sync complete.");
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
}

function openUpdateModal() {
  document.getElementById("update-commit-msg").value = "";
  closeSidebar();
  openModal("modal-update");
}

/* Event Wiring */
function wireEvents() {
  document.querySelectorAll(".side-nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  try {
    if (localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1") {
      setDesktopSidebarCollapsed(true, false);
    } else {
      updateSidebarToggleA11y();
    }
  } catch (_) {
    updateSidebarToggleA11y();
  }

  document.getElementById("btn-open-sidebar").addEventListener("click", toggleSidebar);
  document.getElementById("btn-close-sidebar").addEventListener("click", closeSidebar);
  document.getElementById("drawer-backdrop").addEventListener("click", closeSidebar);

  // Mobile toggleable Period Controls + Auto-Hide Header on Scroll Down / Show on Scroll Up
  document.getElementById("btn-toggle-controls").addEventListener("click", () => {
    const bar = document.getElementById("control-bar");
    setMobileControlsOpen(!bar.classList.contains("controls-open"));
  });

  let lastScrollY = window.scrollY || 0;
  let scrollTicking = false;
  window.addEventListener("scroll", () => {
    if (scrollTicking) return;
    scrollTicking = true;
    window.requestAnimationFrame(() => {
      const bar = document.getElementById("control-bar");
      const currentY = window.scrollY || 0;
      const isMobile = window.innerWidth <= 920;

      if (!isMobile || currentY <= 44) {
        bar.classList.remove("header-hidden");
      } else {
        const delta = currentY - lastScrollY;
        if (delta > 8 && currentY > 64) {
          bar.classList.add("header-hidden");
          if (bar.classList.contains("controls-open")) setMobileControlsOpen(false);
        } else if (delta < -6) {
          bar.classList.remove("header-hidden");
        }
      }
      lastScrollY = Math.max(0, currentY);
      scrollTicking = false;
    });
  }, { passive: true });

  window.addEventListener("resize", () => {
    if (window.innerWidth > 920) {
      const bar = document.getElementById("control-bar");
      bar.classList.remove("header-hidden");
      setMobileControlsOpen(false);
      closeSidebar();
    } else {
      updateSidebarToggleA11y();
    }
  });

  document.getElementById("btn-goto-inbox").addEventListener("click", () => switchTab("inbox"));
  document.getElementById("btn-goto-expenses").addEventListener("click", () => switchTab("expenses"));

  // Scope Controls (Control Bar + Sidebar)
  const resetToAllTime = () => {
    state.scopeYear = "";
    state.scopeMonth = "";
    state.filters.date = "";
    refreshAll();
  };
  document.querySelector('.scope-pill[data-scope="all"]').addEventListener("click", resetToAllTime);
  document.getElementById("btn-sidebar-all-time").addEventListener("click", () => {
    resetToAllTime();
    closeSidebar();
  });

  document.getElementById("scope-year").addEventListener("change", (e) => {
    state.scopeYear = e.target.value;
    if (state.scopeMonth && !state.scopeMonth.startsWith(state.scopeYear)) state.scopeMonth = "";
    state.filters.date = "";
    refreshAll();
  });
  document.getElementById("scope-month").addEventListener("change", (e) => {
    state.scopeMonth = e.target.value;
    if (state.scopeMonth) state.scopeYear = state.scopeMonth.slice(0, 4);
    state.filters.date = "";
    refreshAll();
  });

  const clearDateFilter = () => {
    if (!state.filters.date) return;
    state.filters.date = "";
    refreshAll();
  };
  document.getElementById("btn-clear-date-filter").addEventListener("click", clearDateFilter);
  document.getElementById("btn-clear-date-filter-banner").addEventListener("click", clearDateFilter);

  // Expense Filters
  const filterMap = [
    ["filter-search", "search"],
    ["filter-category", "category"],
    ["filter-type", "type_mode"],
    ["filter-payment", "payment_method"],
    ["filter-day", "day_of_week"],
  ];
  for (const [id, key] of filterMap) {
    document.getElementById(id).addEventListener("input", (e) => {
      state.filters[key] = e.target.value.trim();
      refreshAll();
    });
  }
  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    state.filters = { search: "", category: "", type_mode: "", payment_method: "", day_of_week: "", date: "" };
    for (const [id] of filterMap) document.getElementById(id).value = "";
    refreshAll();
  });

  // Universal Confirmation Modal Controls
  document.getElementById("btn-confirm-ok").addEventListener("click", () => resolveConfirm(true));
  document.getElementById("btn-confirm-cancel").addEventListener("click", () => resolveConfirm(false));
  document.getElementById("btn-confirm-close").addEventListener("click", () => resolveConfirm(false));
  document.getElementById("modal-confirm").addEventListener("click", (e) => {
    if (e.target.id === "modal-confirm") resolveConfirm(false);
  });
  document.addEventListener("keydown", (e) => {
    if (!activeConfirmResolver) return;
    if (e.key === "Escape") {
      e.preventDefault();
      resolveConfirm(false);
    }
  });

  // AI Quick Capture Bar
  document.getElementById("quick-strip-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("quick-strip-input");
    const rawText = input.value.trim();
    if (!rawText) return;
    const ok = await confirmAction({
      eyebrow: "QUICK LIST · CREATE",
      title: "Save to Quick List?",
      message: "This raw expense entry will be saved to your Quick Expense List.",
      details: [["Entry", rawText]],
      confirmLabel: "Save to List",
    });
    if (!ok) return;
    try {
      await api("/api/inbox", { method: "POST", body: JSON.stringify({ text: rawText, split_lines: true }) });
      input.value = "";
      showToast("Saved to Quick Expense List.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Multi-line Quick List Form (supports expenses + AI context, or AI message alone)
  document.getElementById("inbox-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const ta = document.getElementById("inbox-textarea");
    const ctxInput = document.getElementById("inbox-context");
    const rawText = ta.value.trim();
    const context = ctxInput.value.trim();
    if (!rawText && !context) return;
    const splitLines = document.getElementById("inbox-split-lines").checked;
    const linesCount = rawText ? (splitLines ? rawText.split(/\r?\n/).filter((l) => l.trim()).length : 1) : 0;
    const ok = await confirmAction({
      eyebrow: linesCount > 0 ? "QUICK LIST · CREATE" : "AI MESSAGE · UPDATE",
      title: linesCount > 0 ? `Save ${linesCount} item(s) to Quick List?` : "Save pinned AI message?",
      message: linesCount > 0
        ? "These raw items will be queued for manual editing, conversion, or Antigravity digest."
        : "This message will be pinned above your pending Quick List for Antigravity.",
      details: [
        linesCount > 0 ? ["Items", `${linesCount} line(s)`] : null,
        context ? ["AI Context", context] : null,
        linesCount > 0 ? ["Preview", rawText.split(/\r?\n/)[0].slice(0, 64)] : null,
      ],
      confirmLabel: "Save",
    });
    if (!ok) return;
    try {
      const res = await api("/api/inbox", {
        method: "POST",
        body: JSON.stringify({ text: rawText, context, split_lines: splitLines }),
      });
      ta.value = "";
      ctxInput.value = "";
      if (res.count > 0) {
        showToast(`Saved ${res.count} item(s) to Quick Expense List.`);
      } else {
        showToast("Saved pinned message for AI.");
      }
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-edit-ai-message").addEventListener("click", () => {
    const cur = (state.data?.inbox_ai_message?.text) || "";
    const ctxInput = document.getElementById("inbox-context");
    ctxInput.value = cur;
    ctxInput.focus();
    showToast("Edit the message above (leave expenses blank) and click Save to List.");
  });

  document.getElementById("btn-clear-ai-message").addEventListener("click", async () => {
    const cur = (state.data?.inbox_ai_message?.text) || "";
    const ok = await confirmAction({
      eyebrow: "AI MESSAGE · DELETE",
      title: "Clear pinned AI message?",
      message: "This removes the pinned message for Antigravity from your pending Quick List.",
      details: [["Current Message", cur]],
      confirmLabel: "Clear Message",
    });
    if (!ok) return;
    try {
      await api("/api/inbox/message", { method: "DELETE" });
      showToast("Cleared pinned AI message.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-clear-inbox").addEventListener("click", async () => {
    const count = (state.data?.inbox || []).length;
    const ok = await confirmAction({
      eyebrow: "QUICK LIST · CLEAR ALL",
      title: "Clear entire Quick Expense List?",
      message: "All pending list items and any pinned AI message will be removed and logged to the audit trail.",
      details: [["Pending Items", `${count} item(s)`]],
      confirmLabel: "Clear All",
    });
    if (!ok) return;
    try {
      await api("/api/inbox", { method: "DELETE" });
      showToast("Quick Expense List cleared.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Modals & Sync triggers
  document.getElementById("btn-open-add-expense").addEventListener("click", () => openAddExpenseModal());
  document.getElementById("btn-open-add-expense-2").addEventListener("click", () => openAddExpenseModal());
  document.getElementById("btn-open-add-year").addEventListener("click", () => openYearModal());
  document.getElementById("btn-sidebar-add-year").addEventListener("click", () => { closeSidebar(); openYearModal(); });
  document.getElementById("btn-open-add-month").addEventListener("click", () => openMonthModal());
  document.getElementById("btn-sidebar-add-month").addEventListener("click", () => { closeSidebar(); openMonthModal(); });
  document.getElementById("btn-open-import-csv").addEventListener("click", () => openModal("modal-csv"));

  document.getElementById("btn-sync-startup").addEventListener("click", triggerSyncStartup);
  document.getElementById("btn-sync-update").addEventListener("click", openUpdateModal);

  document.getElementById("btn-export-csv").addEventListener("click", () => {
    const qs = new URLSearchParams();
    if (state.scopeYear) qs.set("year", state.scopeYear);
    if (state.scopeMonth) qs.set("month", state.scopeMonth);
    window.location.href = `/api/export/csv?${qs.toString()}`;
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });

  document.getElementById("exp-date").addEventListener("input", (e) => {
    document.getElementById("exp-day-preview").value = computeDayName(e.target.value);
  });

  // Expense Form Submit
  document.getElementById("form-expense").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("exp-id").value;
    const convertId = document.getElementById("exp-convert-inbox-id").value;
    const sym = state.data?.currency_symbol || "₱";
    const payload = {
      date: document.getElementById("exp-date").value,
      item: document.getElementById("exp-item").value,
      amount: document.getElementById("exp-amount").value,
      category: document.getElementById("exp-category").value,
      type_mode: document.getElementById("exp-type").value,
      payment_method: document.getElementById("exp-payment").value,
      notes: document.getElementById("exp-notes").value,
    };
    const ok = await confirmAction({
      eyebrow: id ? "EXPENSE · UPDATE" : convertId ? "QUICK LIST · CONVERT" : "EXPENSE · CREATE",
      title: id ? "Save changes to expense?" : convertId ? "Convert & save expense?" : "Add this expense?",
      message: convertId
        ? "This creates the structured expense below and removes the raw item from your Quick List."
        : id
          ? "The updated values will be saved and recorded in the audit log."
          : "This expense will be added to your ledger and recorded in the audit log.",
      details: [
        ["Date", `${payload.date} (${computeDayName(payload.date)})`],
        ["Item", payload.item],
        ["Amount", fmtMoney(payload.amount, sym)],
        ["Category", payload.category],
        ["Type / Mode", payload.type_mode],
        ["Payment", payload.payment_method],
        payload.notes ? ["Notes", payload.notes] : null,
      ],
      confirmLabel: id ? "Update Expense" : convertId ? "Convert & Save" : "Add Expense",
    });
    if (!ok) return;
    try {
      if (id) {
        await api(`/api/expenses/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("Expense updated.");
      } else if (convertId) {
        await api(`/api/inbox/${encodeURIComponent(convertId)}/convert`, { method: "POST", body: JSON.stringify(payload) });
        showToast("Converted list item into expense & removed from list.");
      } else {
        await api("/api/expenses", { method: "POST", body: JSON.stringify(payload) });
        showToast("Expense added.");
      }
      closeModal("modal-expense");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Year Form Submit
  document.getElementById("form-year").addEventListener("submit", async (e) => {
    e.preventDefault();
    const editYear = document.getElementById("year-edit-mode").value;
    const sym = state.data?.currency_symbol || "₱";
    const payload = {
      year: Number(document.getElementById("year-input").value),
      annual_budget: document.getElementById("year-budget-input").value || null,
      notes: document.getElementById("year-notes-input").value,
    };
    const ok = await confirmAction({
      eyebrow: editYear ? "YEAR SET · UPDATE" : "YEAR SET · CREATE",
      title: editYear ? `Update year ${editYear}?` : `Create year set ${payload.year}?`,
      message: "Confirm saving these annual period settings.",
      details: [
        ["Year", String(payload.year)],
        ["Annual Budget", payload.annual_budget !== null ? fmtMoney(payload.annual_budget, sym) : "None"],
        payload.notes ? ["Notes", payload.notes] : null,
      ],
      confirmLabel: editYear ? "Update Year" : "Create Year",
    });
    if (!ok) return;
    try {
      if (editYear) {
        await api(`/api/years/${encodeURIComponent(editYear)}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast(`Updated year ${editYear}.`);
      } else {
        await api("/api/years", { method: "POST", body: JSON.stringify(payload) });
        showToast(`Created year set ${payload.year}.`);
      }
      closeModal("modal-year");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Month Form Submit
  document.getElementById("form-month").addEventListener("submit", async (e) => {
    e.preventDefault();
    const editKey = document.getElementById("month-edit-key").value;
    const sym = state.data?.currency_symbol || "₱";
    const payload = {
      year: Number(document.getElementById("month-year-input").value),
      month: Number(document.getElementById("month-num-input").value),
      budget_limit: document.getElementById("month-budget-input").value || null,
      notes: document.getElementById("month-notes-input").value,
    };
    const monthKeyLabel = editKey || `${payload.year}-${String(payload.month).padStart(2, "0")}`;
    const ok = await confirmAction({
      eyebrow: editKey ? "MONTH SET · UPDATE" : "MONTH SET · CREATE",
      title: editKey ? `Update month ${monthKeyLabel}?` : `Create month set ${monthKeyLabel}?`,
      message: "Confirm saving these monthly period settings.",
      details: [
        ["Month", monthKeyLabel],
        ["Budget Limit", payload.budget_limit !== null ? fmtMoney(payload.budget_limit, sym) : "None"],
        payload.notes ? ["Notes", payload.notes] : null,
      ],
      confirmLabel: editKey ? "Update Month" : "Create Month",
    });
    if (!ok) return;
    try {
      if (editKey) {
        await api(`/api/months/${encodeURIComponent(editKey)}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast(`Updated month ${editKey}.`);
      } else {
        const res = await api("/api/months", { method: "POST", body: JSON.stringify(payload) });
        showToast(`Created month set ${res.month.label}.`);
      }
      closeModal("modal-month");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Inbox Edit Form Submit
  document.getElementById("form-inbox-edit").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("inbox-edit-id").value;
    const text = document.getElementById("inbox-edit-text").value;
    const context = document.getElementById("inbox-edit-context").value;
    const ok = await confirmAction({
      eyebrow: "QUICK LIST · UPDATE",
      title: "Update pending list item?",
      message: "Confirm saving the updated raw text and AI context.",
      details: [
        ["Text", text],
        context ? ["AI Context", context] : null,
      ],
      confirmLabel: "Save Changes",
    });
    if (!ok) return;
    try {
      await api(`/api/inbox/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify({ text, context }) });
      closeModal("modal-inbox-edit");
      showToast("Quick List item updated.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Git Update Form Submit
  document.getElementById("form-update").addEventListener("submit", async (e) => {
    e.preventDefault();
    const message = document.getElementById("update-commit-msg").value.trim();
    try {
      closeModal("modal-update");
      showToast("Syncing & pushing to GitHub…");
      const res = await api("/api/sync/update", { method: "POST", body: JSON.stringify({ message }) });
      showToast(res.message || "Update complete.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // CSV Import Form
  document.getElementById("csv-file-input").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    document.getElementById("csv-text-input").value = await file.text();
  });
  document.getElementById("form-csv").addEventListener("submit", async (e) => {
    e.preventDefault();
    const csv_text = document.getElementById("csv-text-input").value;
    if (!csv_text.trim()) return;
    const dataRows = Math.max(0, csv_text.trim().split(/\r?\n/).filter((l) => l.trim()).length - 1);
    const ok = await confirmAction({
      eyebrow: "LEDGER · BULK IMPORT",
      title: `Import ~${dataRows} CSV row(s)?`,
      message: "Duplicates already in your ledger will be skipped automatically.",
      details: [["Estimated Rows", `${dataRows} expense row(s)`]],
      confirmLabel: "Import CSV",
    });
    if (!ok) return;
    try {
      const res = await api("/api/import/csv", { method: "POST", body: JSON.stringify({ csv_text }) });
      closeModal("modal-csv");
      document.getElementById("csv-text-input").value = "";
      showToast(`Imported ${res.imported} expense(s) (skipped ${res.skipped}).`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Audit Filters
  document.getElementById("audit-search").addEventListener("input", (e) => {
    state.auditFilters.search = e.target.value.trim();
    refreshAudit();
  });
  document.getElementById("audit-action-filter").addEventListener("change", (e) => {
    state.auditFilters.action = e.target.value;
    refreshAudit();
  });

  // Delegated Click Actions
  document.body.addEventListener("click", async (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;

    try {
      if (btn.dataset.tileTab) {
        switchTab(btn.dataset.tileTab);
      } else if (btn.dataset.sidebarYear) {
        state.scopeYear = btn.dataset.sidebarYear;
        state.scopeMonth = "";
        state.filters.date = "";
        if (state.tab !== "expenses") switchTab("overview");
        else closeSidebar();
        await refreshAll();
      } else if (btn.dataset.sidebarMonth) {
        state.scopeMonth = btn.dataset.sidebarMonth;
        state.scopeYear = state.scopeMonth.slice(0, 4);
        state.filters.date = "";
        if (state.tab !== "expenses") switchTab("overview");
        else closeSidebar();
        await refreshAll();
      } else if (btn.dataset.editExp) {
        const exp = (state.data.expenses || []).find((x) => x.id === btn.dataset.editExp);
        if (exp) openAddExpenseModal(exp);
      } else if (btn.dataset.deleteExp) {
        const id = btn.dataset.deleteExp;
        const exp = (state.data.expenses || []).find((x) => x.id === id);
        const sym = state.data?.currency_symbol || "₱";
        const ok = await confirmAction({
          eyebrow: "EXPENSE · DELETE",
          title: "Delete this expense?",
          message: "It will be soft-deleted (restorable anytime from Undo or the Audit Log).",
          details: exp
            ? [
                ["Item", exp.item],
                ["Amount", fmtMoney(exp.amount, sym)],
                ["Date", `${exp.date} (${exp.day_of_week})`],
              ]
            : [["ID", id]],
          confirmLabel: "Delete Expense",
        });
        if (!ok) return;
        await api(`/api/expenses/${encodeURIComponent(id)}`, { method: "DELETE" });
        await refreshAll();
        showToast("Expense deleted.", "Undo", async () => {
          await api(`/api/expenses/${encodeURIComponent(id)}/restore`, { method: "POST" });
          showToast("Expense restored.");
          await refreshAll();
        });
      } else if (btn.dataset.editInbox) {
        const item = (state.data.inbox || []).find((x) => x.id === btn.dataset.editInbox);
        if (item) {
          document.getElementById("inbox-edit-id").value = item.id;
          document.getElementById("inbox-edit-text").value = item.text;
          document.getElementById("inbox-edit-context").value = item.context || "";
          openModal("modal-inbox-edit");
        }
      } else if (btn.dataset.deleteInbox) {
        const iid = btn.dataset.deleteInbox;
        const item = (state.data.inbox || []).find((x) => x.id === iid);
        const ok = await confirmAction({
          eyebrow: "QUICK LIST · DELETE",
          title: "Remove pending list item?",
          message: "This item will be removed from your Quick Expense List.",
          details: item ? [["Text", item.text], item.context ? ["AI Context", item.context] : null] : [["ID", iid]],
          confirmLabel: "Remove Item",
        });
        if (!ok) return;
        await api(`/api/inbox/${encodeURIComponent(iid)}`, { method: "DELETE" });
        showToast("Removed from Quick List.");
        await refreshAll();
      } else if (btn.dataset.convertInbox) {
        const item = (state.data.inbox || []).find((x) => x.id === btn.dataset.convertInbox);
        if (item) {
          const amtMatch = item.text.match(/\b(\d+(?:\.\d{1,2})?)\b/);
          openAddExpenseModal({
            convertInboxId: item.id,
            item: item.text,
            amount: amtMatch ? amtMatch[1] : "",
          });
        }
      } else if (btn.dataset.jumpYear) {
        state.scopeYear = btn.dataset.jumpYear;
        state.scopeMonth = "";
        state.filters.date = "";
        switchTab("overview");
        await refreshAll();
      } else if (btn.dataset.editYear) {
        const y = (state.data.years || []).find((x) => String(x.year) === btn.dataset.editYear);
        if (y) openYearModal(y);
      } else if (btn.dataset.deleteYear) {
        const yr = btn.dataset.deleteYear;
        const ok = await confirmAction({
          eyebrow: "YEAR SET · DELETE",
          title: `Delete year set ${yr}?`,
          message: "Only empty year sets with no active expenses can be deleted (restorable from Audit Log).",
          details: [["Year", yr]],
          confirmLabel: "Delete Year",
        });
        if (!ok) return;
        await api(`/api/years/${encodeURIComponent(yr)}`, { method: "DELETE" });
        showToast(`Deleted year ${yr}.`);
        await refreshAll();
      } else if (btn.dataset.jumpMonth) {
        state.scopeMonth = btn.dataset.jumpMonth;
        state.scopeYear = state.scopeMonth.slice(0, 4);
        state.filters.date = "";
        switchTab("overview");
        await refreshAll();
      } else if (btn.dataset.editMonth) {
        const m = (state.data.months || []).find((x) => x.key === btn.dataset.editMonth);
        if (m) openMonthModal(m);
      } else if (btn.dataset.deleteMonth) {
        const mk = btn.dataset.deleteMonth;
        const ok = await confirmAction({
          eyebrow: "MONTH SET · DELETE",
          title: `Delete month set ${mk}?`,
          message: "Only empty month sets with no active expenses can be deleted (restorable from Audit Log).",
          details: [["Month", mk]],
          confirmLabel: "Delete Month",
        });
        if (!ok) return;
        await api(`/api/months/${encodeURIComponent(mk)}`, { method: "DELETE" });
        showToast(`Deleted month ${mk}.`);
        await refreshAll();
      } else if (btn.dataset.removeMetaField) {
        const field = btn.dataset.removeMetaField;
        const val = btn.dataset.removeMetaVal;
        const ok = await confirmAction({
          eyebrow: "TAXONOMY · DELETE",
          title: `Remove '${val}'?`,
          message: "Existing expenses keeping this label will not be altered, only future dropdown suggestions.",
          details: [
            ["List", field.replace("_", " ")],
            ["Option", val],
          ],
          confirmLabel: "Remove Option",
        });
        if (!ok) return;
        await api("/api/metadata", {
          method: "DELETE",
          body: JSON.stringify({ field, value: val }),
        });
        showToast(`Removed '${val}'.`);
        await refreshAll();
      } else if (btn.dataset.restoreType) {
        const t = btn.dataset.restoreType;
        const id = btn.dataset.restoreId;
        const ok = await confirmAction({
          eyebrow: "AUDIT · RESTORE",
          title: `Restore deleted ${t}?`,
          message: "This reactivates the soft-deleted record in your ledger.",
          details: [
            ["Type", t],
            ["Target ID", id],
          ],
          confirmLabel: "Restore",
        });
        if (!ok) return;
        const ep = t === "year" ? `/api/years/${id}/restore` : t === "month" ? `/api/months/${id}/restore` : `/api/expenses/${id}/restore`;
        await api(ep, { method: "POST" });
        showToast(`Restored ${t} ${id}.`);
        await refreshAll();
      }
    } catch (err) {
      showToast(err.message);
    }
  });

  // Delegated Submit for Taxonomy Add Forms
  document.body.addEventListener("submit", async (e) => {
    const form = e.target.closest("form[data-add-meta-field]");
    if (!form) return;
    e.preventDefault();
    const input = form.querySelector("input");
    const val = input.value.trim();
    if (!val) return;
    const field = form.dataset.addMetaField;
    const ok = await confirmAction({
      eyebrow: "TAXONOMY · CREATE",
      title: `Add '${val}'?`,
      message: "This option will become available across your dashboard dropdowns.",
      details: [
        ["List", field.replace("_", " ")],
        ["New Option", val],
      ],
      confirmLabel: "Add Option",
    });
    if (!ok) return;
    try {
      await api("/api/metadata", {
        method: "POST",
        body: JSON.stringify({ field, value: val }),
      });
      input.value = "";
      showToast("Added custom option.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });
}

wireEvents();
refreshAll();
