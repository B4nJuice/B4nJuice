#!/usr/bin/env python3
"""Generate grey, theme-aware SVG profile assets from GitHub's API."""

import json
import math
import os
import random
import re
import sys
import textwrap
from datetime import UTC, date, datetime, timedelta
from html import escape
from urllib.request import Request, urlopen

USERNAME = "B4nJuice"
OUT = os.getenv("PROFILE_OUT") or os.path.join(os.path.dirname(__file__), "..", "..", "assets")
FAKE = os.getenv("PROFILE_FAKE") == "1"  # made-up data, no network: for `make preview`
W = 640

TAGLINE = "student @ 42 Lyon"
ABOUT = (
    "I build things in Python and C, and lately a lot of AI-flavoured tools.",
    "Side apps and bots that scratch my own itch.",
)
FACTS = (("school", "42 Lyon"), ("focus", "AI · Python · C"))

LANGUAGES = ("python", "c", "javascript", "typescript", "shell")
TECHNOLOGIES = ("node.js", "git", "linux", "make")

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


def contribution_days():
    """Return (last year's calendar, the year before it) as lists of days."""
    query = """query($login: String!, $from: DateTime!, $to: DateTime!) { user(login: $login) {
      cur: contributionsCollection { ...cal }
      prev: contributionsCollection(from: $from, to: $to) { ...cal } } }
      fragment cal on ContributionsCollection {
      contributionCalendar { weeks { contributionDays { contributionCount date } } } }"""
    now = datetime.now(UTC)
    variables = {"login": USERNAME,
                 "from": (now - timedelta(days=740)).strftime("%Y-%m-%dT00:00:00Z"),
                 "to": (now - timedelta(days=376)).strftime("%Y-%m-%dT00:00:00Z")}
    payload = request("https://api.github.com/graphql",
                      json.dumps({"query": query, "variables": variables}).encode())
    if payload.get("errors"):
        raise RuntimeError(f"GraphQL failed: {payload['errors']}")
    user = payload["data"]["user"]
    return tuple([d for week in user[k]["contributionCalendar"]["weeks"] for d in week["contributionDays"]]
                 for k in ("cur", "prev"))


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


SCENE_W = 250    # width of the scene on the right of the hero
PLANETS = 6      # repos shown


def repositories():
    """Own public repos as (name, total commits, commits in the last 30 days).

    privacy: PUBLIC matters: run locally with a personal token, the API would
    also return private repos.
    """
    query = """query($login: String!, $since: GitTimestamp!) { user(login: $login) {
      repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, orderBy: {field: PUSHED_AT, direction: DESC}) {
        nodes { name defaultBranchRef { target { ... on Commit {
          all: history { totalCount } recent: history(since: $since) { totalCount } } } } } } } }"""
    since = (datetime.now(UTC) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = request("https://api.github.com/graphql",
                      json.dumps({"query": query, "variables": {"login": USERNAME, "since": since}}).encode())
    if payload.get("errors"):
        raise RuntimeError(f"GraphQL failed: {payload['errors']}")
    repos = []
    for node in payload["data"]["user"]["repositories"]["nodes"]:
        target = (node["defaultBranchRef"] or {}).get("target") or {}
        if node["name"] != USERNAME and "all" in target:  # skip this profile repo and empty ones
            repos.append((node["name"], target["all"]["totalCount"], target["recent"]["totalCount"]))
    return repos


def solar_system(repos, x0, height):
    """Repos orbiting the sun: size = commits, speed = commits in the last 30 days.

    Orbits are ellipses (a tilted disc seen from above); each planet rides its
    orbit with animateMotion, so the browser moves it smoothly.
    """
    repos = sorted(repos, key=lambda r: -r[1])[:PLANETS]
    cx, cy = x0 + SCENE_W / 2, height * 0.46
    most = max((r[1] for r in repos), default=1) or 1
    # the sun, breathing slowly
    body = (f'<circle cx="{cx}" cy="{cy}" r="13" class="tn ln"><animate attributeName="r" values="12;15;12" '
            f'dur="4s" repeatCount="indefinite" calcMode="spline" keySplines="0.45 0 0.55 1;0.45 0 0.55 1"/></circle>'
            f'<circle cx="{cx}" cy="{cy}" r="7" class="dot"/>')
    planets = ""
    for i, (name, commits, recent) in enumerate(sorted(repos, key=lambda r: -r[2])):  # busiest closest
        rx = 28 + i * 72 / max(len(repos) - 1, 1)  # outer orbit + half a label stays in the scene
        ry = rx * 0.55
        orbit = (f"M{cx + rx:.1f} {cy:.1f}A{rx:.1f} {ry:.1f} 0 1 1 {cx - rx:.1f} {cy:.1f}"
                 f"A{rx:.1f} {ry:.1f} 0 1 1 {cx + rx:.1f} {cy:.1f}")
        body += f'<path d="{orbit}" class="ln" stroke-dasharray="1 4"/>'
        r = 2.5 + 5 * math.sqrt(commits / most)
        period = 60 / (1 + math.sqrt(recent))  # quiet repos crawl, busy ones spin (60s .. ~8s)
        phase = (i * 0.37 % 1) * period          # spread them around their orbits
        planets += (f'<g><circle r="{r:.1f}" class="{"dot" if recent else "bar"}"/>'
                    f'{t(name if len(name) <= 12 else name[:11] + "…", 0, -r - 4, "tx" if recent else "mu", 9, anchor="middle")}'
                    f'<animateMotion path="{orbit}" dur="{period:.1f}s" begin="-{phase:.1f}s" '
                    f'repeatCount="indefinite"/></g>')
    body += planets
    body += t("repos · size = commits · speed = last 30 days", cx, height - 2, "mu", 9, anchor="middle")
    return body


def make_hero(repos):
    body = t(USERNAME, 0, 34, "hi", 30, 700)
    body += t(TAGLINE, text_width(USERNAME, 30) + 14, 34, "mu", 13)
    y = 66
    for paragraph in ABOUT:
        for line in textwrap.wrap(paragraph, 50):
            body += t(line, 0, y, "tx", 12)
            y += 19
    y += 14
    x = 0
    for key, value in FACTS:
        body += (f'<text x="{x}" y="{y}" font-size="11"><tspan class="mu">{escape(key)}</tspan>'
                 f'<tspan class="hi" dx="8">{escape(value)}</tspan></text>')
        x += 180
    height = max(y + 10, 170)
    write("hero.svg", svg(height, body + solar_system(repos, W - SCENE_W, height)))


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


def view_count():
    req = Request(f"https://komarev.com/ghpvc/?username={USERNAME}&abbreviated=false",
                  headers={"User-Agent": "profile-generator"})
    with urlopen(req, timeout=30) as response:
        numbers = re.findall(r">([\d,.\s]+)</text>", response.read().decode())
    return int(re.sub(r"\D", "", numbers[-1]))


def make_views():
    try:
        count = f"{1234 if FAKE else view_count():,}".replace(",", " ")
    except Exception as error:
        print(f"view counter unavailable: {error}", file=sys.stderr)
        return  # keep the previous views.svg
    label = "profile views"
    x = W - text_width(label, 10) - 10
    body = (f'<line x1="0" y1="20" x2="{x - text_width(count, 16) - 14:.0f}" y2="20" class="ln" '
            f'stroke-dasharray="1 4" stroke-linecap="round"/>'
            f'{t(count, x - 8, 25, "hi", 16, 700, "end")}{t(label, W, 25, "mu", 10, anchor="end")}')
    write("views.svg", svg(34, body))


def week_streak(counts, today):
    """Consecutive weeks (Sunday to Saturday, like GitHub) with at least one contribution."""
    week = today - timedelta(days=(today.weekday() + 1) % 7)  # this week's Sunday

    def active(start):
        return any(counts.get((start + timedelta(days=i)).isoformat()) for i in range(7))

    if not active(week):
        week -= timedelta(days=7)  # this week isn't over yet
    streak = 0
    while active(week):
        streak += 1
        week -= timedelta(days=7)
    return streak


# flame drawn in a unit box: x centred on 0, base at y = 0, tip at y = -1
FLAME = ((0, 0), [(-.30, 0, -.42, -.17, -.42, -.38),       # round left belly
                  (-.42, -.60, -.22, -.70, -.14, -1.0),    # left side up to the tip
                  (-.02, -.86, .06, -.78, .05, -.64),      # down the inside of the tip
                  (.13, -.70, .21, -.74, .26, -.84),       # up to the small right tongue
                  (.38, -.66, .42, -.52, .42, -.38),       # right side
                  (.42, -.15, .28, 0, 0, 0)])              # back to the base
CORE = ((0, -.06), [(-.17, -.06, -.25, -.16, -.24, -.30),
                    (-.23, -.42, -.12, -.48, -.06, -.64),
                    (.02, -.52, .08, -.48, .12, -.52),
                    (.16, -.44, .25, -.38, .24, -.27),
                    (.23, -.14, .15, -.06, 0, -.06)])


def flame(cx, base, streak):
    """A flame, taller with a longer streak, the streak number inside."""
    height = 62 + 34 * min(1, math.log1p(streak) / math.log1p(52))  # a year of weeks = full size

    def path(shape):
        (x0, y0), curves = shape
        d = f"M{cx + x0 * height:.1f} {base + y0 * height:.1f}"
        for c in curves:
            d += "C" + " ".join(f"{cx + c[i] * height:.1f} {base + c[i + 1] * height:.1f}" for i in (0, 2, 4))
        return d + "Z"

    body = f'<path d="{path(FLAME)}" class="tn st" stroke-width="1.5" stroke-linejoin="round"/>'
    body += f'<path d="{path(CORE)}" class="bar"/>'
    body += t(streak, cx, base - height * 0.2, "hi", round(12 + height * 0.15), 700, "middle")
    body += t("week streak", cx, base + 16, "mu", 10, anchor="middle")
    return body


def make_activity(days, prev_days):
    counts = {d["date"]: d["contributionCount"] for d in prev_days + days}

    def window(end, length=30):  # contributions in the `length` days ending at `end`
        return sum(counts.get((end - timedelta(days=i)).isoformat(), 0) for i in range(length))

    values = [d["contributionCount"] for d in days]
    today = date.fromisoformat(days[-1]["date"])
    year_ago = today - timedelta(days=364)  # same weekday
    # three columns spread like flex `space-evenly`: left stats, flame, right stats
    columns = (((sum(values), "contributions / year"),
                (pct(window(today, 365), window(year_ago, 365)), "year over year")),
               ((window(today), "last 30 days"),
                (pct(window(today), window(today - timedelta(days=30))), "vs previous 30 days")))
    widths = [max(max(text_width(str(v), 24), text_width(l, 10)) for v, l in col) for col in columns]
    flame_w = 90  # widest flame, about 0.84 of its 96 px height
    gap = (W - sum(widths) - flame_w) / 4
    lefts = (gap, W - gap - widths[1])
    body = ""
    for x, col in zip(lefts, columns):
        for row, (value, label) in enumerate(col):
            y = row * 58
            body += t(value, x, y + 30, "hi", 24, 700) + t(label, x, y + 48, "mu", 10)
    flame_cx = gap + widths[0] + gap + flame_w / 2
    body += flame(flame_cx, 100, week_streak(counts, today))

    # weekly totals, and the same weeks one year earlier
    weeks = [date.fromisoformat(d["date"]) for d in days[::7]]
    weekly = [sum(values[i:i + 7]) for i in range(0, len(values), 7)]
    last_year = [sum(counts.get((w - timedelta(days=364 - k)).isoformat(), 0) for k in range(7))
                 for w in weeks]
    top, bottom = 132, 212
    peak = max(weekly + last_year, default=0) or 1
    step = W / max(len(weekly) - 1, 1)

    def points(series):
        return " ".join(f"{i * step:.1f},{bottom - v / peak * (bottom - top):.1f}" for i, v in enumerate(series))

    for frac in (0, 0.5, 1):
        y = bottom - frac * (bottom - top)
        body += f'<line x1="0" y1="{y:.1f}" x2="{W}" y2="{y:.1f}" class="ln" stroke-dasharray="1 4"/>'
    if weekly:
        line = points(weekly)
        body += (f'<polyline points="{points(last_year)}" class="st" stroke-width="1" stroke-opacity=".45" '
                 f'stroke-dasharray="3 3" stroke-linejoin="round"/>')
        body += f'<polygon points="0,{bottom} {line} {W},{bottom}" class="tn"/>'
        body += (f'<polyline points="{line}" class="st" stroke-width="1.6" stroke-linejoin="round" '
                 f'stroke-linecap="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="0">'
                 f'<animate attributeName="stroke-dashoffset" from="1" to="0" dur="1.8s" '
                 f'calcMode="spline" keyTimes="0;1" keySplines="0.16 1 0.3 1"/></polyline>')
    body += t(f"weekly contributions · peak {max(weekly, default=0)} / week", 0, 230, "mu", 10)
    legend_x = W - text_width("last year", 10)
    body += t("last year", W, 230, "mu", 10, anchor="end")
    body += (f'<line x1="{legend_x - 26:.0f}" y1="226" x2="{legend_x - 8:.0f}" y2="226" class="st" '
             f'stroke-opacity=".45" stroke-dasharray="3 3"/>')
    legend_x -= 34 + text_width("this year", 10)
    body += t("this year", legend_x, 230, "mu", 10)
    body += (f'<line x1="{legend_x - 26:.0f}" y1="226" x2="{legend_x - 8:.0f}" y2="226" class="st" '
             f'stroke-width="1.6"/>')
    write("activity.svg", svg(238, body))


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


def pct(now, before):
    if not before:
        return "new" if now else "±0%"
    change = round((now - before) / before * 100)
    return f"×{now / before:.0f}" if change >= 1000 else f"{change:+d}%"


def fake_days():
    """Two years of plausible contributions, same shape as contribution_days()."""
    rng = random.Random(42)
    today = datetime.now(UTC).date()
    start = today - timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)  # a Sunday, like GitHub
    def year(first, last, busy):
        out, day = [], first
        while day <= last:
            mood = 0.5 + 0.5 * math.sin(day.toordinal() / 9)  # busy weeks, quiet weeks
            active = rng.random() < busy * mood * (0.5 if day.weekday() >= 5 else 1)
            out.append({"date": day.isoformat(),
                        "contributionCount": round(rng.randint(1, 4) + 10 * mood) if active else 0})
            day += timedelta(days=1)
        return out
    return year(start, today, 0.6), year(start - timedelta(days=371), start - timedelta(days=1), 0.25)


FAKE_REPOS = (("minishell", 312, 40), ("ai-notes", 140, 25), ("discord-bot", 96, 3),
              ("push_swap", 88, 0), ("dotfiles", 54, 8), ("so_long", 41, 0))


def main():
    days, prev_days = fake_days() if FAKE else contribution_days()
    repos = FAKE_REPOS if FAKE else repositories()
    for name in ("stack", "activity"):
        make_header(name)
    make_hero(repos)
    make_stack()
    make_activity(days, prev_days)
    make_weekday(days)
    make_views()
    if FAKE:
        stages = (1, 4, 12, 26, 52)
        write("flames.svg", svg(130, "".join(flame(64 + i * 128, 104, n) for i, n in enumerate(stages))))


if __name__ == "__main__":
    main()
