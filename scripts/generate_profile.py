import html
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Acriz01")
SUBTITLE = "GitHub / Personal Profile"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUTPUT_PATH = Path("assets/profile.svg")

# 液態玻璃 × 發光翡翠綠 × 深炭灰 RGB 點陣主題
THEME = {
    "canvas": "#070B11",
    "banner_bg": "#13161C",
    "banner_core": "#F97316",  # 保留原卡片中心橘色圓點呼應
    "text": "#F8FAFC",
    "muted": "#CBD5E1",
    "muted_dim": "#94A3B8",
    # 貢獻日曆：空格 + 四階發光綠
    "heat": ["#FFFFFF", "#0B4D30", "#10A854", "#2DF584", "#B5FFD4"],
    # 右下貢獻構成（與液態玻璃和翡翠綠協調的四色）
    "breakdown": ["#10B981", "#38BDF8", "#A78BFA", "#F59E0B"],
    "bar_track": "#FFFFFF",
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
        raise RuntimeError(
            f"GitHub API 請求失敗 ({e.code}): {e.read().decode('utf-8', 'ignore')}"
        ) from e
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


def heat_level(count: int) -> int:
    if count <= 0:
        return 0
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 11:
        return 3
    return 4


def build_rgb_dot_pattern(pattern_id: str, radius: float = 1.4) -> str:
    """移植 NanoBanana-Flow.html 的 5 組餘弦 RGB 干涉公式，產生無接縫 68x68 點陣"""
    tau = math.tau
    period = 68.0
    dots = []
    for y in range(2, 68, 4):
        for x in range(2, 68, 4):
            # 對齊原 shader 頻率：(0.029, 0.087) 與 (0.059, -0.059) 的整數週期近似
            a = tau * (2.0 * x + 6.0 * y) / period
            b = tau * (4.0 * x - 4.0 * y) / period
            r = (
                13.3 * math.cos(a + 0.69)
                + 17.4 * math.cos(b + 1.97)
                + 12.8 * math.cos(a + b + 3.07)
                + 2.3 * math.cos(a - b - 1.06)
                + 2.1 * math.cos(a + 2.0 * b - 1.58)
            )
            g = (
                12.3 * math.cos(a + 1.73)
                + 18.2 * math.cos(b - 2.56)
                + 17.2 * math.cos(a + b - 0.93)
                + 2.9 * math.cos(a - b - 2.00)
                + 2.7 * math.cos(a + 2.0 * b + 2.64)
            )
            bl = (
                14.2 * math.cos(a + 2.69)
                + 21.1 * math.cos(b - 1.03)
                + 16.3 * math.cos(a + b + 1.08)
                + 2.1 * math.cos(a - b - 2.84)
                + 1.0 * math.cos(a + 2.0 * b - 0.27)
            )
            # 轉成明亮的珠光虹彩點（提升微點對比方便在小橫幅辨識）
            rr = max(28, min(255, int(148 + r * 2.6)))
            gg = max(28, min(255, int(148 + g * 2.6)))
            bb = max(28, min(255, int(148 + bl * 2.6)))
            dots.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="#{rr:02X}{gg:02X}{bb:02X}" />')
    return (
        f'<pattern id="{pattern_id}" width="68" height="68" patternUnits="userSpaceOnUse">'
        + "".join(dots)
        + "</pattern>"
    )


def build_sweeps(fill_ref: str) -> str:
    """模擬 NanoBanana-Flow.html 的 10 秒三道斜向流光節奏"""
    sweeps = [
        # 第一道：'/' 方向約 49°（靜態預覽時位於中央偏右，剛好照亮標題與圓環）
        (
            49,
            360,
            "0;0.14;0.141;0.859;0.86;1",
            "420,65;1200,65;-360,65;-360,65;-360,65;420,65",
            "420,65",
        ),
        # 第二道：'\' 方向約 -38°（寬幅主掃光）
        (
            -38,
            340,
            "0;0.12;0.52;0.521;1",
            "-290,65;-290,65;1130,65;-290,65;-290,65",
            "-290,65",
        ),
        # 第三道：'\' 方向約 -37°（俐落副掃光）
        (
            -37,
            270,
            "0;0.50;0.90;0.901;1",
            "-260,65;-260,65;1100,65;-260,65;-260,65",
            "-260,65",
        ),
    ]
    parts = []
    for angle, w, kt, vals, init_pos in sweeps:
        parts.append(
            f'<g transform="translate({init_pos})">'
            f'<animateTransform attributeName="transform" type="translate" '
            f'values="{vals}" keyTimes="{kt}" dur="10s" repeatCount="indefinite" />'
            f'<g transform="rotate({angle})">'
            f'<rect x="{-w // 2}" y="-300" width="{w}" height="600" fill="{fill_ref}" />'
            f"</g></g>"
        )
    return "".join(parts)


def build_concentric_rings(cx: int, cy: int, color: str, opacity: float, stroke_w: float) -> str:
    """重現原名片右側的缺口同心圓環，並加上交錯旋轉動畫"""
    rings = []
    for i in range(10):
        r = 22 + i * 8
        circ = 2 * math.pi * r
        seg1 = circ * (0.28 + (i % 3) * 0.06)
        gap1 = circ * 0.065
        seg2 = circ * 0.34
        gap2 = max(8.0, circ - seg1 - gap1 - seg2)
        rot = (i * 37) % 360
        direction = 1 if i % 2 == 0 else -1
        end_rot = rot + direction * 360
        dur = 8 + i * 2  # 內圈 8 秒轉一圈、外圈 26 秒，想更快或更慢改這行
        rings.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
            f'stroke-opacity="{opacity}" stroke-width="{stroke_w}" stroke-linecap="round" '
            f'stroke-dasharray="{seg1:.1f} {gap1:.1f} {seg2:.1f} {gap2:.1f}" '
            f'transform="rotate({rot} {cx} {cy})">'
            f'<animateTransform attributeName="transform" type="rotate" '
            f'from="{rot} {cx} {cy}" to="{end_rot} {cx} {cy}" '
            f'dur="{dur}s" repeatCount="indefinite" />'
            f"</circle>"
        )
    return "".join(rings)


def liquid_glass_card(
    x: float,
    y: float,
    w: float,
    h: float,
    rx: float,
    clip_id: str,
    refract_color: str,
    refract_cx: float,
    refract_cy: float,
    refract_r: float,
) -> str:
    """建立多層次 iPhone Liquid Glass 液態玻璃卡片底板"""
    gloss_h = min(h * 0.48, 52.0)
    return (
        f'<g>'
        # 底部柔和懸浮陰影
        f'<rect x="{x:.1f}" y="{y + 6:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" '
        f'fill="#000000" fill-opacity="0.46" filter="url(#cardShadow)" />'
        # 裁切內部折射光斑與弧面高光
        f'<g clip-path="url(#{clip_id})">'
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="url(#glassFill)" />'
        f'<circle cx="{refract_cx:.1f}" cy="{refract_cy:.1f}" r="{refract_r:.1f}" '
        f'fill="{refract_color}" fill-opacity="0.22" filter="url(#orbBlur)" />'
        # 上方彎月面液態高光帶
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{gloss_h:.1f}" fill="url(#glassTopGloss)" />'
        # 底部微弱焦散反光線
        f'<ellipse cx="{x + w * 0.5:.1f}" cy="{y + h + 2:.1f}" rx="{w * 0.42:.1f}" ry="14" '
        f'fill="#FFFFFF" fill-opacity="0.06" />'
        f"</g>"
        # 外層 Fresnel 雙色玻璃邊緣倒角
        f'<rect x="{x + 0.6:.1f}" y="{y + 0.6:.1f}" width="{w - 1.2:.1f}" height="{h - 1.2:.1f}" '
        f'rx="{rx - 0.5:.1f}" fill="none" stroke="url(#glassRim)" stroke-width="1.2" />'
        # 內層細緻折射亮線
        f'<rect x="{x + 1.8:.1f}" y="{y + 1.8:.1f}" width="{w - 3.6:.1f}" height="{h - 3.6:.1f}" '
        f'rx="{max(4.0, rx - 1.6):.1f}" fill="none" stroke="#FFFFFF" stroke-opacity="0.14" stroke-width="0.7" />'
        f"</g>"
    )


def build_svg(username: str, data: dict) -> str:
    font = "system-ui, -apple-system, 'PingFang TC', 'Noto Sans TC', 'Microsoft JhengHei', sans-serif"
    safe_user = html.escape(username)
    safe_sub = html.escape(SUBTITLE)

    # 1. KPI 四格液態玻璃卡片
    kpis = [
        (f"{data['repo_count']:,}", "公開原創專案", "#38BDF8"),
        (f"{data['total_stars']:,}", "非 Fork 總 Stars", "#34D399"),
        (f"{data['followers']:,}", "追蹤者", "#818CF8"),
        (f"{data['total_contrib']:,}", "近一年貢獻", "#2DF584"),
    ]
    kpi_clips = []
    kpi_svg = []
    for idx, (val, label, tint) in enumerate(kpis):
        kx = 28 + idx * 214.66
        cid = f"kpiClip{idx}"
        kpi_clips.append(f'<clipPath id="{cid}"><rect x="{kx:.1f}" y="170" width="200" height="74" rx="18" /></clipPath>')
        kpi_svg.append(
            liquid_glass_card(kx, 170, 200, 74, 18, cid, tint, kx + 165, 224, 72)
            + f'<circle cx="{kx + 180:.1f}" cy="188" r="2.2" fill="{tint}" opacity="0.88" filter="url(#glowGreenSoft)" />'
            + f'<text x="{kx + 18:.1f}" y="207" font-size="27" font-weight="800" fill="{THEME["text"]}">{val}</text>'
            + f'<text x="{kx + 18:.1f}" y="229" font-size="11.5" fill="{THEME["muted"]}" opacity="0.82">{label}</text>'
        )

    # 2. 貢獻日曆（發光翡翠綠）
    month_labels = []
    last_month = None
    last_label_x = -999.0
    cells_base = []
    cells_glow_soft = []
    cells_glow_hot = []
    active_days = 0
    max_day = 0
    all_days = []

    grid_x0 = 82.0
    grid_y0 = 308.0
    pitch_x = 14.5
    pitch_y = 12.2

    for w_idx, week in enumerate(data["weeks"]):
        days = week["contributionDays"]
        if not days:
            continue
        first_parts = days[0]["date"].split("-")
        month_num = int(first_parts[1])
        day_num = int(first_parts[2])
        if month_num != last_month and not (w_idx <= 1 and day_num > 15):
            lx = grid_x0 + w_idx * pitch_x
            if lx - last_label_x >= 40:
                month_labels.append(
                    f'<text x="{lx:.1f}" y="301" font-size="10.5" fill="{THEME["muted"]}" opacity="0.8">{month_num}月</text>'
                )
                last_label_x = lx
            last_month = month_num

        for day in days:
            cnt = day["contributionCount"]
            all_days.append(day["date"])
            if cnt > 0:
                active_days += 1
            if cnt > max_day:
                max_day = cnt

            lvl = heat_level(cnt)
            cx = grid_x0 + w_idx * pitch_x
            cy = grid_y0 + day["weekday"] * pitch_y
            color = THEME["heat"][lvl]
            tip = f'<title>{day["date"]}: {cnt}</title>'

            if lvl == 0:
                cells_base.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="10.5" height="10" rx="2.5" '
                    f'fill="{color}" fill-opacity="0.06" stroke="#FFFFFF" stroke-opacity="0.10" stroke-width="0.6">{tip}</rect>'
                )
            elif lvl < 3:
                cells_base.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="10.5" height="10" rx="2.5" fill="{color}">{tip}</rect>'
                )
            elif lvl == 3:
                cells_glow_soft.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="10.5" height="10" rx="2.5" fill="{color}">{tip}</rect>'
                )
            else:
                delay = -round(((w_idx * 7 + day["weekday"]) % 11) * 0.38, 1)
                cells_glow_hot.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="10.5" height="10" rx="2.5" fill="{color}">'
                    f'<animate attributeName="opacity" values="0.80;1;0.80" dur="3.4s" begin="{delay}s" repeatCount="indefinite" />'
                    f"{tip}</rect>"
                )

    date_range = f"{all_days[0]} — {all_days[-1]}" if all_days else ""
    legend_rects = []
    for i, c in enumerate(THEME["heat"]):
        lx = 772 + i * 13
        if i == 0:
            legend_rects.append(
                f'<rect x="{lx}" y="399" width="10" height="10" rx="2.5" fill="#FFFFFF" fill-opacity="0.06" '
                f'stroke="#FFFFFF" stroke-opacity="0.12" stroke-width="0.6" />'
            )
        else:
            extra = ' filter="url(#glowGreenSoft)"' if i >= 3 else ""
            legend_rects.append(
                f'<rect x="{lx}" y="399" width="10" height="10" rx="2.5" fill="{c}"{extra} />'
            )

    # 3. 左下：獲星最多的專案（發光翡翠漸層進度條 + 末端四角星）
    top_repos = data["top_repos"]
    max_star = max((r["stargazerCount"] for r in top_repos), default=1) or 1
    repo_rows = []
    star_shape = "M 0,-6 L 1.6,-1.6 L 6,0 L 1.6,1.6 L 0,6 L -1.6,1.6 L -6,0 L -1.6,-1.6 Z"
    for i, repo in enumerate(top_repos):
        ry = 486 + i * 23
        raw_name = repo["name"]
        label = html.escape(raw_name if len(raw_name) <= 16 else raw_name[:15] + "…")
        stars = repo["stargazerCount"]
        bar_w = int((stars / max_star) * 194) if stars > 0 else 0
        sparkle = ""
        if bar_w > 0:
            tip_x = 184 + bar_w
            tip_y = ry - 5
            sparkle = (
                f'<g transform="translate({tip_x},{tip_y})" filter="url(#glowGreenHot)">'
                f'<path d="{star_shape}" fill="#E6FFF0">'
                f'<animateTransform attributeName="transform" type="scale" '
                f'values="0.82;1.2;0.82" dur="2.6s" begin="-{i * 0.85:.2f}s" repeatCount="indefinite" />'
                f"</path></g>"
            )
        repo_rows.append(
            f'<text x="48" y="{ry}" font-size="12.5" font-weight="600" fill="{THEME["text"]}">{label}</text>'
            f'<rect x="184" y="{ry - 8}" width="194" height="6" rx="3" fill="{THEME["bar_track"]}" fill-opacity="0.10" />'
            + (
                f'<rect x="184" y="{ry - 8}" width="{bar_w}" height="6" rx="3" fill="url(#emeraldBarGrad)" filter="url(#glowGreenSoft)" />'
                if bar_w > 0
                else ""
            )
            + sparkle
            + f'<text x="423" y="{ry}" font-size="12.5" font-weight="700" text-anchor="end" fill="{THEME["text"]}">{stars:,}</text>'
        )
    if not repo_rows:
        repo_rows.append(
            f'<text x="48" y="498" font-size="12.5" fill="{THEME["muted_dim"]}">尚無公開專案</text>'
        )

    # 4. 右下：近一年貢獻構成
    parts = [
        ("程式碼提交", data["commits"], THEME["breakdown"][0]),
        ("程式碼審查", data["reviews"], THEME["breakdown"][1]),
        ("發起 Issue", data["issues"], THEME["breakdown"][2]),
        ("發起 PR", data["prs"], THEME["breakdown"][3]),
    ]
    total_parts = sum(v for _, v, _ in parts) or 1
    cur_x = 477.0
    total_w = 375.0
    stack_rects = []
    for _, val, color in parts:
        sw = (val / total_parts) * total_w
        if sw > 0:
            stack_rects.append(f'<rect x="{cur_x:.1f}" y="474" width="{sw:.1f}" height="10" fill="{color}" />')
            cur_x += sw

    legend_items = []
    for idx, (label, val, color) in enumerate(parts):
        lx = 477 + (idx % 2) * 196
        ly = 505 + (idx // 2) * 24
        legend_items.append(
            f'<rect x="{lx}" y="{ly - 8}" width="8.5" height="8.5" rx="2.5" fill="{color}" />'
            f'<text x="{lx + 15}" y="{ly}" font-size="11.5" fill="{THEME["muted"]}" opacity="0.86">{label}</text>'
            f'<text x="{lx + 178}" y="{ly}" font-size="12" font-weight="700" text-anchor="end" fill="{THEME["text"]}">{val:,}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 570" width="900" height="570" font-family="{font}">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0B111B" />
      <stop offset="52%" stop-color="#070B11" />
      <stop offset="100%" stop-color="#050B0A" />
    </linearGradient>

    <!-- 液態玻璃本體與高光漸層 -->
    <linearGradient id="glassFill" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.16" />
      <stop offset="42%" stop-color="#FFFFFF" stop-opacity="0.06" />
      <stop offset="100%" stop-color="#D1FAE5" stop-opacity="0.09" />
    </linearGradient>
    <linearGradient id="glassTopGloss" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.22" />
      <stop offset="65%" stop-color="#FFFFFF" stop-opacity="0.03" />
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
    </linearGradient>
    <linearGradient id="glassRim" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.62" />
      <stop offset="35%" stop-color="#E0F2FE" stop-opacity="0.20" />
      <stop offset="68%" stop-color="#6EE7B7" stop-opacity="0.22" />
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.45" />
    </linearGradient>

    <!-- 發光綠色進度條 -->
    <linearGradient id="emeraldBarGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#0A6E44" />
      <stop offset="58%" stop-color="#1FE878" />
      <stop offset="100%" stop-color="#D8FFE8" />
    </linearGradient>

    <!-- 名片流光遮罩與色散漸層 -->
    <linearGradient id="waveGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#000000" />
      <stop offset="18%" stop-color="#2F2F2F" />
      <stop offset="38%" stop-color="#C8C8C8" />
      <stop offset="50%" stop-color="#FFFFFF" />
      <stop offset="62%" stop-color="#C8C8C8" />
      <stop offset="82%" stop-color="#2F2F2F" />
      <stop offset="100%" stop-color="#000000" />
    </linearGradient>
    <linearGradient id="sheenGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#67E8F9" stop-opacity="0" />
      <stop offset="28%" stop-color="#67E8F9" stop-opacity="0.14" />
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.24" />
      <stop offset="72%" stop-color="#FDBA74" stop-opacity="0.14" />
      <stop offset="100%" stop-color="#FDBA74" stop-opacity="0" />
    </linearGradient>

    <!-- NanoBanana-Flow 干涉 RGB 微點陣 -->
    {build_rgb_dot_pattern("rgbDots", 1.4)}
    {build_rgb_dot_pattern("rgbDotsDim", 1.05)}

    <!-- 動態流光遮罩（完整包覆 844x130 名片範圍） -->
    <mask id="waveMask" maskUnits="userSpaceOnUse" maskContentUnits="userSpaceOnUse" x="0" y="0" width="844" height="130">
      <rect x="0" y="0" width="844" height="130" fill="#000000" />
      {build_sweeps("url(#waveGrad)")}
    </mask>

    <!-- 濾鏡（使用絕對範圍避免光暈被裁切） -->
    <filter id="orbBlur" filterUnits="userSpaceOnUse" x="-140" y="-140" width="1180" height="850">
      <feGaussianBlur stdDeviation="46" />
    </filter>
    <filter id="cardShadow" filterUnits="userSpaceOnUse" x="0" y="0" width="900" height="570">
      <feGaussianBlur stdDeviation="7" />
    </filter>
    <filter id="glowGreenSoft" filterUnits="userSpaceOnUse" x="0" y="0" width="900" height="570">
      <feGaussianBlur stdDeviation="2.5" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
    <filter id="glowGreenHot" filterUnits="userSpaceOnUse" x="0" y="0" width="900" height="570">
      <feGaussianBlur stdDeviation="4.0" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>

    <!-- 裁切區 -->
    <clipPath id="outerClip"><rect x="0" y="0" width="900" height="570" rx="18" /></clipPath>
    <clipPath id="bannerClip"><rect x="0" y="0" width="844" height="130" rx="22" /></clipPath>
    {"".join(kpi_clips)}
    <clipPath id="calClip"><rect x="28" y="260" width="844" height="162" rx="20" /></clipPath>
    <clipPath id="leftClip"><rect x="28" y="438" width="415" height="108" rx="20" /></clipPath>
    <clipPath id="rightClip"><rect x="457" y="438" width="415" height="108" rx="20" /></clipPath>
    <clipPath id="stackClip"><rect x="477" y="474" width="375" height="10" rx="5" /></clipPath>
  </defs>

  <g clip-path="url(#outerClip)">
    <!-- 底色與緩慢飄動的環境光球（供液態玻璃透出折射色澤） -->
    <rect width="900" height="570" fill="url(#bgGrad)" />
    <g filter="url(#orbBlur)">
      <circle cx="150" cy="95" r="155" fill="#38BDF8" fill-opacity="0.22">
        <animate attributeName="cx" values="150;195;150" dur="22s" repeatCount="indefinite" />
      </circle>
      <circle cx="775" cy="90" r="165" fill="#818CF8" fill-opacity="0.20">
        <animate attributeName="cy" values="90;125;90" dur="25s" repeatCount="indefinite" />
      </circle>
      <circle cx="545" cy="340" r="185" fill="#10B981" fill-opacity="0.30">
        <animate attributeName="cx" values="545;495;545" dur="20s" repeatCount="indefinite" />
      </circle>
      <circle cx="240" cy="495" r="145" fill="#059669" fill-opacity="0.26" />
      <circle cx="730" cy="490" r="150" fill="#06B6D4" fill-opacity="0.22" />
    </g>

    <!-- 頂部名片區：RGB 點陣流光 × 旋轉缺口同心環 × 液態玻璃外框 -->
    <g transform="translate(28, 24)">
      <rect x="0" y="6" width="844" height="130" rx="22" fill="#000000" fill-opacity="0.48" filter="url(#cardShadow)" />
      <g clip-path="url(#bannerClip)">
        <rect width="844" height="130" fill="{THEME['banner_bg']}" fill-opacity="0.92" />
        <!-- 待機微光底層點陣 -->
        <rect width="844" height="130" fill="url(#rgbDotsDim)" opacity="0.14" />
        <!-- 斜向珠光色散柔帶 -->
        {build_sweeps("url(#sheenGrad)")}
        <!-- 主角：RGB 干涉點陣流光 -->
        <rect width="844" height="130" fill="url(#rgbDots)" mask="url(#waveMask)" opacity="0.95" />
        <!-- 右側缺口同心環（常駐霧面玻璃線 + 隨流光點亮層，雙層同步交錯旋轉） -->
        <circle cx="702" cy="65" r="12" fill="{THEME['banner_core']}" fill-opacity="0.92" />
        <circle cx="702" cy="65" r="12" fill="url(#glassTopGloss)" />
        {build_concentric_rings(702, 65, "#FFFFFF", 0.16, 1.5)}
        <g mask="url(#waveMask)">
          {build_concentric_rings(702, 65, "#FFFFFF", 0.88, 1.9)}
        </g>
        <!-- 標題與副標（附柔和暗底確保掃光時仍銳利好讀） -->
        <text x="42" y="72" font-size="48" font-weight="800" letter-spacing="-1" fill="#000000" fill-opacity="0.45">{safe_user}</text>
        <text x="40" y="70" font-size="48" font-weight="800" letter-spacing="-1" fill="{THEME['text']}">{safe_user}</text>
        <text x="40" y="70" font-size="48" font-weight="800" letter-spacing="-1" fill="#E0F2FE" opacity="0.7" mask="url(#waveMask)">{safe_user}</text>
        <text x="42" y="102" font-size="13.5" font-weight="600" fill="{THEME['muted']}" opacity="0.9">{safe_sub}</text>
        <!-- 液態玻璃上緣鏡面弧光 -->
        <rect x="0" y="0" width="844" height="44" fill="url(#glassTopGloss)" opacity="0.55" />
      </g>
      <rect x="0.6" y="0.6" width="842.8" height="128.8" rx="21.4" fill="none" stroke="url(#glassRim)" stroke-width="1.25" />
      <rect x="1.8" y="1.8" width="840.4" height="126.4" rx="20.2" fill="none" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="0.7" />
    </g>

    <!-- 四格 KPI 液態玻璃卡片 -->
    {"".join(kpi_svg)}

    <!-- 貢獻日曆液態玻璃卡片（發光翡翠綠） -->
    {liquid_glass_card(28, 260, 844, 162, 20, "calClip", "#10B981", 560, 345, 220)}
    <text x="48" y="285" font-size="13.5" font-weight="800" fill="{THEME['text']}">貢獻日曆</text>
    <text x="852" y="285" font-size="11.5" text-anchor="end" fill="{THEME['muted']}" opacity="0.8">{date_range}</text>
    {"".join(month_labels)}
    <text x="68" y="329" font-size="10.5" text-anchor="end" fill="{THEME['muted']}" opacity="0.76">一</text>
    <text x="68" y="353" font-size="10.5" text-anchor="end" fill="{THEME['muted']}" opacity="0.76">三</text>
    <text x="68" y="377" font-size="10.5" text-anchor="end" fill="{THEME['muted']}" opacity="0.76">五</text>
    {"".join(cells_base)}
    <g filter="url(#glowGreenSoft)">
      {"".join(cells_glow_soft)}
    </g>
    <g filter="url(#glowGreenHot)">
      {"".join(cells_glow_hot)}
    </g>
    <text x="48" y="408" font-size="11.5" fill="{THEME['muted']}" opacity="0.82">活躍 {active_days} 天 · 單日最高 {max_day} 次</text>
    <text x="764" y="408" font-size="10.5" text-anchor="end" fill="{THEME['muted']}" opacity="0.78">少</text>
    {"".join(legend_rects)}
    <text x="852" y="408" font-size="10.5" text-anchor="end" fill="{THEME['muted']}" opacity="0.78">多</text>

    <!-- 左下：獲星最多的專案 -->
    {liquid_glass_card(28, 438, 415, 108, 20, "leftClip", "#10B981", 190, 505, 130)}
    <text x="48" y="462" font-size="13.5" font-weight="800" fill="{THEME['text']}">獲星最多的專案</text>
    {"".join(repo_rows)}

    <!-- 右下：近一年貢獻構成 -->
    {liquid_glass_card(457, 438, 415, 108, 20, "rightClip", "#38BDF8", 730, 500, 140)}
    <text x="477" y="462" font-size="13.5" font-weight="800" fill="{THEME['text']}">近一年貢獻構成</text>
    <rect x="477" y="474" width="375" height="10" rx="5" fill="{THEME['bar_track']}" fill-opacity="0.10" />
    <g filter="url(#glowGreenSoft)">
      <g clip-path="url(#stackClip)">
        {"".join(stack_rects)}
      </g>
    </g>
    {"".join(legend_items)}
  </g>
  <rect x="0.5" y="0.5" width="899" height="569" rx="18" fill="none" stroke="#FFFFFF" stroke-opacity="0.10" stroke-width="1" />
</svg>
"""


def main() -> None:
    data = fetch_profile_data(USERNAME)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(USERNAME, data), encoding="utf-8")
    print(f"Updated {OUTPUT_PATH} for {USERNAME}")


if __name__ == "__main__":
    main()
