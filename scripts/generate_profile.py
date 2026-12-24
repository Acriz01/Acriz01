import html
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "acriz01")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUTPUT_PATH = Path("assets/profile.svg")

# 可自行替換的主題色票
THEME = {
    "bg": "#FFFDF7",
    "banner": "#E85D22",
    "banner_accent": "#F4B433",
    "banner_ring": "#1F1B18",
    "ink": "#1E1B18",
    "muted": "#6B6258",
    "border": "#E5DBC8",
    "bar_bg": "#EFE8DA",
    "heat": ["#EFE8DA", "#F7D9A8", "#EDA55C", "#DD6B2C", "#9E3513"],
    "breakdown": ["#A63A17", "#DE6B2C", "#EBB044", "#6E563F"],
}

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    followers { totalCount }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      orderBy: { field: STARGAZERS, direction: DESC }
    ) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { name stargazerCount }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            weekday
            contributionCount
          }
        }
      }
    }
  }
}
"""


def graphql(variables: dict) -> dict:
    if not TOKEN:
        raise RuntimeError("缺少 GITHUB_TOKEN 環境變數")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "profile-svg-generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub API 請求失敗 ({e.code}): {e.read().decode('utf-8', 'ignore')}") from e
    if "errors" in payload:
        raise RuntimeError(f"GraphQL 錯誤: {payload['errors']}")
    return payload["data"]["user"]


def fetch_profile_data(login: str) -> dict:
    first = graphql({"login": login, "cursor": None})
    repos_info = first["repositories"]
    all_repos = list(repos_info["nodes"])
    page_info = repos_info["pageInfo"]

    while page_info["hasNextPage"]:
        nxt = graphql({"login": login, "cursor": page_info["endCursor"]})
        repos_page = nxt["repositories"]
        all_repos.extend(repos_page["nodes"])
        page_info = repos_page["pageInfo"]

    all_repos.sort(key=lambda r: r["stargazerCount"], reverse=True)
    contrib = first["contributionsCollection"]
    return {
        "repo_count": repos_info["totalCount"],
        "total_stars": sum(r["stargazerCount"] for r in all_repos),
        "followers": first["followers"]["totalCount"],
        "top_repos": all_repos[:3],
        "total_contrib": contrib["contributionCalendar"]["totalContributions"],
        "weeks": contrib["contributionCalendar"]["weeks"][-53:],
        "commits": contrib["totalCommitContributions"],
        "prs": contrib["totalPullRequestContributions"],
        "issues": contrib["totalIssueContributions"],
        "reviews": contrib["totalPullRequestReviewContributions"],
    }


def heat_color(count: int) -> str:
    # 使用固定門檻避免單日極端值讓整張熱力圖過淡
    palette = THEME["heat"]
    if count <= 0:
        return palette[0]
    if count <= 2:
        return palette[1]
    if count <= 5:
        return palette[2]
    if count <= 11:
        return palette[3]
    return palette[4]


def build_svg(username: str, data: dict) -> str:
    font = "system-ui, -apple-system, 'PingFang TC', 'Noto Sans TC', 'Microsoft JhengHei', sans-serif"
    safe_user = html.escape(username)

    # 1. 右上角同心圓裝飾
    rings = []
    for i in range(12):
        r = 14 + i * 11
        rings.append(
            f'<circle cx="745" cy="64" r="{r}" fill="none" stroke="{THEME["banner_ring"]}" '
            f'stroke-width="2" stroke-opacity="0.72" stroke-dasharray="{30 + i * 9} {10 + i * 3}" />'
        )
    rings_svg = "\n".join(rings)

    # 2. KPI 欄位
    kpis = [
        (f"{data['repo_count']:,}", "公開原創專案"),
        (f"{data['total_stars']:,}", "非 Fork 總 Stars"),
        (f"{data['followers']:,}", "Followers"),
        (f"{data['total_contrib']:,}", "近一年貢獻"),
    ]
    kpi_svg = "\n".join(
        f'<text x="{40 + idx * 215}" y="174" font-size="30" font-weight="800" fill="{THEME["ink"]}">{val}</text>'
        f'<text x="{40 + idx * 215}" y="198" font-size="12" fill="{THEME["muted"]}">{label}</text>'
        for idx, (val, label) in enumerate(kpis)
    )

    # 3. 貢獻日曆（最多 53 週 × 7 天）
    cells = []
    active_days = 0
    max_day = 0
    all_days = []
    for w_idx, week in enumerate(data["weeks"]):
        for day in week["contributionDays"]:
            cnt = day["contributionCount"]
            all_days.append(day["date"])
            if cnt > 0:
                active_days += 1
            if cnt > max_day:
                max_day = cnt
            x = 52 + w_idx * 15
            y = 256 + day["weekday"] * 15
            cells.append(
                f'<rect x="{x}" y="{y}" width="12" height="12" rx="2" fill="{heat_color(cnt)}">'
                f'<title>{day["date"]}: {cnt}</title></rect>'
            )
    date_range = f"{all_days[0]} — {all_days[-1]}" if all_days else ""
    legend_rects = "".join(
        f'<rect x="{760 + i * 15}" y="366" width="11" height="11" rx="2" fill="{c}" />'
        for i, c in enumerate(THEME["heat"])
    )

    # 4. Top 3 專案長條圖
    top_repos = data["top_repos"]
    max_star = max((r["stargazerCount"] for r in top_repos), default=1) or 1
    repo_rows = []
    for i, repo in enumerate(top_repos):
        y = 438 + i * 28
        raw_name = repo["name"]
        label = html.escape(raw_name if len(raw_name) <= 20 else raw_name[:19] + "…")
        stars = repo["stargazerCount"]
        bar_w = int((stars / max_star) * 165) if stars > 0 else 0
        repo_rows.append(
            f'<text x="40" y="{y}" font-size="13" font-weight="600" fill="{THEME["ink"]}">{label}</text>'
            f'<rect x="210" y="{y - 10}" width="165" height="10" rx="5" fill="{THEME["bar_bg"]}" />'
            f'<rect x="210" y="{y - 10}" width="{bar_w}" height="10" rx="5" fill="{THEME["banner"]}" />'
            f'<text x="422" y="{y}" font-size="13" font-weight="700" text-anchor="end" fill="{THEME["ink"]}">{stars:,}</text>'
        )
    if not repo_rows:
        repo_rows.append(
            f'<text x="40" y="446" font-size="13" fill="{THEME["muted"]}">尚無公開專案</text>'
        )

    # 5. 貢獻構成堆疊條
    parts = [
        ("Commits", data["commits"], THEME["breakdown"][0]),
        ("Reviews", data["reviews"], THEME["breakdown"][1]),
        ("Issues", data["issues"], THEME["breakdown"][2]),
        ("PRs", data["prs"], THEME["breakdown"][3]),
    ]
    total_parts = sum(v for _, v, _ in parts) or 1
    cur_x = 475.0
    total_w = 385.0
    stack_rects = []
    for _, val, color in parts:
        w = (val / total_parts) * total_w
        if w > 0:
            stack_rects.append(f'<rect x="{cur_x:.1f}" y="428" width="{w:.1f}" height="13" fill="{color}" />')
            cur_x += w

    legend_items = []
    for idx, (label, val, color) in enumerate(parts):
        lx = 475 + (idx % 2) * 195
        ly = 470 + (idx // 2) * 26
        legend_items.append(
            f'<rect x="{lx}" y="{ly - 9}" width="9" height="9" rx="2" fill="{color}" />'
            f'<text x="{lx + 15}" y="{ly}" font-size="12" fill="{THEME["muted"]}">{label}</text>'
            f'<text x="{lx + 160}" y="{ly}" font-size="12" font-weight="700" text-anchor="end" fill="{THEME["ink"]}">{val:,}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 524" width="900" height="524" font-family="{font}">
  <defs>
    <clipPath id="cardClip"><rect x="0" y="0" width="900" height="524" rx="12" /></clipPath>
    <clipPath id="bannerClip"><rect x="0" y="0" width="900" height="128" /></clipPath>
  </defs>
  <g clip-path="url(#cardClip)">
    <rect width="900" height="524" fill="{THEME['bg']}" />

    <!-- Header Banner -->
    <g clip-path="url(#bannerClip)">
      <rect width="900" height="128" fill="{THEME['banner']}" />
      <circle cx="745" cy="64" r="175" fill="{THEME['banner_accent']}" />
      <circle cx="745" cy="64" r="12" fill="{THEME['banner']}" />
      {rings_svg}
      <text x="40" y="76" font-size="48" font-weight="900" letter-spacing="-1" fill="{THEME['ink']}">{safe_user}</text>
      <text x="40" y="106" font-size="13" font-weight="600" fill="{THEME['ink']}" opacity="0.82">GitHub / Personal Profile</text>
    </g>

    <!-- KPI Row -->
    {kpi_svg}
    <line x1="40" y1="214" x2="860" y2="214" stroke="{THEME['border']}" stroke-width="1" />

    <!-- Contribution Heatmap -->
    <text x="40" y="242" font-size="14" font-weight="800" fill="{THEME['ink']}">貢獻日曆</text>
    <text x="860" y="242" font-size="12" text-anchor="end" fill="{THEME['muted']}">{date_range}</text>
    {"".join(cells)}
    <text x="40" y="376" font-size="12" fill="{THEME['muted']}">活躍 {active_days} 天 · 單日最高 {max_day} 次</text>
    <text x="752" y="376" font-size="11" text-anchor="end" fill="{THEME['muted']}">少</text>
    {legend_rects}
    <text x="840" y="376" font-size="11" fill="{THEME['muted']}">多</text>
    <line x1="40" y1="392" x2="860" y2="392" stroke="{THEME['border']}" stroke-width="1" />

    <!-- Bottom Left: Top Repos -->
    <text x="40" y="416" font-size="14" font-weight="800" fill="{THEME['ink']}">獲星最多的專案</text>
    {"".join(repo_rows)}

    <line x1="450" y1="406" x2="450" y2="504" stroke="{THEME['border']}" stroke-width="1" />

    <!-- Bottom Right: Breakdown -->
    <text x="475" y="416" font-size="14" font-weight="800" fill="{THEME['ink']}">近一年貢獻構成</text>
    <rect x="475" y="428" width="385" height="13" rx="3" fill="{THEME['bar_bg']}" />
    <g clip-path="url(#cardClip)">{"".join(stack_rects)}</g>
    {"".join(legend_items)}
  </g>
  <rect x="0.5" y="0.5" width="899" height="523" rx="12" fill="none" stroke="{THEME['border']}" stroke-width="1" />
</svg>
"""


def main() -> None:
    data = fetch_profile_data(USERNAME)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(USERNAME, data), encoding="utf-8")
    print(f"Updated {OUTPUT_PATH} for {USERNAME}")


if __name__ == "__main__":
    main()