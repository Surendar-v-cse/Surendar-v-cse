import html
import json
import os
import re
import textwrap
import urllib.request

OUT = "dist"
PALETTE = ["#ffd200", "#ffb300", "#ff9a00", "#ff7a00", "#ff512f", "#c2410c"]

STYLE = """<style>
text{font-family:'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif}
.title{font-size:18px;font-weight:700}
.label{font-size:14px;fill:#fdba74}
.value{font-size:14px;font-weight:700;fill:#fde68a}
.small{font-size:12px;fill:#fdba74}
.name{font-size:13px;fill:#fde68a}
</style>"""

QUERY = """
query($login:String!){
  user(login:$login){
    login
    pullRequests{totalCount}
    issues{totalCount}
    contributionsCollection{
      totalCommitContributions
      contributionCalendar{totalContributions}
    }
    repositories(ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC, first:100, orderBy:{field:PUSHED_AT,direction:DESC}){
      totalCount
      nodes{
        name
        description
        url
        stargazerCount
        forkCount
        primaryLanguage{name}
        languages(first:10, orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
      }
    }
  }
}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def gql(token, login):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={
            "Authorization": "bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "profile-cards",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(json.dumps(data["errors"], indent=2))
    return data["data"]["user"]


def frame(w, h, label, body):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s">'
        % (w, h, w, h, esc(label))
        + '<defs>'
        '<linearGradient id="sun" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0" stop-color="#ff512f"/><stop offset="0.5" stop-color="#f09819"/><stop offset="1" stop-color="#ffd200"/>'
        '</linearGradient>'
        '<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#261810"/><stop offset="1" stop-color="#1c1210"/>'
        '</linearGradient>'
        '<clipPath id="round"><rect x="0" y="0" width="%d" height="%d" rx="10"/></clipPath>' % (w, h)
        + '</defs>'
        + STYLE
        + '<g clip-path="url(#round)">'
        '<rect width="%d" height="%d" fill="url(#bg)"/>' % (w, h)
        + '<rect width="%d" height="5" fill="url(#sun)"/>' % w
        + body
        + '</g>'
        '<rect x="0.5" y="0.5" width="%d" height="%d" rx="10" fill="none" stroke="#4a2c16"/>' % (w - 1, h - 1)
        + '</svg>'
    )


def title(text):
    return '<text x="25" y="38" class="title" fill="url(#sun)">%s</text>' % esc(text)


def stats_card(user):
    cc = user["contributionsCollection"]
    repos = user["repositories"]["nodes"]
    stars = sum(r["stargazerCount"] for r in repos)
    items = [
        ("Total Stars", stars),
        ("Commits (1 yr)", cc["totalCommitContributions"]),
        ("Contributions (1 yr)", cc["contributionCalendar"]["totalContributions"]),
        ("Pull Requests", user["pullRequests"]["totalCount"]),
        ("Issues", user["issues"]["totalCount"]),
        ("Public Repos", user["repositories"]["totalCount"]),
    ]
    body = title("GitHub Stats")
    for i, (label, value) in enumerate(items):
        col, row = divmod(i, 3)
        x = 25 + col * 235
        y = 82 + row * 32
        body += '<circle cx="%d" cy="%d" r="4" fill="url(#sun)"/>' % (x + 4, y - 5)
        body += '<text x="%d" y="%d" class="label">%s</text>' % (x + 16, y, esc(label))
        body += '<text x="%d" y="%d" class="value" text-anchor="end">%s</text>' % (x + 205, y, esc(format(value, ",")))
    return frame(495, 160, "GitHub stats", body)


def languages_card(user):
    totals = {}
    for r in user["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            totals[e["node"]["name"]] = totals.get(e["node"]["name"], 0) + e["size"]
    body = title("Top Languages")
    top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:6]
    total = sum(v for _, v in top)
    if not total:
        body += '<text x="25" y="85" class="label">No language data yet. Push some code!</text>'
        return frame(495, 130, "Top languages", body)
    # stacked bar
    body += '<clipPath id="bar"><rect x="25" y="56" width="445" height="12" rx="6"/></clipPath><g clip-path="url(#bar)">'
    x = 25.0
    for i, (_, v) in enumerate(top):
        w = 445.0 * v / total
        body += '<rect x="%.2f" y="56" width="%.2f" height="12" fill="%s"/>' % (x, w, PALETTE[i % len(PALETTE)])
        x += w
    body += '</g>'
    # legend
    for i, (name, v) in enumerate(top):
        col, row = divmod(i, 3)
        lx = 25 + col * 235
        ly = 102 + row * 28
        body += '<circle cx="%d" cy="%d" r="5" fill="%s"/>' % (lx + 5, ly - 5, PALETTE[i % len(PALETTE)])
        body += '<text x="%d" y="%d" class="label">%s</text>' % (lx + 18, ly, esc(name))
        body += '<text x="%d" y="%d" class="value" text-anchor="end">%.1f%%</text>' % (lx + 205, ly, 100.0 * v / total)
    return frame(495, 190, "Top languages", body)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def featured_card(user, wanted):
    repo = next((r for r in user["repositories"]["nodes"] if norm(r["name"]) == norm(wanted)), None)
    if repo is None:
        body = title(wanted)
        body += '<text x="25" y="80" class="label">Repository not found among public repos.</text>'
        body += '<text x="25" y="102" class="small">Check the name in FEATURED_REPO inside the workflow file.</text>'
        return frame(495, 130, "Featured project", body)
    body = title(repo["name"])
    desc = repo["description"] or "No description yet."
    lines = textwrap.wrap(desc, 62)[:2]
    for i, line in enumerate(lines):
        body += '<text x="25" y="%d" class="label">%s</text>' % (70 + i * 20, esc(line))
    y = 70 + max(len(lines), 1) * 20 + 22
    x = 25
    lang = (repo["primaryLanguage"] or {}).get("name")
    if lang:
        body += '<circle cx="%d" cy="%d" r="5" fill="#ff9a00"/>' % (x + 5, y - 5)
        body += '<text x="%d" y="%d" class="name">%s</text>' % (x + 18, y, esc(lang))
        x += 40 + 8 * len(lang)
    body += '<text x="%d" y="%d" class="name">Stars %d</text>' % (x, y, repo["stargazerCount"])
    x += 90
    body += '<text x="%d" y="%d" class="name">Forks %d</text>' % (x, y, repo["forkCount"])
    return frame(495, y + 24, "Featured project " + repo["name"], body)


def main():
    token = os.environ["GH_TOKEN"]
    login = os.environ.get("GH_USER") or os.environ["GITHUB_REPOSITORY_OWNER"]
    wanted = os.environ.get("FEATURED_REPO", "DSA MONKEY")
    user = gql(token, login)
    os.makedirs(OUT, exist_ok=True)
    for name, svg in (
        ("stats.svg", stats_card(user)),
        ("languages.svg", languages_card(user)),
        ("featured.svg", featured_card(user, wanted)),
    ):
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote", name)


if __name__ == "__main__":
    main()
