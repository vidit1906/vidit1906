"""Regenerate live profile data: assets/soundings.svg and the activity log in README.md.

Runs daily from .github/workflows/update.yml. Needs GITHUB_TOKEN and GITHUB_USER.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.request

USER = os.environ["GITHUB_USER"]
TOKEN = os.environ["GITHUB_TOKEN"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100, privacy: PUBLIC) {
      totalCount
      nodes { stargazerCount languages(first: 10) { edges { size node { name color } } } }
    }
    recent: repositories(ownerAffiliations: OWNER, isFork: false, first: 6, privacy: PUBLIC,
                         orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes { name url description pushedAt primaryLanguage { name } }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date } }
      }
    }
  }
}
"""

C = {"deep": "#101b23", "deep3": "#1c2e3a", "bathy": "#3a5461", "paper": "#e8e3d5",
     "sounding": "#7fb4c7", "moss": "#8fbf9f", "rose": "#d95fa0"}
SKIP_LANGS = {"Jupyter Notebook", "HTML", "CSS"}


def gql():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(body["errors"])
    return body["data"]["user"]


def streaks(days):
    today = dt.date.today().isoformat()
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    for d in reversed(days):
        if d["contributionCount"]:
            current += 1
        elif d["date"] != today:  # today not counted yet doesn't break the streak
            break
    return current, longest


def languages(repos):
    totals, colors = {}, {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name in SKIP_LANGS:
                continue
            totals[name] = totals.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or C["sounding"]
    top = sorted(totals.items(), key=lambda kv: -kv[1])[:6]
    whole = sum(v for _, v in top) or 1
    return [(n, v / whole, colors[n]) for n, v in top]


def svg(u):
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    cur, best = streaks(days)
    repos = u["repositories"]["nodes"]
    stats = [
        ("CONTRIBUTIONS", cal["totalContributions"]),
        ("COMMITS", u["contributionsCollection"]["totalCommitContributions"]),
        ("STREAK", f"{cur}d"),
        ("BEST STREAK", f"{best}d"),
        ("REPOS", u["repositories"]["totalCount"]),
        ("STARS", sum(r["stargazerCount"] for r in repos)),
    ]
    W, H = 900, 300
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
           "<style>.s{font-family:Fraunces,'Iowan Old Style',Georgia,serif}"
           ".m{font-family:'IBM Plex Mono',ui-monospace,Menlo,monospace;letter-spacing:1.5px}"
           ".f{opacity:0;animation:f .8s ease-out forwards}@keyframes f{to{opacity:1}}"
           ".g{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:g 1.2s ease-out forwards}"
           "@keyframes g{to{transform:scaleX(1)}}</style>",
           f'<rect width="{W}" height="{H}" rx="14" fill="{C["deep"]}"/>',
           f'<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="8" fill="none" stroke="{C["bathy"]}"/>',
           f'<text x="40" y="48" class="m" font-size="12" fill="{C["sounding"]}">SOUNDINGS</text>',
           f'<text x="{W-40}" y="48" class="m" font-size="10" fill="{C["bathy"]}" text-anchor="end">'
           f'TAKEN {dt.date.today():%d %b %Y} · LAST 12 MONTHS</text>']
    # stat grid: 3 columns x 2 rows on the left
    for i, (label, value) in enumerate(stats):
        x, y = 40 + (i % 3) * 150, 105 + (i // 3) * 85
        out.append(f'<g class="f" style="animation-delay:{i*0.12:.2f}s">'
                   f'<text x="{x}" y="{y}" class="s" font-size="38" fill="{C["paper"]}">{value}</text>'
                   f'<text x="{x}" y="{y+22}" class="m" font-size="9.5" fill="{C["moss"]}">{label}</text></g>')
    # languages on the right
    lx, lw = 520, 340
    out.append(f'<line x1="490" y1="72" x2="490" y2="{H-40}" stroke="{C["deep3"]}" stroke-width="1.4"/>')
    out.append(f'<text x="{lx}" y="80" class="m" font-size="10" fill="{C["sounding"]}">INSTRUMENTS BY VOLUME</text>')
    for i, (name, share, color) in enumerate(languages(repos)):
        y = 108 + i * 28
        out.append(f'<text x="{lx}" y="{y}" class="m" font-size="11" fill="{C["paper"]}">{html.escape(name)}</text>'
                   f'<text x="{lx+lw}" y="{y}" class="m" font-size="10" fill="{C["bathy"]}" text-anchor="end">{share:.0%}</text>'
                   f'<rect x="{lx}" y="{y+6}" width="{lw}" height="4" rx="2" fill="{C["deep3"]}"/>'
                   f'<rect class="g" style="animation-delay:{0.3+i*0.1:.1f}s" x="{lx}" y="{y+6}" '
                   f'width="{max(lw*share,3):.1f}" height="4" rx="2" fill="{color}"/>')
    out.append("</svg>")
    return "\n".join(out)


def ago(iso):
    delta = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if delta.days >= 30:
        return f"{delta.days // 30}mo ago"
    if delta.days >= 1:
        return f"{delta.days}d ago"
    return f"{max(delta.seconds // 3600, 1)}h ago"


def activity(u):
    rows = []
    for r in u["recent"]["nodes"]:
        if r["name"] == USER:
            continue
        lang = f" `{r['primaryLanguage']['name']}`" if r["primaryLanguage"] else ""
        desc = f" — {r['description']}" if r["description"] else ""
        rows.append(f"- 📍 [**{r['name']}**]({r['url']}){lang}{desc} · <sub>pushed {ago(r['pushedAt'])}</sub>")
    return "\n".join(rows[:5])


def main():
    u = gql()
    with open("assets/soundings.svg", "w") as f:
        f.write(svg(u))
    with open("README.md") as f:
        readme = f.read()
    readme = re.sub(r"(<!--ACTIVITY:START-->).*?(<!--ACTIVITY:END-->)",
                    lambda m: m.group(1) + "\n" + activity(u) + "\n" + m.group(2), readme, flags=re.S)
    with open("README.md", "w") as f:
        f.write(readme)


if __name__ == "__main__":
    main()
