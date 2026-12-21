import html
import json
import os
import urllib.request

USERNAME = "AlexAsuma"
TOKEN = os.environ["GH_TOKEN"]
OUTPUT_DIR = "assets"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
    }
    pullRequests(first: 1) {
      totalCount
    }
    issues(first: 1) {
      totalCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def fetch_github_data() -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-Stats-Generator",
        },
    )
    with urllib.request.urlopen(req) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    if "errors" in result:
        raise RuntimeError(f"GraphQL error: {result['errors']}")
    return result["data"]["user"]


def build_stats_svg(user: dict) -> str:
    contrib = user["contributionsCollection"]
    commits = contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    prs = user["pullRequests"]["totalCount"]
    issues = user["issues"]["totalCount"]
    repos = user["repositories"]["nodes"]
    stars = sum(repo["stargazerCount"] for repo in repos)

    metrics = [
        ("Total Commits (1y)", f"{commits:,}"),
        ("Pull Requests", f"{prs:,}"),
        ("Issues Opened", f"{issues:,}"),
        ("Stars Earned", f"{stars:,}"),
    ]

    rows = []
    for idx, (label, value) in enumerate(metrics):
        y = 78 + idx * 29
        rows.append(
            f'<circle cx="28" cy="{y - 4}" r="3.5" fill="#3fb950" />'
            f'<text x="42" y="{y}" fill="#8b949e" font-size="13">{label}</text>'
            f'<text x="436" y="{y}" fill="#c9d1d9" font-size="13" font-weight="600" text-anchor="end">{value}</text>'
        )

    return f"""<svg width="460" height="195" viewBox="0 0 460 195" xmlns="http://www.w3.org/2000/svg">
  <style>
    text {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
  </style>
  <rect x="0.5" y="0.5" width="459" height="194" rx="8" fill="#0d1117" stroke="#30363d" />
  <text x="24" y="34" fill="#2ea043" font-size="15" font-weight="700">{USERNAME} // GitHub Stats</text>
  <line x1="24" y1="48" x2="436" y2="48" stroke="#21262d" stroke-width="1" />
  {"".join(rows)}
</svg>
"""


def build_langs_svg(user: dict) -> str:
    lang_totals: dict[str, dict] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            color = edge["node"]["color"] or "#3fb950"
            size = edge["size"]
            if name not in lang_totals:
                lang_totals[name] = {"size": 0, "color": color}
            lang_totals[name]["size"] += size

    sorted_langs = sorted(lang_totals.items(), key=lambda x: x[1]["size"], reverse=True)[:6]
    total_bytes = sum(item[1]["size"] for item in sorted_langs) or 1

    bar_width = 412.0
    cursor_x = 24.0
    segments = []
    legend = []

    for idx, (name, info) in enumerate(sorted_langs):
        pct = (info["size"] / total_bytes) * 100
        seg_w = (info["size"] / total_bytes) * bar_width
        color = info["color"]
        safe_name = html.escape(name)

        segments.append(
            f'<rect x="{cursor_x:.2f}" y="54" width="{seg_w:.2f}" height="10" fill="{color}" />'
        )
        cursor_x += seg_w

        col = idx % 2
        row = idx // 2
        lx = 24 + col * 212
        ly = 92 + row * 30
        legend.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}" />'
            f'<text x="{lx + 16}" y="{ly}" fill="#c9d1d9" font-size="12.5">{safe_name}</text>'
            f'<text x="{lx + 194}" y="{ly}" fill="#8b949e" font-size="12" text-anchor="end">{pct:.1f}%</text>'
        )

    return f"""<svg width="460" height="195" viewBox="0 0 460 195" xmlns="http://www.w3.org/2000/svg">
  <style>
    text {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
  </style>
  <defs>
    <clipPath id="bar-clip">
      <rect x="24" y="54" width="412" height="10" rx="5" />
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="459" height="194" rx="8" fill="#0d1117" stroke="#30363d" />
  <text x="24" y="34" fill="#2ea043" font-size="15" font-weight="700">Top Languages</text>
  <g clip-path="url(#bar-clip)">
    {"".join(segments)}
  </g>
  {"".join(legend)}
</svg>
"""


def main() -> None:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    user = fetch_github_data()

    with open(os.path.join(OUTPUT_DIR, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(build_stats_svg(user))

    with open(os.path.join(OUTPUT_DIR, "langs.svg"), "w", encoding="utf-8") as f:
        f.write(build_langs_svg(user))


if __name__ == "__main__":
    main()