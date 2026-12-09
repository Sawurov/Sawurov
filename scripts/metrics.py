#!/usr/bin/env python3
"""Render a matrix/HUD-style GitHub stats card as SVG.

Runs inside GitHub Actions (stdlib only):
    GITHUB_TOKEN=... python scripts/metrics.py <login> dist/metrics.svg
Local preview with fake data:
    python scripts/metrics.py --mock dist/metrics.svg
"""
import base64
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
W, H = 1000, 300
GREEN, DIM, SOFT = "#00ff41", "#3fa35a", "#7fbf8f"
BAR_SHADES = ["#00ff41", "#19d94a", "#2cb552", "#2f9150", "#2a6e43", "#225336"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "matrix-metrics"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    u = data["data"]["user"]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    cc = u["contributionsCollection"]
    return {
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "repos": u["repositories"]["totalCount"],
        "contributed": u["repositoriesContributedTo"]["totalCount"],
        "followers": u["followers"]["totalCount"],
        "langs": langs,
    }


MOCK = {
    "contributions": 1772, "commits": 1204, "prs": 86, "issues": 23, "stars": 41,
    "repos": 49, "contributed": 12, "followers": 29,
    "langs": {"TypeScript": 540000, "JavaScript": 210000, "Python": 90000, "CSS": 60000,
              "PLpgSQL": 30000, "HTML": 20000, "Shell": 5000},
}


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def face(family, file):
    b64 = base64.b64encode((FONTS / file).read_bytes()).decode()
    return f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{b64}) format('woff2');}}"


def render(m):
    o = []
    css = (
        face("jbl", "jbm-light.woff2") + face("jbr", "jbm-regular.woff2") + face("jbx", "jbm-xlight.woff2") +
        ".row{opacity:0;animation:in .35s ease-out forwards}@keyframes in{from{opacity:0;transform:translateX(-6px)}to{opacity:1;transform:none}}"
        ".bar{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:grow 1.1s cubic-bezier(.6,0,.2,1) forwards}"
        "@keyframes grow{to{transform:scaleX(1)}}"
        ".bl{animation:bl 1.1s steps(1) infinite}@keyframes bl{50%{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important;opacity:1!important;transform:none!important}}"
    )
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
             f'role="img" aria-label="GitHub metrics">')
    o.append('<defs><pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
             '<path d="M40 0H0V40" fill="none" stroke="#0d2a15"/></pattern>'
             '<pattern id="crt" width="3" height="3" patternUnits="userSpaceOnUse">'
             '<rect width="3" height="1" fill="#000" opacity="0.28"/></pattern></defs>')
    o.append(f"<style>{css}</style>")
    o.append(f'<rect width="{W}" height="{H}" fill="#030604"/>')
    o.append(f'<rect width="{W}" height="{H}" fill="url(#grid)" opacity="0.5"/>')

    # status bar
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    o.append(f'<circle class="bl" cx="40" cy="38" r="3.5" fill="{GREEN}"/>')
    o.append(f'<text x="52" y="42" font-family="jbr" font-size="11" fill="{DIM}" letter-spacing="1.5">SYSTEM_METRICS  //  LIVE FEED</text>')
    o.append(f'<text x="{W-40}" y="42" font-family="jbr" font-size="11" fill="{DIM}" letter-spacing="1.5" '
             f'text-anchor="end">LAST SYNC {now}</text>')
    o.append(f'<line x1="40" y1="56" x2="{W-40}" y2="56" stroke="{GREEN}" stroke-opacity="0.18"/>')

    # left: metric rows with dotted leaders
    rows = [
        ("contributions.year", m["contributions"]),
        ("commits.year", m["commits"]),
        ("pull_requests", m["prs"]),
        ("issues", m["issues"]),
        ("stars.earned", m["stars"]),
        ("repos.public", m["repos"]),
        ("contributed_to", m["contributed"]),
    ]
    y = 92
    for i, (k, v) in enumerate(rows):
        val = f"{v:,}"
        dots = "." * max(3, 30 - len(k) - len(val))
        d = 0.15 + i * 0.12
        o.append(f'<g class="row" style="animation-delay:{d:.2f}s">'
                 f'<text x="40" y="{y}" font-family="jbr" font-size="12.5" fill="{GREEN}">[ OK ]</text>'
                 f'<text x="92" y="{y}" font-family="jbl" font-size="12.5" fill="{SOFT}" xml:space="preserve">'
                 f'{esc(k)} <tspan fill="#2a5a37">{dots}</tspan> <tspan fill="#d7ffe0" font-family="jbr">{esc(val)}</tspan></text></g>')
        y += 27

    o.append(f'<line x1="430" y1="76" x2="430" y2="270" stroke="{GREEN}" stroke-opacity="0.2"/>')

    # right: language bars
    total = sum(m["langs"].values()) or 1
    top = sorted(m["langs"].items(), key=lambda kv: -kv[1])[:6]
    o.append(f'<text x="470" y="88" font-family="jbr" font-size="11" fill="{DIM}" letter-spacing="2">// LANGUAGES</text>')
    bx, bw, y = 620, 240, 118
    for i, (name, size) in enumerate(top):
        pct = size / total * 100
        d = 0.4 + i * 0.12
        col = BAR_SHADES[i % len(BAR_SHADES)]
        o.append(f'<text x="470" y="{y}" font-family="jbl" font-size="12.5" fill="{SOFT}">{esc(name[:16])}</text>')
        o.append(f'<rect x="{bx}" y="{y-9}" width="{bw}" height="8" fill="#0b2213"/>')
        o.append(f'<rect class="bar" style="animation-delay:{d:.2f}s" x="{bx}" y="{y-9}" '
                 f'width="{max(2, bw*pct/100):.1f}" height="8" fill="{col}"/>')
        o.append(f'<text x="{W-40}" y="{y}" font-family="jbr" font-size="12.5" fill="#d7ffe0" text-anchor="end">{pct:4.1f}%</text>')
        y += 27

    # corners + crt
    L, x0, y0, x1, y1 = 22, 14, 14, W - 14, H - 14
    o.append(f'<path d="M{x0},{y0+L}V{y0}H{x0+L} M{x1-L},{y0}H{x1}V{y0+L} M{x1},{y1-L}V{y1}H{x1-L} M{x0+L},{y1}H{x0}V{y1-L}" '
             f'fill="none" stroke="{GREEN}" stroke-opacity="0.55" stroke-width="1.5"/>')
    o.append(f'<rect width="{W}" height="{H}" fill="url(#crt)"/>')
    o.append("</svg>")
    return "\n".join(o)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--mock":
        data, out = MOCK, args[1]
    else:
        login, out = args[0], args[1]
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        data = fetch(login, token)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(render(data), encoding="utf-8")
    print("written", out)


if __name__ == "__main__":
    main()
