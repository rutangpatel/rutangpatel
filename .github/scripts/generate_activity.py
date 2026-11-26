"""Draw assets/activity.png: contributions per month for the last 12 months.

Data comes from the public contribution calendar of the profile, so no token is
needed for the chart. Public commit and merged-PR counts come from the GitHub
search API and are skipped quietly if the API is unavailable.

Usage:
    python generate_activity.py --user rutangpatel --out assets/activity.png
    python generate_activity.py --offline days.json --commits 68 --prs 15 --out preview.png
"""
import argparse, calendar, collections, html, json, os, random, re, sys
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
CREAM = (252, 230, 190)
PALE = (250, 243, 224)
NAVY = (15, 53, 99)
SHADOW = (5, 25, 70)
TERRA = (242, 164, 104)
RIM = (158, 211, 247)
W, H = 1792, 560


def fetch_days(user):
    """Return {YYYY-MM-DD: count} from the public contribution calendar."""
    r = requests.get(f"https://github.com/users/{user}/contributions",
                     headers={"User-Agent": "profile-activity-chart"}, timeout=30)
    r.raise_for_status()
    raw = r.text
    cells = {m.group(2): m.group(1) for m in re.finditer(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*?id="(contribution-day-component-\d+-\d+)"', raw)}
    tips = {m.group(1): html.unescape(m.group(2)) for m in re.finditer(
        r'for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]+)</tool-tip>', raw)}
    days = {}
    for cid, date in cells.items():
        m = re.match(r"(\d+) contribution", tips.get(cid, ""))
        days[date] = int(m.group(1)) if m else 0
    if not days:
        raise RuntimeError("calendar markup not recognised")
    return days


def search_count(url, token):
    try:
        h = {"Accept": "application/vnd.github+json"}
        if token:
            h["Authorization"] = f"Bearer {token}"
        r = requests.get(url, headers=h, timeout=30)
        r.raise_for_status()
        return int(r.json()["total_count"])
    except Exception as e:  # noqa: BLE001 - optional numbers, never fail the run
        print("skipping a search count:", e, file=sys.stderr)
        return None


def monthly(days):
    last = max(days)
    y, m = int(last[:4]), int(last[5:7])
    months = []
    for _ in range(12):
        months.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()
    tot = collections.Counter()
    for d, c in days.items():
        tot[(int(d[:4]), int(d[5:7]))] += c
    return [(f"{calendar.month_abbr[m]}", tot[(y, m)]) for y, m in months]


def sea_background():
    src = Image.open(os.path.join(HERE, "sea.jpg")).convert("RGB")
    src = src.resize((int(src.width * 1.25), int(src.height * 1.25)), Image.LANCZOS)
    bg = Image.new("RGB", (W, H))
    x, i = 0, 0
    while x < W:
        t = src if i % 2 == 0 else ImageOps.mirror(src)
        bg.paste(t.crop((0, 40, t.width, 40 + H)), (x, 0))
        x += t.width
        i += 1
    deep = Image.new("RGB", (W, H), (8, 48, 110))
    return Image.blend(bg, deep, 0.20).convert("RGBA")


def shadow_text(img, xy, s, font, fill, anchor, blur=3):
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((xy[0], xy[1] + 3), s, font=font, fill=SHADOW + (220,),
                            anchor=anchor, stroke_width=2, stroke_fill=SHADOW + (220,))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text(xy, s, font=font, fill=fill + (255,), anchor=anchor,
                             stroke_width=1, stroke_fill=fill + (255,))
    return img


def render(days, commits, prs, out):
    data = monthly(days)
    total = sum(c for _, c in data)
    font = os.path.join(HERE, "PatrickHand.ttf")
    f_title, f_sub = ImageFont.truetype(font, 64), ImageFont.truetype(font, 34)
    f_val, f_mon = ImageFont.truetype(font, 36), ImageFont.truetype(font, 36)
    f_chip = ImageFont.truetype(font, 38)

    img = sea_background()
    img = shadow_text(img, (64, 52), "Contributions per month", f_title, CREAM, "la")
    img = shadow_text(img, (66, 128), "Last 12 months", f_sub, CREAM, "la")

    # summary chips, top right
    chips = [f"{total} contributions"]
    if commits is not None:
        chips.append(f"{commits} public commits")
    if prs is not None:
        chips.append(f"{prs} pull requests merged")
    d = ImageDraw.Draw(img)
    x = W - 56
    for text in reversed(chips):
        tw = d.textlength(text, font=f_chip)
        box = (x - tw - 44, 58, x, 58 + 62)
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle(box, 31, fill=PALE + (232,))
        img = Image.alpha_composite(img, layer)
        ImageDraw.Draw(img).text(((box[0] + box[2]) / 2, 58 + 33), text, font=f_chip,
                                 fill=NAVY + (255,), anchor="mm")
        x = box[0] - 16

    # bars
    left, right, base, top = 96, W - 96, 470, 250
    slot = (right - left) / 12
    bw = 78
    peak = max(c for _, c in data) or 1
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.line((left - 30, base + 10, right + 30, base + 10), fill=CREAM + (110,), width=3)
    for i, (mon, c) in enumerate(data):
        cx = left + slot * (i + 0.5)
        h = max(8, int((base - top) * c / peak)) if c else 8
        col = TERRA if c == peak else PALE
        ld.rounded_rectangle((cx - bw / 2, base + 10 - h, cx + bw / 2, base + 10), 22,
                             fill=col + (240 if c else 120,))
    sh = layer.filter(ImageFilter.GaussianBlur(6))
    sh = Image.merge("RGBA", (Image.new("L", sh.size, 5), Image.new("L", sh.size, 25),
                              Image.new("L", sh.size, 70), sh.split()[3].point(lambda v: int(v * .45))))
    img = Image.alpha_composite(img, sh.transform(img.size, Image.AFFINE, (1, 0, 0, 0, 1, -4)))
    img = Image.alpha_composite(img, layer)
    for i, (mon, c) in enumerate(data):
        cx = left + slot * (i + 0.5)
        h = max(8, int((base - top) * c / peak)) if c else 8
        img = shadow_text(img, (cx, base + 10 - h - 14), str(c), f_val, CREAM, "ms")
        img = shadow_text(img, (cx, base + 62), mon, f_mon, CREAM, "ms")

    # rounded corners and rim
    r = 40
    m = Image.new("L", (W * 2, H * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, W * 2 - 1, H * 2 - 1), r * 2, fill=255)
    m = m.resize((W, H), Image.LANCZOS)
    res = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    res.paste(img, (0, 0), m)
    rim = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((2, 2, W * 2 - 3, H * 2 - 3), r * 2,
                                          outline=RIM + (190,), width=5)
    res = Image.alpha_composite(res, rim.resize((W, H), Image.LANCZOS))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    res.save(out, optimize=True)
    print("wrote", out, "| months:", data, "| total:", total)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("GH_USER", "rutangpatel"))
    ap.add_argument("--out", default="assets/activity.png")
    ap.add_argument("--offline", help="JSON file of {date: count} instead of fetching")
    ap.add_argument("--commits", type=int)
    ap.add_argument("--prs", type=int)
    a = ap.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    if a.offline:
        days = json.load(open(a.offline))
        commits, prs = a.commits, a.prs
    else:
        days = fetch_days(a.user)
        commits = search_count(f"https://api.github.com/search/commits?q=author:{a.user}&per_page=1", token)
        prs = search_count(f"https://api.github.com/search/issues?q=author:{a.user}+type:pr+is:merged&per_page=1", token)
    render(days, commits, prs, a.out)
