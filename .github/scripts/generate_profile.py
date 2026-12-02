#!/usr/bin/env python3
"""Generate grey, theme-aware SVG profile assets from GitHub's API."""

import json
import os
import sys
from datetime import UTC, date, datetime, timedelta
from html import escape
from urllib.request import Request, urlopen

USERNAME = "B4nJuice"
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "assets")
W = 640

TAGLINE = "student @ 42 Lyon"
ABOUT = (
    "I build things in Python and C, and lately a lot of AI-flavoured tools.",
    "Mostly 42 projects, side apps and bots that scratch my own itch.",
)
FACTS = (("school", "42 Lyon"), ("focus", "AI · Python · C"))

LANGUAGES = ("python", "c", "typescript", "javascript", "rust", "shell", "sql")
TECHNOLOGIES = ("svelte", "adonisjs", "node.js", "postgresql", "docker", "git", "linux", "make")

# Greys only: darker in light mode, lighter in dark mode, readable on both.
STYLE = (
    "<style>"
    "text{font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}"
    ".hi{fill:#424a53}.tx{fill:#57606a}.mu{fill:#8c959f}"
    ".ln{stroke:#d0d7de}.st{stroke:#6e7681}.tn{fill:#6e7681;fill-opacity:.10}.dot{fill:#6e7681}.bar{fill:#6e7681;fill-opacity:.28}"
    "@media(prefers-color-scheme:dark){"
    ".hi{fill:#e6edf3}.tx{fill:#c9d1d9}.mu{fill:#8b949e}"
    ".ln{stroke:#30363d}.st{stroke:#adbac7}.tn{fill:#c9d1d9;fill-opacity:.10}.dot{fill:#adbac7}.bar{fill:#adbac7;fill-opacity:.28}}"
    "</style>"
)


def request(url, data=None):
    req = Request(url, data=data, headers={
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "profile-generator",
    })
    token = os.getenv("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "B" + "earer " + token)
    try:
        with urlopen(req, timeout=30) as response:
            return json.load(response)
    except Exception as error:
        print(f"GitHub request failed for {url}: {error}", file=sys.stderr)
        raise


def api(path):
    return request(f"https://api.github.com{path}")


def contribution_days():
    query = """query($login: String!) { user(login: $login) { contributionsCollection {
      contributionCalendar { weeks { contributionDays { contributionCount date } } } } } }"""
    payload = request("https://api.github.com/graphql",
                      json.dumps({"query": query, "variables": {"login": USERNAME}}).encode())
    if payload.get("errors"):
        raise RuntimeError(f"GraphQL failed: {payload['errors']}")
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [d for week in weeks for d in week["contributionDays"]]


def svg(height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" '
            f'viewBox="0 0 {W} {height}" fill="none">{STYLE}{body}</svg>\n')


def t(value, x, y, cls="tx", size=12, weight=400, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{extra}>{escape(str(value))}</text>')


def write(name, content):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
        fh.write(content)


def text_width(label, size):
    return len(label) * size * 0.6


def make_header(name):
    label = f"~/{name}"
    end = 14 + text_width(label, 13) + 10
    body = (f'<rect x="0" y="9" width="6" height="6" rx="1" class="dot"/>'
            f'{t(label, 14, 17, "hi", 13, 600)}'
            f'<line x1="{end:.0f}" y1="12.5" x2="{W}" y2="12.5" class="ln" stroke-dasharray="1 4" stroke-linecap="round"/>')
    write(f"hd-{name}.svg", svg(24, body))


def make_hero():
    body = t(USERNAME, 0, 34, "hi", 30, 700)
    body += t(TAGLINE, text_width(USERNAME, 30) + 14, 34, "mu", 13)
    y = 66
    for line in ABOUT:
        body += t(line, 0, y, "tx", 12)
        y += 19
    y += 14
    x = 0
    for key, value in FACTS:
        body += (f'<text x="{x}" y="{y}" font-size="11"><tspan class="mu">{escape(key)}</tspan>'
                 f'<tspan class="hi" dx="8">{escape(value)}</tspan></text>')
        x += 240
    write("hero.svg", svg(y + 10, body))


def pills(items, x0, y0, col_width, filled):
    body, x, y = "", x0, y0
    for item in items:
        w = text_width(item, 10.5) + (30 if filled else 22)
        if x + w > x0 + col_width:
            x, y = x0, y + 30
        body += f'<rect x="{x}" y="{y}" width="{w:.0f}" height="22" rx="4" class="tn ln"/>'
        tx = x + 11
        if filled:
            body += f'<circle cx="{x + 12}" cy="{y + 11}" r="2.5" class="dot"/>'
            tx += 9
        body += t(item, tx, y + 15, "tx", 10.5)
        x += w + 8
    return body, y + 22


def make_stack():
    half = W / 2
    body = t("languages", 0, 12, "mu", 10, extra=' letter-spacing="1.2"')
    body += t("technologies", half + 10, 12, "mu", 10, extra=' letter-spacing="1.2"')
    body += f'<line x1="{half - 6}" y1="2" x2="{half - 6}" y2="100%" class="ln"/>'
    left, h1 = pills(LANGUAGES, 0, 26, half - 24, True)
    right, h2 = pills(TECHNOLOGIES, half + 10, 26, half - 10, False)
    height = max(h1, h2) + 6
    write("stack.svg", svg(height, body.replace('y2="100%"', f'y2="{height - 4}"') + left + right))


def clip(value, size, width):
    limit = int(width / (size * 0.6))
    return value if len(value) <= limit else value[: limit - 1] + "…"


def make_projects(repos):
    picks = [r for r in repos if not r.get("fork") and not r.get("archived")
             and r["name"] != USERNAME][:4]
    rowh = 46
    body = ""
    for i, repo in enumerate(picks):
        y = i * rowh
        if i:
            body += f'<line x1="0" y1="{y}" x2="{W}" y2="{y}" class="ln"/>'
        body += t(repo["name"], 0, y + 20, "hi", 13, 600)
        desc = repo.get("description")
        if desc:
            body += t(clip(desc, 11, W - 130), 0, y + 37, "mu", 11)
        lang = (repo.get("language") or "").lower()
        if lang:
            body += f'<circle cx="{W - text_width(lang, 11) - 12}" cy="{y + 16}" r="3" class="dot"/>'
            body += t(lang, W, y + 20, "tx", 11, anchor="end")
        pushed = repo.get("pushed_at", "")[:10]
        if pushed:
            body += t(f"updated {pushed}", W, y + 37, "mu", 10, anchor="end")
    if not picks:
        body = t("no public projects yet", 0, 20, "mu", 12)
    write("projects.svg", svg(max(len(picks), 1) * rowh + 4, body))


def streaks(days):
    active = {d["date"] for d in days if d["contributionCount"]}
    current, day = 0, datetime.now(UTC).date()
    if day.isoformat() not in active:
        day -= timedelta(days=1)  # today not over yet
    while day.isoformat() in active:
        current += 1
        day -= timedelta(days=1)
    best = run = 0
    prev = None
    for d in sorted(date.fromisoformat(x) for x in active):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best, prev = max(best, run), d
    return current, best


def make_activity(days):
    values = [d["contributionCount"] for d in days]
    weekly = [sum(values[i:i + 7]) for i in range(0, len(values), 7)]
    total = sum(values)
    current, best = streaks(days)
    stats = ((total, "contributions / year"), (sum(v > 0 for v in values), "active days"),
             (current, "day streak"), (best, "best streak"))
    body = ""
    for i, (value, label) in enumerate(stats):
        x = i * 165
        body += t(value, x, 30, "hi", 24, 700) + t(label, x, 48, "mu", 10)

    top, bottom = 70, 150
    peak = max(weekly, default=0) or 1
    step = W / max(len(weekly) - 1, 1)
    pts = [(i * step, bottom - v / peak * (bottom - top)) for i, v in enumerate(weekly)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    for frac in (0, 0.5, 1):
        y = bottom - frac * (bottom - top)
        body += f'<line x1="0" y1="{y:.1f}" x2="{W}" y2="{y:.1f}" class="ln" stroke-dasharray="1 4"/>'
    if pts:
        body += f'<polygon points="0,{bottom} {line} {W},{bottom}" class="tn"/>'
        body += (f'<polyline points="{line}" class="st" stroke-width="1.6" stroke-linejoin="round" '
                 f'stroke-linecap="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="0">'
                 f'<animate attributeName="stroke-dashoffset" from="1" to="0" dur="1.8s" '
                 f'calcMode="spline" keyTimes="0;1" keySplines="0.16 1 0.3 1"/></polyline>')
    body += t("weekly contributions", 0, 168, "mu", 10)
    body += t(f"peak {max(weekly, default=0)} / week", W, 168, "mu", 10, anchor="end")
    write("activity.svg", svg(176, body))


def make_weekday(days):
    names = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    totals = [0] * 7
    for d in days:
        totals[date.fromisoformat(d["date"]).weekday()] += d["contributionCount"]
    peak = max(totals) or 1
    body, rowh, labelw, barw = "", 18, 40, W - 100
    for i, (name, value) in enumerate(zip(names, totals)):
        y = i * rowh
        w = max(2, value / peak * barw)
        cls = "dot" if value == peak else "bar"
        body += t(name, 0, y + 12, "mu", 10)
        body += f'<rect x="{labelw}" y="{y + 4}" width="{w:.0f}" height="9" rx="2" class="{cls}"/>'
        body += t(value, W, y + 12, "tx", 10, anchor="end")
    write("weekday.svg", svg(7 * rowh, body))


def main():
    repos = api(f"/users/{USERNAME}/repos?per_page=100&sort=pushed")
    days = contribution_days()
    for name in ("stack", "projects", "activity"):
        make_header(name)
    make_hero()
    make_stack()
    make_projects(repos)
    make_activity(days)
    make_weekday(days)


if __name__ == "__main__":
    main()
