"""Builds profile.svg: a terminal-style card with the contribution heatmap,
an ASCII portrait and contribution stats. Run daily by the workflow."""

import datetime as dt
import json
import os
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "slvnvc")
TOKEN = os.environ["GH_TOKEN"]
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      restrictedContributionsCount
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""

BG, PANEL, BORDER = "#0d1117", "#010409", "#30363d"
DIM, TEXT, GREEN = "#7d8590", "#e6edf3", "#3fb950"
LEVELS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]


def fetch():
    body = json.dumps({"query": QUERY, "variables": {"login": USER}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    data = json.load(urllib.request.urlopen(req))
    return data["data"]["user"]["contributionsCollection"]


def stats(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    for i, c in enumerate(reversed(counts)):
        if c:
            current += 1
        elif i > 0:  # today may still be empty
            break
    active = sum(1 for c in counts if c)
    return current, longest, active


def level(count, peak):
    if count == 0:
        return 0
    return min(4, 1 + int(3 * count / max(peak, 1)))


def window(x, y, w, h, title):
    dots = "".join(
        f'<circle cx="{x + 14 + i * 14}" cy="{y + 13}" r="4.5" fill="{c}"/>'
        for i, c in enumerate(["#ff5f57", "#febc2e", "#28c840"])
    )
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{PANEL}" stroke="{BORDER}"/>'
        f"{dots}"
        f'<text x="{x + w / 2}" y="{y + 17}" fill="{DIM}" font-size="11" text-anchor="middle">{escape(title)}</text>'
    )


def build(cc):
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    peak = max((d["contributionCount"] for d in days), default=0)
    current, longest, active = stats(days)
    total = cal["totalContributions"]
    avg = total / active if active else 0

    W = 900
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="620" viewBox="0 0 {W} 620" '
        f'font-family="ui-monospace,SFMono-Regular,Consolas,Menlo,monospace">',
        f'<rect width="{W}" height="620" rx="12" fill="{BG}"/>',
    ]

    # Heatmap
    out.append(window(16, 16, W - 32, 190, f"{USER}@hub ~ $ ./contributions.sh"))
    cell, gap = 11, 3
    gx = (W - len(weeks) * (cell + gap)) / 2
    gy = 58
    month_seen = set()
    for wi, w in enumerate(weeks):
        for d in w["contributionDays"]:
            date = dt.date.fromisoformat(d["date"])
            row = (date.weekday() + 1) % 7
            x, y = gx + wi * (cell + gap), gy + row * (cell + gap)
            out.append(
                f'<rect x="{x:.1f}" y="{y}" width="{cell}" height="{cell}" rx="2" '
                f'fill="{LEVELS[level(d["contributionCount"], peak)]}"/>'
            )
            if date.day <= 7 and row == 0 and date.month not in month_seen:
                month_seen.add(date.month)
                out.append(
                    f'<text x="{x:.1f}" y="{gy - 8}" fill="{DIM}" font-size="10">{date.strftime("%b")}</text>'
                )
    out.append(
        f'<text x="{gx}" y="{gy + 7 * (cell + gap) + 16}" fill="{DIM}" font-size="11">'
        f"{total} contributions in the last year</text>"
    )

    # whoami: portrait + stats
    out.append(window(16, 222, W - 32, 382, f"{USER}@hub ~ $ whoami"))
    lines = open(os.path.join(ROOT, "assets", "portrait.txt"), encoding="utf-8").read().splitlines()
    fs, lh = 5.0, 5.0
    out.append(f'<text x="40" y="250" fill="#c9d1d9" font-size="{fs}" xml:space="preserve">')
    for i, line in enumerate(lines):
        out.append(f'<tspan x="40" dy="{0 if i == 0 else lh}">{escape(line)}</tspan>')
    out.append("</text>")

    sx = 470
    tiles = [
        ("current streak", f"{current}", "days", GREEN),
        ("longest streak", f"{longest}", "days", TEXT),
        ("contributions", f"{total:,}", "last year", TEXT),
        ("active days", f"{active}", "last year", TEXT),
        ("commits", f"{cc['totalCommitContributions']:,}", "public", TEXT),
        ("avg / active day", f"{avg:.1f}", "contributions", TEXT),
    ]
    for i, (label, value, sub, color) in enumerate(tiles):
        x = sx + (i % 2) * 200
        y = 262 + (i // 2) * 62
        out.append(f'<text x="{x}" y="{y}" fill="{DIM}" font-size="11"># {label}</text>')
        out.append(
            f'<text x="{x}" y="{y + 26}" fill="{color}" font-size="24" font-weight="700">{value}'
            f'<tspan fill="{DIM}" font-size="11" font-weight="400" dx="6">{sub}</tspan></text>'
        )

    # Monthly bars (last 12 months)
    months = {}
    for d in days:
        key = d["date"][:7]
        months[key] = months.get(key, 0) + d["contributionCount"]
    keys = sorted(months)[-12:]
    mpeak = max((months[k] for k in keys), default=0) or 1
    out.append(f'<text x="{sx}" y="460" fill="{DIM}" font-size="11"># contributions / month</text>')
    bw, base = 26, 580
    for i, k in enumerate(keys):
        h = 95 * months[k] / mpeak
        x = sx + i * (bw + 6)
        out.append(
            f'<rect x="{x}" y="{base - h:.1f}" width="{bw}" height="{h:.1f}" rx="3" '
            f'fill="{GREEN if months[k] == mpeak else "#238636"}"/>'
        )
        out.append(
            f'<text x="{x + bw / 2}" y="{base + 13}" fill="{DIM}" font-size="9" text-anchor="middle">'
            f"{dt.date.fromisoformat(k + '-01').strftime('%b')[0]}</text>"
        )
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    svg = build(fetch())
    with open(os.path.join(ROOT, "assets", "profile.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    print("profile.svg written")
