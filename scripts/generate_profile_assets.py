#!/usr/bin/env python3
"""Regenerate the SVG cards used by the profile README.

Reads live data from the GitHub GraphQL/REST APIs using GITHUB_TOKEN and
writes assets/stats.svg, assets/langs.svg and assets/activity.svg.
"""

import json
import os
import sys
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

LOGIN = os.environ.get("PROFILE_LOGIN", "ty1972873004")
TOKEN = os.environ.get("GITHUB_TOKEN")
API = "https://api.github.com"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

LANG_COLORS = {
    "Java": "#f59e0b",
    "Dart": "#38bdf8",
    "TypeScript": "#6366f1",
    "Go": "#2dd4bf",
    "Python": "#facc15",
    "Vue": "#42b883",
    "JavaScript": "#eab308",
    "HTML": "#fb7185",
    "Kotlin": "#c084fc",
}


def request(path, method="GET", body=None):
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is required")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "profile-assets-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def graphql(query, variables=None):
    payload = {"query": query}
    if variables:
        payload["variables"] = variables
    out = request("/graphql", "POST", payload)
    if "errors" in out:
        raise RuntimeError(out["errors"])
    return out["data"]


def fetch_user():
    return request(f"/users/{LOGIN}")


def fetch_public_repos():
    repos = []
    page = 1
    while True:
        chunk = request(f"/users/{LOGIN}/repos?per_page=100&page={page}&type=owner&sort=pushed")
        repos.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return [r for r in repos if not r["private"]]


def fetch_contributions(created_at):
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    start_year = int(created_at[:4])
    end_year = datetime.now(timezone.utc).year
    days = {}
    total = 0
    for year in range(start_year, end_year + 1):
        data = graphql(
            query,
            {
                "login": LOGIN,
                "from": f"{year}-01-01T00:00:00Z",
                "to": f"{year}-12-31T23:59:59Z",
            },
        )
        calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
        total += calendar["totalContributions"]
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    return total, days


def fetch_languages(repos):
    totals = defaultdict(int)
    for repo in repos:
        if repo["fork"] or repo["name"] in (LOGIN, f"{LOGIN}.github.io"):
            continue
        try:
            langs = request(f"/repos/{LOGIN}/{repo['name']}/languages")
        except Exception:
            continue
        for name, size in langs.items():
            totals[name] += size
    return totals


def streak(days):
    today = datetime.now(timezone.utc).date()
    current = 0
    cursor = today
    while days.get(cursor.isoformat(), 0) > 0:
        current += 1
        cursor -= timedelta(days=1)
    longest = run = 0
    for key in sorted(days):
        if days[key] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return current, longest


def write(name, content):
    os.makedirs(ASSETS, exist_ok=True)
    path = os.path.join(ASSETS, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    print(f"wrote {path}")


def card_frame(width, height, title, subtitle=""):
    sub = (
        f'<text x="{width - 28}" y="40" text-anchor="end" font-family="{MONO}" '
        f'font-size="12" fill="#64748b">{subtitle}</text>'
        if subtitle
        else ""
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{title}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0b1020"/>
      <stop offset="0.55" stop-color="#0d1428"/>
      <stop offset="1" stop-color="#0a0f1e"/>
    </linearGradient>
    <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#2dd4bf"/>
      <stop offset="1" stop-color="#a78bfa"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="url(#bg)" stroke="#1e293b" stroke-width="1.5"/>
  <rect x="28" y="27" width="4" height="16" rx="2" fill="url(#accent)"/>
  <text x="42" y="40" font-family="{SANS}" font-size="15" font-weight="700" fill="#e2e8f0">{title}</text>
  {sub}
'''


def render_stats(user, repos, contributions):
    width, height = 520, 220
    stars = sum(r["stargazers_count"] for r in repos)
    forks = sum(r["forks_count"] for r in repos)
    current, longest = streak_cache
    since = user["created_at"][:4]
    years = datetime.now(timezone.utc).year - int(since)
    items = [
        ("公开仓库", f"{user['public_repos']}", "repositories"),
        ("获得 Star", f"{stars}", "stargazers"),
        ("关注者", f"{user['followers']}", "followers"),
        ("累计贡献", f"{contributions}", "contributions"),
    ]
    cells = []
    positions = [(28, 96), (268, 96), (28, 158), (268, 158)]
    for (label, value, _), (x, y) in zip(items, positions):
        cells.append(
            f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="30" font-weight="800" '
            f'fill="#f1f5f9">{value}</text>\n'
            f'  <text x="{x}" y="{y + 19}" font-family="{SANS}" font-size="12" '
            f'fill="#8b98ac">{label}</text>'
        )
    body = f'''{card_frame(width, height, "GitHub Stats", f"since {since}")}
  {chr(10).join("  " + c for c in cells).lstrip()}
  <line x1="28" y1="192" x2="{width - 28}" y2="192" stroke="#1e293b" stroke-width="1"/>
  <text x="28" y="211" font-family="{MONO}" font-size="11" fill="#64748b">current streak {current}d · longest {longest}d · {forks} forks</text>
</svg>
'''
    write("stats.svg", body)


def render_langs(totals):
    width, height = 520, 220
    total = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    top = ranked[:4]
    rest = sum(v for _, v in ranked[4:])
    if rest:
        top.append(("Other", rest))
    colors = [LANG_COLORS.get(name, "#64748b") for name, _ in top]
    bar_x, bar_y, bar_w, bar_h, gap = 28, 92, width - 56, 14, 4
    usable = bar_w - gap * (len(top) - 1)
    segs = []
    x = bar_x
    legend = []
    for idx, ((name, size), color) in enumerate(zip(top, colors)):
        seg_w = max(usable * size / total, 3)
        segs.append(
            f'<rect x="{x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" rx="4" fill="{color}"/>'
        )
        pct = size / total * 100
        col = idx % 2
        row = idx // 2
        lx = 28 + col * 240
        ly = 142 + row * 30
        legend.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>'
            f'<text x="{lx + 18}" y="{ly}" font-family="{SANS}" font-size="13" font-weight="600" '
            f'fill="#e2e8f0">{name}</text>'
            f'<text x="{lx + 220}" y="{ly}" text-anchor="end" font-family="{MONO}" font-size="12" '
            f'fill="#8b98ac">{pct:.1f}%</text>'
        )
        x += seg_w + gap
    body = f'''{card_frame(width, height, "Top Languages", "own public repos")}
  {"".join(segs)}
  {chr(10).join("  " + l for l in legend).lstrip()}
</svg>
'''
    write("langs.svg", body)


def render_activity(days):
    width, height = 860, 220
    today = datetime.now(timezone.utc).date()
    # grid ends on the current week's Saturday so columns are full weeks
    end = today + timedelta(days=(5 - today.weekday()) % 7)
    start = end - timedelta(weeks=52, days=6)
    cell, gap = 11, 3
    left, top = 44, 68
    grid_w = 53 * (cell + gap) - gap
    grid_h = 7 * (cell + gap) - gap
    level_color = ["#161d2e", "#0e4429", "#006d32", "#26a641", "#39d353"]

    def level(count):
        if count <= 0:
            return 0
        if count <= 2:
            return 1
        if count <= 5:
            return 2
        if count <= 9:
            return 3
        return 4

    cells = []
    month_labels = []
    seen_month = set()
    year_total = 0
    for col in range(53):
        week_start = start + timedelta(weeks=col)
        for row in range(7):
            day = week_start + timedelta(days=row)
            if day > today:
                continue
            key = day.isoformat()
            count = days.get(key, 0)
            if day.year == today.year:
                year_total += count
            if row == 0 and (day.year, day.month) not in seen_month and day.day <= 7:
                seen_month.add((day.year, day.month))
                month_labels.append(
                    f'<text x="{left + col * (cell + gap)}" y="{top - 10}" font-family="{SANS}" '
                    f'font-size="11" fill="#8b98ac">{day.strftime("%b")}</text>'
                )
            cx = left + col * (cell + gap)
            cy = top + row * (cell + gap)
            if count > 0:
                cells.append(
                    f'<rect x="{cx}" y="{cy}" width="{cell}" height="{cell}" rx="2.5" '
                    f'fill="{level_color[level(count)]}"><title>{key}: {count}</title></rect>'
                )
            else:
                cells.append(
                    f'<rect x="{cx}" y="{cy}" width="{cell}" height="{cell}" rx="2.5" fill="{level_color[0]}"/>'
                )
    weekday_labels = []
    for row, name in [(0, "Mon"), (2, "Wed"), (4, "Fri"), (6, "Sun")]:
        weekday_labels.append(
            f'<text x="{left - 8}" y="{top + row * (cell + gap) + 9}" text-anchor="end" '
            f'font-family="{SANS}" font-size="10" fill="#64748b">{name}</text>'
        )
    legend_x = left + grid_w - 130
    legend_y = top + grid_h + 24
    legend_cells = "".join(
        f'<rect x="{legend_x + 34 + i * (cell + gap)}" y="{legend_y - 10}" width="{cell}" '
        f'height="{cell}" rx="2.5" fill="{c}"/>'
        for i, c in enumerate(level_color)
    )
    body = f'''{card_frame(width, height, "Contribution Activity", f"{year_total} contributions in {today.year}")}
  {"".join(month_labels)}
  {"".join(weekday_labels)}
  {"".join(cells)}
  <text x="{legend_x}" y="{legend_y}" font-family="{SANS}" font-size="11" fill="#8b98ac">Less</text>
  {legend_cells}
  <text x="{legend_x + 34 + 5 * (cell + gap) + 4}" y="{legend_y}" font-family="{SANS}" font-size="11" fill="#8b98ac">More</text>
</svg>
'''
    write("activity.svg", body)


if __name__ == "__main__":
    user = fetch_user()
    repos = fetch_public_repos()
    contributions, days = fetch_contributions(user["created_at"])
    streak_cache = streak(days)
    render_stats(user, repos, contributions)
    render_langs(fetch_languages(repos))
    render_activity(days)
    print(f"stats: repos={user['public_repos']} contributions={contributions} streak={streak_cache}")
