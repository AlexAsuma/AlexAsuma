import html
import json
import os
import sys
import urllib.error
import urllib.request

USERNAME = "AlexAsuma"
OUTPUT_DIR = "assets"
MAX_LANGS = 8

QUERY = """
query($login: String!, $cursor: String) {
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
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        isPrivate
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


def safe_hex_color(value: str | None) -> str:
    if isinstance(value, str) and value.startswith("#") and len(value) in (4, 7):
        return value
    return "#3fb950"


def graphql_request(variables: dict, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-Stats-Generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc

    if "errors" in result:
        raise RuntimeError(f"GitHub GraphQL error: {result['errors']}")

    user = result.get("data", {}).get("user")
    if user is None:
        raise RuntimeError(f"GitHub user '{USERNAME}' not found in API response.")
    return user


def fetch_github_data(token: str) -> tuple[dict, list[dict]]:
    summary_user: dict | None = None
    all_repos: list[dict] = []
    cursor: str | None = None

    while True:
        user = graphql_request({"login": USERNAME, "cursor": cursor}, token)
        if summary_user is None:
            summary_user = user

        repo_conn = user["repositories"]
        for node in repo_conn.get("nodes") or []:
            if node is not None:
                all_repos.append(node)

        page_info = repo_conn["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        cursor = page_info["endCursor"]

    return summary_user, all_repos


def build_stats_svg(user: dict, repos: list[dict]) -> str:
    contrib = user["contributionsCollection"]
    commits = contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    prs = user["pullRequests"]["totalCount"]
    issues = user["issues"]["totalCount"]
    stars = sum(repo.get("stargazerCount", 0) for repo in repos)
    repo_count = len(repos)

    metrics = [
        ("Total Commits (1y)", f"{commits:,}"),
        ("Pull Requests", f"{prs:,}"),
        ("Issues Opened", f"{issues:,}"),
        ("Stars Earned", f"{stars:,}"),
        ("Repositories", f"{repo_count:,}"),
    ]

    rows = []
    for idx, (label, value) in enumerate(metrics):
        y = 78 + idx * 27
        rows.append(
            f'<circle cx="28" cy="{y - 4}" r="3.5" fill="#3fb950" />'
            f'<text x="42" y="{y}" fill="#8b949e" font-size="13">{html.escape(label)}</text>'
            f'<text x="436" y="{y}" fill="#c9d1d9" font-size="13" font-weight="600" text-anchor="end">{html.escape(value)}</text>'
        )

    safe_user = html.escape(USERNAME)
    return f"""<svg width="460" height="210" viewBox="0 0 460 210" xmlns="http://www.w3.org/2000/svg">
  <style>
    text {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
  </style>
  <rect x="0.5" y="0.5" width="459" height="209" rx="8" fill="#0d1117" stroke="#30363d" />
  <text x="24" y="34" fill="#2ea043" font-size="15" font-weight="700">{safe_user} // GitHub Stats</text>
  <line x1="24" y1="48" x2="436" y2="48" stroke="#21262d" stroke-width="1" />
  {"".join(rows)}
</svg>
"""


def build_langs_svg(repos: list[dict]) -> str:
    lang_totals: dict[str, dict] = {}
    for repo in repos:
        edges = repo.get("languages", {}).get("edges") or []
        for edge in edges:
            if not edge or not edge.get("node"):
                continue
            name = edge["node"]["name"]
            color = safe_hex_color(edge["node"].get("color"))
            size = edge.get("size", 0)
            if size <= 0:
                continue
            if name not in lang_totals:
                lang_totals[name] = {"size": 0, "color": color}
            lang_totals[name]["size"] += size

    sorted_langs = sorted(lang_totals.items(), key=lambda item: item[1]["size"], reverse=True)[:MAX_LANGS]
    total_bytes = sum(info["size"] for _, info in sorted_langs) or 1

    bar_width = 412.0
    cursor_x = 24.0
    segments = []
    legend = []

    if not sorted_langs:
        legend.append(
            '<text x="24" y="110" fill="#8b949e" font-size="13">No language data found.</text>'
        )
    else:
        for idx, (name, info) in enumerate(sorted_langs):
            pct = (info["size"] / total_bytes) * 100
            seg_w = (info["size"] / total_bytes) * bar_width
            color = info["color"]

            display_name = name if len(name) <= 15 else name[:14] + "…"
            safe_name = html.escape(display_name)

            segments.append(
                f'<rect x="{cursor_x:.2f}" y="54" width="{seg_w:.2f}" height="12" fill="{color}" />'
            )
            cursor_x += seg_w

            col = idx % 2
            row = idx // 2
            lx = 24 + col * 212
            ly = 98 + row * 29
            legend.append(
                f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}" />'
                f'<text x="{lx + 16}" y="{ly}" fill="#c9d1d9" font-size="12.5">{safe_name}</text>'
                f'<text x="{lx + 200}" y="{ly}" fill="#8b949e" font-size="12" text-anchor="end">{pct:.1f}%</text>'
            )

    return f"""<svg width="460" height="210" viewBox="0 0 460 210" xmlns="http://www.w3.org/2000/svg">
  <style>
    text {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
  </style>
  <defs>
    <clipPath id="bar-clip">
      <rect x="24" y="54" width="412" height="12" rx="6" />
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="459" height="209" rx="8" fill="#0d1117" stroke="#30363d" />
  <text x="24" y="34" fill="#2ea043" font-size="15" font-weight="700">Top Languages</text>
  <g clip-path="url(#bar-clip)">
    <rect x="24" y="54" width="412" height="12" fill="#21262d" />
    {"".join(segments)}
  </g>
  {"".join(legend)}
</svg>
"""


def main() -> None:
    token = os.environ.get("STATS_TOKEN", "").strip()
    if not token:
        print(
            "Error: STATS_TOKEN environment variable is missing. "
            "Add your Personal Access Token as a repository secret named STATS_TOKEN.",
            file=sys.stderr,
        )
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    user, repos = fetch_github_data(token)

    with open(os.path.join(OUTPUT_DIR, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(build_stats_svg(user, repos))

    with open(os.path.join(OUTPUT_DIR, "langs.svg"), "w", encoding="utf-8") as f:
        f.write(build_langs_svg(repos))

    private_count = sum(1 for repo in repos if repo.get("isPrivate"))
    public_count = len(repos) - private_count
    print(
        f"Fetched {len(repos)} non-fork repos ({public_count} public, {private_count} private). "
        f"Wrote {OUTPUT_DIR}/stats.svg and {OUTPUT_DIR}/langs.svg."
    )


if __name__ == "__main__":
    main()