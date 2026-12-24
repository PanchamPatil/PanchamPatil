#!/usr/bin/env python3
"""Generate real GitHub analytics SVGs for PanchamPatil (dark + light themes).

Uses only the Python standard library so GitHub Actions requires zero pip installs.
Reads live data from GitHub's public API and contribution calendar HTML.
Never fabricates missing metrics: unavailable counts render honestly.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "PanchamPatil")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
ROOT = Path(__file__).resolve().parent.parent
STATS_DIR = ROOT / "assets" / "stats"
README_PATH = ROOT / "README.md"

# Add lowercase repo names here if you want to omit them from the auto-synced README table.
EXCLUDED_FROM_REPO_INDEX = {USERNAME.lower()}
AUTO_REPOS_START = "<!-- AUTO-REPOS:START -->"
AUTO_REPOS_END = "<!-- AUTO-REPOS:END -->"

USER_AGENT = f"{USERNAME}-profile-stats/1.0"

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0D1117",
        "panel": "#161B22",
        "panel_alt": "#11161D",
        "border": "#30363D",
        "border_accent": "#1F3A4D",
        "text": "#F0F6FC",
        "muted": "#8B949E",
        "cyan": "#00E5FF",
        "purple": "#8B5CF6",
        "orange": "#F97316",
        "green": "#10B981",
        "track": "#21262D",
        "grid": "#1E2530",
        "dot0": "#161B22",
        "dot1": "#0E445A",
        "dot2": "#007B99",
        "dot3": "#00B8D4",
        "dot4": "#00E5FF",
        "snake": "#8B5CF6",
        "snake_glow": "#00E5FF",
    },
    "light": {
        "bg": "#FFFFFF",
        "panel": "#F6F8FA",
        "panel_alt": "#EFF3F8",
        "border": "#D0D7DE",
        "border_accent": "#BAE6FD",
        "text": "#0F172A",
        "muted": "#475569",
        "cyan": "#0284C7",
        "purple": "#7C3AED",
        "orange": "#EA580C",
        "green": "#059669",
        "track": "#E2E8F0",
        "grid": "#E5E7EB",
        "dot0": "#EBEDF0",
        "dot1": "#BAE6FD",
        "dot2": "#38BDF8",
        "dot3": "#0284C7",
        "dot4": "#0369A1",
        "snake": "#7C3AED",
        "snake_glow": "#0284C7",
    },
}

LANG_COLORS: dict[str, str] = {
    "Shell": "#00E5FF",
    "Python": "#3572A5",
    "HTML": "#F97316",
    "CSS": "#8B5CF6",
    "JavaScript": "#FACC15",
    "TypeScript": "#3178C6",
    "PHP": "#777BB4",
    "Dart": "#00B4AB",
    "Dockerfile": "#2496ED",
    "C": "#94A3B8",
    "C++": "#F472B6",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
}

LANG_COLORS_LIGHT: dict[str, str] = {
    "Shell": "#0284C7",
    "Python": "#1D4ED8",
    "HTML": "#EA580C",
    "CSS": "#7C3AED",
    "JavaScript": "#CA8A04",
    "TypeScript": "#2563EB",
    "PHP": "#6D28D9",
    "Dart": "#0D9488",
    "Dockerfile": "#0369A1",
    "C": "#475569",
    "C++": "#DB2777",
    "Go": "#0891B2",
    "Rust": "#C2410C",
}

MONO = "JetBrains Mono, Fira Code, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "Space Grotesk, Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif"


def http_get(url: str, accept: str = "application/vnd.github+json") -> str:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_json(url: str) -> Any:
    return json.loads(http_get(url))


def fetch_contributions(username: str) -> dict[str, Any]:
    """Fetch last-year contribution grid from GitHub's public contributions endpoint."""
    url = f"https://github.com/users/{username}/contributions"
    raw = http_get(url, accept="text/html")

    total_match = re.search(r"([\d,]+)\s+contributions?\s+in the last year", raw)
    total_year = int(total_match.group(1).replace(",", "")) if total_match else 0

    # Map tooltip element ID -> contribution count
    id_counts: dict[str, int] = {}
    for m in re.finditer(r'for="([^"]+)"[^>]*>([^<]+)</tool-tip>', raw):
        tid, label = m.group(1), m.group(2).strip()
        if "No contributions" in label:
            id_counts[tid] = 0
        else:
            cm = re.search(r"(\d+)\s+contribution", label)
            id_counts[tid] = int(cm.group(1)) if cm else 0

    days: list[dict[str, Any]] = []
    for m in re.finditer(r"<td\b[^>]*>", raw):
        tag = m.group(0)
        dm = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        lm = re.search(r'data-level="(\d)"', tag)
        im = re.search(r'id="([^"]+)"', tag)
        if not dm or not lm:
            continue
        date_str = dm.group(1)
        level = int(lm.group(1))
        count = id_counts.get(im.group(1), 0) if im else 0
        days.append({"date": date_str, "level": level, "count": count})

    days.sort(key=lambda d: d["date"])
    if not total_year and days:
        total_year = sum(d["count"] for d in days)

    return {"total_last_year": total_year, "days": days}


def compute_streaks_and_monthly(days: list[dict[str, Any]]) -> dict[str, Any]:
    if not days:
        return {
            "active_days": 0,
            "longest_streak": 0,
            "current_streak": 0,
            "peak_count": 0,
            "peak_date": "—",
            "monthly": [],
        }

    longest = 0
    running = 0
    peak_count = 0
    peak_date = "—"
    active_days = 0

    for d in days:
        if d["count"] > 0:
            active_days += 1
            running += 1
            if running > longest:
                longest = running
            if d["count"] >= peak_count:
                peak_count = d["count"]
                peak_date = d["date"]
        else:
            running = 0

    # Current streak counting back from latest day (allowing today=0 if yesterday>0)
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["count"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["count"] > 0:
        current += 1
        idx -= 1

    # Aggregate last 12 months
    buckets: dict[str, int] = {}
    for d in days:
        ym = d["date"][:7]
        buckets[ym] = buckets.get(ym, 0) + d["count"]

    sorted_keys = sorted(buckets.keys())[-12:]
    monthly = []
    for ym in sorted_keys:
        parsed = dt.date(int(ym[:4]), int(ym[5:7]), 1)
        monthly.append({"ym": ym, "label": parsed.strftime("%b"), "count": buckets[ym]})

    return {
        "active_days": active_days,
        "longest_streak": longest,
        "current_streak": current,
        "peak_count": peak_count,
        "peak_date": peak_date,
        "monthly": monthly,
    }


def collect_stats(username: str) -> dict[str, Any]:
    user = fetch_json(f"https://api.github.com/users/{username}")
    repos = fetch_json(f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=pushed")
    own_repos = [r for r in repos if not r.get("fork")]
    own_repos.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)

    repo_index = []
    for r in own_repos:
        rname = str(r.get("name", ""))
        if rname.lower() in EXCLUDED_FROM_REPO_INDEX:
            continue
        repo_index.append(
            {
                "name": rname,
                "url": str(r.get("html_url", "")),
                "description": (r.get("description") or "").strip(),
                "language": str(r.get("language") or "—"),
                "stars": int(r.get("stargazers_count", 0)),
                "forks": int(r.get("forks_count", 0)),
                "pushed_at": str(r.get("pushed_at") or "")[:10],
            }
        )

    total_stars = sum(int(r.get("stargazers_count", 0)) for r in own_repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in own_repos)

    lang_bytes: dict[str, int] = {}
    primary_langs: dict[str, int] = {}
    for r in own_repos:
        if r.get("language"):
            pl = str(r["language"])
            primary_langs[pl] = primary_langs.get(pl, 0) + 1
        try:
            langs = fetch_json(r["languages_url"])
            for k, v in langs.items():
                lang_bytes[k] = lang_bytes.get(k, 0) + int(v)
        except (urllib.error.URLError, KeyError, json.JSONDecodeError):
            continue

    total_bytes = sum(lang_bytes.values())
    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)
    lang_list = [
        {
            "name": name,
            "bytes": b,
            "percent": round((b / total_bytes) * 100, 2) if total_bytes else 0.0,
        }
        for name, b in sorted_langs
    ]

    contrib = fetch_contributions(username)
    streak_info = compute_streaks_and_monthly(contrib["days"])

    created_raw = user.get("created_at", "")[:10]
    try:
        created_year = dt.date.fromisoformat(created_raw).year
    except ValueError:
        created_year = None

    return {
        "username": username,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "member_since": created_raw or "—",
        "member_year": created_year,
        "public_repos": int(user.get("public_repos", len(own_repos))),
        "own_repos_count": len(own_repos),
        "followers": int(user.get("followers", 0)),
        "following": int(user.get("following", 0)),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "contributions_last_year": contrib["total_last_year"],
        "active_days": streak_info["active_days"],
        "longest_streak": streak_info["longest_streak"],
        "current_streak": streak_info["current_streak"],
        "peak_count": streak_info["peak_count"],
        "peak_date": streak_info["peak_date"],
        "monthly": streak_info["monthly"],
        "total_bytes": total_bytes,
        "languages": lang_list,
        "primary_languages": primary_langs,
        "repos": repo_index,
        "days": contrib["days"],
    }


def fmt_bytes(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f} MB"
    if n >= 1_000:
        return f"{n / 1_000:.1f} KB"
    return f"{n} B"


def fmt_short_date(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%b %d, %Y")
    except ValueError:
        return iso


def hud_corners(w: int, h: int, color: str, size: int = 12, inset: int = 10) -> str:
    x1, y1, x2, y2 = inset, inset, w - inset, h - inset
    return (
        f'<path d="M{x1},{y1 + size} L{x1},{y1} L{x1 + size},{y1} '
        f'M{x2 - size},{y1} L{x2},{y1} L{x2},{y1 + size} '
        f'M{x1},{y2 - size} L{x1},{y2} L{x1 + size},{y2} '
        f'M{x2 - size},{y2} L{x2},{y2} L{x2},{y2 - size}" '
        f'fill="none" stroke="{color}" stroke-width="1.25" stroke-opacity="0.7" stroke-linecap="square"/>'
    )


def render_overview_svg(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 540, 232
    items = [
        ("PUBLIC REPOS", str(data["public_repos"]), t["cyan"], "repo"),
        ("STARS EARNED", str(data["total_stars"]), t["orange"], "star"),
        ("CONTRIBUTIONS", str(data["contributions_last_year"]), t["purple"], "commit"),
        ("ACTIVE DAYS", str(data["active_days"]), t["green"], "pulse"),
    ]
    icon_paths = {
        "repo": '<path d="M4 3.5h8a1.5 1.5 0 0 1 1.5 1.5v8.5H5.5a2 2 0 0 0-1.5.7V3.5Z M4 11.5h9.5 M6.5 6.5h4.5" stroke="{c}" stroke-width="1.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        "star": '<path d="M8.5 2.5l1.8 3.6 4 .6-2.9 2.8.7 4-3.6-1.9-3.6 1.9.7-4L2.7 6.7l4-.6z" stroke="{c}" stroke-width="1.35" fill="none" stroke-linejoin="round"/>',
        "commit": '<circle cx="8.5" cy="8.5" r="2.7" stroke="{c}" stroke-width="1.4" fill="none"/><path d="M2 8.5h3.8M11.2 8.5H15" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>',
        "pulse": '<path d="M2 9h3l2-4.5 2.6 8 2-3.5H15" stroke="{c}" stroke-width="1.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    }

    cards_svg = []
    coords = [(24, 68), (278, 68), (24, 134), (278, 134)]
    for (label, value, color, icon_key), (cx, cy) in zip(items, coords):
        icon = icon_paths[icon_key].format(c=color)
        cards_svg.append(
            f'<g transform="translate({cx},{cy})">'
            f'<rect width="238" height="54" rx="8" fill="{t["panel"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="0" y="12" width="2.5" height="30" rx="1.25" fill="{color}" opacity="0.9"/>'
            f'<g transform="translate(14,18)">{icon}</g>'
            f'<text x="40" y="22" font-family="{MONO}" font-size="9.5" letter-spacing="1.2" fill="{t["muted"]}">{label}</text>'
            f'<text x="40" y="42" font-family="{SANS}" font-size="20" font-weight="700" fill="{t["text"]}">{value}</text>'
            f"</g>"
        )

    member_since = html.escape(str(data["member_since"]))
    forks = data["total_forks"]
    followers = data["followers"]
    gen_at = html.escape(data["generated_at"])

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title desc">
  <title id="title">Pancham Patil GitHub Telemetry Overview</title>
  <desc id="desc">Live public GitHub metrics: {data['public_repos']} public repositories, {data['total_stars']} stars, {data['contributions_last_year']} contributions in the last year, {data['active_days']} active days.</desc>
  <defs>
    <linearGradient id="ov-border-{theme_name}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="{t['border']}" stop-opacity="0.8"/>
      <stop offset="100%" stop-color="{t['purple']}" stop-opacity="0.55"/>
    </linearGradient>
    <style>
      .pulse {{ animation: ov-pulse 2.8s ease-in-out infinite; }}
      @keyframes ov-pulse {{ 0%,100% {{ opacity: 0.45; }} 50% {{ opacity: 1; }} }}
      @media (prefers-reduced-motion: reduce) {{ .pulse {{ animation: none; opacity: 1; }} }}
    </style>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="12" fill="{t['bg']}" stroke="url(#ov-border-{theme_name})" stroke-width="1.2"/>
  {hud_corners(w, h, t['cyan'], size=10, inset=8)}
  <g transform="translate(24,22)">
    <circle class="pulse" cx="4" cy="4" r="3.2" fill="{t['cyan']}"/>
    <text x="14" y="8" font-family="{MONO}" font-size="10.5" letter-spacing="1.4" fill="{t['cyan']}">// TELEMETRY · OVERVIEW</text>
    <text x="{w-48}" y="8" text-anchor="end" font-family="{MONO}" font-size="9.5" fill="{t['muted']}">LIVE API SNAPSHOT</text>
    <text x="0" y="30" font-family="{SANS}" font-size="17" font-weight="700" fill="{t['text']}">GitHub Profile Statistics</text>
    <line x1="0" y1="39" x2="{w-48}" y2="39" stroke="{t['border']}" stroke-width="1"/>
  </g>
  {"".join(cards_svg)}
  <g transform="translate(24,209)">
    <text x="0" y="0" font-family="{MONO}" font-size="9.5" fill="{t['muted']}">FORKS: <tspan fill="{t['text']}">{forks}</tspan>  ·  FOLLOWERS: <tspan fill="{t['text']}">{followers}</tspan>  ·  SINCE: <tspan fill="{t['text']}">{member_since}</tspan></text>
    <text x="{w-48}" y="0" text-anchor="end" font-family="{MONO}" font-size="8.5" fill="{t['muted']}">{gen_at}</text>
  </g>
</svg>
"""


def render_languages_svg(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    cmap = LANG_COLORS if theme_name == "dark" else LANG_COLORS_LIGHT
    w, h = 420, 232
    langs = data["languages"][:5]
    if len(data["languages"]) > 5:
        other_bytes = sum(x["bytes"] for x in data["languages"][5:])
        other_pct = round((other_bytes / data["total_bytes"]) * 100, 2) if data["total_bytes"] else 0.0
        langs.append({"name": "Other", "bytes": other_bytes, "percent": other_pct})

    bar_x, bar_y, bar_w, bar_h = 24, 72, w - 48, 12
    segs = []
    cursor = float(bar_x)
    for idx, item in enumerate(langs):
        seg_w = max((item["percent"] / 100.0) * bar_w, 2.0) if item["bytes"] > 0 else 0.0
        if idx == len(langs) - 1:
            seg_w = max((bar_x + bar_w) - cursor, 0.0)
        color = cmap.get(item["name"], t["muted"])
        segs.append(f'<rect x="{cursor:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{color}"/>')
        cursor += seg_w

    rows = []
    row_y0 = 104
    for i, item in enumerate(langs[:5]):
        ry = row_y0 + i * 21
        color = cmap.get(item["name"], t["muted"])
        name = html.escape(item["name"])
        pct = f"{item['percent']:.1f}%"
        sz = fmt_bytes(item["bytes"])
        rows.append(
            f'<g transform="translate(24,{ry})">'
            f'<circle cx="5" cy="4" r="3.6" fill="{color}"/>'
            f'<text x="16" y="7.5" font-family="{SANS}" font-size="11.5" font-weight="600" fill="{t["text"]}">{name}</text>'
            f'<text x="200" y="7.5" font-family="{MONO}" font-size="9.5" fill="{t["muted"]}">{sz}</text>'
            f'<rect x="260" y="1.5" width="70" height="5" rx="2.5" fill="{t["track"]}"/>'
            f'<rect x="260" y="1.5" width="{max(item["percent"]/100.0*70.0, 2.0):.2f}" height="5" rx="2.5" fill="{color}">'
            f'<animate attributeName="width" from="0" to="{max(item["percent"]/100.0*70.0, 2.0):.2f}" dur="0.9s" fill="freeze"/>'
            f'</rect>'
            f'<text x="{w-48}" y="7.5" text-anchor="end" font-family="{MONO}" font-size="10.5" fill="{t["text"]}">{pct}</text>'
            f"</g>"
        )

    total_str = fmt_bytes(data["total_bytes"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title desc">
  <title id="title">Pancham Patil Most Used Languages</title>
  <desc id="desc">Language distribution by byte share across {data['own_repos_count']} public repositories totaling {total_str}.</desc>
  <defs>
    <clipPath id="lang-clip-{theme_name}">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6"/>
    </clipPath>
    <linearGradient id="lg-border-{theme_name}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t['purple']}" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="{t['border']}" stop-opacity="0.8"/>
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0.55"/>
    </linearGradient>
    <style>
      @media (prefers-reduced-motion: reduce) {{ animate {{ display: none; }} }}
    </style>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="12" fill="{t['bg']}" stroke="url(#lg-border-{theme_name})" stroke-width="1.2"/>
  {hud_corners(w, h, t['purple'], size=10, inset=8)}
  <g transform="translate(24,22)">
    <text x="0" y="8" font-family="{MONO}" font-size="10.5" letter-spacing="1.4" fill="{t['purple']}">// CODEBASE · LANGUAGES</text>
    <text x="{w-48}" y="8" text-anchor="end" font-family="{MONO}" font-size="9.5" fill="{t['muted']}">{total_str}</text>
    <text x="0" y="30" font-family="{SANS}" font-size="17" font-weight="700" fill="{t['text']}">Language Share</text>
    <line x1="0" y1="39" x2="{w-48}" y2="39" stroke="{t['border']}" stroke-width="1"/>
  </g>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6" fill="{t['track']}"/>
  <g clip-path="url(#lang-clip-{theme_name})">
    {"".join(segs)}
  </g>
  {"".join(rows)}
  <text x="24" y="214" font-family="{MONO}" font-size="8.6" fill="{t['muted']}">Measured across {data['own_repos_count']} public repos (byte share via GitHub API).</text>
</svg>
"""


def render_streak_activity_svg(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 980, 198
    left_w = 340
    # Left: 3 clean streak KPIs
    peak_date = fmt_short_date(data["peak_date"]) if data["peak_date"] != "—" else "—"
    kpis = [
        ("TOTAL (12M)", str(data["contributions_last_year"]), "last 365 days", t["cyan"]),
        ("LONGEST STREAK", f"{data['longest_streak']}d", "consecutive days", t["purple"]),
        ("PEAK DAY", str(data["peak_count"]), peak_date, t["orange"]),
    ]
    kpi_svg = []
    for i, (label, val, sub, color) in enumerate(kpis):
        kx = 24 + i * 106
        kpi_svg.append(
            f'<g transform="translate({kx},70)">'
            f'<rect width="98" height="94" rx="8" fill="{t["panel"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="14" y="0" width="70" height="2" rx="1" fill="{color}"/>'
            f'<text x="49" y="26" text-anchor="middle" font-family="{MONO}" font-size="8.5" letter-spacing="0.8" fill="{t["muted"]}">{label}</text>'
            f'<text x="49" y="57" text-anchor="middle" font-family="{SANS}" font-size="26" font-weight="700" fill="{color}">{val}</text>'
            f'<text x="49" y="79" text-anchor="middle" font-family="{MONO}" font-size="8.3" fill="{t["muted"]}">{html.escape(sub)}</text>'
            f"</g>"
        )

    # Right: Monthly contribution bar chart (real 12-month buckets)
    monthly = data["monthly"]
    chart_x, chart_y, chart_w, chart_h = left_w + 32, 72, w - (left_w + 56), 74
    max_val = max((m["count"] for m in monthly), default=1) or 1

    grid_lines = []
    for frac in (0.0, 0.5, 1.0):
        gy = chart_y + chart_h - frac * chart_h
        lbl = int(round(max_val * frac))
        grid_lines.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x+chart_w}" y2="{gy:.1f}" '
            f'stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>'
            f'<text x="{chart_x-8}" y="{gy+3:.1f}" text-anchor="end" font-family="{MONO}" font-size="8.2" fill="{t["muted"]}">{lbl}</text>'
        )

    bars = []
    if monthly:
        slot = chart_w / len(monthly)
        bw = min(slot * 0.56, 26.0)
        for i, m in enumerate(monthly):
            cnt = m["count"]
            bx = chart_x + i * slot + (slot - bw) / 2.0
            bh = (cnt / max_val) * chart_h if cnt > 0 else 2.5
            by = chart_y + chart_h - bh
            fill = t["cyan"] if cnt > 0 else t["track"]
            if cnt == max_val and cnt > 0:
                fill = t["orange"]
            opacity = "0.95" if cnt > 0 else "0.7"
            val_label = (
                f'<text x="{bx+bw/2:.1f}" y="{by-5:.1f}" text-anchor="middle" font-family="{MONO}" font-size="8.5" fill="{t["text"]}">{cnt}</text>'
                if cnt > 0
                else ""
            )
            bars.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{fill}" opacity="{opacity}"/>'
                f"{val_label}"
                f'<text x="{bx+bw/2:.1f}" y="{chart_y+chart_h+15}" text-anchor="middle" font-family="{MONO}" font-size="8.8" fill="{t["muted"]}">{m["label"]}</text>'
            )

    current_lbl = f"{data['current_streak']}d current streak"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title desc">
  <title id="title">Pancham Patil Contribution Streak and Monthly Activity</title>
  <desc id="desc">{data['contributions_last_year']} contributions across the last 12 months. Longest streak: {data['longest_streak']} days. Peak day: {data['peak_count']} on {peak_date}.</desc>
  <defs>
    <linearGradient id="sa-border-{theme_name}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.5"/>
      <stop offset="50%" stop-color="{t['border']}" stop-opacity="0.8"/>
      <stop offset="100%" stop-color="{t['orange']}" stop-opacity="0.5"/>
    </linearGradient>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="12" fill="{t['bg']}" stroke="url(#sa-border-{theme_name})" stroke-width="1.2"/>
  {hud_corners(w, h, t['cyan'], size=10, inset=8)}
  <g transform="translate(24,22)">
    <text x="0" y="8" font-family="{MONO}" font-size="10.5" letter-spacing="1.4" fill="{t['cyan']}">// ACTIVITY · STREAK &amp; CADENCE</text>
    <text x="{w-48}" y="8" text-anchor="end" font-family="{MONO}" font-size="9.5" fill="{t['muted']}">{html.escape(current_lbl)} · 12-MONTH WINDOW</text>
    <text x="0" y="30" font-family="{SANS}" font-size="17" font-weight="700" fill="{t['text']}">Contribution Streak &amp; Monthly Activity</text>
    <line x1="0" y1="39" x2="{w-48}" y2="39" stroke="{t['border']}" stroke-width="1"/>
  </g>
  {"".join(kpi_svg)}
  <line x1="{left_w + 10}" y1="70" x2="{left_w + 10}" y2="164" stroke="{t['border']}" stroke-width="1"/>
  {"".join(grid_lines)}
  {"".join(bars)}
  <text x="{chart_x}" y="182" font-family="{MONO}" font-size="8.4" fill="{t['muted']}">SOURCE: github.com/users/{html.escape(data['username'])}/contributions  ·  <tspan fill="{t['orange']}">■</tspan> peak month  <tspan fill="{t['cyan']}">■</tspan> active month</text>
</svg>
"""


def render_snake_fallback_svg(data: dict[str, Any], theme_name: str) -> str:
    """Render an animated baseline contribution grid snake from real day data.

    In production on GitHub, .github/workflows/snake.yml replaces these files
    daily using Platane/snk/svg-only@v3. This ensures immediate local previews
    and first-commit rendering have a real, accurate, animated snake graphic.
    """
    t = THEMES[theme_name]
    days = data["days"]
    # Map real dates onto 53 x 7 grid
    cols = 53
    rows = 7
    cell = 13
    gap = 3
    step = cell + gap
    pad_x = 34
    pad_y = 56
    w = pad_x * 2 + cols * step - gap
    h = pad_y + rows * step + 40

    grid: dict[tuple[int, int], int] = {}
    month_marks: list[tuple[int, str]] = []
    if days:
        first_date = dt.date.fromisoformat(days[0]["date"])
        # GitHub Sunday=0 .. Saturday=6
        sunday_offset = (first_date.weekday() + 1) % 7
        seen_months: set[str] = set()
        for d in days:
            cur = dt.date.fromisoformat(d["date"])
            idx = (cur - first_date).days + sunday_offset
            col = idx // 7
            row = idx % 7
            if 0 <= col < cols and 0 <= row < rows:
                grid[(col, row)] = int(d["level"])
                ym = d["date"][:7]
                if ym not in seen_months and cur.day <= 7:
                    seen_months.add(ym)
                    month_marks.append((col, cur.strftime("%b")))

    dots_palette = [t["dot0"], t["dot1"], t["dot2"], t["dot3"], t["dot4"]]
    cells_svg = []
    for c in range(cols):
        for r in range(rows):
            lvl = grid.get((c, r), 0)
            cx = pad_x + c * step
            cy = pad_y + r * step
            fill = dots_palette[min(max(lvl, 0), 4)]
            stroke = t["border"] if lvl == 0 else "none"
            sw = ' stroke-width="0.6" stroke-opacity="0.55"' if lvl == 0 else ""
            cells_svg.append(
                f'<rect x="{cx}" y="{cy}" width="{cell}" height="{cell}" rx="3" fill="{fill}"'
                + (f' stroke="{stroke}"{sw}' if lvl == 0 else "")
                + "/>"
            )

    # Month labels
    month_svg = [
        f'<text x="{pad_x + col * step}" y="{pad_y - 10}" font-family="{MONO}" font-size="9" fill="{t["muted"]}">{lbl}</text>'
        for col, lbl in month_marks[:12]
    ]

    # Build a smooth serpentine patrol path across the grid for the snake
    pts = []
    for c in range(cols):
        row_order = range(rows) if c % 2 == 0 else range(rows - 1, -1, -1)
        for r in row_order:
            px = pad_x + c * step + cell / 2.0
            py = pad_y + r * step + cell / 2.0
            pts.append((px, py))
    path_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)

    # 4-segment glowing cyber snake gliding smoothly along the real grid
    snake_segments = []
    dur = "32s"
    delays = [0.0, -0.18, -0.34, -0.50]
    radii = [5.2, 4.4, 3.6, 2.8]
    opacities = [1.0, 0.85, 0.65, 0.42]
    fills = [t["snake_glow"], t["snake"], t["snake"], t["snake"]]
    for delay, rad, op, fl in zip(delays, radii, opacities, fills):
        snake_segments.append(
            f'<circle r="{rad}" fill="{fl}" opacity="{op}">'
            f'<animateMotion dur="{dur}" repeatCount="indefinite" begin="{delay}s" path="{path_d}"/>'
            f"</circle>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title desc">
  <title id="title">Pancham Patil Animated Contribution Snake</title>
  <desc id="desc">Animated serpentine scanner traversing the real 365-day GitHub contribution grid ({data['contributions_last_year']} contributions).</desc>
  <defs>
    <filter id="snk-glow-{theme_name}" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.2" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      @media (prefers-reduced-motion: reduce) {{ .snake-layer {{ display: none; }} }}
    </style>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="12" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.2"/>
  {hud_corners(w, h, t['purple'], size=10, inset=8)}
  <text x="{pad_x}" y="28" font-family="{MONO}" font-size="10.5" letter-spacing="1.4" fill="{t['purple']}">// CONTRIBUTION GRID · SNAKE TELEMETRY</text>
  <text x="{w - pad_x}" y="28" text-anchor="end" font-family="{MONO}" font-size="9.5" fill="{t['muted']}">{data['contributions_last_year']} CONTRIBUTIONS · LAST 12 MONTHS</text>
  {"".join(month_svg)}
  {"".join(cells_svg)}
  <g class="snake-layer" filter="url(#snk-glow-{theme_name})">
    {"".join(snake_segments)}
  </g>
  <g transform="translate({pad_x},{h - 18})">
    <text x="0" y="0" font-family="{MONO}" font-size="8.8" fill="{t['muted']}">Auto-regenerated daily via GitHub Actions (Platane/snk)</text>
    <text x="{w - pad_x * 2 - 122}" y="0" text-anchor="end" font-family="{MONO}" font-size="8.6" fill="{t['muted']}">Less</text>
    <rect x="{w - pad_x * 2 - 114}" y="-9" width="11" height="11" rx="2.2" fill="{t['dot0']}" stroke="{t['border']}" stroke-width="0.6"/>
    <rect x="{w - pad_x * 2 - 99}" y="-9" width="11" height="11" rx="2.2" fill="{t['dot1']}"/>
    <rect x="{w - pad_x * 2 - 84}" y="-9" width="11" height="11" rx="2.2" fill="{t['dot2']}"/>
    <rect x="{w - pad_x * 2 - 69}" y="-9" width="11" height="11" rx="2.2" fill="{t['dot3']}"/>
    <rect x="{w - pad_x * 2 - 54}" y="-9" width="11" height="11" rx="2.2" fill="{t['dot4']}"/>
    <text x="{w - pad_x * 2}" y="0" text-anchor="end" font-family="{MONO}" font-size="8.6" fill="{t['muted']}">More</text>
  </g>
</svg>
"""


def render_auto_repos_markdown(data: dict[str, Any]) -> str:
    """Build a clean, GitHub-native auto-synced repository index table."""
    repos = data.get("repos", [])
    if not repos:
        return "_No public repositories found yet._"

    lines = [
        '<h4 align="left"><code>// LIVE PUBLIC REPOSITORY INDEX (AUTO-SYNCED)</code></h4>',
        "",
        "| Repository | Primary Language | Stars | Updated | Description |",
        "| :--- | :--- | :---: | :---: | :--- |",
    ]
    for r in repos:
        name = r["name"].replace("|", "\\|")
        url = r["url"]
        lang = f"`{r['language']}`" if r["language"] and r["language"] != "—" else "—"
        stars = str(r.get("stars", 0))
        updated = r.get("pushed_at") or "—"
        desc = (r.get("description") or "No description added yet.").replace("|", "\\|")
        lines.append(f"| [**{name}**]({url}) | {lang} | {stars} | `{updated}` | {desc} |")

    lines.append("")
    lines.append(f"<sub>Auto-updated daily from the GitHub API (`{data['generated_at']}`). Push a new public repo and it appears here automatically.</sub>")
    return "\n".join(lines)


def update_readme_auto_repos(data: dict[str, Any]) -> bool:
    if not README_PATH.exists():
        return False
    raw = README_PATH.read_text(encoding="utf-8")
    if AUTO_REPOS_START not in raw or AUTO_REPOS_END not in raw:
        return False
    block = f"{AUTO_REPOS_START}\n{render_auto_repos_markdown(data)}\n{AUTO_REPOS_END}"
    pattern = re.compile(
        re.escape(AUTO_REPOS_START) + r".*?" + re.escape(AUTO_REPOS_END),
        re.DOTALL,
    )
    updated = pattern.sub(lambda _: block, raw, count=1)
    if updated != raw:
        README_PATH.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    generate_snake = "--with-snake" in sys.argv

    try:
        data = collect_stats(USERNAME)
    except Exception as exc:
        print(f"[warn] Failed to fetch live stats: {exc}", file=sys.stderr)
        snapshot = STATS_DIR / "stats.json"
        if snapshot.exists():
            print("[info] Using cached stats.json snapshot.", file=sys.stderr)
            data = json.loads(snapshot.read_text(encoding="utf-8"))
        else:
            return 1

    (STATS_DIR / "stats.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    readme_updated = update_readme_auto_repos(data)

    for theme_name in ("dark", "light"):
        suffix = "" if theme_name == "dark" else "-light"
        (STATS_DIR / f"stats-overview{suffix}.svg").write_text(
            render_overview_svg(data, theme_name), encoding="utf-8"
        )
        (STATS_DIR / f"languages{suffix}.svg").write_text(
            render_languages_svg(data, theme_name), encoding="utf-8"
        )
        (STATS_DIR / f"streak-activity{suffix}.svg").write_text(
            render_streak_activity_svg(data, theme_name), encoding="utf-8"
        )
        if generate_snake:
            snake_name = "github-snake-dark.svg" if theme_name == "dark" else "github-snake-light.svg"
            (STATS_DIR / snake_name).write_text(
                render_snake_fallback_svg(data, theme_name), encoding="utf-8"
            )

    print(
        f"[ok] Generated stats SVGs for {USERNAME}: "
        f"{data['public_repos']} repos, {data['total_stars']} stars, "
        f"{data['contributions_last_year']} contributions (12m), "
        f"{len(data['languages'])} languages, readme_updated={readme_updated}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
