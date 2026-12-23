"""Power BI-style zero-CDN executive BI frontend for Tomato Ads Intelligence.

Provides pure HTML/CSS/JS + custom interactive SVG charts with floating HTML
tooltips (zero external CDN dependencies) for:
  - GET /                    -> Executive BI Dashboard, Ads, Incrementality, W21,
                                Single-Restaurant Portal & AI Analyst
  - GET /budget-optimizer    -> Constrained Budget Allocation Simulator
  - GET /forecast-uncertainty -> Weekly Forecast & Uncertainty Explorer

All existing DOM IDs, API routes, filters, D-010 attributed/causal separation,
and single-restaurant isolation guarantees are strictly preserved.
"""

from __future__ import annotations

from typing import Final


def _esc_html(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


SHARED_BI_CSS: Final[str] = """
:root {
  --bi-bg: #e6ecf5;
  --bi-surface: #ffffff;
  --bi-surface-alt: #f4f7fb;
  --bi-header-tint: linear-gradient(180deg, #f8fafc 0%, #edf2f9 100%);
  --bi-border: #d5dfec;
  --bi-border-strong: #b8c7dc;
  --bi-text: #0f172a;
  --bi-text-secondary: #334155;
  --bi-muted: #5b6b82;
  --bi-accent: #1d4ed8;
  --bi-accent-bright: #2563eb;
  --bi-accent-hover: #1e3a8a;
  --bi-accent-soft: #eff6ff;
  --bi-accent-border: #bfdbfe;
  --bi-brand: #ea580c;
  --bi-brand-rose: #e11d48;
  --bi-good: #059669;
  --bi-good-soft: #ecfdf5;
  --bi-warn: #b45309;
  --bi-warn-soft: #fffbeb;
  --bi-danger: #be123c;
  --bi-danger-soft: #fff1f2;
  --bi-nav: #090f1d;
  --bi-nav-hover: #162238;
  --bi-nav-border: #1e293b;
  --bi-radius: 8px;
  --bi-radius-sm: 5px;
  --bi-shadow: 0 1px 3px rgba(15, 23, 42, 0.07), 0 2px 8px rgba(15, 23, 42, 0.04);
  --bi-shadow-hover: 0 8px 20px rgba(15, 23, 42, 0.11), 0 2px 6px rgba(29, 78, 216, 0.07);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  font-family: "Inter", "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
  margin: 0;
  background: radial-gradient(1300px 420px at 55% -90px, #f1f5ff 0%, var(--bi-bg) 72%);
  background-color: var(--bi-bg);
  color: var(--bi-text);
  font-size: 13px;
  line-height: 1.48;
  -webkit-font-smoothing: antialiased;
}
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, summary:focus-visible {
  outline: 2px solid var(--bi-accent-bright);
  outline-offset: 2px;
}
.bi-layout { display: flex; min-height: 100vh; }

/* Deep Obsidian-Navy Navigation Sidebar */
aside#sidebar {
  width: 238px;
  flex-shrink: 0;
  background: linear-gradient(180deg, #070c18 0%, #0f172a 60%, #111c33 100%);
  color: #cbd5e1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  border-right: 1px solid #1e293b;
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
  box-shadow: 3px 0 14px rgba(2, 6, 23, 0.18);
  z-index: 35;
}
.nav-brand {
  padding: 16px 15px 14px;
  background: rgba(255, 255, 255, 0.025);
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
  display: flex;
  align-items: center;
  gap: 11px;
}
.nav-logo {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: linear-gradient(135deg, #f97316 0%, #e11d48 100%);
  color: #fff;
  font-weight: 800;
  font-size: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  letter-spacing: -0.02em;
  box-shadow: 0 3px 10px rgba(225, 29, 72, 0.38);
}
.nav-brand-title { font-size: 13.5px; font-weight: 700; color: #ffffff; line-height: 1.2; letter-spacing: -0.01em; }
.nav-brand .sub { font-size: 10.5px; font-weight: 500; color: #94a3b8; margin-top: 2px; }
aside nav { padding: 10px 9px; }
.nav-section {
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.09em;
  color: #64748b;
  padding: 13px 10px 5px;
  display: block;
  font-weight: 700;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 11px;
  border-radius: var(--bi-radius-sm);
  color: #cbd5e1;
  font-size: 12.5px;
  font-weight: 500;
  margin: 2px 2px;
  text-decoration: none;
  border-left: 3px solid transparent;
  transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
}
.nav-item:hover { background: var(--bi-nav-hover); color: #ffffff; text-decoration: none; }
.nav-item.active {
  background: linear-gradient(90deg, rgba(37, 99, 235, 0.30) 0%, rgba(37, 99, 235, 0.06) 100%);
  color: #ffffff;
  border-left-color: #f97316;
  font-weight: 600;
}
.nav-footer {
  padding: 12px 12px 15px;
  font-size: 11px;
  color: #94a3b8;
  border-top: 1px solid rgba(148, 163, 184, 0.14);
  background: rgba(2, 6, 23, 0.3);
}
.nav-footer .nav-item {
  margin: 0 0 8px 0;
  background: linear-gradient(135deg, rgba(249, 115, 22, 0.18), rgba(225, 29, 72, 0.18));
  border: 1px solid rgba(249, 115, 22, 0.35);
  border-left-width: 1px;
  color: #fff7ed;
  justify-content: center;
  font-weight: 600;
}
.nav-footer .nav-item:hover {
  background: linear-gradient(135deg, #ea580c, #e11d48);
  border-color: transparent;
  color: #fff;
}
.nav-note { font-size: 10.5px; line-height: 1.4; color: #64748b; text-align: center; }

/* Distinct Separated Midnight-Indigo Top Command Header */
.bi-content { flex: 1; min-width: 0; display: flex; flex-direction: column; }
header.bi-topbar {
  background: linear-gradient(112deg, #0f172a 0%, #172554 58%, #1e1b4b 100%);
  color: #f8fafc;
  padding: 12px 24px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  border-bottom: 2px solid #2563eb;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.16);
  position: sticky;
  top: 0;
  z-index: 30;
}
.topbar-title { display: flex; align-items: center; gap: 11px; flex-wrap: wrap; }
.topbar-title h1 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
  letter-spacing: -0.015em;
}
.topbar-title .subtitle {
  font-size: 12px;
  color: #cbd5e1;
  padding-left: 11px;
  border-left: 1px solid rgba(148, 163, 184, 0.35);
}
.topbar-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.top-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  border-radius: var(--bi-radius-sm);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
  border: 1px solid rgba(148, 163, 184, 0.32);
  background: rgba(255, 255, 255, 0.08);
  color: #f1f5f9;
  transition: background 0.14s ease, border-color 0.14s ease, transform 0.1s ease;
}
.top-btn:hover { background: rgba(255, 255, 255, 0.17); border-color: rgba(255, 255, 255, 0.5); color: #ffffff; }
.top-btn.primary {
  background: linear-gradient(135deg, #ea580c 0%, #e11d48 100%);
  border-color: rgba(255, 255, 255, 0.22);
  color: #ffffff;
  box-shadow: 0 2px 8px rgba(225, 29, 72, 0.35);
}
.top-btn.primary:hover {
  background: linear-gradient(135deg, #c2410c 0%, #be123c 100%);
  color: #ffffff;
}

main.bi-main {
  max-width: 1440px;
  width: 100%;
  margin: 0 auto;
  padding: 16px 22px 36px;
}

/* Coverage Strip — Rich Tinted Slate-Indigo Sub-Banner */
.coverage-bar {
  background: linear-gradient(90deg, #1e293b 0%, #1e3a8a 100%);
  color: #e2e8f0;
  border: 1px solid #1e3a8a;
  border-radius: var(--bi-radius);
  padding: 8px 14px;
  font-size: 11.5px;
  margin-bottom: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.10);
}
.coverage-bar strong { color: #fbbf24; }
.coverage-bar code {
  background: rgba(255, 255, 255, 0.12);
  color: #f8fafc;
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 11px;
}

/* Slicer Ribbon (High-Contrast Command Filter Bar) */
.slicer-bar {
  background: var(--bi-surface);
  border: 1px solid #c7d4e5;
  border-left: 4px solid var(--bi-accent);
  border-radius: var(--bi-radius);
  padding: 9px 14px;
  margin-bottom: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  box-shadow: var(--bi-shadow);
}
.slicer-group { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.slicer-label { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: #334155; }
.view-tabs {
  display: inline-flex;
  background: #edf2f9;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 3px;
  gap: 3px;
  flex-wrap: wrap;
}
.view-tab {
  background: transparent;
  color: #475569;
  border: 0;
  border-radius: 4px;
  padding: 5px 11px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.14s ease, color 0.14s ease, box-shadow 0.14s ease;
}
.view-tab:hover { background: #dbe4f0; color: var(--bi-text); }
.view-tab.active {
  background: linear-gradient(135deg, #1d4ed8 0%, #2563eb 100%);
  color: #ffffff;
  box-shadow: 0 2px 5px rgba(29, 78, 216, 0.30);
}

/* KPI Grids & Separated Panel Cards */
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(178px, 1fr));
  gap: 11px;
  margin-bottom: 14px;
}
.two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
  gap: 14px;
  margin-bottom: 14px;
}
.card {
  background: var(--bi-surface);
  border: 1px solid var(--bi-border);
  border-radius: var(--bi-radius);
  padding: 15px 17px;
  box-shadow: var(--bi-shadow);
  margin-bottom: 14px;
}
.two-col .card, .grid .card { margin-bottom: 0; }

/* Distinct Separated Card Header Band */
.card-head {
  margin: -15px -17px 14px -17px;
  padding: 11px 17px 10px 20px;
  background: var(--bi-header-tint);
  border-bottom: 1px solid #d5dfec;
  border-radius: var(--bi-radius) var(--bi-radius) 0 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  position: relative;
}
.card-head::before {
  content: "";
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 4px;
  border-radius: 0 3px 3px 0;
  background: var(--bi-accent-bright);
}
#incrementalitySection .card:first-child .card-head::before { background: var(--bi-good); }
#week21Section .card-head::before { background: var(--bi-danger); }
#aiAnalystSection .card-head::before { background: #6366f1; }
#restaurantSection .card-head::before { background: var(--bi-brand); }
.card h3 { margin: 0; font-size: 13.5px; font-weight: 700; color: #0f172a; letter-spacing: -0.01em; }
.card-sub { font-size: 11.5px; color: var(--bi-muted); margin-top: 2px; }

/* Multi-Tonal KPI Tiles */
.kpi-tile {
  background: linear-gradient(180deg, #f5f9ff 0%, #ffffff 52%);
  border: 1px solid #cdd9ea;
  border-top: 3.5px solid var(--bi-accent-bright);
  border-radius: var(--bi-radius);
  padding: 12px 14px;
  box-shadow: var(--bi-shadow);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 98px;
  min-width: 0;
  overflow: hidden;
  transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
}
#restKpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.kpi-tile:hover {
  transform: translateY(-2px);
  box-shadow: var(--bi-shadow-hover);
  border-color: #93b4e0;
}
.kpi-tile.tone-good {
  background: linear-gradient(180deg, #ecfdf5 0%, #ffffff 56%);
  border-color: #bbf7d0;
  border-top-color: var(--bi-good);
}
.kpi-tile.tone-warn {
  background: linear-gradient(180deg, #fffbeb 0%, #ffffff 58%);
  border-color: #fde68a;
  border-top-color: #d97706;
}
.kpi-tile.tone-warn .val { color: #9a3412; }
.kpi-tile.tone-danger {
  background: linear-gradient(180deg, #fff1f2 0%, #ffffff 58%);
  border-color: #fecdd3;
  border-top-color: var(--bi-danger);
}
.kpi-tile.tone-slate {
  background: linear-gradient(180deg, #f1f5f9 0%, #ffffff 58%);
  border-color: #cbd5e1;
  border-top-color: #475569;
}
/* Featured Hero North-Star KPI Tile (Deep Emerald-Teal Contrast Card) */
.kpi-tile.tone-hero {
  background: linear-gradient(135deg, #064e3b 0%, #0f766e 100%);
  border: 1px solid #047857;
  border-top: 3.5px solid #34d399;
  color: #ffffff;
  box-shadow: 0 4px 14px rgba(5, 150, 105, 0.24);
}
.kpi-tile.tone-hero:hover {
  box-shadow: 0 8px 22px rgba(5, 150, 105, 0.34);
  border-color: #34d399;
}
.kpi-tile.tone-hero .label { color: #a7f3d0; }
.kpi-tile.tone-hero .val { color: #ffffff; }
.kpi-tile.tone-hero .sub-note { color: #d1fae5; }
.kpi-tile.tone-hero .kpi-info-btn {
  background: rgba(255, 255, 255, 0.14);
  border-color: rgba(255, 255, 255, 0.3);
  color: #ecfdf5;
}
.kpi-tile.tone-hero .kpi-info-btn:hover {
  background: rgba(255, 255, 255, 0.26);
  color: #ffffff;
}
.kpi-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.kpi-mid { display: flex; flex-direction: column; gap: 4px; margin-top: 5px; min-width: 0; }
.kpi-spark { width: 100%; height: 22px; overflow: hidden; }
.kpi-info-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  border: 1px solid var(--bi-border-strong);
  background: var(--bi-surface-alt);
  color: var(--bi-muted);
  font-size: 10px;
  font-weight: 700;
  padding: 0;
  flex-shrink: 0;
  cursor: help;
  transition: background 0.12s ease, color 0.12s ease, border-color 0.12s ease;
}
.kpi-info-btn:hover, .kpi-info-btn:focus-visible {
  background: var(--bi-accent-soft);
  color: var(--bi-accent);
  border-color: var(--bi-accent-border);
}
.label {
  font-size: 10px;
  color: var(--bi-muted);
  text-transform: uppercase;
  letter-spacing: 0.055em;
  font-weight: 700;
  display: block;
}
.val {
  font-size: 20px;
  font-weight: 700;
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
  color: var(--bi-text);
  line-height: 1.18;
  letter-spacing: -0.02em;
}
.sub-note { font-size: 11px; color: var(--bi-muted); margin-top: 5px; line-height: 1.38; }

/* Chart Legends & Expandable Methodology Drawers */
.chart-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  font-size: 11.5px;
  color: var(--bi-muted);
  margin: 0 0 8px 0;
  padding: 5px 10px;
  background: var(--bi-surface-alt);
  border: 1px solid var(--bi-border);
  border-radius: var(--bi-radius-sm);
}
.legend-item { display: inline-flex; align-items: center; gap: 6px; font-weight: 500; }
.legend-swatch { width: 10px; height: 10px; border-radius: 2px; display: inline-block; flex-shrink: 0; }
.legend-line { width: 16px; height: 2.5px; border-radius: 2px; display: inline-block; flex-shrink: 0; }

details.bi-details {
  margin-top: 10px;
  border: 1px solid var(--bi-border);
  border-radius: var(--bi-radius-sm);
  background: var(--bi-surface-alt);
  padding: 7px 11px;
  font-size: 12px;
  color: var(--bi-text-secondary);
}
details.bi-details summary {
  cursor: pointer;
  font-weight: 600;
  color: var(--bi-text);
  font-size: 11.5px;
  user-select: none;
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
details.bi-details summary::after {
  content: "+";
  font-weight: 700;
  color: var(--bi-muted);
  font-size: 13px;
}
details.bi-details[open] summary::after { content: "\2212"; }
details.bi-details .details-body {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--bi-border);
  line-height: 1.5;
}

/* Loading Skeletons */
.kpi-skeleton {
  background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%);
  background-size: 200% 100%;
  animation: biShimmer 1.3s ease-in-out infinite;
  border-radius: var(--bi-radius);
  height: 96px;
  border: 1px solid var(--bi-border);
}
@keyframes biShimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
.bi-fade-in { animation: biFadeIn 0.16s ease-out; }
@keyframes biFadeIn {
  from { opacity: 0.7; transform: translateY(2px); }
  to { opacity: 1; transform: translateY(0); }
}

/* Styled Select Chevron */
select {
  appearance: none;
  -webkit-appearance: none;
  padding-right: 28px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 20 20' fill='none'%3E%3Cpath d='M6 8l4 4 4-4' stroke='%2364748b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 9px center;
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.001ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.001ms !important;
    scroll-behavior: auto !important;
  }
}
.warn { color: var(--bi-warn); }
.good { color: var(--bi-good); }
.danger { color: var(--bi-danger); }

.badge {
  display: inline-block;
  padding: 2px 7px;
  border-radius: 3px;
  font-size: 10.5px;
  font-weight: 600;
  background: var(--bi-good-soft);
  color: var(--bi-good);
  margin-right: 5px;
}
.badge.blue { background: var(--bi-accent-soft); color: var(--bi-accent); }
.badge.warn { background: var(--bi-warn-soft); color: var(--bi-warn); }
.badge.danger { background: var(--bi-danger-soft); color: var(--bi-danger); }
.badge.neutral { background: #e2e8f0; color: var(--bi-text-secondary); }

/* Controls & Inputs */
.ask { display: flex; gap: 8px; margin: 8px 0; }
input[type=text], input[type=number], select {
  padding: 6px 10px;
  border: 1px solid var(--bi-border-strong);
  border-radius: var(--bi-radius-sm);
  font-size: 12.5px;
  background: #fff;
  color: var(--bi-text);
  font-family: inherit;
  transition: border-color 0.12s ease, box-shadow 0.12s ease;
}
input[type=text]:hover, input[type=number]:hover, select:hover { border-color: #94a3b8; }
input[type=text]:focus, input[type=number]:focus, select:focus {
  border-color: var(--bi-accent);
  box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.14);
  outline: none;
}
input[type=text] { flex: 1; }
button {
  background: var(--bi-accent);
  color: #fff;
  border: 0;
  border-radius: var(--bi-radius-sm);
  padding: 6px 13px;
  font-weight: 600;
  font-size: 12.5px;
  cursor: pointer;
  font-family: inherit;
  transition: background 0.12s ease, transform 0.08s ease;
}
button:hover { background: var(--bi-accent-hover); }
button:active { transform: translateY(0.5px); }
button.secondary { background: #1e3a8a; }
button.ghost { background: var(--bi-surface); color: var(--bi-text-secondary); border: 1px solid var(--bi-border-strong); }
button.ghost:hover { background: var(--bi-surface-alt); border-color: #94a3b8; color: var(--bi-text); }
button:disabled, input:disabled, select:disabled { opacity: 0.55; cursor: not-allowed; }
.pill {
  background: var(--bi-surface);
  color: var(--bi-text-secondary);
  border: 1px solid var(--bi-border-strong);
  border-radius: var(--bi-radius-sm);
  padding: 4px 9px;
  font-size: 11.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.12s ease, border-color 0.12s ease;
}
.pill:hover { background: var(--bi-accent-soft); border-color: var(--bi-accent-border); color: var(--bi-accent); }

.control-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(168px, 1fr));
  gap: 10px;
  margin-top: 8px;
}
.control-group { display: flex; flex-direction: column; gap: 3px; }
.control-label { font-size: 11px; color: var(--bi-muted); font-weight: 600; }

/* Tables with Separated Dark-Slate Headers, Zebra Contrast & Data Bars */
.table-scroll { max-height: 440px; overflow: auto; border: 1px solid #cbd5e1; border-radius: var(--bi-radius-sm); box-shadow: inset 0 1px 2px rgba(15, 23, 42, 0.03); }
table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 8px 11px; border-bottom: 1px solid #e2e8f0; white-space: nowrap; }
th {
  background: #1e293b;
  font-weight: 700;
  color: #e2e8f0;
  font-size: 10.5px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  position: sticky;
  top: 0;
  z-index: 2;
  border-bottom: 2px solid #0f172a;
}
th.sortable { cursor: pointer; user-select: none; transition: background 0.12s ease, color 0.12s ease; }
th.sortable:hover { color: #93c5fd; background: #0f172a; }
tr:nth-child(even) td { background: #f8fafc; }
tr:hover td { background: #eff6ff; }
tr.row-highlight td { background: #dbeafe; font-weight: 600; }
.num { text-align: right; }
.cell-bar-wrap { display: flex; align-items: center; justify-content: flex-end; gap: 8px; }
.cell-bar-track { width: 64px; height: 7px; background: #e2e8f0; border-radius: 4px; overflow: hidden; flex-shrink: 0; }
.cell-bar-fill { height: 100%; background: linear-gradient(90deg, #1d4ed8, #3b82f6); border-radius: 4px; }

/* Progress Bars */
.bar-row { display: flex; align-items: center; gap: 8px; margin: 5px 0; font-size: 12px; font-variant-numeric: tabular-nums; padding: 2px 4px; border-radius: 3px; transition: background 0.1s ease; }
.bar-row:hover { background: var(--bi-accent-soft); }
.bar-track { flex: 1; background: #e2e8f0; height: 8px; border-radius: 3px; overflow: hidden; }
.bar-fill { height: 100%; border-radius: 3px; background: var(--bi-accent); }

/* AI Analyst Chatbot Experience */
#aiAnalystSection .card-head {
  background: linear-gradient(118deg, #0f172a 0%, #1e1b4b 55%, #312e81 100%);
  border-bottom: 1px solid #312e81;
  color: #ffffff;
  padding: 13px 18px;
}
#aiAnalystSection .card-head::before { background: linear-gradient(180deg, #818cf8, #f97316); }
#aiAnalystSection .card-head h3 { color: #ffffff; font-size: 14.5px; display: flex; align-items: center; gap: 8px; }
#aiAnalystSection .card-head .card-sub { color: #c7d2fe; }
#aiAnalystSection #analystModeBadge {
  background: rgba(255, 255, 255, 0.12);
  color: #e0e7ff;
  border: 1px solid rgba(199, 210, 254, 0.28);
  padding: 4px 10px;
  border-radius: 999px;
}
.chat-head-left { display: flex; align-items: center; gap: 12px; }
.chat-bot-avatar {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: linear-gradient(135deg, #4f46e5 0%, #2563eb 60%, #06b6d4 100%);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 3px 10px rgba(79, 70, 229, 0.38);
  font-weight: 800;
  font-size: 12px;
}
.chat-bot-avatar.sm { width: 28px; height: 28px; border-radius: 8px; font-size: 11px; margin-top: 2px; }
.chat-user-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: linear-gradient(135deg, #0f172a, #334155);
  color: #f8fafc;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 700;
  margin-top: 2px;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.18);
}
.chat-online-dot {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 10.5px;
  font-weight: 600;
  color: #6ee7b7;
  background: rgba(16, 185, 129, 0.16);
  border: 1px solid rgba(110, 231, 183, 0.3);
  padding: 2px 8px;
  border-radius: 999px;
}
.chat-online-dot::before {
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #34d399;
  box-shadow: 0 0 6px #34d399;
}
.chat-shell {
  background: linear-gradient(180deg, #f1f5fb 0%, #f8fafc 100%);
  border: 1px solid #d5dfec;
  border-radius: 10px;
  padding: 14px 16px;
}
.chat-welcome {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 12px;
}
.chat-welcome-bubble {
  background: #ffffff;
  border: 1px solid #dbe4f0;
  border-radius: 4px 16px 16px 16px;
  padding: 10px 14px;
  font-size: 12.5px;
  color: #1e293b;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
  max-width: 840px;
  line-height: 1.5;
}
.chat-prompts-label {
  font-size: 10.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
  margin: 0 0 6px 38px;
}
.chat-prompts-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0 0 12px 38px;
  align-items: center;
}
.ask-quick-pill {
  border-radius: 999px !important;
  padding: 5px 12px !important;
  background: #ffffff !important;
  border: 1px solid #cbd5e1 !important;
  color: #1e293b !important;
  font-weight: 600 !important;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  transition: transform 0.12s ease, border-color 0.12s ease, background 0.12s ease !important;
}
.ask-quick-pill:hover {
  transform: translateY(-1px);
  background: #eff6ff !important;
  border-color: #60a5fa !important;
  color: #1d4ed8 !important;
}
.chat-composer {
  display: flex;
  align-items: center;
  gap: 8px;
  background: #ffffff;
  border: 1.5px solid #cbd5e1;
  border-radius: 999px;
  padding: 5px 6px 5px 16px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.chat-composer:focus-within {
  border-color: #4f46e5;
  box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.14), 0 3px 10px rgba(15, 23, 42, 0.06);
}
.chat-composer input[type=text] {
  border: 0 !important;
  background: transparent !important;
  padding: 6px 4px !important;
  font-size: 13px !important;
  box-shadow: none !important;
}
.chat-composer input[type=text]:focus { box-shadow: none !important; outline: none !important; }
.chat-send-btn {
  border-radius: 999px !important;
  padding: 7px 16px !important;
  background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%) !important;
  color: #ffffff !important;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  box-shadow: 0 2px 6px rgba(79, 70, 229, 0.28);
}
.chat-send-btn:hover { background: linear-gradient(135deg, #1d4ed8 0%, #4338ca 100%) !important; }

.ask-input-zone { background: transparent; border: 0; padding: 0; }
.ask-answer-zone {
  background: transparent;
  border: 0;
  border-top: 1px solid #dbe4f0;
  border-radius: 0;
  padding: 14px 0 2px 0;
  margin-top: 14px;
  display: none;
}
.conv-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  padding: 6px 12px;
  background: #e8eef7;
  border-radius: 8px;
  font-size: 11.5px;
  color: #334155;
}
.conv-exchange { margin-bottom: 16px; }
.chat-row-user {
  display: flex;
  justify-content: flex-end;
  align-items: flex-start;
  gap: 9px;
  margin-bottom: 10px;
}
.chat-bubble-user {
  background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
  color: #ffffff;
  border-radius: 16px 4px 16px 16px;
  padding: 9px 14px;
  max-width: 78%;
  font-size: 13px;
  line-height: 1.45;
  box-shadow: 0 3px 10px rgba(37, 99, 235, 0.22);
}
.chat-turn-tag {
  display: block;
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #c7d2fe;
  margin-bottom: 2px;
  font-weight: 700;
}
.chat-row-bot {
  display: flex;
  justify-content: flex-start;
  align-items: flex-start;
  gap: 10px;
}
.chat-bubble-bot {
  flex: 1;
  min-width: 0;
  background: #ffffff;
  border: 1px solid #d5dfec;
  border-radius: 4px 16px 16px 16px;
  padding: 12px 15px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
}
.followup-zone {
  background: #eef2ff;
  border: 1px solid #c7d2fe;
  border-radius: 12px;
  padding: 10px 12px;
  margin-top: 12px;
  display: none;
}
.typing-bubble {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  border-radius: 4px 16px 16px 16px;
  padding: 8px 14px;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
  color: #334155;
  font-size: 12.5px;
}
.typing-dots { display: inline-flex; gap: 3px; align-items: center; }
.typing-dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #4f46e5;
  display: inline-block;
  animation: chatBounce 1.2s infinite ease-in-out;
}
.typing-dots i:nth-child(2) { animation-delay: 0.16s; }
.typing-dots i:nth-child(3) { animation-delay: 0.32s; }
@keyframes chatBounce {
  0%, 80%, 100% { transform: scale(0.65); opacity: 0.45; }
  40% { transform: scale(1); opacity: 1; }
}
pre { background: #0f172a; color: #e2e8f0; padding: 11px; border-radius: var(--bi-radius-sm); overflow-x: auto; font-size: 11.5px; margin-top: 8px; }
details.sql-inspector { margin-top: 9px; border-top: 1px solid var(--bi-border); padding-top: 7px; font-size: 12px; color: var(--bi-text-secondary); }
details.sql-inspector summary { cursor: pointer; font-weight: 600; color: var(--bi-text); }

/* Status Bars */
.loading-bar { display: none; margin: 8px 0; padding: 8px 12px; border-radius: var(--bi-radius-sm); background: var(--bi-accent-soft); border: 1px solid var(--bi-accent-border); color: #1e3a8a; font-size: 12.5px; font-weight: 500; }
.error-bar { display: none; margin: 8px 0; padding: 8px 12px; border-radius: var(--bi-radius-sm); background: var(--bi-danger-soft); border: 1px solid #fecdd3; color: var(--bi-danger); font-size: 12.5px; font-weight: 500; }

/* Interactive SVG Charts & Floating Tooltip */
svg { overflow: visible; display: block; }
.svg-hit { cursor: pointer; transition: opacity 0.12s ease; }
.svg-hit:hover { opacity: 0.84; }
.bi-tooltip {
  position: fixed;
  z-index: 9999;
  pointer-events: none;
  display: none;
  max-width: 310px;
  background: #0f172a;
  color: #f8fafc;
  border: 1px solid #334155;
  border-radius: 5px;
  padding: 8px 11px;
  font-size: 12px;
  line-height: 1.45;
  box-shadow: 0 10px 25px rgba(15, 23, 42, 0.30);
  font-variant-numeric: tabular-nums;
}
.bi-tooltip .tt-title { font-weight: 700; color: #ffffff; margin-bottom: 4px; border-bottom: 1px solid #334155; padding-bottom: 3px; }
.bi-tooltip .tt-row { display: flex; justify-content: space-between; gap: 14px; }
.bi-tooltip .tt-k { color: #94a3b8; }
.bi-tooltip .tt-v { font-weight: 600; color: #f8fafc; }

.section-hidden { display: none !important; }

@media (max-width: 960px) {
  .bi-layout { flex-direction: column; }
  aside#sidebar { position: static; width: 100%; height: auto; border-right: 0; border-bottom: 1px solid #020617; }
  .two-col { grid-template-columns: 1fr; }
  #restKpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  main.bi-main { padding: 12px 12px 28px; }
}
"""


SHARED_TOOLTIP_JS: Final[str] = """
function biSparkline(vals, color) {
  const nums = (vals || []).map(Number).filter(Number.isFinite);
  if (nums.length < 2) return '';
  const w = 120, h = 22, min = Math.min(...nums), max = Math.max(...nums), span = (max - min) || 1;
  const coords = nums.map((v, i) => [((i / (nums.length - 1)) * (w - 4) + 2), (h - 3 - ((v - min) / span) * (h - 6))]);
  const pts = coords.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
  const areaPts = '2,' + (h - 2) + ' ' + pts + ' ' + (w - 2) + ',' + (h - 2);
  const stroke = color || '#2563eb';
  return '<div class="kpi-spark"><svg width="100%" height="' + h + '" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" aria-hidden="true">'
    + '<polygon fill="' + stroke + '" fill-opacity="0.14" points="' + areaPts + '"/>'
    + '<polyline fill="none" stroke="' + stroke + '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="' + pts + '"/></svg></div>';
}
(function(){
  if (typeof window === 'undefined' || typeof document === 'undefined' || typeof document.createElement !== 'function' || !document.body) return;
  let tip = document.getElementById('biTooltip');
  if (!tip) {
    tip = document.createElement('div');
    tip.id = 'biTooltip';
    tip.className = 'bi-tooltip';
    document.body.appendChild(tip);
  }
  function positionTip(e) {
    const pad = 14;
    const vw = window.innerWidth, vh = window.innerHeight;
    const rect = tip.getBoundingClientRect();
    let left = e.clientX + pad;
    let top = e.clientY + pad;
    if (left + rect.width > vw - 8) left = Math.max(8, e.clientX - rect.width - pad);
    if (top + rect.height > vh - 8) top = Math.max(8, e.clientY - rect.height - pad);
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  window.biTipShow = function(e, html) {
    tip.innerHTML = html;
    tip.style.display = 'block';
    positionTip(e);
  };
  window.biTipMove = function(e) {
    if (tip.style.display === 'block') positionTip(e);
  };
  window.biTipHide = function() {
    tip.style.display = 'none';
  };
  if (typeof document.addEventListener === 'function') {
    document.addEventListener('mouseover', function(e) {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (el) window.biTipShow(e, el.getAttribute('data-tip'));
    });
    document.addEventListener('mousemove', function(e) {
      if (tip.style.display === 'block') window.biTipMove(e);
    });
    document.addEventListener('mouseout', function(e) {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (el) window.biTipHide();
    });
    document.addEventListener('focusin', function(e) {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (el) {
        const r = el.getBoundingClientRect();
        window.biTipShow({ clientX: r.right, clientY: r.bottom }, el.getAttribute('data-tip'));
      }
    });
    document.addEventListener('focusout', function(e) {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (el) window.biTipHide();
    });
  }
})();
"""


def _render_sidebar(active: str, is_home: bool = False) -> str:
    def item(href: str, label: str, match: str) -> str:
        mark = " active" if active == match else ""
        return f'<a href="{_esc_html(href)}" class="nav-item{mark}">{_esc_html(label)}</a>'

    home_links = (
        '<a href="/" class="nav-item active" data-nav-view="all" onclick="setViewMode(\'all\');return false;">Executive Overview</a>'
        '<a href="#weeklyTrendSection" class="nav-item" data-nav-view="ads" onclick="setViewMode(\'ads\');return false;">Ads &amp; Cities</a>'
        '<a href="#incrementalitySection" class="nav-item" data-nav-view="causal" onclick="setViewMode(\'causal\');return false;">Incrementality &amp; W21</a>'
        '<a href="#restaurantSection" class="nav-item" data-nav-view="restaurant" onclick="setViewMode(\'restaurant\');return false;">Restaurant Portal</a>'
        '<a href="#aiAnalystSection" class="nav-item" data-nav-view="ai" onclick="setViewMode(\'ai\');return false;">AI Analyst (Semantic)</a>'
        if is_home
        else (
            item("/", "Executive Overview", "bi")
            + item("/#weeklyTrendSection", "Ads & Cities", "ads")
            + item("/#incrementalitySection", "Incrementality & W21", "causal")
            + item("/#restaurantSection", "Restaurant Portal", "restaurant")
            + item("/#aiAnalystSection", "AI Analyst (Semantic)", "ai")
        )
    )
    return (
        '<aside id="sidebar">'
        "<div>"
        '<div class="nav-brand">'
        '<div class="nav-logo">TA</div>'
        '<div><div class="nav-brand-title">Tomato Ads Intelligence</div>'
        '<div class="sub">Executive BI &amp; Causal Platform</div></div>'
        "</div>"
        "<nav>"
        '<span class="nav-section">Business Intelligence</span>'
        + home_links
        + '<span class="nav-section">Decision Intelligence</span>'
        + item("/budget-optimizer", "Budget Optimizer", "budget-optimizer")
        + item("/forecast-uncertainty", "Forecast & Uncertainty", "forecast-uncertainty")
        + "</nav>"
        "</div>"
        '<div class="nav-footer">'
        '<a href="/executive-readout.pdf" target="_blank" rel="noopener" class="nav-item">Executive Readout PDF</a>'
        '<div class="nav-note">Tomato Boost Analytics &bull; 6 Apr &ndash; 4 Oct 2026</div>'
        "</div>"
        "</aside>"
    )


def render_main_dashboard_html() -> str:
    """Render the redesigned Power BI-style main dashboard (GET /)."""
    sidebar = _render_sidebar(active="bi", is_home=True)
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Tomato Ads Intelligence — Executive BI</title>
  <style>__SHARED_BI_CSS__</style>
</head>
<body>
  <div class="bi-layout">
    __SIDEBAR__
    <div class="bi-content">
      <header class="bi-topbar">
        <div class="topbar-title">
          <h1>Executive Overview</h1>
          <span class="subtitle">Boost Incrementality, Ads Performance &amp; Diagnostic Platform</span>
        </div>
        <div id="hdrLinks" class="topbar-actions">
          <a href="/budget-optimizer" class="top-btn">Budget Optimizer</a>
          <a href="/forecast-uncertainty" class="top-btn">Forecast &amp; Uncertainty</a>
          <a href="/executive-readout.pdf" aria-label="Open two-page Executive Readout PDF" target="_blank" rel="noopener" class="top-btn primary">Executive Readout PDF</a>
        </div>
      </header>
      <main class="bi-main">
        <div id="datasetRangeBar" class="coverage-bar">
          <span><strong>Observation Window:</strong> 6 Apr &ndash; 4 Oct 2026 (<code>2026-04-06</code> to <code>2026-10-04</code>) &bull; 26 Project Weeks &bull; 9 Cities &bull; 1,080 Restaurants</span>
          <span>Wave 1 Rollout: 1 Jun 2026 (W9) &bull; Wave 2 Rollout: 27 Jul 2026 (W17)</span>
        </div>

        <div class="slicer-bar" role="region" aria-label="Dashboard slicers">
          <div class="slicer-group">
            <span class="slicer-label">Workspace</span>
            <div class="view-tabs" id="viewTabs">
              <button type="button" class="view-tab active" data-view="all" onclick="setViewMode('all')">All Overview</button>
              <button type="button" class="view-tab" data-view="ads" onclick="setViewMode('ads')">Ads &amp; Cities</button>
              <button type="button" class="view-tab" data-view="causal" onclick="setViewMode('causal')">Incrementality &amp; W21</button>
              <button type="button" class="view-tab" data-view="restaurant" onclick="setViewMode('restaurant')">Restaurant Portal</button>
              <button type="button" class="view-tab" data-view="ai" onclick="setViewMode('ai')">AI Analyst</button>
            </div>
          </div>
          <div class="slicer-group">
            <span class="slicer-label">Period</span>
            <select id="waveSlicer" onchange="renderWeeklyTrends()">
              <option value="all">All Weeks (W1&ndash;W26)</option>
              <option value="pre">Pre-Boost (W1&ndash;W8)</option>
              <option value="wave1">Wave 1 Rollout (W9&ndash;W16)</option>
              <option value="wave2">Full 9-City Rollout (W17&ndash;W26)</option>
            </select>
            <span class="slicer-label">City Focus</span>
            <select id="globalCitySlicer" onchange="renderCityTable(); renderBudgetPanel(cachedAdsData && cachedAdsData.budget_utilization);">
              <option value="">All 9 Cities</option>
            </select>
          </div>
        </div>

        <div class="grid" id="kpis">
          <div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div>
        </div>

        <div id="aiAnalystSection" class="card" data-group="ai" style="margin-bottom:16px;">
          <div class="card-head">
            <div class="chat-head-left">
              <div class="chat-bot-avatar" aria-hidden="true">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3L12 3z"/></svg>
              </div>
              <div>
                <h3>AI Analyst — Read-Only Semantic Analytics <span class="chat-online-dot">Assistant Online</span></h3>
                <div class="card-sub">Conversational BI assistant — answers with verified numbers, interactive charts, and executable SQL.</div>
              </div>
            </div>
            <span id="analystModeBadge" class="badge neutral">Mode: Semantic Analytics</span>
          </div>
          <div class="chat-shell">
            <div class="ask-input-zone">
              <div class="chat-welcome">
                <div class="chat-bot-avatar sm" aria-hidden="true">AI</div>
                <div class="chat-welcome-bubble">
                  <strong>Hello! I&#39;m your Tomato Boost AI Analyst.</strong> Ask me about city CTR, causal incremental ROAS (CS-DiD), Kolkata&#39;s Week-21 anomaly, or campaign AOV — or click a suggested prompt below to start chatting.
                </div>
              </div>
              <div class="chat-prompts-label">Suggested Prompts</div>
              <div class="chat-prompts-row">
                <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Show CTR by city')">&#10024; CTR by city</button>
                <button class="pill ask-quick-pill" type="button" onclick="quickAsk('What is the causal incremental ROAS of Boost?')">&#128200; Causal iROAS (CS-DiD)</button>
                <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Why did Kolkata GMV drop in week 21?')">&#128269; Kolkata Week-21 Root Cause</button>
                <button class="pill ask-quick-pill" type="button" onclick="quickAsk('What was Boost restaurant AOV before versus after launch?')">&#127860; Q9 Boost Pre/Post AOV</button>
                <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Show cost per click by city')">&#128176; CPC by city</button>
                <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Show GMV by week')">&#128202; Weekly GMV</button>
                <button id="clearConvTopBtn" class="pill" type="button" onclick="clearConversation()" style="display:none;background:#fff1f2;color:#be123c;border-color:#fecdd3;border-radius:999px;">Reset chat</button>
              </div>
              <div class="chat-composer">
                <input id="q" type="text" maxlength="1000" onkeydown="if(event.key==='Enter')ask()" placeholder="Message Tomato AI Analyst… (e.g. Show CTR by city, What is the incremental ROAS?)" />
                <button id="askSubmitBtn" class="chat-send-btn" type="button" onclick="ask()">
                  <span>Ask</span>
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
                </button>
              </div>
            </div>
            <div id="askLoading" class="loading-bar" role="status" aria-live="polite" style="background:transparent;border:0;padding:8px 0 0 0;">
              <div style="display:flex;align-items:center;gap:10px;">
                <div class="chat-bot-avatar sm" aria-hidden="true">AI</div>
                <div class="typing-bubble"><span class="typing-dots"><i></i><i></i><i></i></span><span>Querying governed semantic layer &amp; validating read-only SQL…</span></div>
              </div>
            </div>
            <div id="askError" class="error-bar" role="alert"></div>
            <div id="ansPanel" class="ask-answer-zone">
              <div class="conv-header">
                <span id="convContextInfo"><strong>Live Chat Session</strong> (in-memory only &bull; cleared on refresh &bull; up to 4 recent turns used as context)</span>
                <button id="clearConvBtn" class="pill" type="button" onclick="clearConversation()" style="background:#fff1f2;color:#be123c;border-color:#fecdd3;font-weight:600;border-radius:999px;">Clear conversation</button>
              </div>
              <div id="conversationThread">
                <div id="ansProvenance" style="margin-bottom:6px;"></div>
                <div id="ans" style="font-size:14px;line-height:1.5;"></div>
                <div id="ansCaveats" style="font-size:12px;color:#4b5563;margin-top:6px;"></div>
                <div id="askChart" style="display:none;margin-top:12px;"></div>
                <div id="askTblWrap" style="display:none;margin-top:12px;overflow-x:auto;"><table id="askTbl"></table></div>
                <details id="sqlDetails" class="sql-inspector" style="display:none;" open>
                  <summary>Validated Read-Only SQL &amp; Methodology Provenance</summary>
                  <div id="sqlMeta" style="font-size:11.5px;color:#605e5c;margin-top:5px;"></div>
                  <pre id="sqlbox" style="display:none;"></pre>
                </details>
              </div>
              <div id="followUpZone" class="followup-zone">
                <div class="label" style="margin:0 0 6px 8px;color:#3730a3;">Reply in Thread (retains context from up to 4 recent turns)</div>
                <div class="chat-composer">
                  <input id="followUpInput" type="text" maxlength="1000" onkeydown="if(event.key==='Enter')askFollowUp()" placeholder="Send a follow-up message… (e.g. And what about week 21?, Compare with Mumbai)" />
                  <button id="followUpBtn" type="button" onclick="askFollowUp()" class="chat-send-btn">
                    <span>Send</span>
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div id="weeklyTrendSection" class="card" data-group="ads" style="margin-bottom:16px;">
          <div class="card-head">
            <div>
              <h3>Ads Team — Weekly Performance Trends (Weeks 1–26)</h3>
              <div class="card-sub">Interactive combo view: weekly bars + 3-week moving average line. Hover any week for full GMV, orders, spend, CTR, and ROAS details.</div>
            </div>
            <select id="trendMetric" onchange="renderWeeklyTrends()">
              <option value="gmv">Delivered GMV (INR)</option>
              <option value="ad_spend">Boost Ad Spend (INR)</option>
              <option value="ctr">CTR (Served %)</option>
              <option value="attributed_roas">Attributed ROAS (x)</option>
            </select>
          </div>
          <div id="weeklyTrendChart"></div>
        </div>

        <div id="incrementalitySection" class="two-col" data-group="causal">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>Attributed ROAS vs. Causal Incremental ROAS (95% CIs)</h3>
                <div class="card-sub">Strict D-010 separation: descriptive 24h last-click attribution vs. Callaway–Sant'Anna DiD causal impact.</div>
              </div>
              <span class="badge warn">D-010 Separation</span>
            </div>
            <div id="roasComparePanel"></div>
          </div>
          <div class="card">
            <div class="card-head">
              <div>
                <h3>Campaign Budget Utilization (411 Campaigns)</h3>
                <div class="card-sub">In-flight spend vs. scheduled flight budget across objectives and cities.</div>
              </div>
              <span class="badge blue">36.3% Utilized</span>
            </div>
            <div id="budgetPanel"></div>
          </div>
        </div>

        <div id="week21Section" class="card" data-group="causal" style="margin-bottom:16px;">
          <div class="card-head">
            <div>
              <h3>Kolkata Week-21 GMV Incident Summary (M4 Root-Cause Audit)</h3>
              <div class="card-sub">Exact LMDI multiplicative decomposition and segment isolation (24–30 Aug 2026).</div>
            </div>
            <span class="badge danger">−20.74% WoW Anomaly</span>
          </div>
          <div id="week21Panel"></div>
        </div>

        <div id="cityPerfSection" class="card" data-group="ads" style="margin-bottom:16px;">
          <div class="card-head">
            <div>
              <h3>Ads Team — Performance by City</h3>
              <div class="card-sub">Click any column header to sort. Attributed ROAS is descriptive (24h last-click) and distinct from portfolio causal iROAS.</div>
            </div>
            <span id="cityCountBadge" class="badge neutral">9 Cities</span>
          </div>
          <div class="table-scroll"><table id="cityTbl"></table></div>
        </div>

        <div id="restaurantSection" class="card" data-group="restaurant">
          <div class="card-head">
            <div>
              <h3>Restaurant-Facing Dashboard — Single-Restaurant View</h3>
              <div class="card-sub"><strong>Scope Note:</strong> All queries below are scoped strictly to the selected restaurant (no peer listings or cross-restaurant metrics exposed). Demonstration-level selector for login-free review — not authenticated production access control.</div>
            </div>
            <span class="badge blue">Single-Restaurant Isolation</span>
          </div>
          <div class="ask" style="flex-wrap:wrap;">
            <select id="restCityFilter" onchange="filterRestaurantOptions()">
              <option value="">All Cities</option>
            </select>
            <select id="restSelect" onchange="loadSingleRestaurant()" style="flex:1;min-width:260px;"></select>
          </div>
          <div id="restMeta" style="font-size:13px;color:#201f1e;background:#faf9f8;border:1px solid #e1dfdd;border-radius:4px;padding:8px 11px;margin:8px 0 12px;"></div>
          <div class="grid" id="restKpis"></div>
          <div id="restWeeklyChart" style="margin-top:12px;"></div>
        </div>
      </main>
    </div>
  </div>
  <script>
__SHARED_TOOLTIP_JS__
    let allRestOptions = [];
    let cachedAdsData = null;
    let citySort = { col: 'spend', asc: false };
    const MAX_HISTORY_TURNS = 4;
    const MAX_HISTORY_CHARS = 350;
    const MAX_QUESTION_CHARS = 1000;
    let conversationExchanges = [];
    let isAskPending = false;

    function esc(s) { return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
    function escAttr(s) { return esc(s).replace(/\\n/g, ' '); }
    function fmtPct(v) { return v === null || v === undefined ? 'N/A' : (v * 100).toFixed(2) + '%'; }
    function fmtRoas(v) { return v === null || v === undefined ? 'N/A' : v.toFixed(2) + 'x'; }
    function fmtInrShort(v) {
      const a = Math.abs(v);
      const sign = v < 0 ? '−' : '';
      if (a >= 1e7) return sign + '₹' + (a / 1e6).toFixed(2) + 'M';
      if (a >= 1e6) return sign + '₹' + (a / 1e6).toFixed(2) + 'M';
      if (a >= 1e3) return sign + '₹' + Math.round(a / 1e3) + 'K';
      return sign + '₹' + Math.round(a);
    }

    function setViewMode(mode) {
      document.querySelectorAll('#viewTabs .view-tab').forEach(b => b.classList.toggle('active', b.dataset.view === mode));
      document.querySelectorAll('aside#sidebar [data-nav-view]').forEach(a => a.classList.toggle('active', a.dataset.navView === mode));
      document.querySelectorAll('[data-group]').forEach(el => {
        if (mode === 'all' || el.dataset.group === mode) {
          el.classList.remove('section-hidden');
          el.classList.add('bi-fade-in');
        } else {
          el.classList.add('section-hidden');
        }
      });
    }

    function renderSvgBars(items, fmtVal, color) {
      if (!items.length) return '';
      const maxV = Math.max(...items.map(d => Math.abs(d.value)), 1e-9);
      const rowH = 28, w = 740, lblW = 165, barMaxW = 430;
      const h = items.length * rowH + 16;
      const bars = items.map((d, idx) => {
        const y = 10 + idx * rowH;
        const bw = Math.max(3, (Math.abs(d.value) / maxV) * barMaxW);
        const fill = d.color || color || '#0078d4';
        const tip = `<div class="tt-title">${esc(d.label)}</div><div class="tt-row"><span class="tt-k">Value</span><span class="tt-v">${esc(fmtVal(d.value))}</span></div>`;
        return `<g class="svg-hit" data-tip="${escAttr(tip)}">` +
               `<text x="${lblW - 10}" y="${y + 15}" text-anchor="end" font-size="11.5" fill="#323130">${esc(d.label)}</text>` +
               `<rect x="${lblW}" y="${y + 4}" width="${barMaxW}" height="15" rx="3" fill="#f3f2f1" />` +
               `<rect x="${lblW}" y="${y + 4}" width="${bw.toFixed(1)}" height="15" rx="3" fill="${fill}" />` +
               `<text x="${lblW + bw + 8}" y="${y + 15}" font-size="11.5" font-weight="600" fill="#201f1e">${esc(fmtVal(d.value))}</text></g>`;
      }).join('');
      return `<svg role="img" aria-label="Result chart" viewBox="0 0 ${w} ${h}" style="width:100%;max-width:${w}px;height:auto;background:#ffffff;border:1px solid #e1dfdd;border-radius:4px;padding:6px;">${bars}</svg>`;
    }

    function renderWeeklyTrends() {
      if (!cachedAdsData || !cachedAdsData.weekly_trends) return;
      const metric = document.getElementById('trendMetric').value;
      const wave = document.getElementById('waveSlicer') ? document.getElementById('waveSlicer').value : 'all';
      let series = cachedAdsData.weekly_trends;
      if (wave === 'pre') series = series.filter(r => r.week_num <= 8);
      else if (wave === 'wave1') series = series.filter(r => r.week_num >= 9 && r.week_num <= 16);
      else if (wave === 'wave2') series = series.filter(r => r.week_num >= 17);
      if (!series.length) return;

      const vals = series.map(r => Number(r[metric] || 0));
      const maxV = Math.max(...vals, 1e-9);
      const w = 980, h = 250, padL = 74, padR = 24, padT = 34, padB = 38;
      const plotW = w - padL - padR, plotH = h - padT - padB;
      const stepX = plotW / series.length;
      const bw = Math.min(34, Math.max(11, stepX - 8));
      const fmt = v => metric === 'ctr' ? (v * 100).toFixed(2) + '%'
                    : metric === 'attributed_roas' ? v.toFixed(2) + 'x'
                    : fmtInrShort(v);

      const grid = [0, 0.25, 0.5, 0.75, 1.0].map(frac => {
        const gy = padT + plotH * (1 - frac);
        const gv = maxV * frac;
        return `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${w - padR}" y2="${gy.toFixed(1)}" stroke="${frac === 0 ? '#c8c6c4' : '#edebe9'}" stroke-dasharray="${frac === 0 ? '0' : '3,3'}" stroke-width="1"/>` +
               `<text x="${padL - 8}" y="${(gy + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#605e5c">${esc(fmt(gv))}</text>`;
      }).join('');

      let markers = '';
      const maPts = [];
      const rects = series.map((r, i) => {
        const v = Number(r[metric] || 0);
        const bh = (v / maxV) * plotH;
        const cx = padL + i * stepX + stepX / 2;
        const x = cx - bw / 2;
        const y = padT + (plotH - bh);
        const win = vals.slice(Math.max(0, i - 2), i + 1);
        const ma = win.reduce((a, b) => a + b, 0) / win.length;
        maPts.push(cx.toFixed(1) + ',' + (padT + plotH - (ma / maxV) * plotH).toFixed(1));

        if (r.week_num === 9 || r.week_num === 17 || r.week_num === 21) {
          const mCol = r.week_num === 21 ? '#a4262c' : '#0078d4';
          const mLbl = r.week_num === 9 ? 'Wave 1' : (r.week_num === 17 ? 'Wave 2' : 'W21 Incident');
          markers += `<line x1="${cx.toFixed(1)}" y1="${padT - 6}" x2="${cx.toFixed(1)}" y2="${padT + plotH}" stroke="${mCol}" stroke-dasharray="3,3" stroke-width="1.2" opacity="0.7"/>` +
                     `<text x="${cx.toFixed(1)}" y="${padT - 10}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${mCol}">${mLbl}</text>`;
        }
        const fill = r.week_num === 21 ? 'url(#gradDanger)' : (r.week_num >= 17 ? 'url(#gradFull)' : (r.week_num >= 9 ? 'url(#gradWave1)' : 'url(#gradPre)'));
        const tip = `<div class="tt-title">Week ${r.week_num} (${esc(r.week_start)} to ${esc(r.week_end)})</div>` +
                    `<div class="tt-row"><span class="tt-k">Delivered GMV</span><span class="tt-v">₹${Number(r.gmv||0).toLocaleString()}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">Delivered Orders</span><span class="tt-v">${Number(r.delivered_orders||0).toLocaleString()}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">Ad Spend</span><span class="tt-v">₹${Number(r.ad_spend||0).toLocaleString()}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">CTR (Served)</span><span class="tt-v">${r.ctr != null ? (r.ctr*100).toFixed(2)+'%' : 'N/A'}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">Attributed ROAS</span><span class="tt-v">${r.attributed_roas != null ? Number(r.attributed_roas).toFixed(2)+'x' : 'N/A'}</span></div>`;
        return `<g class="svg-hit" data-tip="${escAttr(tip)}">` +
               `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(2, bh).toFixed(1)}" rx="2.5" fill="${fill}"/>` +
               `<text x="${cx.toFixed(1)}" y="${h - 14}" text-anchor="middle" font-size="10" fill="#605e5c">W${r.week_num}</text></g>`;
      }).join('');
      const maLine = maPts.length > 1 ? `<polyline fill="none" stroke="#0f172a" stroke-width="2" stroke-linejoin="round" points="${maPts.join(' ')}"/>` : '';
      const legendHtml =
        `<div class="chart-legend">` +
        `<span class="legend-item"><strong>Peak:</strong> ${esc(fmt(maxV))}</span>` +
        `<span class="legend-item"><span class="legend-swatch" style="background:#94a3b8;"></span>Pre-Boost (W1–W8)</span>` +
        `<span class="legend-item"><span class="legend-swatch" style="background:#0284c7;"></span>Wave 1 (W9–W16)</span>` +
        `<span class="legend-item"><span class="legend-swatch" style="background:#1d4ed8;"></span>Full Rollout (W17–W26)</span>` +
        `<span class="legend-item"><span class="legend-swatch" style="background:#e11d48;"></span>W21 Kolkata Incident</span>` +
        `<span class="legend-item"><span class="legend-line" style="background:#0f172a;"></span>3-Week Moving Avg</span>` +
        `</div>`;
      const defs =
        `<defs>` +
        `<linearGradient id="gradPre" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#94a3b8"/><stop offset="100%" stop-color="#cbd5e1"/></linearGradient>` +
        `<linearGradient id="gradWave1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#38bdf8"/><stop offset="100%" stop-color="#0284c7"/></linearGradient>` +
        `<linearGradient id="gradFull" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#2563eb"/><stop offset="100%" stop-color="#1e40af"/></linearGradient>` +
        `<linearGradient id="gradDanger" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#f43f5e"/><stop offset="100%" stop-color="#9f1239"/></linearGradient>` +
        `</defs>`;
      document.getElementById('weeklyTrendChart').innerHTML =
        legendHtml +
        `<svg role="img" aria-label="Weekly performance trend" viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;padding:4px 0;">` +
        defs + grid + markers + rects + maLine + `</svg>`;
    }

    function renderRoasComparison(rc) {
      if (!rc) return;
      const attr = rc.attributed, caus = rc.causal_incremental;
      const ciR = caus.ci_95_restaurant_clustered, ciC = caus.ci_95_city_clustered;
      const maxX = 3.6, w = 540, barW = 345, x0 = 158;
      const sx = v => x0 + (v / maxX) * barW;
      const attrTip = `<div class="tt-title">Attributed ROAS (Descriptive)</div>` +
                      `<div class="tt-row"><span class="tt-k">Value</span><span class="tt-v">${attr.value.toFixed(2)}x</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Attributed GMV</span><span class="tt-v">₹${Math.round(attr.numerator_inr).toLocaleString()}</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Ad Spend</span><span class="tt-v">₹${Math.round(attr.denominator_inr).toLocaleString()}</span></div>`;
      const causTip = `<div class="tt-title">Causal Incremental ROAS (CS-DiD)</div>` +
                      `<div class="tt-row"><span class="tt-k">Point Estimate</span><span class="tt-v">${caus.value.toFixed(2)}x</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Primary 95% CI (Rest)</span><span class="tt-v">[${ciR[0].toFixed(2)}x, ${ciR[1].toFixed(2)}x]</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Sensitivity 95% CI (City)</span><span class="tt-v">[${ciC[0].toFixed(2)}x, ${ciC[1].toFixed(2)}x]</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Incremental GMV</span><span class="tt-v">₹${Math.round(caus.numerator_inr).toLocaleString()}</span></div>`;
      const ticks = [0, 1.0, 2.0, 3.0].map(t =>
        `<line x1="${sx(t)}" y1="22" x2="${sx(t)}" y2="112" stroke="${t===1.0 ? '#605e5c' : '#edebe9'}" stroke-dasharray="${t===1.0 ? '4,3' : '0'}" stroke-width="${t===1.0 ? '1.5' : '1'}"/>` +
        `<text x="${sx(t)}" y="126" text-anchor="middle" font-size="10" fill="#605e5c">${t.toFixed(1)}x</text>`
      ).join('');
      const svg =
        `<svg role="img" aria-label="Attributed vs Causal iROAS with 95% CI" viewBox="0 0 ${w} 138" style="width:100%;height:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;">` +
        `<defs>` +
        `<linearGradient id="gradAttr" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#f59e0b"/><stop offset="100%" stop-color="#b45309"/></linearGradient>` +
        `<linearGradient id="gradCaus" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#10b981"/><stop offset="100%" stop-color="#047857"/></linearGradient>` +
        `</defs>` +
        ticks +
        `<text x="${sx(1.0)}" y="15" text-anchor="middle" font-size="10" font-weight="700" fill="#475569">1.0x Break-even</text>` +
        `<g class="svg-hit" data-tip="${escAttr(attrTip)}">` +
        `<text x="${x0 - 10}" y="48" text-anchor="end" font-size="11.5" font-weight="600" fill="#1e293b">Attributed (Sales)</text>` +
        `<rect x="${x0}" y="33" width="${(attr.value/maxX)*barW}" height="22" rx="4" fill="url(#gradAttr)"/>` +
        `<text x="${sx(attr.value) + 7}" y="48" font-size="12" font-weight="700" fill="#9a3412">${attr.value.toFixed(2)}x</text></g>` +
        `<g class="svg-hit" data-tip="${escAttr(causTip)}">` +
        `<text x="${x0 - 10}" y="92" text-anchor="end" font-size="11.5" font-weight="600" fill="#1e293b">Causal iROAS (DiD)</text>` +
        `<rect x="${x0}" y="77" width="${(caus.value/maxX)*barW}" height="22" rx="4" fill="url(#gradCaus)"/>` +
        `<line x1="${sx(ciR[0])}" y1="88" x2="${sx(ciR[1])}" y2="88" stroke="#064e3b" stroke-width="2.5"/>` +
        `<line x1="${sx(ciR[0])}" y1="81" x2="${sx(ciR[0])}" y2="95" stroke="#064e3b" stroke-width="2.5"/>` +
        `<line x1="${sx(ciR[1])}" y1="81" x2="${sx(ciR[1])}" y2="95" stroke="#064e3b" stroke-width="2.5"/>` +
        `<text x="${sx(ciR[1]) + 8}" y="92" font-size="11" font-weight="700" fill="#047857">${caus.value.toFixed(2)}x (CI ${ciR[0].toFixed(2)}–${ciR[1].toFixed(2)}x)</text></g>` +
        `</svg>`;
      document.getElementById('roasComparePanel').innerHTML =
        svg +
        `<div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:4px;">` +
        `<span class="badge">Pre-trends Wald p = ${caus.pretrend_gmv_p_value}</span>` +
        `<span class="badge">Placebo (-6w) p = ${caus.placebo_gmv_p_value}</span>` +
        `<span class="badge warn">${caus.overstatement_ratio.toFixed(2)}× Attribution Overstatement</span></div>` +
        `<details class="bi-details"><summary>Causal Inference &amp; Confidence Interval Methodology</summary><div class="details-body">` +
        `<strong>Primary Inference (D-016):</strong> Restaurant-clustered 95% CI <strong>[${ciR[0].toFixed(2)}x, ${ciR[1].toFixed(2)}x]</strong> (N = 1,080 restaurants; matches Executive KPI card).<br/>` +
        `<strong>Sensitivity Inference (UQ-02):</strong> City-clustered 95% CI <strong>[${ciC[0].toFixed(2)}x, ${ciC[1].toFixed(2)}x]</strong> (G = 9 cities, wild-bootstrap verified; ${caus.treated_restaurants} treated vs ${caus.control_restaurants} never-treated controls across ${caus.treated_post_unit_weeks.toLocaleString()} post-adoption restaurant-weeks; D-010 strict separation).</div></details>`;
    }

    function renderBudgetPanel(bu) {
      if (!bu) return;
      const ov = bu.overall;
      const sr = ov.spend_reconciliation || {};
      const outSpend = Number(sr.out_of_flight_spend_inr ?? (ov.total_spend_inr - ov.inflight_spend_inr));
      const focusCity = document.getElementById('globalCitySlicer') ? document.getElementById('globalCitySlicer').value : '';
      const objHtml = bu.by_objective.map(o =>
        `<span class="badge blue">${esc(o.objective)}: ${o.utilization_pct.toFixed(1)}% (${o.campaigns})</span>`
      ).join('');
      const cityBars = bu.by_city.map(c => {
        const hi = focusCity && c.city === focusCity;
        const tip = `<div class="tt-title">${esc(c.city)} Budget Utilization</div>` +
                    `<div class="tt-row"><span class="tt-k">Campaigns</span><span class="tt-v">${c.campaigns}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">In-Flight Spend</span><span class="tt-v">₹${Math.round(c.inflight_spend_inr).toLocaleString()}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">Flight Budget</span><span class="tt-v">₹${Math.round(c.allocated_budget_inr).toLocaleString()}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">Utilization</span><span class="tt-v">${c.utilization_pct.toFixed(2)}%</span></div>`;
        return `<div class="bar-row" style="${hi ? 'background:#eff6fc;font-weight:700;' : ''}" data-tip="${escAttr(tip)}">` +
               `<span style="width:84px;">${esc(c.city)}</span>` +
               `<div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, c.utilization_pct)}%;background:${hi ? '#004578' : '#0078d4'};"></div></div>` +
               `<span style="width:48px;text-align:right;font-weight:600;">${c.utilization_pct.toFixed(1)}%</span></div>`;
      }).join('');
      document.getElementById('budgetPanel').innerHTML =
        `<div style="font-size:12.5px;margin-bottom:8px;"><strong>In-Flight Campaign Spend:</strong> <strong>₹${ov.inflight_spend_inr.toLocaleString()}</strong> of <strong>₹${ov.allocated_budget_inr.toLocaleString()}</strong> scheduled flight budget (<strong>${ov.utilization_pct.toFixed(2)}%</strong> utilized across ${ov.campaigns} campaigns).</div>` +
        `<div style="margin-bottom:8px;">${objHtml}</div>` +
        cityBars +
        `<details class="bi-details"><summary>Spend Reconciliation vs. Executive KPI</summary><div class="details-body">` +
        `₹${ov.inflight_spend_inr.toLocaleString()} in-flight (${Number(sr.inflight_clicks || 804508).toLocaleString()} clicks) + ` +
        `₹${outSpend.toLocaleString(undefined, {minimumFractionDigits:2, maximumFractionDigits:2})} out-of-flight ` +
        `(${Number(sr.post_launch_pre_flight_clicks || 332)} pre-campaign-start clicks = ₹${Number(sr.post_launch_pre_flight_spend_inr || 3222.57).toLocaleString()} + ` +
        `${Number(sr.pre_launch_clicks || 36)} pre-city-launch clicks = ₹${Number(sr.pre_launch_spend_inr || 337.97).toLocaleString()}) = ` +
        `<strong>₹${ov.total_spend_inr.toLocaleString()}</strong> Total Billed Ad Spend.</div></details>`;
    }

    function renderWeek21Panel(w21) {
      if (!w21) return;
      const f = Object.values(w21.lmdi_factors || {});
      const maxAbs = Math.max(...f.map(x => Math.abs(Number(x.gmv_contribution_inr || 0))), 1);
      const labelMap = {
        'sessions': 'Sessions (Traffic)',
        'attempts/sessions': 'Attempts / Session',
        'delivered/attempts': 'Delivery Rate',
        'AOV': 'Average Order Value'
      };
      const fmtSignedInr = v => (v < 0 ? '−₹' : '+₹') + Math.abs(Math.round(v)).toLocaleString();
      const lmdiBars = f.map(x => {
        const val = Number(x.gmv_contribution_inr || 0);
        const pct = Math.min(100, (Math.abs(val) / maxAbs) * 100);
        const col = val < 0 ? '#be123c' : '#059669';
        const prettyLbl = labelMap[x.label] || x.label;
        const tip = `<div class="tt-title">${esc(prettyLbl)}</div>` +
                    `<div class="tt-row"><span class="tt-k">Factor Change</span><span class="tt-v">${x.pct_change >= 0 ? '+' : ''}${Number(x.pct_change).toFixed(2)}%</span></div>` +
                    `<div class="tt-row"><span class="tt-k">GMV Contribution</span><span class="tt-v">${fmtSignedInr(val)}</span></div>` +
                    `<div class="tt-row"><span class="tt-k">Share of Drop</span><span class="tt-v">${Number(x.share_of_drop_pct).toFixed(1)}%</span></div>`;
        return `<div class="bar-row" data-tip="${escAttr(tip)}">` +
               `<span style="width:148px;font-weight:600;color:#334155;">${esc(prettyLbl)}</span>` +
               `<div class="bar-track"><div class="bar-fill" style="width:${pct.toFixed(1)}%;background:${col};"></div></div>` +
               `<span style="width:128px;text-align:right;font-weight:600;color:${col};">${fmtSignedInr(val)} (${Number(x.share_of_drop_pct).toFixed(1)}%)</span></div>`;
      }).join('');
      document.getElementById('week21Panel').innerHTML =
        `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px;align-items:stretch;font-size:12.5px;line-height:1.5;">` +
        `<div style="background:#f8fafc;border:1px solid #e2e8f0;border-left:3px solid #be123c;border-radius:6px;padding:12px 15px;display:flex;flex-direction:column;justify-content:space-between;gap:8px;">` +
        `<div style="font-weight:700;color:#0f172a;font-size:13px;">Observed Anomaly (${esc(w21.city)}, Week 21: 24–30 Aug 2026)</div>` +
        `<div>Week-20 GMV: <strong>₹${w21.week_20_gmv.toLocaleString()}</strong> &rarr; Week-21 GMV: <strong>₹${w21.week_21_gmv.toLocaleString()}</strong> (<strong class="danger">${fmtSignedInr(w21.total_change_inr)} / ${w21.total_change_pct}% WoW</strong>).</div>` +
        `<div>Isolated segment: <strong>Android v7.4.0 &times; UPI</strong> failed <strong>${w21.android_740_upi_failures}/${w21.android_740_upi_attempts}</strong> attempts (<strong>${w21.android_740_upi_fail_rate_pct}%</strong> vs <strong>${w21.baseline_w20_upi_fail_rate_pct}%</strong> W20 baseline &rarr; ${w21.excess_failures} excess failures).</div>` +
        `<div style="color:#475569;">Direct estimated impact: <strong style="color:#0f172a;">~₹${w21.estimated_lost_gmv_inr.toLocaleString()}</strong> lost GMV &bull; Resolved 2026-08-30 on Android v7.4.1.</div>` +
        `</div>` +
        `<div style="display:flex;flex-direction:column;justify-content:space-between;padding:2px 0;">` +
        `<div class="label" style="margin-bottom:8px;">Exact LMDI Factor Contributions (INR &amp; Share of Drop)</div>` +
        `<div style="display:flex;flex-direction:column;gap:8px;flex:1;justify-content:space-between;">${lmdiBars}</div>` +
        `</div></div>`;
    }

    function sortCityBy(col) {
      if (citySort.col === col) citySort.asc = !citySort.asc;
      else { citySort.col = col; citySort.asc = col === 'city'; }
      renderCityTable();
    }

    function renderCityTable() {
      if (!cachedAdsData || !cachedAdsData.by_city) return;
      const focusCity = document.getElementById('globalCitySlicer') ? document.getElementById('globalCitySlicer').value : '';
      let rows = [...cachedAdsData.by_city];
      if (focusCity) rows = rows.filter(r => r.city === focusCity);
      rows.sort((a, b) => {
        const av = a[citySort.col], bv = b[citySort.col];
        if (typeof av === 'string') return citySort.asc ? av.localeCompare(bv) : bv.localeCompare(av);
        return citySort.asc ? (av - bv) : (bv - av);
      });
      const maxGmv = Math.max(...cachedAdsData.by_city.map(r => r.gmv), 1);
      const arrow = c => citySort.col === c ? (citySort.asc ? ' ▲' : ' ▼') : '';
      const badgeEl = document.getElementById('cityCountBadge');
      if (badgeEl) badgeEl.textContent = rows.length + (rows.length === 1 ? ' City' : ' Cities');
      document.getElementById('cityTbl').innerHTML =
        `<tr>` +
        `<th class="sortable" onclick="sortCityBy('city')">City${arrow('city')}</th>` +
        `<th class="sortable num" onclick="sortCityBy('gmv')">Delivered GMV${arrow('gmv')}</th>` +
        `<th class="sortable num" onclick="sortCityBy('impressions')">Impressions${arrow('impressions')}</th>` +
        `<th class="sortable num" onclick="sortCityBy('clicks')">Clicks${arrow('clicks')}</th>` +
        `<th class="sortable num" onclick="sortCityBy('ctr')">CTR (Served)${arrow('ctr')}</th>` +
        `<th class="sortable num" onclick="sortCityBy('spend')">Ad Spend${arrow('spend')}</th>` +
        `<th class="sortable num" onclick="sortCityBy('attributed_roas')">Attributed ROAS${arrow('attributed_roas')}</th>` +
        `</tr>` +
        rows.map(r => {
          const pct = Math.min(100, (r.gmv / maxGmv) * 100);
          return `<tr>` +
                 `<td><strong>${esc(r.city)}</strong></td>` +
                 `<td class="num"><div class="cell-bar-wrap"><span>₹${r.gmv.toLocaleString()}</span><div class="cell-bar-track"><div class="cell-bar-fill" style="width:${pct.toFixed(1)}%;"></div></div></div></td>` +
                 `<td class="num">${r.impressions.toLocaleString()}</td>` +
                 `<td class="num">${r.clicks.toLocaleString()}</td>` +
                 `<td class="num">${(r.ctr*100).toFixed(2)}%</td>` +
                 `<td class="num">₹${r.spend.toLocaleString()}</td>` +
                 `<td class="num"><span class="badge warn" style="margin:0;">${r.attributed_roas.toFixed(2)}x</span></td>` +
                 `</tr>`;
        }).join('');
    }

    function buildAskVisualsParts(res) {
      const rows = res && res.rows;
      if (!Array.isArray(rows) || rows.length === 0) return {chartHtml: '', tableHtml: ''};
      const cols = Object.keys(rows[0]);
      const tableHtml = '<tr>' + cols.map(c => `<th>${esc(c)}</th>`).join('') + '</tr>' +
        rows.map(r => '<tr>' + cols.map(c => `<td>${esc(r[c])}</td>`).join('') + '</tr>').join('');
      let chartHtml = '';
      if (rows.length > 1) {
        const labelCols = cols.filter(c => typeof rows[0][c] === 'string' || c === 'week_num' || c === 'month_num');
        const numCols = cols.filter(c => typeof rows[0][c] === 'number' && c !== 'week_num' && c !== 'month_num');
        if (numCols.length > 0) {
          const valCol = numCols[numCols.length - 1];
          const items = rows.slice(0, 26).map(r => ({
            label: labelCols.map(lc => lc === 'week_num' ? 'W' + r[lc] : r[lc]).join(' · ') || String(r[cols[0]]),
            value: Number(r[valCol] || 0)
          }));
          const fmt = v => valCol.includes('ctr') || valCol.includes('rate') ? (v * 100).toFixed(2) + '%'
                        : valCol.includes('pct') ? v.toFixed(2) + '%'
                        : valCol.includes('roas') ? v.toFixed(2) + 'x'
                        : Math.abs(v) >= 100 ? '₹' + v.toLocaleString() : String(v);
          chartHtml = `<div class="label" style="margin-bottom:4px;">Chart — ${esc(valCol)}</div>` + renderSvgBars(items, fmt, '#0078d4');
        }
      } else if (rows.length === 1) {
        const r0 = rows[0];
        if ('incremental_roas' in r0 && 'ci_95_low' in r0) {
          chartHtml = renderSvgBars([
            {label: '95% CI Low (Rest)', value: Number(r0.ci_95_low), color: '#6ee7b7'},
            {label: 'Causal iROAS (CS-DiD)', value: Number(r0.incremental_roas), color: '#107c10'},
            {label: '95% CI High (Rest)', value: Number(r0.ci_95_high), color: '#6ee7b7'}
          ], v => v.toFixed(4) + 'x');
        } else if ('boost_pre_launch_aov' in r0 && 'boost_post_launch_aov' in r0) {
          chartHtml = renderSvgBars([
            {label: 'Boost Pre-Launch AOV', value: Number(r0.boost_pre_launch_aov), color: '#605e5c'},
            {label: 'Boost Post-Launch AOV', value: Number(r0.boost_post_launch_aov), color: '#0078d4'},
            {label: 'Non-Boost Post-Launch AOV', value: Number(r0.non_boost_post_launch_aov), color: '#107c10'}
          ], v => '₹' + v.toFixed(2));
        }
      }
      return {chartHtml, tableHtml};
    }

    function renderAskVisuals(res) {
      const chartBox = document.getElementById('askChart');
      const tblWrap = document.getElementById('askTblWrap');
      const tbl = document.getElementById('askTbl');
      if (!chartBox || !tblWrap || !tbl) return;
      const parts = buildAskVisualsParts(res);
      chartBox.innerHTML = parts.chartHtml;
      chartBox.style.display = parts.chartHtml ? 'block' : 'none';
      tbl.innerHTML = parts.tableHtml;
      tblWrap.style.display = parts.tableHtml ? 'block' : 'none';
    }

    function filterRestaurantOptions() {
      const city = document.getElementById('restCityFilter').value;
      const sel = document.getElementById('restSelect');
      const filtered = city ? allRestOptions.filter(o => o.city === city) : allRestOptions;
      sel.innerHTML = filtered.map(o =>
        `<option value="${o.restaurant_id}">${esc(o.name)} (${o.restaurant_id} • ${o.city} • ${o.cuisine}${o.has_boost_campaign ? ' • Boost' : ' • Non-Boost'})</option>`
      ).join('');
      if (filtered.length > 0) loadSingleRestaurant();
    }

    async function loadSingleRestaurant() {
      const rid = document.getElementById('restSelect').value;
      if (!rid) return;
      const data = await (await fetch('/api/dashboard/restaurant?restaurant_id=' + encodeURIComponent(rid))).json();
      const r = data.restaurant;
      const m = data.metrics;
      document.getElementById('restMeta').innerHTML =
        `<strong>${esc(r.name)}</strong> (<code>${esc(r.restaurant_id)}</code>) &bull; ${esc(r.city)} &bull; ${esc(r.cuisine)} &bull; ` +
        (r.has_boost_campaign
          ? `<span class="badge blue" style="margin:0;">Boost ${esc(r.campaign_id)}</span> ${esc(r.campaign_start_date)} to ${esc(r.campaign_end_date)} (budget ₹${r.daily_budget_inr.toLocaleString()}/day)`
          : '<span class="badge neutral" style="margin:0;">No Boost campaign run during period</span>');
      document.getElementById('restKpis').innerHTML = [
        ['Ad Spend', '₹' + m.ad_spend.toLocaleString(), '', 'Boost campaign spend'],
        ['Impressions', m.impressions.toLocaleString(), '', 'Total served impressions'],
        ['Clicks', m.clicks.toLocaleString(), '', 'Total billed clicks'],
        ['Delivered Orders', m.orders.toLocaleString(), '', `${m.total_order_attempts.toLocaleString()} total attempts`],
        ['Delivered GMV', '₹' + m.gmv.toLocaleString(), 'tone-good', 'Completed orders only'],
        ['CTR (Served)', fmtPct(m.ctr), '', 'Clicks / served impr.'],
        ['Conversion Rate (24h)', fmtPct(m.conversion_rate), '', 'Attr. orders / clicks'],
        ['Attributed ROAS (24h)', fmtRoas(m.attributed_roas), m.attributed_roas !== null ? 'tone-warn' : '', 'Attr. GMV / ad spend']
      ].map(([l,v,tone,sub]) =>
        `<div class="kpi-tile ${tone||''}"><div class="label">${l}</div><div class="val" style="font-size:19px;margin-top:6px;">${v}</div><div class="sub-note">${sub}</div></div>`
      ).join('');

      if (Array.isArray(data.weekly) && data.weekly.length) {
        const maxG = Math.max(...data.weekly.map(w => Number(w.gmv || 0)), 1);
        const bars = data.weekly.map((w, i) => {
          const val = Number(w.gmv || 0);
          const bh = (val / maxG) * 76;
          const x = 36 + i * 33;
          const col = w.ad_spend > 0 ? '#0078d4' : '#b3b0ad';
          const tip = `<div class="tt-title">Week ${w.week_num} (${esc(w.week_start)})</div>` +
                      `<div class="tt-row"><span class="tt-k">Delivered GMV</span><span class="tt-v">₹${val.toLocaleString()}</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Orders</span><span class="tt-v">${Number(w.delivered_orders||0).toLocaleString()}</span></div>` +
                      `<div class="tt-row"><span class="tt-k">Ad Spend</span><span class="tt-v">₹${Number(w.ad_spend||0).toLocaleString()}</span></div>`;
          return `<g class="svg-hit" data-tip="${escAttr(tip)}">` +
                 `<rect x="${x}" y="${90 - bh}" width="22" height="${Math.max(2, bh)}" rx="2.5" fill="${col}"/>` +
                 `<text x="${x + 11}" y="106" text-anchor="middle" font-size="9.5" fill="#605e5c">W${w.week_num}</text></g>`;
        }).join('');
        document.getElementById('restWeeklyChart').innerHTML =
          `<div class="label" style="margin-bottom:4px;">Selected Restaurant Weekly Delivered GMV (Blue = Active Ad Spend Week &bull; Grey = Organic Only)</div>` +
          `<svg role="img" aria-label="Selected restaurant weekly GMV" viewBox="0 0 920 116" style="width:100%;height:auto;background:#faf9f8;border:1px solid #e1dfdd;border-radius:4px;">${bars}</svg>`;
      }
    }

    async function load() {
      try {
        const st = await (await fetch('/api/analyst/status')).json();
        const badge = document.getElementById('analystModeBadge');
        if (st && st.llm_enabled) {
          badge.textContent = 'Mode: Hybrid (Deterministic + Nemotron Governed SQL)';
          badge.className = 'badge blue';
        } else {
          badge.textContent = 'Mode: Deterministic Semantic Engine';
          badge.className = 'badge';
        }
      } catch (_) {}

      const ads = await (await fetch('/api/dashboard/ads')).json();
      cachedAdsData = ads;
      if (ads.dataset_coverage) {
        const dc = ads.dataset_coverage;
        document.getElementById('datasetRangeBar').innerHTML =
          `<span><strong>Observation Window:</strong> ${esc(dc.start_date)} to ${esc(dc.end_date)} &bull; ${dc.project_weeks} Project Weeks &bull; ${dc.cities} Cities &bull; ${dc.restaurants.toLocaleString()} Restaurants</span>` +
          `<span>Wave 1 Rollout: ${esc(dc.wave_1_launch_date)} (W9) &bull; Wave 2 Rollout: ${esc(dc.wave_2_launch_date)} (W17)</span>`;
      }
      const k = ads.kpis;
      const wt = ads.weekly_trends || [];
      const spSpend = biSparkline(wt.map(r => r.ad_spend), '#0078d4');
      const spCtr = biSparkline(wt.filter(r => r.ctr != null).map(r => r.ctr), '#0078d4');
      const spRoas = biSparkline(wt.filter(r => r.attributed_roas != null).map(r => r.attributed_roas), '#d97706');
      const spGmv = biSparkline(wt.map(r => r.gmv), '#107c10');

      const kpiCards = [
        ['Total Billed Ad Spend', '₹' + k.ad_spend.toLocaleString(), '', `All ${k.clicks.toLocaleString()} billed clicks`, spSpend,
         '<div class="tt-title">Total Billed Ad Spend</div><div class="tt-row"><span class="tt-k">Definition</span><span class="tt-v">SUM(cost_inr) across all clicks</span></div><div class="tt-row"><span class="tt-k">Period</span><span class="tt-v">29 May – 4 Oct 2026</span></div>'],
        ['CTR / CPC', (k.ctr*100).toFixed(2) + '% &bull; ₹' + k.cpc.toFixed(2), '', 'Served impressions (D-002)', spCtr,
         '<div class="tt-title">CTR &amp; CPC (D-002)</div><div class="tt-row"><span class="tt-k">CTR Formula</span><span class="tt-v">Clicks / Total Served Impr.</span></div><div class="tt-row"><span class="tt-k">CPC Formula</span><span class="tt-v">Total Ad Spend / Clicks</span></div>'],
        ['In-Flight Budget Utilized', k.budget_utilization_pct.toFixed(1) + '%', 'tone-slate', '₹7.77M of ₹21.40M flight budget', '',
         '<div class="tt-title">Campaign Budget Utilization</div><div class="tt-row"><span class="tt-k">Numerator</span><span class="tt-v">In-flight spend (₹7.77M)</span></div><div class="tt-row"><span class="tt-k">Denominator</span><span class="tt-v">Scheduled budget (₹21.40M)</span></div>'],
        ['Attributed ROAS (Sales)', k.attributed_roas.toFixed(2) + 'x', 'tone-warn', '24h last-click descriptive (D-010)', spRoas,
         '<div class="tt-title">Attributed ROAS (Descriptive)</div><div class="tt-row"><span class="tt-k">Policy</span><span class="tt-v">24h Last-Click (D-003/D-012)</span></div><div class="tt-row"><span class="tt-k">Caveat</span><span class="tt-v">Includes organic baseline orders</span></div>'],
        ['Causal Incremental ROAS', k.incremental_roas.toFixed(2) + 'x', 'tone-hero', `95% CI: ${k.incremental_roas_ci_95[0].toFixed(2)}–${k.incremental_roas_ci_95[1].toFixed(2)}x (D-016)`, '',
         '<div class="tt-title">Causal Incremental ROAS (CS-DiD)</div><div class="tt-row"><span class="tt-k">Estimator</span><span class="tt-v">Callaway–Sant&#39;Anna ATT(g,t)</span></div><div class="tt-row"><span class="tt-k">Primary SE</span><span class="tt-v">Restaurant-clustered (N=1,080)</span></div>'],
        ['Incremental GMV', '₹' + Math.round(k.incremental_gmv).toLocaleString(), 'tone-good', "Callaway–Sant'Anna DiD", spGmv,
         '<div class="tt-title">Causal Incremental GMV</div><div class="tt-row"><span class="tt-k">Basis</span><span class="tt-v">5,089 treated post unit-weeks</span></div><div class="tt-row"><span class="tt-k">Definition</span><span class="tt-v">Delivered GMV (D-001)</span></div>'],
        ['Incremental Orders', Math.round(k.incremental_orders).toLocaleString(), 'tone-good', '411 treated vs 669 controls', '',
         '<div class="tt-title">Causal Incremental Orders</div><div class="tt-row"><span class="tt-k">Cohort Split</span><span class="tt-v">411 treated / 669 never-treated</span></div><div class="tt-row"><span class="tt-k">Pre-trends</span><span class="tt-v">Wald p = 0.3618 (pass)</span></div>']
      ];
      document.getElementById('kpis').innerHTML = kpiCards.map(([l,v,tone,sub,spark,infoTip]) =>
        `<div class="kpi-tile ${tone||''}">` +
        `<div class="kpi-top"><span class="label">${l}</span><button type="button" class="kpi-info-btn" aria-label="Metric info: ${esc(l)}" data-tip="${escAttr(infoTip)}">i</button></div>` +
        `<div class="kpi-mid"><div class="val">${v}</div>${spark||''}</div>` +
        `<div class="sub-note">${sub}</div></div>`
      ).join('');

      const citySlicer = document.getElementById('globalCitySlicer');
      if (citySlicer && Array.isArray(ads.by_city)) {
        const sortedCities = [...new Set(ads.by_city.map(r => r.city))].sort();
        citySlicer.innerHTML = '<option value="">All 9 Cities</option>' + sortedCities.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
      }

      renderWeeklyTrends();
      renderRoasComparison(ads.roas_comparison);
      renderBudgetPanel(ads.budget_utilization);
      renderWeek21Panel(ads.week21_incident);
      renderCityTable();

      const dir = await (await fetch('/api/restaurants')).json();
      allRestOptions = dir.options || [];
      const cities = [...new Set(allRestOptions.map(o => o.city))].sort();
      document.getElementById('restCityFilter').innerHTML =
        '<option value="">All Cities</option>' + cities.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
      filterRestaurantOptions();
    }

    function buildBoundedHistory() {
      return conversationExchanges.slice(-MAX_HISTORY_TURNS).map(ex => ({
        question: String(ex.question || '').slice(0, MAX_HISTORY_CHARS),
        answer: String((ex.response && ex.response.answer) || '').slice(0, MAX_HISTORY_CHARS)
      }));
    }

    function setAskLoading(loading) {
      isAskPending = loading;
      const loadingEl = document.getElementById('askLoading');
      if (loadingEl) loadingEl.style.display = loading ? 'block' : 'none';
      ['q', 'askSubmitBtn', 'followUpInput', 'followUpBtn', 'clearConvBtn', 'clearConvTopBtn'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.disabled = loading;
      });
      document.querySelectorAll('.ask-quick-pill').forEach(btn => { btn.disabled = loading; });
    }

    function showAskError(msg) {
      const errEl = document.getElementById('askError');
      if (!errEl) return;
      errEl.textContent = msg || '';
      errEl.style.display = msg ? 'block' : 'none';
    }

    function renderConversation() {
      const panel = document.getElementById('ansPanel');
      const thread = document.getElementById('conversationThread');
      const followZone = document.getElementById('followUpZone');
      const topClear = document.getElementById('clearConvTopBtn');
      const info = document.getElementById('convContextInfo');

      if (!conversationExchanges.length) {
        panel.style.display = 'none';
        followZone.style.display = 'none';
        if (topClear) topClear.style.display = 'none';
        thread.innerHTML =
          `<div id="ansProvenance" style="margin-bottom:6px;"></div>` +
          `<div id="ans" style="font-size:14px;line-height:1.5;"></div>` +
          `<div id="ansCaveats" style="font-size:12px;color:#4b5563;margin-top:6px;"></div>` +
          `<div id="askChart" style="display:none;margin-top:12px;"></div>` +
          `<div id="askTblWrap" style="display:none;margin-top:12px;overflow-x:auto;"><table id="askTbl"></table></div>` +
          `<details id="sqlDetails" class="sql-inspector" style="display:none;" open>` +
          `<summary>Validated Read-Only SQL &amp; Methodology Provenance</summary>` +
          `<div id="sqlMeta" style="font-size:11.5px;color:#605e5c;margin-top:5px;"></div>` +
          `<pre id="sqlbox" style="display:none;"></pre></details>`;
        return;
      }

      panel.style.display = 'block';
      followZone.style.display = 'block';
      if (topClear) topClear.style.display = 'inline-block';
      const sentCount = Math.min(conversationExchanges.length, MAX_HISTORY_TURNS);
      if (info) {
        info.innerHTML = `<strong>Session Conversation (${conversationExchanges.length} ${conversationExchanges.length === 1 ? 'exchange' : 'exchanges'})</strong> ` +
          `<span style="color:#605e5c;">&bull; in-memory only (cleared on page reload) &bull; ${sentCount}/${MAX_HISTORY_TURNS} recent turn(s) active for follow-up context</span>`;
      }

      const lastIdx = conversationExchanges.length - 1;
      thread.innerHTML = conversationExchanges.map((ex, idx) => {
        const res = ex.response || {};
        const isLast = idx === lastIdx;
        const isNemotron = String(res.engine || '').startsWith('nemotron');
        let provHtml = isNemotron
          ? `<span class="badge blue">Engine: Nemotron-Assisted (Governed Read-Only SQL)</span>`
          : `<span class="badge">Engine: Deterministic Semantic Router</span>`;
        if (res.fallback_used) provHtml += `<span class="badge warn">Fallback to Deterministic Engine</span>`;
        if (res.value !== null && res.value !== undefined) provHtml += `<span class="badge neutral">Scalar Value: ${esc(res.value)}</span>`;

        const cavParts = [];
        if (res.plan_summary) cavParts.push(`<strong>Query Plan:</strong> ${esc(res.plan_summary)}`);
        if (Array.isArray(res.caveats) && res.caveats.length) cavParts.push(`<strong>Analytical Caveats:</strong> ${res.caveats.map(esc).join(' &bull; ')}`);

        const visuals = buildAskVisualsParts(res);
        const hasSql = Boolean(res.sql);
        const metaItems = [
          'Execution Mode: Read-Only DuckDB',
          'Governance: semantic/metrics.yml + sql_guard.py',
          isNemotron ? `Model: ${res.model || 'Nemotron'}` : 'Router: Deterministic Semantic Templates'
        ];
        if (res.latency_ms) metaItems.push(`Latency: ${Math.round(res.latency_ms)} ms`);

        const turnBadge = ex.isFollowUp ? `Follow-up #${idx}` : 'Initial Question';
        return (
          `<div class="conv-exchange${ex.isFollowUp ? ' is-followup' : ''}" data-turn="${idx + 1}">` +
          `<div class="chat-row-user">` +
          `<div class="chat-bubble-user"><span class="chat-turn-tag">Turn ${idx + 1} (${turnBadge}):</span><strong>${esc(ex.question)}</strong></div>` +
          `<div class="chat-user-avatar" aria-hidden="true">YOU</div>` +
          `</div>` +
          `<div class="chat-row-bot">` +
          `<div class="chat-bot-avatar sm" aria-hidden="true">AI</div>` +
          `<div class="chat-bubble-bot">` +
          `<div${isLast ? ' id="ansProvenance"' : ''} class="turn-provenance" style="margin-bottom:7px;">${provHtml}</div>` +
          `<div${isLast ? ' id="ans"' : ''} class="turn-answer" style="font-size:13.5px;line-height:1.55;color:#0f172a;">${esc(res.answer)}</div>` +
          (cavParts.length ? `<div${isLast ? ' id="ansCaveats"' : ''} class="turn-caveats" style="font-size:11.5px;color:#475569;background:#f8fafc;border-left:3px solid #6366f1;padding:6px 10px;border-radius:4px;margin-top:8px;">${cavParts.join('<br/>')}</div>` : `<div${isLast ? ' id="ansCaveats"' : ''} class="turn-caveats" style="display:none;"></div>`) +
          `<div${isLast ? ' id="askChart"' : ''} class="turn-chart" style="display:${visuals.chartHtml ? 'block' : 'none'};margin-top:12px;">${visuals.chartHtml}</div>` +
          `<div${isLast ? ' id="askTblWrap"' : ''} class="turn-tbl-wrap table-scroll" style="display:${visuals.tableHtml ? 'block' : 'none'};margin-top:12px;"><table${isLast ? ' id="askTbl"' : ''} class="turn-tbl">${visuals.tableHtml}</table></div>` +
          `<details${isLast ? ' id="sqlDetails"' : ''} class="sql-inspector" style="display:${hasSql ? 'block' : 'none'};"${isLast ? ' open' : ''}>` +
          `<summary>Validated Read-Only SQL &amp; Methodology Provenance</summary>` +
          `<div${isLast ? ' id="sqlMeta"' : ''} class="turn-sql-meta" style="font-size:11.5px;color:#64748b;margin-top:5px;">${hasSql ? esc(metaItems.join(' • ')) : ''}</div>` +
          `<pre${isLast ? ' id="sqlbox"' : ''} class="turn-sqlbox" style="display:${hasSql ? 'block' : 'none'};">${hasSql ? esc(res.sql) : ''}</pre>` +
          `</details></div></div></div>`
        );
      }).join('');
    }

    function clearConversation() {
      if (isAskPending) return;
      conversationExchanges = [];
      showAskError('');
      const qEl = document.getElementById('q');
      const fuEl = document.getElementById('followUpInput');
      if (qEl) qEl.value = '';
      if (fuEl) fuEl.value = '';
      renderConversation();
    }

    async function submitQuestion(rawQuestion, isFollowUp) {
      if (isAskPending) return false;
      const trimmed = String(rawQuestion || '').trim();
      if (!trimmed) return false;
      if (trimmed.length > MAX_QUESTION_CHARS) {
        showAskError(`Question exceeds the ${MAX_QUESTION_CHARS}-character safety limit (${trimmed.length} characters). Please shorten your question.`);
        return false;
      }
      showAskError('');
      const historyPayload = buildBoundedHistory();
      setAskLoading(true);
      try {
        const resp = await fetch('/api/ask', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({question: trimmed, history: historyPayload})
        });
        if (!resp.ok) throw new Error(`API returned HTTP ${resp.status}`);
        const res = await resp.json();
        if (!res || typeof res.answer !== 'string') throw new Error('Malformed response from /api/ask');
        conversationExchanges.push({
          question: trimmed,
          isFollowUp: Boolean(isFollowUp && conversationExchanges.length > 0),
          response: res
        });
        renderConversation();
        return true;
      } catch (err) {
        showAskError(`Unable to complete request (${err && err.message ? err.message : 'network error'}). Earlier conversation turns have been preserved.`);
        return false;
      } finally {
        setAskLoading(false);
      }
    }

    function quickAsk(text) {
      if (isAskPending) return;
      if (conversationExchanges.length === 0) {
        document.getElementById('q').value = text;
        ask();
      } else {
        const fu = document.getElementById('followUpInput');
        fu.value = text;
        askFollowUp();
      }
    }

    async function ask() {
      await submitQuestion(document.getElementById('q').value, conversationExchanges.length > 0);
    }

    async function askFollowUp() {
      const fu = document.getElementById('followUpInput');
      const ok = await submitQuestion(fu.value, true);
      if (ok) fu.value = '';
    }

    load();
  </script>
</body>
</html>"""
    return (
        html.replace("__SHARED_BI_CSS__", SHARED_BI_CSS)
        .replace("__SIDEBAR__", sidebar)
        .replace("__SHARED_TOOLTIP_JS__", SHARED_TOOLTIP_JS)
    )


def _render_subpage_shell(
    title: str,
    active: str,
    section_title: str,
    section_subtitle: str,
    content_html: str,
    script_html: str,
) -> str:
    sidebar = _render_sidebar(active=active, is_home=False)
    return (
        '<!doctype html><html lang="en"><head>'
        '<meta charset="utf-8"/>'
        '<meta name="viewport" content="width=device-width, initial-scale=1"/>'
        f"<title>{_esc_html(title)}</title>"
        f"<style>{SHARED_BI_CSS}</style>"
        "</head><body>"
        '<div class="bi-layout">'
        + sidebar
        + '<div class="bi-content">'
        '<header class="bi-topbar">'
        f'<div class="topbar-title"><h1 id="pageTitle">{_esc_html(section_title)}</h1>'
        f'<span class="subtitle">{_esc_html(section_subtitle)}</span></div>'
        '<div class="topbar-actions">'
        '<a href="/" class="top-btn">Executive Overview</a>'
        '<a href="/executive-readout.pdf" target="_blank" rel="noopener" class="top-btn primary">Executive Readout PDF</a>'
        "</div></header>"
        f'<main class="bi-main">{content_html}</main>'
        "</div></div>"
        f"<script>{SHARED_TOOLTIP_JS}</script>"
        f"<script>{script_html}</script>"
        "</body></html>"
    )


def render_budget_optimizer_html() -> str:
    """Render the redesigned Power BI-style Budget Optimizer page."""
    controls = """
    <div class="card" style="margin-bottom:14px;">
      <div class="card-head">
        <div>
          <h3>Optimization Controls &amp; Constraints</h3>
          <div class="card-sub">Constrained scenario simulator using portfolio-level CS-DiD causal deflation (never fabricated campaign-level causal returns).</div>
        </div>
        <div style="display:flex;gap:8px;">
          <button id="optRunBtn" type="button" onclick="runOptimization()">Run Optimization</button>
          <button id="optResetBtn" type="button" class="ghost" onclick="resetDefaults()">Reset Defaults</button>
        </div>
      </div>
      <div class="control-row">
        <div class="control-group"><label class="control-label" for="optTotalBudget">Total Budget (INR)</label><input id="optTotalBudget" type="number" step="100000"/></div>
        <div class="control-group"><label class="control-label" for="optMaxInc">Max Increase / Campaign (%)</label><input id="optMaxInc" type="number" step="5"/></div>
        <div class="control-group"><label class="control-label" for="optMaxDec">Max Decrease / Campaign (%)</label><input id="optMaxDec" type="number" step="5"/></div>
        <div class="control-group"><label class="control-label" for="optMinAlloc">Min Allocation / Campaign (INR)</label><input id="optMinAlloc" type="number" step="500"/></div>
        <div class="control-group"><label class="control-label" for="optObjective">Objective</label>
          <select id="optObjective">
            <option value="maximize_incremental_gmv">Maximize est. incremental GMV (diminishing returns)</option>
            <option value="attributed_roas_weighted">Weight by attributed ROAS (descriptive)</option>
            <option value="equal_split">Equal allocation across campaigns</option>
            <option value="break_even_causal">Causal break-even (deflated hist. avg ROAS &gt;= 1.0x)</option>
          </select>
        </div>
        <div class="control-group"><label class="control-label" for="optCity">City Filter</label><select id="optCity" onchange="onCityChange()"><option value="">All Cities</option></select></div>
        <div class="control-group"><label class="control-label" for="optAlpha">Response Curve Alpha</label><input id="optAlpha" type="number" step="0.05" min="0.05" max="0.95"/></div>
      </div>
    </div>
    """
    content = (
        '<div id="optLoading" class="loading-bar" role="status">Running constrained optimization…</div>'
        '<div id="optError" class="error-bar" role="alert"></div>'
        '<div id="optKpis" class="grid"><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div></div>'
        + controls
        + '<div class="two-col">'
        '<div class="card"><div class="card-head"><div><h3>Current vs. Recommended Allocation (Top 14)</h3>'
        '<div class="card-sub">Paired bars: Grey = scheduled flight proxy, Blue = recommended allocation. Hover for full breakdown.</div></div></div>'
        '<div id="optChartAlloc"></div></div>'
        '<div class="card"><div class="card-head"><div><h3>Estimated Incremental GMV by Campaign (Top 14)</h3>'
        '<div class="card-sub">Portfolio-deflated scenario estimates (not experimentally measured campaign lift).</div></div></div>'
        '<div id="optChartGmv"></div></div>'
        '</div>'
        '<div class="card" style="margin-top:14px;"><div class="card-head"><div><h3>Budget Reconciliation &amp; Reallocation</h3>'
        '<div class="card-sub">Current scheduled flight budget vs. proposed allocation vs. requested total budget.</div></div></div>'
        '<div id="optChartUtil"></div></div>'
        '<div class="card"><div class="card-head"><div><h3>Recommended Allocation by Campaign</h3>'
        '<div class="card-sub">Click headers to sort or search by campaign ID / city / cuisine.</div></div>'
        '<input id="optSearch" type="text" placeholder="Filter campaign, city, or cuisine…" oninput="renderTable(optState.result ? optState.result.allocation_table : [])" style="max-width:260px;"/></div>'
        '<div class="table-scroll"><table id="optTable"></table></div></div>'
        '<div class="two-col">'
        '<div class="card"><div class="card-head"><div><h3>Scenario Comparison Across Objectives</h3><div class="card-sub">Evaluated under identical budget and campaign bounds.</div></div></div><div id="optScenarios"></div></div>'
        '<div class="card"><div class="card-head"><div><h3>Total Budget Sensitivity (&plusmn;20%)</h3><div class="card-sub">How estimated incremental GMV and ROAS scale with budget.</div></div></div><div id="optSensitivity"></div></div>'
        '</div>'
        '<div class="card" style="margin-top:14px;"><div class="card-head"><div><h3>Explanation, Assumptions &amp; Limitations</h3></div><span class="badge warn">Decision Support Simulation</span></div>'
        '<div id="optExplanation" style="white-space:pre-wrap;line-height:1.55;font-size:12.5px;color:#323130;"></div></div>'
    )
    script = r"""
const optState = { cities: [], defaults: null, result: null, sortCol: 'recommended_budget', sortAsc: false };
const $ = (id) => document.getElementById(id);
function esc(s){ return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function escAttr(s){ return esc(s).replace(/\n/g, ' '); }
function fmtInr(v){ const x = Number(v); if (!Number.isFinite(x)) return '\u20b90'; return (x < 0 ? '\u2212\u20b9' : '\u20b9') + Math.abs(x).toLocaleString(undefined,{maximumFractionDigits:0}); }
function fmtRoas(v){ const x = Number(v); return Number.isFinite(x) ? x.toFixed(2) + 'x' : 'N/A'; }
function fmtPct(v){ const x = Number(v); return Number.isFinite(x) ? x.toFixed(2) + '%' : 'N/A'; }
function setLoading(show){ $('optLoading').style.display = show ? 'block' : 'none'; $('optRunBtn').disabled = show; }
function setError(msg){ const el = $('optError'); el.textContent = msg; el.style.display = msg ? 'block' : 'none'; }

async function loadOptimizer(){
  setLoading(true); setError('');
  try {
    const resp = await fetch('/api/optimizer/summary');
    const data = await resp.json();
    if (!resp.ok || data.error) throw new Error(data.error || ('HTTP ' + resp.status));
    optState.cities = data.cities || [];
    $('optCity').innerHTML = '<option value="">All Cities</option>' + optState.cities.map(c => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
    optState.defaults = data.defaults;
    const k = optState.defaults.kpis;
    $('optTotalBudget').value = k.total_available_budget;
    $('optMaxInc').value = 50;
    $('optMaxDec').value = 50;
    $('optMinAlloc').value = 1000;
    $('optObjective').value = optState.defaults.objective || 'maximize_incremental_gmv';
    $('optAlpha').value = 0.5;
    optState.result = data.defaults;
    renderResult(data.defaults);
  } catch (err) {
    setError('Failed to load optimizer: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

async function onCityChange(){
  const city = $('optCity').value || '';
  setLoading(true); setError('');
  try {
    const url = city ? ('/api/optimizer/summary?city=' + encodeURIComponent(city)) : '/api/optimizer/summary';
    const resp = await fetch(url);
    const data = await resp.json();
    if (!resp.ok || data.error) throw new Error(data.error || ('HTTP ' + resp.status));
    if (data.defaults && data.defaults.kpis) {
      $('optTotalBudget').value = data.defaults.kpis.total_available_budget;
    }
    await runOptimization();
  } catch (err) {
    setError('City filter update failed: ' + (err && err.message ? err.message : 'network error'));
    setLoading(false);
  }
}

async function runOptimization(){
  setLoading(true); setError('');
  try {
    const payload = {
      total_budget: parseFloat($('optTotalBudget').value) || 0,
      max_increase_pct: (parseFloat($('optMaxInc').value) || 0) / 100.0,
      max_decrease_pct: (parseFloat($('optMaxDec').value) || 0) / 100.0,
      min_allocation: parseFloat($('optMinAlloc').value) || 0,
      objective: $('optObjective').value,
      city: $('optCity').value || null,
      response_alpha: parseFloat($('optAlpha').value) || 0.5,
    };
    const resp = await fetch('/api/optimizer/run', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await resp.json();
    if (!resp.ok || data.error) throw new Error(data.error || ('HTTP ' + resp.status));
    optState.result = data;
    renderResult(data);
  } catch (err) {
    setError('Optimization failed: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

function resetDefaults(){
  if (!optState.defaults) return;
  const k = optState.defaults.kpis;
  $('optTotalBudget').value = k.total_available_budget;
  $('optMaxInc').value = 50;
  $('optMaxDec').value = 50;
  $('optMinAlloc').value = 1000;
  $('optObjective').value = 'maximize_incremental_gmv';
  $('optCity').value = '';
  $('optAlpha').value = 0.5;
  runOptimization();
}

function renderKPIs(k){
  const liftTone = k.est_incremental_gmv_lift >= 0 ? 'tone-good' : 'tone-danger';
  const cards = [
    ['Total Available Budget', fmtInr(k.total_available_budget), '', 'Requested scenario constraint',
     '<div class="tt-title">Total Available Budget</div><div class="tt-row"><span class="tt-k">Constraint</span><span class="tt-v">Exact allocation within \u20b91</span></div>'],
    ['Current Allocation (Proxy)', fmtInr(k.current_allocation), 'tone-slate', 'Scheduled flight budget, not actual spend',
     '<div class="tt-title">Scheduled Flight Budget Proxy</div><div class="tt-row"><span class="tt-k">Formula</span><span class="tt-v">daily_budget \u00d7 duration_days</span></div><div class="tt-row"><span class="tt-k">Actual Spend</span><span class="tt-v">\u20b97.77M (~36.3% utilized)</span></div>'],
    ['Proposed Allocation', fmtInr(k.proposed_allocation), '', 'Reconciled within \u20b91 tolerance',
     '<div class="tt-title">Proposed Allocation</div><div class="tt-row"><span class="tt-k">Solver</span><span class="tt-v">Constrained water-filling</span></div>'],
    ['Est. Incr. GMV (Current)', fmtInr(k.est_incremental_gmv_current), 'tone-slate', 'Evaluated at scheduled flight proxy',
     '<div class="tt-title">Baseline Scenario GMV</div><div class="tt-row"><span class="tt-k">Basis</span><span class="tt-v">Portfolio-deflated (delta ~0.32x)</span></div>'],
    ['Est. Incr. GMV (Proposed)', fmtInr(k.est_incremental_gmv_proposed), k.est_incremental_gmv_lift >= 0 ? 'tone-hero' : 'tone-danger', 'Lift: ' + (k.est_incremental_gmv_lift >= 0 ? '+' : '') + fmtInr(k.est_incremental_gmv_lift),
     '<div class="tt-title">Proposed Scenario GMV</div><div class="tt-row"><span class="tt-k">95% Band</span><span class="tt-v">' + fmtInr(k.est_incremental_gmv_ci_low) + ' \u2013 ' + fmtInr(k.est_incremental_gmv_ci_high) + '</span></div>'],
    ['Expected Incr. ROAS', fmtRoas(k.expected_incremental_roas), 'tone-good', '95% range: ' + fmtRoas(k.expected_incremental_roas_ci[0]) + '\u2013' + fmtRoas(k.expected_incremental_roas_ci[1]),
     '<div class="tt-title">Expected Incremental ROAS</div><div class="tt-row"><span class="tt-k">Note</span><span class="tt-v">Lower than realized 0.98x due to scaling to flight budget</span></div>'],
    ['Budget Reallocated', fmtPct(k.budget_reallocation_pct), 'tone-warn', k.campaigns_increased + ' up \u00b7 ' + k.campaigns_decreased + ' down',
     '<div class="tt-title">Portfolio Reallocation</div><div class="tt-row"><span class="tt-k">Formula</span><span class="tt-v">0.5 \u00d7 \u03a3|new \u2212 current| / total</span></div>'],
    ['Active Campaigns', String(k.campaigns), '', 'Scoped to current city filter',
     '<div class="tt-title">Active Campaigns</div><div class="tt-row"><span class="tt-k">Unchanged</span><span class="tt-v">' + k.campaigns_unchanged + ' campaigns</span></div>'],
  ];
  $('optKpis').innerHTML = cards.map(([l,v,tone,sub,tip]) =>
    '<div class="kpi-tile ' + tone + '">'
    + '<div class="kpi-top"><span class="label">' + esc(l) + '</span><button type="button" class="kpi-info-btn" aria-label="Info: ' + esc(l) + '" data-tip="' + escAttr(tip) + '">i</button></div>'
    + '<div class="kpi-mid"><div class="val">' + esc(v) + '</div></div>'
    + '<div class="sub-note">' + esc(sub) + '</div></div>'
  ).join('');
}

function renderAllocChart(table){
  const items = [...table].sort((a,b) => b.recommended_budget - a.recommended_budget).slice(0, 14);
  const w = 680, padL = 106, padR = 88, padT = 26, padB = 18, rowH = 30;
  const h = padT + padB + items.length * rowH;
  const maxV = Math.max(...items.flatMap(d => [d.current_budget, d.recommended_budget]), 1);
  const x = v => padL + (v / maxV) * (w - padL - padR);
  let rows = '';
  items.forEach((d, i) => {
    const y0 = padT + i * rowH;
    const w1 = Math.max(2, x(d.current_budget) - padL);
    const w2 = Math.max(2, x(d.recommended_budget) - padL);
    const tip = '<div class="tt-title">' + esc(d.campaign_name) + ' (' + esc(d.cuisine) + ')</div>'
      + '<div class="tt-row"><span class="tt-k">Current (Flight Proxy)</span><span class="tt-v">' + fmtInr(d.current_budget) + '</span></div>'
      + '<div class="tt-row"><span class="tt-k">Recommended</span><span class="tt-v">' + fmtInr(d.recommended_budget) + '</span></div>'
      + '<div class="tt-row"><span class="tt-k">Change</span><span class="tt-v">' + fmtInr(d.budget_change) + ' (' + fmtPct(d.change_pct) + ')</span></div>'
      + '<div class="tt-row"><span class="tt-k">Attributed ROAS</span><span class="tt-v">' + fmtRoas(d.attributed_roas) + '</span></div>';
    rows += '<g class="svg-hit" data-tip="' + escAttr(tip) + '">'
      + '<text x="' + (padL - 8) + '" y="' + (y0 + 17) + '" text-anchor="end" font-size="11" font-weight="600" fill="#334155">' + esc(d.campaign_id) + '</text>'
      + '<rect x="' + padL + '" y="' + (y0 + 4) + '" width="' + w1.toFixed(1) + '" height="9" rx="2" fill="#94a3b8"/>'
      + '<rect x="' + padL + '" y="' + (y0 + 15) + '" width="' + w2.toFixed(1) + '" height="9" rx="2" fill="#1d4ed8"/>'
      + '<text x="' + (Math.max(x(d.current_budget), x(d.recommended_budget)) + 7) + '" y="' + (y0 + 18) + '" font-size="10.5" font-weight="600" fill="#0f172a">' + fmtInr(d.recommended_budget) + '</text>'
      + '</g>';
  });
  $('optChartAlloc').innerHTML =
    '<svg role="img" aria-label="Current vs recommended allocation" viewBox="0 0 ' + w + ' ' + h + '" style="width:100%;height:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:4px;">'
    + '<text x="' + padL + '" y="16" font-size="10.5" fill="#64748b">Top bar (Slate) = Current Flight Proxy &bull; Bottom bar (Blue) = Recommended</text>'
    + rows + '</svg>';
}

function renderGmvChart(table){
  const items = [...table].sort((a,b) => b.est_incremental_gmv - a.est_incremental_gmv).slice(0, 14);
  const w = 680, padL = 106, padR = 88, padT = 26, padB = 18, rowH = 30;
  const h = padT + padB + items.length * rowH;
  const maxV = Math.max(...items.map(d => d.est_incremental_gmv), 1);
  const x = v => padL + (v / maxV) * (w - padL - padR);
  let rows = '';
  items.forEach((d, i) => {
    const y0 = padT + i * rowH;
    const bw = Math.max(2, x(d.est_incremental_gmv) - padL);
    const tip = '<div class="tt-title">' + esc(d.campaign_name) + '</div>'
      + '<div class="tt-row"><span class="tt-k">Est. Incr. GMV</span><span class="tt-v">' + fmtInr(d.est_incremental_gmv) + '</span></div>'
      + '<div class="tt-row"><span class="tt-k">Portfolio-CI Range</span><span class="tt-v">' + fmtInr(d.est_incremental_gmv_ci_low) + ' \u2013 ' + fmtInr(d.est_incremental_gmv_ci_high) + '</span></div>'
      + '<div class="tt-row"><span class="tt-k">Est. Incr. ROAS</span><span class="tt-v">' + fmtRoas(d.est_incremental_roas) + '</span></div>';
    rows += '<g class="svg-hit" data-tip="' + escAttr(tip) + '">'
      + '<text x="' + (padL - 8) + '" y="' + (y0 + 17) + '" text-anchor="end" font-size="11" font-weight="600" fill="#334155">' + esc(d.campaign_id) + '</text>'
      + '<rect x="' + padL + '" y="' + (y0 + 7) + '" width="' + bw.toFixed(1) + '" height="14" rx="2.5" fill="#059669"/>'
      + '<text x="' + (padL + bw + 7) + '" y="' + (y0 + 18) + '" font-size="10.5" font-weight="600" fill="#0f172a">' + fmtInr(d.est_incremental_gmv) + '</text>'
      + '</g>';
  });
  $('optChartGmv').innerHTML =
    '<svg role="img" aria-label="Estimated incremental GMV by campaign" viewBox="0 0 ' + w + ' ' + h + '" style="width:100%;height:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:4px;">'
    + '<text x="' + padL + '" y="16" font-size="10.5" fill="#64748b">Estimated incremental GMV (portfolio-deflated causal scale)</text>'
    + rows + '</svg>';
}

function renderUtilChart(k){
  const w = 780, h = 132, padL = 175, padR = 120, padT = 16;
  const items = [
    { label: 'Current Allocation (Proxy)', value: k.current_allocation, color: '#94a3b8' },
    { label: 'Proposed Allocation', value: k.proposed_allocation, color: '#1d4ed8' },
    { label: 'Requested Total Budget', value: k.total_available_budget, color: '#059669' },
  ];
  const maxV = Math.max(...items.map(d => d.value), 1);
  const bars = items.map((d, i) => {
    const cy = padT + i * 36 + 14;
    const bw = Math.max(4, (d.value / maxV) * (w - padL - padR));
    const tip = '<div class="tt-title">' + esc(d.label) + '</div><div class="tt-row"><span class="tt-k">Amount</span><span class="tt-v">' + fmtInr(d.value) + '</span></div>';
    return '<g class="svg-hit" data-tip="' + escAttr(tip) + '">'
      + '<text x="' + (padL - 10) + '" y="' + (cy + 4) + '" text-anchor="end" font-size="11.5" font-weight="600" fill="#334155">' + esc(d.label) + '</text>'
      + '<rect x="' + padL + '" y="' + (cy - 8) + '" width="' + (w - padL - padR) + '" height="16" rx="3" fill="#e2e8f0"/>'
      + '<rect x="' + padL + '" y="' + (cy - 8) + '" width="' + bw.toFixed(1) + '" height="16" rx="3" fill="' + d.color + '"/>'
      + '<text x="' + (padL + bw + 8) + '" y="' + (cy + 4) + '" font-size="11.5" font-weight="700" fill="#0f172a">' + fmtInr(d.value) + '</text>'
      + '</g>';
  }).join('');
  $('optChartUtil').innerHTML =
    '<svg role="img" aria-label="Budget utilization" viewBox="0 0 ' + w + ' ' + h + '" style="width:100%;height:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:4px;">'
    + bars + '</svg>';
}

function sortOptBy(col){
  if (optState.sortCol === col) optState.sortAsc = !optState.sortAsc;
  else { optState.sortCol = col; optState.sortAsc = (col === 'campaign_id' || col === 'city'); }
  if (optState.result) renderTable(optState.result.allocation_table);
}

function renderTable(table){
  const q = ($('optSearch') ? $('optSearch').value : '').trim().toLowerCase();
  let rowsData = [...(table || [])];
  if (q) rowsData = rowsData.filter(d => (d.campaign_id + ' ' + d.city + ' ' + d.cuisine).toLowerCase().includes(q));
  rowsData.sort((a, b) => {
    const av = a[optState.sortCol], bv = b[optState.sortCol];
    if (typeof av === 'string') return optState.sortAsc ? av.localeCompare(bv) : bv.localeCompare(av);
    return optState.sortAsc ? (av - bv) : (bv - av);
  });
  const arrow = c => optState.sortCol === c ? (optState.sortAsc ? ' \u25b2' : ' \u25bc') : '';
  const th = '<tr>'
    + '<th class="sortable" onclick="sortOptBy(\'campaign_id\')">Campaign' + arrow('campaign_id') + '</th>'
    + '<th class="sortable" onclick="sortOptBy(\'city\')">City' + arrow('city') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'current_budget\')">Current Proxy' + arrow('current_budget') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'recommended_budget\')">Recommended' + arrow('recommended_budget') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'budget_change\')">Change' + arrow('budget_change') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'change_pct\')">Change %' + arrow('change_pct') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'attributed_roas\')">Attr. ROAS' + arrow('attributed_roas') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'est_incremental_gmv\')">Est. Incr. GMV' + arrow('est_incremental_gmv') + '</th>'
    + '<th class="sortable num" onclick="sortOptBy(\'est_incremental_roas\')">Est. Incr. ROAS' + arrow('est_incremental_roas') + '</th>'
    + '</tr>';
  const rows = rowsData.map(d => {
    const cls = d.budget_change > 1 ? 'good' : (d.budget_change < -1 ? 'danger' : '');
    return '<tr>'
      + '<td><strong>' + esc(d.campaign_id) + '</strong></td>'
      + '<td>' + esc(d.city) + '</td>'
      + '<td class="num">' + fmtInr(d.current_budget) + '</td>'
      + '<td class="num"><strong>' + fmtInr(d.recommended_budget) + '</strong></td>'
      + '<td class="num ' + cls + '">' + fmtInr(d.budget_change) + '</td>'
      + '<td class="num ' + cls + '">' + fmtPct(d.change_pct) + '</td>'
      + '<td class="num">' + fmtRoas(d.attributed_roas) + '</td>'
      + '<td class="num">' + fmtInr(d.est_incremental_gmv) + '</td>'
      + '<td class="num">' + fmtRoas(d.est_incremental_roas) + '</td>'
      + '</tr>';
  }).join('');
  $('optTable').innerHTML = th + (rows || '<tr><td colspan="9" class="sub-note">No campaigns match filter.</td></tr>');
}

function renderScenarios(scenarios){
  const rows = scenarios.map(s => {
    if (s.error) return '<tr><td>' + esc(s.objective_label) + '</td><td colspan="4" class="sub-note">Infeasible under constraints</td></tr>';
    return '<tr class="' + (s.is_selected ? 'row-highlight' : '') + '">'
      + '<td>' + esc(s.objective_label) + (s.is_selected ? ' <span class="badge blue" style="margin:0;">Selected</span>' : '') + '</td>'
      + '<td class="num">' + fmtInr(s.est_incremental_gmv) + '</td>'
      + '<td class="num">' + fmtRoas(s.expected_incremental_roas) + '</td>'
      + '<td class="num">' + fmtInr(s.total_allocated) + '</td>'
      + '<td class="num">' + fmtPct(s.reallocation_pct) + '</td>'
      + '</tr>';
  }).join('');
  $('optScenarios').innerHTML =
    '<div class="table-scroll"><table><tr><th>Scenario / Objective</th><th class="num">Est. Incr. GMV</th><th class="num">Exp. iROAS</th><th class="num">Allocated</th><th class="num">Realloc %</th></tr>' + rows + '</table></div>';
}

function renderSensitivity(sens){
  const rows = sens.map(s => {
    if (s.error) return '<tr><td class="num">' + fmtInr(s.total_budget) + '</td><td colspan="3" class="sub-note">Infeasible under constraints</td></tr>';
    return '<tr>'
      + '<td class="num"><strong>' + fmtInr(s.total_budget) + '</strong></td>'
      + '<td class="num">' + fmtInr(s.est_incremental_gmv) + '</td>'
      + '<td class="num">' + fmtRoas(s.expected_incremental_roas) + '</td>'
      + '<td class="num">' + fmtPct(s.reallocation_pct) + '</td>'
      + '</tr>';
  }).join('');
  $('optSensitivity').innerHTML =
    '<div class="table-scroll"><table><tr><th class="num">Total Budget</th><th class="num">Est. Incr. GMV</th><th class="num">Exp. iROAS</th><th class="num">Realloc %</th></tr>' + rows + '</table></div>';
}

function renderExplanation(data){
  const k = data.kpis;
  $('optExplanation').innerHTML =
    '<strong>Why these changes:</strong> ' + esc(data.explanation) + '\n\n'
    + '<strong>Scenario vs. current:</strong> Moving from current allocation (' + fmtInr(k.current_allocation)
    + ') to proposed (' + fmtInr(k.proposed_allocation) + ') reallocates ' + fmtPct(k.budget_reallocation_pct)
    + ' of the budget. Estimated incremental GMV changes from ' + fmtInr(k.est_incremental_gmv_current)
    + ' to ' + fmtInr(k.est_incremental_gmv_proposed)
    + ' (lift ' + fmtInr(k.est_incremental_gmv_lift) + ').\n'
    + '<strong>Expected incremental ROAS:</strong> ' + fmtRoas(k.expected_incremental_roas)
    + ' (95% range ' + fmtRoas(k.expected_incremental_roas_ci[0]) + '\u2013' + fmtRoas(k.expected_incremental_roas_ci[1]) + ').\n\n'
    + '<strong>Assumptions &amp; limitations:</strong>\n' + esc(data.assumptions);
}

function renderResult(data){
  renderKPIs(data.kpis);
  renderAllocChart(data.allocation_table);
  renderGmvChart(data.allocation_table);
  renderUtilChart(data.kpis);
  renderTable(data.allocation_table);
  renderScenarios(data.scenarios);
  renderSensitivity(data.sensitivity);
  renderExplanation(data);
}

loadOptimizer();
"""
    return _render_subpage_shell(
        title="Budget Optimizer — Tomato Ads Intelligence",
        active="budget-optimizer",
        section_title="Budget Optimizer",
        section_subtitle="Scenario-based constrained Boost budget allocation across 411 campaigns",
        content_html=content,
        script_html=script,
    )


def render_forecast_uncertainty_html() -> str:
    """Render the redesigned Power BI-style Forecast & Uncertainty page."""
    controls = """
    <div class="card" style="margin-bottom:14px;">
      <div class="card-head">
        <div>
          <h3>Forecast Controls</h3>
          <div class="card-sub">Weekly descriptive extrapolation with rolling-origin CV and sequential centred residual-bootstrap prediction intervals.</div>
        </div>
        <div style="display:flex;gap:8px;">
          <button id="fcRunBtn" type="button" onclick="runForecast()">Run Forecast</button>
          <button id="fcResetBtn" type="button" class="ghost" onclick="resetForecastDefaults()">Reset Defaults</button>
        </div>
      </div>
      <div class="control-row">
        <div class="control-group"><label class="control-label" for="fcTarget">Target Metric</label>
          <select id="fcTarget">
            <option value="gmv">Delivered GMV (INR)</option>
            <option value="orders">Delivered Orders</option>
            <option value="ad_spend">Boost Ad Spend (INR)</option>
          </select>
        </div>
        <div class="control-group"><label class="control-label" for="fcHorizon">Forecast Horizon</label>
          <select id="fcHorizon">
            <option value="4">4 weeks</option>
            <option value="6">6 weeks</option>
            <option value="8" selected>8 weeks</option>
          </select>
        </div>
        <div class="control-group"><label class="control-label" for="fcModel">Model</label>
          <select id="fcModel">
            <option value="auto" selected>Auto (Rolling-Origin CV)</option>
            <option value="naive">Naive (Random Walk)</option>
            <option value="drift">Drift (Random Walk + Drift)</option>
            <option value="ses">Simple Exponential Smoothing (SES)</option>
            <option value="holt">Holt's Linear Trend</option>
          </select>
        </div>
        <div class="control-group"><label class="control-label" for="fcCity">City Filter</label><select id="fcCity"><option value="">All Cities</option></select></div>
        <div class="control-group"><label class="control-label" for="fcBootstrap">Bootstrap Paths</label><input id="fcBootstrap" type="number" value="2000" min="100" max="10000" step="500"/></div>
      </div>
    </div>
    """
    content = (
        '<div id="fcLoading" class="loading-bar" role="status">Computing forecast and bootstrap prediction intervals…</div>'
        '<div id="fcError" class="error-bar" role="alert"></div>'
        '<div id="fcKpis" class="grid"><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div><div class="kpi-skeleton"></div></div>'
        + controls
        + '<div class="card"><div class="card-head"><div><h3>Forecast Fan Chart with 80% &amp; 95% Prediction Intervals</h3>'
        '<div class="card-sub">Solid blue = historical actuals &bull; Dashed amber = point forecast &bull; Shaded ribbons = empirical 80% / 95% prediction intervals (not confidence intervals). Hover any week for details.</div></div>'
        '<span class="badge warn">Descriptive Extrapolation</span></div>'
        '<div id="fcChart"></div></div>'
        '<div class="two-col">'
        '<div class="card"><div class="card-head"><div><h3>Forecast Summary</h3><div class="card-sub">Horizon milestones and interval widths.</div></div></div><div id="fcSummary"></div></div>'
        '<div class="card"><div class="card-head"><div><h3>Model Evaluation (Rolling-Origin CV)</h3><div class="card-sub">In-sample fit vs. out-of-sample expanding-window CV.</div></div></div><div id="fcEval"></div></div>'
        '</div>'
        '<div class="card" style="margin-top:14px;"><div class="card-head"><div><h3>Candidate Model Comparison</h3><div class="card-sub">Lowest CV RMSE selected; ties broken by interpretability (no seasonal models on &le;26 weeks).</div></div></div><div id="fcModelComparison"></div></div>'
        '<div class="card" style="margin-top:14px;"><div class="card-head"><div><h3>Interpretation &amp; Statistical Limitations</h3></div><span class="badge blue">Non-Causal</span></div>'
        '<div id="fcInterpretation" style="white-space:pre-wrap;line-height:1.55;font-size:12.5px;color:#323130;"></div></div>'
    )
    script = """
const fcState = { cities: [], result: null };
const $ = (id) => document.getElementById(id);
function esc(s){ return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function escAttr(s){ return esc(s).replace(/\\n/g, ' '); }
function fmtTarget(v, target){
  const x = Number(v);
  if (!Number.isFinite(x)) return '\\u2014';
  if (target === 'orders') return Math.round(x).toLocaleString();
  return (x < 0 ? '\\u2212\\u20b9' : '\\u20b9') + Math.abs(x).toLocaleString(undefined,{maximumFractionDigits:0});
}
function fmtAxis(v, target){
  const a = Math.abs(v), s = v < 0 ? '-' : '';
  const p = target === 'orders' ? '' : '₹';
  if (a >= 1e6) return s + p + (a / 1e6).toFixed(1) + 'M';
  if (a >= 1e3) return s + p + (a / 1e3).toFixed(0) + 'K';
  return s + p + Math.round(a);
}
function fmtNum(v){ const x = Number(v); return Number.isFinite(x) ? x.toLocaleString(undefined,{maximumFractionDigits:2}) : '\\u2014'; }
function setLoading(show){ $('fcLoading').style.display = show ? 'block' : 'none'; $('fcRunBtn').disabled = show; }
function setError(msg){ const el = $('fcError'); el.textContent = msg; el.style.display = msg ? 'block' : 'none'; }

async function loadForecast(){
  setLoading(true); setError('');
  try {
    const resp = await fetch('/api/forecast/summary?target=gmv');
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    fcState.cities = data.coverage.cities || [];
    $('fcCity').innerHTML = '<option value="">All Cities</option>' + fcState.cities.map(c => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
    $('fcHorizon').value = 8;
    $('fcModel').value = 'auto';
    $('fcBootstrap').value = 2000;
    await runForecast();
  } catch (err) {
    setError('Failed to load forecast: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

async function runForecast(){
  setLoading(true); setError('');
  try {
    const payload = {
      target: $('fcTarget').value,
      horizon: parseInt($('fcHorizon').value) || 8,
      model: $('fcModel').value,
      city: $('fcCity').value || null,
      n_bootstrap: parseInt($('fcBootstrap').value) || 2000,
    };
    const resp = await fetch('/api/forecast/run', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    fcState.result = data;
    renderForecast(data);
    const compResp = await fetch('/api/forecast/model-comparison?target=' + encodeURIComponent(payload.target) + '&horizon=' + payload.horizon + (payload.city ? '&city=' + encodeURIComponent(payload.city) : ''));
    const comp = await compResp.json();
    renderModelComparison(comp);
  } catch (err) {
    setError('Forecast failed: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

function resetForecastDefaults(){
  $('fcTarget').value = 'gmv';
  $('fcHorizon').value = 8;
  $('fcModel').value = 'auto';
  $('fcCity').value = '';
  $('fcBootstrap').value = 2000;
  runForecast();
}

function renderKPIs(data){
  const t = data.target;
  const sp = biSparkline((data.historical || []).map(d => d.value), '#1d4ed8');
  const dirTone = data.forecast_direction === 'up' ? 'tone-good' : (data.forecast_direction === 'down' ? 'tone-warn' : 'tone-slate');
  const cards = [
    ['Latest Actual', fmtTarget(data.last_actual, t), '', 'Week ' + data.last_actual_week + ' (' + (data.series_end_date || '') + ')', sp,
     '<div class="tt-title">Latest Observed Actual</div><div class="tt-row"><span class="tt-k">Target</span><span class="tt-v">' + esc(data.target_label) + '</span></div><div class="tt-row"><span class="tt-k">Series Span</span><span class="tt-v">' + esc(data.series_start_date || '') + ' to ' + esc(data.series_end_date || '') + '</span></div>'],
    ['Next-Period Forecast', fmtTarget(data.forecast_next_period, t), 'tone-warn', 'Week ' + (data.last_actual_week + 1), '',
     '<div class="tt-title">1-Step-Ahead Forecast</div><div class="tt-row"><span class="tt-k">Type</span><span class="tt-v">Descriptive extrapolation</span></div>'],
    ['Horizon-End Forecast', fmtTarget(data.forecast_horizon_end, t), 'tone-hero', 'Week ' + (data.last_actual_week + data.horizon), '',
     '<div class="tt-title">Horizon-End Forecast</div><div class="tt-row"><span class="tt-k">95% PI Width</span><span class="tt-v">' + esc(fmtTarget(data.uncertainty.pi_95_width_at_h, t)) + '</span></div>'],
    ['Trajectory', data.forecast_direction.charAt(0).toUpperCase() + data.forecast_direction.slice(1), dirTone, 'Over ' + data.horizon + '-week horizon', '',
     '<div class="tt-title">Forecast Trajectory</div><div class="tt-row"><span class="tt-k">Basis</span><span class="tt-v">Horizon-end vs. latest actual</span></div>'],
    ['Model Used', data.model_used.toUpperCase(), '', 'Rolling-origin CV selected', '',
     '<div class="tt-title">Selected Forecast Model</div><div class="tt-row"><span class="tt-k">Criterion</span><span class="tt-v">Lowest CV RMSE (interpretability tie-break)</span></div>'],
    ['Valid History', data.n_observations + ' weeks', 'tone-slate', (data.n_dropped_missing ? data.n_dropped_missing + ' pre-launch excl.' : 'Complete 26-week series'), '',
     '<div class="tt-title">Historical Observations</div><div class="tt-row"><span class="tt-k">Seasonality</span><span class="tt-v">Not modeled (&le;26 weeks too short)</span></div>'],
  ];
  $('fcKpis').innerHTML = cards.map(([l,v,tone,sub,spark,tip]) =>
    '<div class="kpi-tile ' + tone + '">'
    + '<div class="kpi-top"><span class="label">' + esc(l) + '</span><button type="button" class="kpi-info-btn" aria-label="Info: ' + esc(l) + '" data-tip="' + escAttr(tip) + '">i</button></div>'
    + '<div class="kpi-mid"><div class="val">' + esc(v) + '</div>' + (spark || '') + '</div>'
    + '<div class="sub-note">' + esc(sub) + '</div></div>'
  ).join('');
}

function renderForecastChart(data){
  const t = data.target;
  const hist = data.historical || [];
  const fc = data.forecast || [];
  const width = 960, height = 315, padL = 74, padR = 32, padT = 32, padB = 38;
  const allX = hist.map(d => d.week).concat(fc.map(d => d.week));
  const allY = hist.map(d => d.value).concat(fc.map(d => d.value), fc.map(d => d.lo95), fc.map(d => d.hi95));
  const minX = Math.min(...allX), maxX = Math.max(...allX);
  const rawMinY = Math.min(...allY), rawMaxY = Math.max(...allY);
  const yPad = (rawMaxY - rawMinY || 1) * 0.08;
  const minY = rawMinY - yPad, maxY = rawMaxY + yPad;
  const rangeY = (maxY - minY) || 1;
  const x = w => padL + ((w - minX) / (maxX - minX || 1)) * (width - padL - padR);
  const y = v => padT + ((maxY - v) / rangeY) * (height - padT - padB);

  let poly95 = '', poly80 = '';
  if (fc.length) {
    const anchor = hist.length ? [{ week: hist[hist.length - 1].week, lo95: hist[hist.length - 1].value, hi95: hist[hist.length - 1].value, lo80: hist[hist.length - 1].value, hi80: hist[hist.length - 1].value }] : [];
    const bandPts = anchor.concat(fc);
    const up95 = bandPts.map(d => x(d.week).toFixed(1) + ',' + y(d.hi95).toFixed(1));
    const dn95 = [...bandPts].reverse().map(d => x(d.week).toFixed(1) + ',' + y(d.lo95).toFixed(1));
    poly95 = '<polygon points="' + up95.concat(dn95).join(' ') + '" fill="#fed7aa" opacity="0.55"/>';
    const up80 = bandPts.map(d => x(d.week).toFixed(1) + ',' + y(d.hi80).toFixed(1));
    const dn80 = [...bandPts].reverse().map(d => x(d.week).toFixed(1) + ',' + y(d.lo80).toFixed(1));
    poly80 = '<polygon points="' + up80.concat(dn80).join(' ') + '" fill="#fb923c" opacity="0.40"/>';
  }

  const histPts = hist.map(d => x(d.week).toFixed(1) + ',' + y(d.value).toFixed(1)).join(' ');
  const fcChain = (hist.length ? [hist[hist.length - 1]] : []).concat(fc);
  const fcPts = fcChain.map(d => x(d.week).toFixed(1) + ',' + y(d.value).toFixed(1)).join(' ');
  const splitX = hist.length ? x(hist[hist.length - 1].week) : padL;

  let grid = '', yaxis = '';
  for (let i = 0; i <= 4; i++){
    const v = minY + (maxY - minY) * (i / 4);
    const yy = y(v);
    grid += '<line x1="' + padL + '" y1="' + yy.toFixed(1) + '" x2="' + (width - padR) + '" y2="' + yy.toFixed(1) + '" stroke="' + (i === 0 ? '#c8c6c4' : '#edebe9') + '" stroke-dasharray="' + (i === 0 ? '0' : '3,3') + '"/>';
    yaxis += '<text x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end" font-size="10.5" fill="#605e5c">' + esc(fmtAxis(v, t)) + '</text>';
  }
  const xStep = Math.max(1, Math.ceil(allX.length / 10));
  let xaxis = '';
  allX.forEach((w, idx) => {
    if (idx % xStep === 0 || idx === allX.length - 1) {
      xaxis += '<text x="' + x(w).toFixed(1) + '" y="' + (height - padB + 17) + '" text-anchor="middle" font-size="10.5" fill="#605e5c">W' + w + '</text>';
    }
  });

  const histDots = hist.map(d => {
    const tip = '<div class="tt-title">Historical — Week ' + d.week + '</div>'
      + '<div class="tt-row"><span class="tt-k">' + esc(data.target_label) + '</span><span class="tt-v">' + esc(fmtTarget(d.value, t)) + '</span></div>';
    return '<circle class="svg-hit" cx="' + x(d.week).toFixed(1) + '" cy="' + y(d.value).toFixed(1) + '" r="4" fill="#0078d4" stroke="#fff" stroke-width="1.5" data-tip="' + escAttr(tip) + '"/>';
  }).join('');

  const fcDots = fc.map(d => {
    const tip = '<div class="tt-title">Forecast — Week ' + d.week + ' (' + esc(data.model_used.toUpperCase()) + ')</div>'
      + '<div class="tt-row"><span class="tt-k">Point Forecast</span><span class="tt-v">' + esc(fmtTarget(d.value, t)) + '</span></div>'
      + '<div class="tt-row"><span class="tt-k">80% PI</span><span class="tt-v">' + esc(fmtTarget(d.lo80, t)) + ' to ' + esc(fmtTarget(d.hi80, t)) + '</span></div>'
      + '<div class="tt-row"><span class="tt-k">95% PI</span><span class="tt-v">' + esc(fmtTarget(d.lo95, t)) + ' to ' + esc(fmtTarget(d.hi95, t)) + '</span></div>';
    return '<circle class="svg-hit" cx="' + x(d.week).toFixed(1) + '" cy="' + y(d.value).toFixed(1) + '" r="4.5" fill="#c2410c" stroke="#fff" stroke-width="1.5" data-tip="' + escAttr(tip) + '"/>';
  }).join('');

  const legendHtml =
    '<div class="chart-legend">'
    + '<span class="legend-item"><strong>' + esc(data.target_label) + '</strong> (' + esc(data.model_used.toUpperCase()) + ', ' + data.horizon + '-wk horizon)</span>'
    + '<span class="legend-item"><span class="legend-line" style="background:#1d4ed8;"></span>Historical Actuals</span>'
    + '<span class="legend-item"><span class="legend-line" style="background:#c2410c;"></span>Point Forecast</span>'
    + '<span class="legend-item"><span class="legend-swatch" style="background:#fb923c;opacity:0.6;"></span>80% Prediction Interval</span>'
    + '<span class="legend-item"><span class="legend-swatch" style="background:#fed7aa;"></span>95% Prediction Interval</span>'
    + '</div>';
  $('fcChart').innerHTML =
    legendHtml
    + '<svg role="img" aria-label="Forecast with prediction intervals" viewBox="0 0 ' + width + ' ' + height + '" style="width:100%;height:auto;background:#f8fafc;border:1px solid #e2e8f0;border-radius:4px;">'
    + grid
    + '<line x1="' + splitX.toFixed(1) + '" y1="' + padT + '" x2="' + splitX.toFixed(1) + '" y2="' + (height - padB) + '" stroke="#64748b" stroke-dasharray="4,3" stroke-width="1.2"/>'
    + '<text x="' + (splitX + 6).toFixed(1) + '" y="' + (padT + 12) + '" font-size="10" font-weight="700" fill="#64748b">Forecast Origin (W' + data.last_actual_week + ')</text>'
    + poly95 + poly80
    + (histPts ? '<polyline points="' + histPts + '" fill="none" stroke="#1d4ed8" stroke-width="2.4" stroke-linejoin="round"/>' : '')
    + (fcPts ? '<polyline points="' + fcPts + '" fill="none" stroke="#c2410c" stroke-width="2.4" stroke-dasharray="6,4" stroke-linejoin="round"/>' : '')
    + histDots + fcDots + yaxis + xaxis
    + '</svg>';
}

function renderSummary(data){
  const t = data.target, u = data.uncertainty;
  $('fcSummary').innerHTML =
    '<div class="grid" style="margin:0;">'
    + '<div class="kpi-tile"><div class="label">Latest Actual</div><div class="val" style="font-size:18px;">' + fmtTarget(data.last_actual, t) + '</div><div class="sub-note">Week ' + data.last_actual_week + '</div></div>'
    + '<div class="kpi-tile tone-warn"><div class="label">Next-Period Forecast</div><div class="val" style="font-size:18px;">' + fmtTarget(data.forecast_next_period, t) + '</div><div class="sub-note">Week ' + (data.last_actual_week + 1) + '</div></div>'
    + '<div class="kpi-tile tone-good"><div class="label">Horizon-End Forecast</div><div class="val" style="font-size:18px;">' + fmtTarget(data.forecast_horizon_end, t) + '</div><div class="sub-note">Week ' + (data.last_actual_week + data.horizon) + '</div></div>'
    + '<div class="kpi-tile tone-slate"><div class="label">95% PI Width (h=' + data.horizon + ')</div><div class="val" style="font-size:18px;">' + fmtTarget(u.pi_95_width_at_h, t) + '</div><div class="sub-note">80% PI width: ' + fmtTarget(u.pi_80_width_at_h, t) + '</div></div>'
    + '</div>';
}

function renderEval(data){
  const cv = data.rolling_origin_cv || {};
  const ins = data.in_sample || {};
  $('fcEval').innerHTML =
    '<div class="table-scroll"><table>'
    + '<tr><th>Metric</th><th class="num">In-Sample Fit</th><th class="num">Rolling-Origin CV (' + (cv.n_folds || 0) + ' folds)</th></tr>'
    + '<tr><td>MAE</td><td class="num">' + fmtNum(ins.mae) + '</td><td class="num"><strong>' + fmtNum(cv.mae) + '</strong></td></tr>'
    + '<tr><td>RMSE</td><td class="num">' + fmtNum(ins.rmse) + '</td><td class="num"><strong>' + fmtNum(cv.rmse) + '</strong></td></tr>'
    + '<tr><td>sMAPE (%)</td><td class="num">' + fmtNum(ins.smape) + '%</td><td class="num"><strong>' + fmtNum(cv.smape) + '%</strong></td></tr>'
    + '</table></div>'
    + '<div class="sub-note" style="margin-top:6px;">Expanding-window rolling-origin CV at ' + data.horizon + '-week horizon. sMAPE uses a symmetric zero-safe denominator.</div>';
}

function renderModelComparison(comp){
  if (!comp || comp.error) {
    $('fcModelComparison').innerHTML = '<div class="sub-note">Model comparison unavailable: ' + esc(comp && comp.error ? comp.error : '') + '</div>';
    return;
  }
  const models = comp.models || {};
  const rows = Object.entries(models).map(([name, r]) => {
    const isSel = name === comp.selected;
    if (!r || r.error) return '<tr><td>' + esc(name.toUpperCase()) + '</td><td colspan="4" class="sub-note">' + esc(r && r.error ? r.error : '') + '</td></tr>';
    return '<tr class="' + (isSel ? 'row-highlight' : '') + '">'
      + '<td><strong>' + esc(name.toUpperCase()) + '</strong>' + (isSel ? ' <span class="badge blue" style="margin-left:6px;">Selected</span>' : '') + '</td>'
      + '<td class="num">' + (r.mae != null ? fmtNum(r.mae) : '\\u2014') + '</td>'
      + '<td class="num">' + (r.rmse != null ? fmtNum(r.rmse) : '\\u2014') + '</td>'
      + '<td class="num">' + (r.smape != null ? fmtNum(r.smape) + '%' : '\\u2014') + '</td>'
      + '<td class="num">' + r.n_folds + ' folds</td>'
      + '</tr>';
  }).join('');
  $('fcModelComparison').innerHTML =
    '<div class="table-scroll"><table><tr><th>Model</th><th class="num">MAE</th><th class="num">RMSE</th><th class="num">sMAPE (%)</th><th class="num">Folds</th></tr>' + rows + '</table></div>';
}

function renderForecast(data){
  renderKPIs(data);
  renderForecastChart(data);
  renderSummary(data);
  renderEval(data);
  $('fcInterpretation').innerHTML = esc(data.interpretation);
}

loadForecast();
"""
    return _render_subpage_shell(
        title="Forecast & Uncertainty — Tomato Ads Intelligence",
        active="forecast-uncertainty",
        section_title="Forecast & Uncertainty",
        section_subtitle="Weekly business performance forecast with 80% and 95% bootstrap prediction intervals",
        content_html=content,
        script_html=script,
    )
