#!/usr/bin/env python3
"""Scan docs/*/meta.json and generate docs/index.html."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
CATALOG_PATH = ROOT / "catalog.json"
OUTPUT_PATH = DOCS_DIR / "index.html"

DEFAULT_CATALOG = {
    "site": {
        "eyebrow": "RESEARCH NOTES",
        "title": "调研库",
        "pageTitle": "调研库 · Research",
        "description": "技术调研报告，每篇一条问题链，讲清为什么演变成现在这样。",
        "lede": "每篇只回答一条问题链：起点是真实需求，中间每个方案都是被上一个方案的缺陷逼出来的，终点是今天你在用的那套东西。",
        "footer": "纯静态页，无脚本追踪。字体跟随系统，深浅色自适应。",
    },
    "categoryOrder": [],
    "series": [],
}


def load_catalog() -> dict:
    if CATALOG_PATH.exists():
        data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        merged = dict(DEFAULT_CATALOG)
        merged["site"] = {**DEFAULT_CATALOG["site"], **data.get("site", {})}
        merged["categoryOrder"] = data.get("categoryOrder", [])
        merged["series"] = data.get("series", [])
        return merged
    return DEFAULT_CATALOG


def extract_from_html(index_path: Path) -> tuple[str, str, str]:
    text = index_path.read_text(encoding="utf-8", errors="ignore")
    title_m = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
    desc_m = re.search(
        r'<meta\s+name=["\']description["\']\s+content=["\'](.*?)["\']',
        text,
        re.S | re.I,
    )
    read_m = re.search(r"约\s*(\d+)\s*分钟读完", text)
    title = html.unescape(title_m.group(1).strip()) if title_m else index_path.parent.name
    desc = html.unescape(desc_m.group(1).strip()) if desc_m else ""
    reading = f"约 {read_m.group(1)} 分钟" if read_m else ""
    return title, desc, reading


def scan_articles() -> list[dict]:
    articles: list[dict] = []
    if not DOCS_DIR.exists():
        return articles

    for entry in sorted(DOCS_DIR.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith((".", "_")) or entry.name == "pagefind":
            continue
        index_html = entry / "index.html"
        if not index_html.exists():
            continue

        html_title, html_desc, html_reading = extract_from_html(index_html)
        meta_path = entry / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

        title = (meta.get("title") or html_title).strip()
        desc = (meta.get("desc") or meta.get("description") or html_desc).strip()
        date = str(meta.get("date") or "").strip()
        category = str(meta.get("category") or "未分类").strip() or "未分类"
        raw_tags = meta.get("tags") or []
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
        reading_time = str(meta.get("readingTime") or html_reading).strip()

        articles.append(
            {
                "slug": entry.name,
                "href": f"./{entry.name}/",
                "title": title,
                "desc": desc,
                "date": date,
                "year": date[:4] if len(date) >= 4 and date[:4].isdigit() else "其他",
                "category": category,
                "tags": tags,
                "readingTime": reading_time,
            }
        )

    articles.sort(key=lambda a: (a["date"] or "0000-00-00", a["slug"]), reverse=True)
    return articles


def ordered_categories(articles: list[dict], preferred_order: list[str]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for a in articles:
        counts[a["category"]] = counts.get(a["category"], 0) + 1

    result: list[tuple[str, int]] = []
    seen: set[str] = set()
    for cat in preferred_order:
        if cat in counts:
            result.append((cat, counts[cat]))
            seen.add(cat)
    for cat in sorted(counts.keys()):
        if cat not in seen:
            result.append((cat, counts[cat]))
    return result


def resolve_series(series_cfg: list[dict], articles: list[dict]) -> list[dict]:
    by_slug = {a["slug"]: a for a in articles}
    resolved: list[dict] = []
    for item in series_cfg:
        items = [by_slug[s] for s in item.get("articles", []) if s in by_slug]
        if not items:
            continue
        resolved.append(
            {
                "id": item.get("id", ""),
                "title": item.get("title", ""),
                "desc": item.get("desc", ""),
                "articles": [
                    {
                        "slug": a["slug"],
                        "href": a["href"],
                        "title": a["title"],
                        "date": a["date"],
                        "readingTime": a["readingTime"],
                    }
                    for a in items
                ],
            }
        )
    return resolved


def render_static_cards(articles: list[dict]) -> str:
    parts: list[str] = []
    for a in articles:
        tags_html = "".join(
            f'<button type="button" class="tag" data-tag="{html.escape(t)}">{html.escape(t)}</button>'
            for t in a["tags"]
        )
        meta_bits = []
        if a["date"]:
            meta_bits.append(f'<span>{html.escape(a["date"])}</span>')
        if a["readingTime"]:
            meta_bits.append(f'<span>{html.escape(a["readingTime"])}</span>')
        meta_html = '<span class="dot">·</span>'.join(meta_bits)
        desc_html = f'<p>{html.escape(a["desc"])}</p>' if a["desc"] else ""
        parts.append(
            f'<li class="item">'
            f'<a class="card" href="{html.escape(a["href"])}">'
            f'<div class="card-top">'
            f'<span class="cat-badge">{html.escape(a["category"])}</span>'
            f'<span class="meta">{meta_html}</span>'
            f"</div>"
            f'<h2>{html.escape(a["title"])}</h2>'
            f"{desc_html}"
            f'<div class="tags">{tags_html}</div>'
            f"</a></li>"
        )
    return "\n".join(parts)


def render_series_html(series_list: list[dict]) -> str:
    if not series_list:
        return ""
    blocks: list[str] = []
    for s in series_list:
        links = []
        for idx, a in enumerate(s["articles"], start=1):
            num = f"{idx:02d}"
            sub = " · ".join(x for x in [a["date"], a["readingTime"]] if x)
            links.append(
                f'<li><a href="{html.escape(a["href"])}">'
                f'<span class="s-num">{num}</span>'
                f'<span class="s-title">{html.escape(a["title"])}</span>'
                f'<span class="s-meta">{html.escape(sub)}</span>'
                f"</a></li>"
            )
        desc_html = f'<p class="series-desc">{html.escape(s["desc"])}</p>' if s["desc"] else ""
        blocks.append(
            f'<div class="series-item">'
            f'<div class="series-head">'
            f'<span class="series-name">{html.escape(s["title"])}</span>'
            f'<span class="series-count">{len(s["articles"])} 篇</span>'
            f"</div>"
            f"{desc_html}"
            f'<ol class="series-links">{"".join(links)}</ol>'
            f"</div>"
        )
    return (
        f'<details class="series-box" id="seriesBox">'
        f'<summary>'
        f'<span class="series-label">专题阅读路径</span>'
        f'<span class="series-hint">{len(series_list)} 个专题 · 按问题链顺序阅读</span>'
        f"</summary>"
        f'<div class="series-body">{"".join(blocks)}</div>'
        f"</details>"
    )


def build_html(catalog: dict, articles: list[dict]) -> str:
    site = catalog["site"]
    categories = ordered_categories(articles, catalog.get("categoryOrder", []))
    series_list = resolve_series(catalog.get("series", []), articles)

    tabs_html = [
        f'<button type="button" class="tab active" data-cat="">全部<span class="cnt">{len(articles)}</span></button>'
    ]
    for cat, cnt in categories:
        tabs_html.append(
            f'<button type="button" class="tab" data-cat="{html.escape(cat)}">'
            f'{html.escape(cat)}<span class="cnt">{cnt}</span></button>'
        )

    static_list_html = render_static_cards(articles)
    series_html = render_series_html(series_list)
    articles_json = json.dumps(articles, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{html.escape(site["pageTitle"])}</title>
<meta name="description" content="{html.escape(site["description"])}">
<style>
:root{{
  --ink:#1a1a1a;--muted:#66625c;--faint:#9a968e;--bg:#fdfcfa;--panel:#ffffff;
  --line:#e8e4dc;--line2:#d9d4ca;--accent:#2b6cb0;--accent-soft:#eaf2fb;
  --code-bg:#f4f2ed;--mark-bg:#fff3c4;--mark-ink:#1a1a1a;
}}
@media (prefers-color-scheme: dark){{:root{{
  --ink:#e9e7e2;--muted:#a5a29b;--faint:#7d7a74;--bg:#171614;--panel:#1e1d1a;
  --line:#2f2d28;--line2:#3b3833;--accent:#7fb2e8;--accent-soft:#1c2a3a;
  --code-bg:#252320;--mark-bg:#4a3d14;--mark-ink:#f7efe0;
}}}}
*{{box-sizing:border-box}}
body{{
  margin:0;background:var(--bg);color:var(--ink);
  font-family:"Hiragino Sans GB","PingFang SC","Noto Sans CJK SC",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
  font-size:17px;line-height:1.75;letter-spacing:.012em;-webkit-font-smoothing:antialiased;
}}
.wrap{{max-width:46rem;margin:0 auto;padding:4.5rem 1.5rem 6rem}}
.eyebrow{{font-size:.7rem;letter-spacing:.16em;color:var(--faint);font-weight:600;margin-bottom:.75rem}}
h1{{font-size:2.1rem;line-height:1.25;margin:0 0 .9rem;letter-spacing:-.018em}}
.lede{{color:var(--muted);margin:0 0 2.2rem;max-width:36rem}}

/* Search & controls */
.controls{{margin-bottom:1.6rem}}
.search-wrap{{position:relative;margin-bottom:1rem}}
.search-input{{
  width:100%;padding:.65rem 2.6rem .65rem 2.35rem;border:1px solid var(--line2);
  border-radius:.6rem;background:var(--panel);color:var(--ink);font:inherit;font-size:.94rem;
  outline:none;transition:border-color .15s,box-shadow .15s;
}}
.search-input:focus{{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}}
.search-input::placeholder{{color:var(--faint)}}
.search-icon{{
  position:absolute;left:.8rem;top:50%;transform:translateY(-50%);
  width:16px;height:16px;color:var(--faint);pointer-events:none;
}}
.search-kbd{{
  position:absolute;right:.7rem;top:50%;transform:translateY(-50%);
  font-size:.74rem;color:var(--faint);border:1px solid var(--line2);border-radius:.3rem;
  padding:.05rem .38rem;line-height:1.4;pointer-events:none;background:var(--bg);
}}
.search-clear{{
  position:absolute;right:.55rem;top:50%;transform:translateY(-50%);
  border:none;background:transparent;color:var(--faint);cursor:pointer;
  font-size:1.05rem;line-height:1;padding:.25rem .4rem;display:none;
}}
.search-clear:hover{{color:var(--ink)}}
.search-wrap.has-value .search-kbd{{display:none}}
.search-wrap.has-value .search-clear{{display:block}}

.toolbar{{
  display:flex;align-items:center;justify-content:space-between;gap:.75rem;flex-wrap:wrap;
}}
.tabs{{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center}}
.tab{{
  border:1px solid transparent;background:transparent;color:var(--muted);
  font:inherit;font-size:.84rem;padding:.26rem .65rem;border-radius:999px;
  cursor:pointer;transition:background .15s,color .15s,border-color .15s;
  display:inline-flex;align-items:center;gap:.35rem;
}}
.tab:hover{{color:var(--ink);background:var(--code-bg)}}
.tab.active{{background:var(--accent-soft);color:var(--accent);font-weight:600}}
.tab .cnt{{font-size:.74rem;opacity:.75}}

.view-switch{{
  display:inline-flex;border:1px solid var(--line);border-radius:.45rem;
  overflow:hidden;background:var(--panel);
}}
.view-btn{{
  border:none;background:transparent;color:var(--muted);font:inherit;font-size:.78rem;
  padding:.24rem .58rem;cursor:pointer;transition:background .15s,color .15s;
}}
.view-btn+.view-btn{{border-left:1px solid var(--line)}}
.view-btn:hover{{color:var(--ink)}}
.view-btn.active{{background:var(--accent-soft);color:var(--accent);font-weight:600}}

.active-filters{{
  display:none;align-items:center;gap:.5rem;flex-wrap:wrap;
  margin-top:.85rem;font-size:.82rem;color:var(--muted);
}}
.active-filters.show{{display:flex}}
.filter-chip{{
  display:inline-flex;align-items:center;gap:.35rem;padding:.15rem .55rem;
  border-radius:999px;background:var(--accent-soft);color:var(--accent);font-weight:600;
}}
.filter-chip button{{
  border:none;background:transparent;color:inherit;cursor:pointer;padding:0;font-size:.95rem;line-height:1;
}}
.reset-btn{{
  border:none;background:transparent;color:var(--faint);cursor:pointer;
  font:inherit;font-size:.8rem;text-decoration:underline;padding:0 .2rem;
}}
.reset-btn:hover{{color:var(--ink)}}

/* Series box */
.series-box{{
  margin:0 0 1.6rem;border:1px solid var(--line);border-radius:.65rem;
  background:var(--panel);overflow:hidden;
}}
.series-box summary{{
  list-style:none;cursor:pointer;padding:.75rem 1rem;
  display:flex;align-items:center;justify-content:space-between;gap:.75rem;
  font-size:.88rem;user-select:none;
}}
.series-box summary::-webkit-details-marker{{display:none}}
.series-label{{font-weight:600;color:var(--ink)}}
.series-label::before{{content:"▸ ";color:var(--accent);font-size:.8rem}}
.series-box[open] .series-label::before{{content:"▾ "}}
.series-hint{{font-size:.78rem;color:var(--faint)}}
.series-body{{border-top:1px solid var(--line);padding:.9rem 1rem 1rem;display:grid;gap:1rem}}
.series-head{{display:flex;align-items:baseline;justify-content:space-between;gap:.5rem}}
.series-name{{font-weight:700;font-size:.96rem}}
.series-count{{font-size:.76rem;color:var(--faint)}}
.series-desc{{margin:.25rem 0 .65rem;font-size:.86rem;color:var(--muted);line-height:1.55}}
.series-links{{list-style:none;margin:0;padding:0;display:grid;gap:.35rem}}
.series-links a{{
  display:flex;align-items:baseline;gap:.6rem;padding:.35rem .5rem;border-radius:.4rem;
  text-decoration:none;color:inherit;font-size:.9rem;transition:background .12s;
}}
.series-links a:hover{{background:var(--code-bg)}}
.series-links a:hover .s-title{{color:var(--accent)}}
.s-num{{font-variant-numeric:tabular-nums;font-size:.76rem;font-weight:600;color:var(--accent);flex-shrink:0}}
.s-title{{flex:1;min-width:0}}
.s-meta{{font-size:.76rem;color:var(--faint);flex-shrink:0}}

/* Article list: card view */
.list{{list-style:none;margin:0;padding:0}}
.card{{
  display:block;padding:1.45rem 0;border-top:1px solid var(--line);
  text-decoration:none;color:inherit;
}}
.card:hover h2{{color:var(--accent)}}
.card-top{{
  display:flex;align-items:center;justify-content:space-between;gap:.6rem;
  margin-bottom:.42rem;font-size:.78rem;color:var(--faint);
}}
.cat-badge{{font-weight:600;color:var(--muted)}}
.meta{{display:inline-flex;align-items:center;gap:.4rem;font-variant-numeric:tabular-nums}}
.dot{{opacity:.5}}
.card h2{{margin:0 0 .45rem;font-size:1.18rem;line-height:1.45;font-weight:700;transition:color .15s}}
.card p{{margin:0 0 .75rem;color:var(--muted);font-size:.93rem;line-height:1.65}}
.tags{{display:flex;gap:.42rem;flex-wrap:wrap;align-items:center}}
.tag{{
  border:none;padding:.14rem .55rem;border-radius:.9rem;background:var(--accent-soft);
  color:var(--accent);font:inherit;font-size:.76rem;font-weight:600;cursor:pointer;
  transition:filter .15s,transform .1s;
}}
.tag:hover{{filter:brightness(.94)}}
.tag.selected{{background:var(--accent);color:var(--bg)}}

/* Compact view */
.list.compact .card{{padding:.78rem 0}}
.list.compact .card-top{{display:none}}
.list.compact .card p{{display:none}}
.list.compact .compact-row{{
  display:flex;align-items:baseline;gap:.85rem;flex-wrap:wrap;
}}
.compact-date{{
  font-size:.82rem;color:var(--faint);font-variant-numeric:tabular-nums;
  width:5.8rem;flex-shrink:0;
}}
.compact-title{{
  font-size:1rem;font-weight:600;flex:1;min-width:12rem;line-height:1.45;
  transition:color .15s;
}}
.card:hover .compact-title{{color:var(--accent)}}
.compact-tags{{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center}}

/* Year group */
.year-heading{{
  margin:2rem 0 .2rem;font-size:.82rem;letter-spacing:.1em;color:var(--faint);
  font-weight:700;font-variant-numeric:tabular-nums;
}}
.year-heading:first-child{{margin-top:.4rem}}

/* Full-text search (Pagefind) */
.ft-section{{
  display:none;margin-top:2rem;padding-top:1.4rem;border-top:1px dashed var(--line2);
}}
.ft-section.show{{display:block}}
.ft-head{{
  display:flex;align-items:baseline;justify-content:space-between;gap:.5rem;
  margin-bottom:.8rem;
}}
.ft-title{{font-size:.86rem;font-weight:700;color:var(--muted);letter-spacing:.04em}}
.ft-status{{font-size:.78rem;color:var(--faint)}}
.ft-list{{list-style:none;margin:0;padding:0;display:grid;gap:.75rem}}
.ft-card{{
  display:block;padding:.9rem 1rem;border:1px solid var(--line);border-radius:.55rem;
  background:var(--panel);text-decoration:none;color:inherit;transition:border-color .15s;
}}
.ft-card:hover{{border-color:var(--accent)}}
.ft-card h3{{margin:0 0 .3rem;font-size:.98rem;line-height:1.4}}
.ft-card:hover h3{{color:var(--accent)}}
.ft-excerpt{{margin:0;font-size:.86rem;color:var(--muted);line-height:1.6}}
.ft-excerpt mark{{
  background:var(--mark-bg);color:var(--mark-ink);padding:0 .18rem;border-radius:.2rem;
}}

.empty{{
  padding:2.5rem 0;text-align:center;color:var(--faint);font-size:.94rem;
  border-top:1px solid var(--line);
}}

.foot{{
  margin-top:4rem;padding-top:1.5rem;border-top:1px solid var(--line);
  font-size:.82rem;color:var(--faint);display:flex;justify-content:space-between;
  gap:1rem;flex-wrap:wrap;
}}
@media (max-width:600px){{
  .wrap{{padding:3rem 1.15rem 4.5rem}}
  h1{{font-size:1.75rem}}
  .compact-date{{width:auto}}
}}
@media print{{
  body{{font-size:11pt}}
  .controls,.series-box,.ft-section{{display:none}}
}}
</style>
</head>
<body>
<div class="wrap" data-pagefind-ignore="all">
  <div class="eyebrow">{html.escape(site["eyebrow"])}</div>
  <h1>{html.escape(site["title"])}</h1>
  <p class="lede">{html.escape(site["lede"])}</p>

  <div class="controls">
    <div class="search-wrap" id="searchWrap">
      <svg class="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="11" cy="11" r="7"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line>
      </svg>
      <input class="search-input" id="searchInput" type="search" placeholder="搜索标题、标签或文章正文..." autocomplete="off" aria-label="搜索调研报告">
      <span class="search-kbd" aria-hidden="true">/</span>
      <button type="button" class="search-clear" id="searchClear" aria-label="清空搜索">×</button>
    </div>

    <div class="toolbar">
      <div class="tabs" id="catTabs" role="tablist" aria-label="分类筛选">
        {"".join(tabs_html)}
      </div>
      <div class="view-switch" id="viewSwitch" role="group" aria-label="视图切换">
        <button type="button" class="view-btn active" data-view="card">卡片</button>
        <button type="button" class="view-btn" data-view="compact">紧凑</button>
        <button type="button" class="view-btn" data-view="year">按年</button>
      </div>
    </div>

    <div class="active-filters" id="activeFilters"></div>
  </div>

  {series_html}

  <div id="listMount">
    <ul class="list" id="articleList">
{static_list_html}
    </ul>
  </div>

  <section class="ft-section" id="ftSection" aria-live="polite">
    <div class="ft-head">
      <span class="ft-title">正文全文命中</span>
      <span class="ft-status" id="ftStatus"></span>
    </div>
    <ul class="ft-list" id="ftList"></ul>
  </section>

  <div class="foot">
    <span>{html.escape(site["footer"])}</span>
    <span id="totalStat">共 {len(articles)} 篇调研</span>
  </div>
</div>

<script>
const ARTICLES = {articles_json};

const state = {{
  q: "",
  cat: "",
  tag: "",
  view: "card"
}};

const searchWrap = document.getElementById("searchWrap");
const searchInput = document.getElementById("searchInput");
const searchClear = document.getElementById("searchClear");
const catTabs = document.getElementById("catTabs");
const viewSwitch = document.getElementById("viewSwitch");
const activeFilters = document.getElementById("activeFilters");
const listMount = document.getElementById("listMount");
const seriesBox = document.getElementById("seriesBox");
const ftSection = document.getElementById("ftSection");
const ftStatus = document.getElementById("ftStatus");
const ftList = document.getElementById("ftList");
const totalStat = document.getElementById("totalStat");

function esc(s) {{
  return String(s || "").replace(/[&<>"']/g, c => (
    {{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]
  ));
}}

function readUrlState() {{
  const p = new URLSearchParams(location.search);
  if (p.get("q")) state.q = p.get("q");
  if (p.get("cat")) state.cat = p.get("cat");
  if (p.get("tag")) state.tag = p.get("tag");
  const v = p.get("view");
  if (v === "card" || v === "compact" || v === "year") {{
    state.view = v;
  }} else {{
    try {{
      const saved = localStorage.getItem("rp_view");
      if (saved === "card" || saved === "compact" || saved === "year") state.view = saved;
    }} catch (_) {{}}
  }}
  searchInput.value = state.q;
}}

function syncUrlState() {{
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.cat) p.set("cat", state.cat);
  if (state.tag) p.set("tag", state.tag);
  if (state.view !== "card") p.set("view", state.view);
  const qs = p.toString();
  const next = qs ? `${{location.pathname}}?${{qs}}` : location.pathname;
  history.replaceState(null, "", next);
}}

function matchArticle(a) {{
  if (state.cat && a.category !== state.cat) return false;
  if (state.tag && !(a.tags || []).includes(state.tag)) return false;
  if (state.q) {{
    const needle = state.q.toLowerCase();
    const hay = [a.title, a.desc, a.category, a.date, ...(a.tags || [])].join(" ").toLowerCase();
    if (!hay.includes(needle)) return false;
  }}
  return true;
}}

function cardItemHtml(a, compact) {{
  const tags = (a.tags || []).map(t => {{
    const sel = t === state.tag ? " selected" : "";
    return `<button type="button" class="tag${{sel}}" data-tag="${{esc(t)}}">${{esc(t)}}</button>`;
  }}).join("");

  if (compact) {{
    return `<li class="item"><a class="card" href="${{esc(a.href)}}">` +
      `<div class="compact-row">` +
      `<span class="compact-date">${{esc(a.date)}}</span>` +
      `<span class="compact-title">${{esc(a.title)}}</span>` +
      `<span class="compact-tags">${{tags}}</span>` +
      `</div></a></li>`;
  }}

  const meta = [a.date, a.readingTime].filter(Boolean).map(x => `<span>${{esc(x)}}</span>`).join('<span class="dot">·</span>');
  const desc = a.desc ? `<p>${{esc(a.desc)}}</p>` : "";
  return `<li class="item"><a class="card" href="${{esc(a.href)}}">` +
    `<div class="card-top"><span class="cat-badge">${{esc(a.category)}}</span><span class="meta">${{meta}}</span></div>` +
    `<h2>${{esc(a.title)}}</h2>` +
    desc +
    `<div class="tags">${{tags}}</div>` +
    `</a></li>`;
}}

function render() {{
  searchWrap.classList.toggle("has-value", Boolean(state.q));

  catTabs.querySelectorAll(".tab").forEach(btn => {{
    btn.classList.toggle("active", btn.dataset.cat === state.cat);
  }});
  viewSwitch.querySelectorAll(".view-btn").forEach(btn => {{
    btn.classList.toggle("active", btn.dataset.view === state.view);
  }});

  if (seriesBox) {{
    seriesBox.style.display = (state.q || state.cat || state.tag) ? "none" : "";
  }}

  const chips = [];
  if (state.tag) {{
    chips.push(`<span class="filter-chip">标签：${{esc(state.tag)}}<button type="button" id="clearTag" aria-label="清除标签">×</button></span>`);
  }}
  if (chips.length) {{
    activeFilters.innerHTML = chips.join("") + `<button type="button" class="reset-btn" id="resetAll">重置筛选</button>`;
    activeFilters.classList.add("show");
  }} else {{
    activeFilters.innerHTML = "";
    activeFilters.classList.remove("show");
  }}

  const filtered = ARTICLES.filter(matchArticle);
  totalStat.textContent = filtered.length === ARTICLES.length
    ? `共 ${{ARTICLES.length}} 篇调研`
    : `显示 ${{filtered.length}} / ${{ARTICLES.length}} 篇调研`;

  if (!filtered.length) {{
    listMount.innerHTML = `<div class="empty">当前筛选条件下暂无匹配文章${{state.q ? "（正在检索文章正文...）" : ""}}</div>`;
  }} else if (state.view === "year") {{
    const groups = new Map();
    for (const a of filtered) {{
      const y = a.year || "其他";
      if (!groups.has(y)) groups.set(y, []);
      groups.get(y).push(a);
    }}
    let htmlStr = "";
    for (const [year, items] of groups.entries()) {{
      htmlStr += `<div class="year-heading">${{esc(year)}}（${{items.length}}）</div>`;
      htmlStr += `<ul class="list compact">${{items.map(a => cardItemHtml(a, true)).join("")}}</ul>`;
    }}
    listMount.innerHTML = htmlStr;
  }} else {{
    const isCompact = state.view === "compact";
    listMount.innerHTML = `<ul class="list${{isCompact ? " compact" : ""}}">${{filtered.map(a => cardItemHtml(a, isCompact)).join("")}}</ul>`;
  }}

  syncUrlState();
}}

// Pagefind progressive full-text search
let pagefindMod = null;
let pagefindFailed = false;
let ftTimer = null;
let ftReqId = 0;

async function ensurePagefind() {{
  if (pagefindMod) return pagefindMod;
  if (pagefindFailed) return null;
  try {{
    pagefindMod = await import("./pagefind/pagefind.js");
    await pagefindMod.init();
    return pagefindMod;
  }} catch (_) {{
    pagefindFailed = true;
    return null;
  }}
}}

function scheduleFullTextSearch() {{
  clearTimeout(ftTimer);
  const q = state.q.trim();
  if (!q) {{
    ftSection.classList.remove("show");
    ftList.innerHTML = "";
    return;
  }}
  const myId = ++ftReqId;
  ftTimer = setTimeout(async () => {{
    const pf = await ensurePagefind();
    if (!pf || myId !== ftReqId) {{
      const emptyEl = listMount.querySelector(".empty");
      if (emptyEl && pagefindFailed) emptyEl.textContent = "当前筛选条件下暂无匹配文章";
      return;
    }}
    ftSection.classList.add("show");
    ftStatus.textContent = "检索中...";
    try {{
      const res = await pf.search(q);
      if (myId !== ftReqId) return;
      const top = res.results.slice(0, 8);
      if (!top.length) {{
        ftStatus.textContent = "正文无额外命中";
        ftList.innerHTML = "";
        const emptyEl = listMount.querySelector(".empty");
        if (emptyEl) emptyEl.textContent = "标题、标签与正文均未找到匹配内容";
        return;
      }}
      const items = await Promise.all(top.map(r => r.data()));
      if (myId !== ftReqId) return;
      ftStatus.textContent = `命中 ${{res.results.length}} 篇`;
      ftList.innerHTML = items.map(item => {{
        const relUrl = "./" + String(item.url || "").replace(/^\\/+/, "");
        const title = (item.meta && item.meta.title) || relUrl;
        return `<li><a class="ft-card" href="${{esc(relUrl)}}"><h3>${{esc(title)}}</h3><p class="ft-excerpt">${{item.excerpt || ""}}</p></a></li>`;
      }}).join("");
      const emptyEl = listMount.querySelector(".empty");
      if (emptyEl) emptyEl.textContent = "标题与标签未直接命中，请查看下方正文搜索结果";
    }} catch (_) {{
      ftSection.classList.remove("show");
    }}
  }}, 180);
}}

// Events
searchInput.addEventListener("input", () => {{
  state.q = searchInput.value;
  render();
  scheduleFullTextSearch();
}});

searchClear.addEventListener("click", () => {{
  state.q = "";
  searchInput.value = "";
  render();
  scheduleFullTextSearch();
  searchInput.focus();
}});

catTabs.addEventListener("click", e => {{
  const btn = e.target.closest(".tab");
  if (!btn) return;
  state.cat = btn.dataset.cat || "";
  render();
}});

viewSwitch.addEventListener("click", e => {{
  const btn = e.target.closest(".view-btn");
  if (!btn) return;
  state.view = btn.dataset.view;
  try {{ localStorage.setItem("rp_view", state.view); }} catch (_) {{}}
  render();
}});

listMount.addEventListener("click", e => {{
  const tagBtn = e.target.closest(".tag");
  if (!tagBtn) return;
  e.preventDefault();
  e.stopPropagation();
  const clicked = tagBtn.dataset.tag || "";
  state.tag = state.tag === clicked ? "" : clicked;
  render();
}});

activeFilters.addEventListener("click", e => {{
  if (e.target.id === "clearTag") {{
    state.tag = "";
    render();
  }} else if (e.target.id === "resetAll") {{
    state.q = "";
    state.cat = "";
    state.tag = "";
    searchInput.value = "";
    render();
    scheduleFullTextSearch();
  }}
}});

document.addEventListener("keydown", e => {{
  if (e.key === "/" && document.activeElement !== searchInput && !e.metaKey && !e.ctrlKey && !e.altKey) {{
    e.preventDefault();
    searchInput.focus();
    searchInput.select();
  }} else if (e.key === "Escape" && document.activeElement === searchInput) {{
    if (state.q) {{
      state.q = "";
      searchInput.value = "";
      render();
      scheduleFullTextSearch();
    }} else {{
      searchInput.blur();
    }}
  }}
}});

readUrlState();
render();
if (state.q) scheduleFullTextSearch();
</script>
</body>
</html>
"""


def main() -> None:
    catalog = load_catalog()
    articles = scan_articles()
    html_out = build_html(catalog, articles)
    OUTPUT_PATH.write_text(html_out, encoding="utf-8")
    print(f"Generated {OUTPUT_PATH.relative_to(ROOT)} with {len(articles)} articles.")


if __name__ == "__main__":
    main()
