"""Draws the profile cards (stelae, annals, languages, Nile graph, project) as SVG.

Usage: GITHUB_TOKEN=... python scripts/cards.py <login> <output folder>
Only the Python standard library is needed. Letter shapes come from glyphs.json
(Della Respira and Noto Sans Egyptian Hieroglyphs, both under the SIL Open Font License).
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

GLYPHS = json.loads((Path(__file__).parent / "glyphs.json").read_text(encoding="utf-8"))

STONE, EDGE = "#120d08", "#5c4320"
GOLD, SAND, DUST = "#dba64a", "#f0dcb2", "#b39a6d"
FAIENCE, CARNELIAN = "#2f9c95", "#b5472f"
FEATURED = "TerraliX"
FEATURED_TEXT = "A land claiming and protection plugin for Paper servers, with sales, rentals and auctions."


# ---------- text as shapes ----------

def width(text, size, font="text", track=0):
    table = GLYPHS[font]
    return sum(table.get(c, table.get("?", [500, ""]))[0] * size / 1000 + track for c in text)


def text(x, y, value, size, fill=SAND, anchor="start", font="text", track=0, extra=""):
    table = GLYPHS[font]
    if anchor != "start":
        x -= width(value, size, font, track) / (2 if anchor == "middle" else 1)
    scale, parts = size / 1000, []
    for c in value:
        advance, path = table.get(c, table.get("?", [500, ""]))
        if path:
            parts.append(f'<path transform="translate({x:.2f} {y:.2f}) scale({scale:.4f})" d="{path}"/>')
        x += advance * scale + track
    return f'<g fill="{fill}" {extra}>{"".join(parts)}</g>'


def wrap(value, size, limit):
    lines, line = [], ""
    for word in value.split():
        trial = f"{line} {word}".strip()
        if width(trial, size) > limit and line:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def escape(value):
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def svg(w, h, label, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{escape(label)}"><title>{escape(label)}</title><defs>{defs}</defs>{body}</svg>\n')


def slab(w, h):
    return (f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="{STONE}" stroke="{EDGE}" stroke-width="1.5"/>'
            f'<rect x="6" y="6" width="{w - 12}" height="{h - 12}" fill="none" stroke="{EDGE}" stroke-width=".75" opacity=".7"/>')


def numerals(n):
    """Egyptian numerals: lotus = 1000, coil of rope = 100, heel bone = 10, stroke = 1."""
    if not 0 < n < 10000:
        return ""
    return "".join(sign * (n // unit % 10) for sign, unit in (("𓆼", 1000), ("𓍢", 100), ("𓎆", 10), ("𓏺", 1)))


# ---------- data ----------

def query(token, body, variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": body, "variables": variables}).encode(),
        {"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    if answer.get("errors"):
        raise SystemExit(f"GitHub returned an error: {answer['errors']}")
    return answer["data"]["user"]


def fetch(login, token):
    base = query(token, """query($login:String!){user(login:$login){
        contributionsCollection{contributionYears}
        pullRequests{totalCount} issues{totalCount}
        repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{
          name description stargazerCount forkCount primaryLanguage{name color}
          languages(first:12,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}}}""",
                 {"login": login})
    days, commits = {}, 0
    for year in base["contributionsCollection"]["contributionYears"]:
        part = query(token, """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
            contributionsCollection(from:$from,to:$to){totalCommitContributions
              contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""",
                     {"login": login, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
                     )["contributionsCollection"]
        commits += part["totalCommitContributions"]
        for week in part["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    # the profile repository itself counts only for the languages, not for the numbers about projects
    every = base["repositories"]["nodes"]
    repos = [r for r in every if r["name"].lower() != login.lower()]
    return {"days": days, "commits": commits, "pulls": base["pullRequests"]["totalCount"],
            "issues": base["issues"]["totalCount"], "repos": repos, "every": every}


def streaks(days, today):
    """Returns ((length, first day, last day) of the current streak, the same for the longest)."""
    runs, run = [], []
    for key in sorted(d for d in days if d <= today.isoformat()):
        date = dt.date.fromisoformat(key)
        if days[key] and run and (date - run[-1]).days == 1:
            run.append(date)
        elif days[key]:
            run = [date]
            runs.append(run)
    pack = lambda r: (len(r), r[0], r[-1]) if r else (0, None, None)
    # a day still in progress does not break the streak
    current = runs[-1] if runs and (today - runs[-1][-1]).days <= 1 else []
    return pack(current), pack(max(runs, key=len, default=[]))


def span(first, last):
    if not first:
        return "waiting for the flood"
    show = lambda d: f"{d:%b} {d.day}"
    return show(first) if first == last else f"{show(first)} – {show(last)}"


# ---------- cards ----------

def stelae(data, today):
    current, longest = streaks(data["days"], today)
    active = sorted(d for d, n in data["days"].items() if n)
    total = sum(data["days"].values())
    since = f"since {dt.date.fromisoformat(active[0]):%b %Y}" if active else "waiting for the flood"
    columns = [(total, "Total contributions", since, 22), (current[0], "Current streak", span(*current[1:]), 0),
               (longest[0], "Longest streak", span(*longest[1:]), 22)]
    w, h, sw, body = 840, 262, 236, ""
    for i, (value, name, note, top) in enumerate(columns):
        x, mid = 26 + i * 276, 26 + i * 276 + sw / 2
        r, y0, main = sw / 2, top + 4, i == 1
        # round-topped stela on its plinth
        body += (f'<path d="M{x} {h - 16}V{y0 + 92}A{r} 92 0 0 1 {x + sw} {y0 + 92}V{h - 16}Z" fill="{STONE}" stroke="{GOLD if main else EDGE}" stroke-width="{2 if main else 1.5}"/>'
                 f'<path d="M{x + 8} {h - 16}V{y0 + 92}A{r - 8} 84 0 0 1 {x + sw - 8} {y0 + 92}V{h - 16}" fill="none" stroke="{EDGE}" stroke-width=".8"/>'
                 f'<rect x="{x - 9}" y="{h - 16}" width="{sw + 18}" height="12" fill="{STONE}" stroke="{GOLD if main else EDGE}" stroke-width="{2 if main else 1.5}"/>')
        # winged sun over each inscription
        cy = y0 + 37
        body += f'<circle cx="{mid}" cy="{cy}" r="8" fill="{CARNELIAN}" stroke="{GOLD}"/>'
        for side in (-1, 1):
            for k in range(4):
                body += (f'<path d="M{mid + side * 11} {cy - 3 + k * 3}Q{mid + side * (30 - k * 3)} {cy - 8 + k * 4} {mid + side * (58 - k * 9)} {cy - 1 + k * 4}" '
                         f'fill="none" stroke="{GOLD}" stroke-width="1.6" stroke-linecap="round"/>')
        number = f"{value:,}"
        body += text(mid, y0 + 116, number, 58 if main else 52, GOLD if main else SAND, "middle")
        signs = numerals(value)
        if signs:
            size = min(36, 190 / max(1, width(signs, 1, "glyph")))
            body += text(mid, h - 90 + (0 if main else 3), signs, size, GOLD, "middle", "glyph", extra=f'opacity=".85" stroke="{GOLD}" stroke-width="14"')
        body += text(mid, h - 56, name, 18.5, SAND, "middle") + text(mid, h - 33, note, 14, DUST, "middle")
    return svg(w, h, f"{total} contributions in total, current streak of {current[0]} days, longest streak of {longest[0]} days", body)


def annals(data):
    rows = [("Commits", data["commits"]), ("Pull requests", data["pulls"]), ("Issues", data["issues"]),
            ("Public projects", len(data["repos"])), ("Stars earned", sum(r["stargazerCount"] for r in data["repos"]))]
    w, h = 412, 214
    body = slab(w, h) + text(24, 41, "Annals", 23, GOLD)
    body += text(w - 24, 45, "𓂀", 34, GOLD, "end", "glyph", extra=f'stroke="{GOLD}" stroke-width="12"')
    for i, (name, value) in enumerate(rows):
        y = 74 + i * 28
        body += text(24, y, name, 17) + text(w - 24, y, f"{value:,}", 18, GOLD, "end")
        a, b = 24 + width(name, 17) + 10, w - 24 - width(f"{value:,}", 18) - 10
        body += f'<path d="M{a:.0f} {y - 3}H{b:.0f}" stroke="{EDGE}" stroke-width="1.4" stroke-dasharray="1.4 6" stroke-linecap="round"/>'
    return svg(w, h, "GitHub annals: " + ", ".join(f"{n} {v}" for n, v in rows), body)


def languages(data):
    sizes = {}
    for repo in data["every"]:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] = sizes.get(edge["node"]["name"], 0) + edge["size"]
    total = sum(sizes.values()) or 1
    top = sorted(sizes.items(), key=lambda kv: -kv[1])[:6]
    paints = [GOLD, FAIENCE, CARNELIAN, "#e9d3a1", "#7d8f4e", "#6c7fb0"]
    w, h, x = 412, 214, 24.0
    body = slab(w, h) + text(24, 41, "Most used languages", 23, GOLD)
    if not top:
        body += text(24, 90, "Nothing carved yet.", 17, DUST)
    room, shares = w - 48, [max(size / total, .012) for _, size in top]
    for i, share in enumerate(shares):
        part = room * share / sum(shares)
        body += f'<rect x="{x:.1f}" y="62" width="{max(part - (2 if i < len(shares) - 1 else 0), 1):.1f}" height="14" fill="{paints[i]}"/>'
        x += part
    for i, (name, size) in enumerate(top):
        cx, y = 24 + (i % 2) * 186, 112 + i // 2 * 32
        share = 100 * size / total
        body += f'<circle cx="{cx + 6}" cy="{y - 5}" r="6" fill="{paints[i]}"/>'
        body += text(cx + 20, y, f"{name} {share:.3g}%" if share >= 99.95 else f"{name} {share:.1f}%" if share >= .1 else f"{name} <0.1%", 16)
    return svg(w, h, "Most used languages: " + ", ".join(f"{n} {100 * s / total:.1f}%" for n, s in top), body)


def nile(data, today):
    dates = [today - dt.timedelta(days=30 - i) for i in range(31)]
    values = [data["days"].get(d.isoformat(), 0) for d in dates]
    w, h, left, right, top, bed = 840, 292, 62, 30, 78, 236
    peak = max(values)
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if peak <= s * 5)
    ceiling = max(step * -(-peak // step), step * 3)
    px = lambda i: left + i * (w - left - right) / 30
    py = lambda v: bed - (bed - top) * v / ceiling
    body = slab(w, h) + text(24, 41, "The flood of the last 31 days", 23, GOLD)
    body += text(w - 24, 40, f"{sum(values)} contributions", 16, DUST, "end")
    for v in range(0, ceiling + 1, step):
        body += f'<path d="M{left} {py(v):.1f}H{w - right}" stroke="{EDGE}" stroke-width=".8" opacity="{.9 if v else 0}"/>'
        body += text(left - 12, py(v) + 5, str(v), 14, DUST, "end")
    # monotone curve, so the water never dips below zero
    pts = [(px(i), py(v)) for i, v in enumerate(values)]
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        m = (x1 + x2) / 2
        d += f"C{m:.1f} {y1:.1f} {m:.1f} {y2:.1f} {x2:.1f} {y2:.1f}"
    low = bed + 13
    area = f"{d}V{low}H{left}Z"
    zig = "M0 5L5 1L10 5L15 1L20 5"
    defs = (f'<linearGradient id="w" x1="0" y1="{top}" x2="0" y2="{low}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#3fb3aa"/><stop offset="1" stop-color="#14504f"/></linearGradient>'
            f'<pattern id="z" width="20" height="9" patternUnits="userSpaceOnUse"><path d="{zig}" fill="none" stroke="#0c2f30" stroke-width="1.3" opacity=".75"/></pattern>')
    body += f'<path d="{area}" fill="url(#w)"/><path d="{area}" fill="url(#z)"/><path d="{d}" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linejoin="round"/>'
    for i, (x, y) in enumerate(pts):
        if values[i]:
            body += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{SAND}" stroke="{STONE}" stroke-width="1.5"/>'
            body += text(x, y - 10, str(values[i]), 14, SAND, "middle")
    for i, date in enumerate(dates):
        if i % 3 == 0:
            label = f"{date:%b} {date.day}" if i == 0 or date.day <= 3 else str(date.day)
            body += text(px(i), h - 20, label, 14, DUST, "middle")
    return svg(w, h, f"Contribution graph: {sum(values)} contributions in the last 31 days, {peak} on the busiest day", body, defs)


def project(data):
    repo = next((r for r in data["repos"] if r["name"] == FEATURED), None) or {
        "name": FEATURED, "description": None, "stargazerCount": 0, "forkCount": 0, "primaryLanguage": {"name": "Java"}}
    w, h = 520, 168
    body = slab(w, h) + text(24, 50, "𓉴", 38, GOLD, font="glyph", extra=f'stroke="{GOLD}" stroke-width="12"')
    body += text(66, 46, repo["name"], 27, GOLD)
    for i, line in enumerate(wrap(repo["description"] or FEATURED_TEXT, 17, w - 48)[:3]):
        body += text(24, 80 + i * 23, line, 17)
    x = 24
    if repo["primaryLanguage"]:
        name = repo["primaryLanguage"]["name"]
        body += f'<circle cx="{x + 6}" cy="{h - 25}" r="6" fill="{GOLD}"/>' + text(x + 20, h - 20, name, 15, DUST)
        x += 20 + width(name, 15) + 26
    for value, one, many in ((repo["stargazerCount"], "star", "stars"), (repo["forkCount"], "fork", "forks")):
        if value:
            label = f"{value:,} {one if value == 1 else many}"
            body += text(x, h - 20, label, 15, DUST)
            x += width(label, 15) + 26
    return svg(w, h, f"{repo['name']}: {repo['description'] or FEATURED_TEXT}", body)


def draw(data, folder, today):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, card in (("stelae", stelae(data, today)), ("annals", annals(data)), ("languages", languages(data)),
                       ("nile", nile(data, today)), ("terralix", project(data))):
        (folder / f"{name}.svg").write_text(card, encoding="utf-8")


if __name__ == "__main__":
    login, folder = sys.argv[1], sys.argv[2]
    draw(fetch(login, os.environ["GITHUB_TOKEN"]), folder, dt.datetime.now(dt.timezone.utc).date())
