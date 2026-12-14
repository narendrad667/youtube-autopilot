"""Code-generated animated visual segments (v2 upgrade, Dec 2026).

Free/unlimited libraries only: Pillow (motion graphics) + Matplotlib
(animated charts) + FFmpeg (encode). No GPU, no API, no quota — these
segments render on the GitHub runner CPU in seconds and replace one
FLUX image slot in selected scenes, so the video explains numbers
visually instead of only showing pictures:
- stat:       huge animated counter (e.g. temperature rising)
- comparison: animated bars comparing quantities
- timeline:   events appearing along a line (cause -> effect)
- chart:      Matplotlib line chart drawing itself
- fact:       big kinetic fact card
Every function fails soft: on any error it returns False and the
caller falls back to a normal image slot, so a visual bug can never
kill the daily video.
"""
import math
import os
import subprocess
import textwrap

W, H = 1280, 720
FPS = 24
ACCENT = (255, 209, 0)      # yellow
ACCENT2 = (0, 209, 255)     # cyan
WHITE = (255, 255, 255)
DIM = (200, 210, 225)

_FONT_DIRS = ["/usr/share/fonts/truetype/dejavu",
              "/usr/share/fonts/truetype/liberation"]


def _font(size, bold=True):
    from PIL import ImageFont
    names = (["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"] if bold
             else ["DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    for d in _FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _bg(bg_image=None):
    """Dark gradient background, or the scene photo darkened+blurred."""
    from PIL import Image, ImageDraw, ImageFilter
    if bg_image and os.path.exists(bg_image):
        try:
            img = Image.open(bg_image).convert("RGB")
            img = img.resize((W, H)).filter(ImageFilter.GaussianBlur(6))
            dark = Image.new("RGB", (W, H), (5, 10, 25))
            return Image.blend(img, dark, 0.72)
        except Exception:
            pass
    img = Image.new("RGB", (W, H), (8, 14, 34))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)],
               fill=(int(8 + 10 * k), int(14 + 8 * k), int(34 + 26 * k)))
    # subtle stars/particles
    import random
    rng = random.Random(42)
    for _ in range(90):
        x, y = rng.randrange(W), rng.randrange(H)
        r = rng.choice([1, 1, 2])
        d.ellipse([x, y, x + r, y + r], fill=(120, 150, 200))
    return img


def _wrap(draw, text, font, max_w):
    lines = []
    for para in str(text).split("\n"):
        words, cur = para.split(), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def _title(draw, text, y=64, size=54, color=WHITE):
    font = _font(size)
    lines = _wrap(draw, text, font, W - 180)[:2]
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((W - w) / 2, y), line, font=font, fill=color,
                  stroke_width=2, stroke_fill=(0, 0, 0))
        y += size + 12
    # accent underline
    draw.rounded_rectangle([W / 2 - 90, y + 2, W / 2 + 90, y + 10],
                           radius=4, fill=ACCENT)
    return y + 34


def _fmt_num(v):
    if abs(v) >= 1000:
        return "{:,.0f}".format(v)
    if abs(v) >= 100:
        return "{:.0f}".format(v)
    if abs(v) >= 10:
        return "{:.1f}".format(v).rstrip("0").rstrip(".")
    return "{:.2f}".format(v).rstrip("0").rstrip(".")


def _frame_stat(base, visual, t):
    from PIL import ImageDraw
    img = base.copy()
    d = ImageDraw.Draw(img)
    y = _title(d, visual.get("title") or visual.get("label") or "")
    value = float(visual.get("value") or 0)
    start = float(visual.get("start") or 0)
    unit = str(visual.get("unit") or "")
    p = _ease(t / 0.75)
    cur = start + (value - start) * p
    text = _fmt_num(cur) + unit
    font = _font(170)
    while d.textlength(text, font=font) > W - 160 and font.size > 60:
        font = _font(font.size - 10)
    w = d.textlength(text, font=font)
    scale = 0.92 + 0.08 * _ease(t / 0.3)
    d.text(((W - w) / 2, y + 60), text, font=font, fill=ACCENT,
           stroke_width=3, stroke_fill=(0, 0, 0))
    label = str(visual.get("label") or "")
    if label and visual.get("title"):
        lf = _font(44, bold=False)
        for i, line in enumerate(_wrap(d, label, lf, W - 240)[:2]):
            lw = d.textlength(line, font=lf)
            d.text(((W - lw) / 2, y + 290 + i * 56), line, font=lf,
                   fill=DIM)
    # progress bar (kept clear of the karaoke captions at the bottom)
    d.rounded_rectangle([240, H - 160, W - 240, H - 140], radius=10,
                        fill=(40, 55, 90))
    if (W - 480) * p > 44:
        d.rounded_rectangle([240, H - 160, 240 + (W - 480) * p,
                             H - 140], radius=10, fill=ACCENT2)
    return img


def _frame_comparison(base, visual, t):
    from PIL import ImageDraw
    img = base.copy()
    d = ImageDraw.Draw(img)
    y = _title(d, visual.get("title") or "Comparison")
    items = (visual.get("items") or [])[:4]
    if not items:
        return img
    max_v = max(abs(float(i.get("value") or 0)) for i in items) or 1
    unit = str(visual.get("unit") or "")
    bar_x, bar_w = 430, W - 430 - 190
    row_h = min(104, (H - y - 60) // max(1, len(items)))
    for idx, item in enumerate(items):
        p = _ease((t - idx * 0.12) / 0.65)
        if p <= 0:
            continue
        v = float(item.get("value") or 0)
        yy = y + 26 + idx * row_h
        lf = _font(38)
        label = str(item.get("label") or "")[:26]
        d.text((bar_x - 24 - d.textlength(label, font=lf), yy + 8),
               label, font=lf, fill=WHITE)
        d.rounded_rectangle([bar_x, yy, bar_x + bar_w, yy + 52],
                            radius=12, fill=(40, 55, 90))
        w = bar_w * (abs(v) / max_v) * p
        color = ACCENT if idx == 0 else ACCENT2
        if w > 44:
            d.rounded_rectangle([bar_x, yy, bar_x + w, yy + 52],
                                radius=12, fill=color)
        vf = _font(40)
        d.text((bar_x + w + 18, yy + 4),
               _fmt_num(v * p) + unit, font=vf, fill=color)
    return img


def _frame_timeline(base, visual, t):
    from PIL import ImageDraw
    img = base.copy()
    d = ImageDraw.Draw(img)
    y = _title(d, visual.get("title") or "What happens next")
    events = (visual.get("events") or [])[:4]
    if not events:
        return img
    x0, x1, ly = 150, W - 150, y + 190
    p = _ease(t / 0.85)
    d.line([(x0, ly), (x1, ly)], fill=(70, 90, 130), width=6)
    d.line([(x0, ly), (x0 + (x1 - x0) * p, ly)], fill=ACCENT, width=6)
    n = len(events)
    for idx, ev in enumerate(events):
        fx = x0 + (x1 - x0) * (idx / max(1, n - 1) if n > 1 else 0.5)
        appear = _ease((t - idx * 0.18) / 0.25)
        if appear <= 0:
            continue
        r = 16 + 8 * appear
        d.ellipse([fx - r, ly - r, fx + r, ly + r], fill=ACCENT2,
                   outline=WHITE, width=4)
        lf = _font(36)
        label = str(ev.get("label") or "")
        lines = _wrap(d, label, lf, 270)[:3]
        for i, line in enumerate(lines):
            lw = d.textlength(line, font=lf)
            d.text((fx - lw / 2, ly + 44 + i * 46), line, font=lf,
                   fill=WHITE)
        tf = _font(30, bold=False)
        sub = str(ev.get("text") or "")
        for i, line in enumerate(_wrap(d, sub, tf, 270)[:2]):
            lw = d.textlength(line, font=tf)
            d.text((fx - lw / 2, ly - 130 + i * 38), line, font=tf,
                   fill=DIM)
    return img


def _frame_fact(base, visual, t):
    from PIL import ImageDraw
    img = base.copy()
    d = ImageDraw.Draw(img)
    p = _ease(t / 0.35)
    text = str(visual.get("text") or visual.get("title") or "")
    font = _font(72)
    lines = _wrap(d, text, font, W - 260)[:4]
    total_h = len(lines) * 92
    y = (H - total_h) / 2 - 30 + int(40 * (1 - p))
    d.rounded_rectangle([110, y - 46, W - 110, y + total_h + 30],
                        radius=28, fill=(10, 18, 42),
                        outline=ACCENT, width=4)
    for i, line in enumerate(lines):
        # highlight numbers in accent by drawing whole line white;
        # first line gets accent treatment for punch
        color = ACCENT if i == 0 else WHITE
        lw = d.textlength(line, font=font)
        d.text(((W - lw) / 2, y + i * 92), line, font=font, fill=color,
               stroke_width=2, stroke_fill=(0, 0, 0))
    return img


def _chart_frames(visual, duration, bg_image):
    """Matplotlib animated line chart frames (Pillow images)."""
    import io
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    points = [float(p) for p in (visual.get("points") or [])][:12]
    if len(points) < 3:
        return None
    labels = [str(x) for x in (visual.get("labels") or [])]
    n_frames = max(1, int(duration * FPS))
    frames = []
    for f in range(n_frames):
        t = f / max(1, n_frames - 1)
        upto = max(2, int(round(_ease(t / 0.8) * len(points))))
        fig, ax = plt.subplots(figsize=(12.8, 7.2), dpi=100)
        fig.patch.set_facecolor("#0a1226")
        ax.set_facecolor("#0a1226")
        xs = list(range(len(points)))
        ax.plot(xs[:upto], points[:upto], color="#ffd100", lw=5,
                marker="o", markersize=11, markerfacecolor="#00d1ff",
                markeredgecolor="white", markeredgewidth=2)
        ax.fill_between(xs[:upto], points[:upto],
                        min(points) - abs(min(points)) * 0.1,
                        color="#00d1ff", alpha=0.18)
        ax.set_title(str(visual.get("title") or ""),
                     color="white", fontsize=30, fontweight="bold",
                     pad=24)
        ax.tick_params(colors="#c8d2e1", labelsize=17)
        for spine in ax.spines.values():
            spine.set_color("#465a82")
        ax.grid(color="#2c3d63", lw=1)
        if labels and len(labels) == len(points):
            ax.set_xticks(xs)
            ax.set_xticklabels(labels, rotation=0)
        unit = str(visual.get("unit") or "")
        if unit:
            ax.set_ylabel(unit, color="#c8d2e1", fontsize=19)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
        plt.close(fig)
        buf.seek(0)
        frames.append(Image.open(buf).convert("RGB").resize((W, H)))
    return frames


_FRAME_BUILDERS = {
    "stat": _frame_stat,
    "comparison": _frame_comparison,
    "timeline": _frame_timeline,
    "fact": _frame_fact,
}


def make_visual_segment(visual, duration, out_path, bg_image=None):
    """Render one animated segment mp4. Returns True on success."""
    try:
        if not isinstance(visual, dict) or duration < 2:
            return False
        vtype = str(visual.get("type") or "").lower()
        n_frames = max(1, int(duration * FPS))
        if vtype == "chart":
            frames = _chart_frames(visual, duration, bg_image)
            if not frames:
                return False
            frame_iter = iter(frames)
        elif vtype in _FRAME_BUILDERS:
            base = _bg(bg_image)
            builder = _FRAME_BUILDERS[vtype]

            def frame_iter():
                for f in range(n_frames):
                    yield builder(base, visual,
                                  f / max(1, n_frames - 1))
            frame_iter = frame_iter()
        else:
            return False
        cmd = ["ffmpeg", "-y", "-v", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
               "-pix_fmt", "yuv420p", "-t", "%.3f" % duration, out_path]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE)
        try:
            for frame in frame_iter:
                proc.stdin.write(frame.convert("RGB").tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        err = proc.stderr.read().decode("utf-8", "ignore")
        proc.wait()
        ok = (proc.returncode == 0 and os.path.exists(out_path)
              and os.path.getsize(out_path) > 20000)
        print("Visual segment %s: %s" % (vtype, "OK" if ok else
                                         "FAILED " + err[-300:]))
        return ok
    except Exception as e:
        print("Visual segment failed (%s): %s" % (visual, e))
        return False


if __name__ == "__main__":
    tests = [
        {"type": "stat", "title": "Global temperature rise",
         "label": "degrees hotter within a decade", "value": 4.5,
         "unit": "°C"},
        {"type": "comparison", "title": "Sea level rise by city",
         "unit": " m", "items": [
             {"label": "Miami", "value": 2.1},
             {"label": "Mumbai", "value": 1.4},
             {"label": "London", "value": 0.8}]},
        {"type": "timeline", "title": "The chain reaction", "events": [
            {"label": "Day 1", "text": "Ice starts melting"},
            {"label": "Week 2", "text": "Rivers flood"},
            {"label": "Month 3", "text": "Coasts underwater"},
            {"label": "Year 1", "text": "New map of Earth"}]},
        {"type": "chart", "title": "Ocean heat content",
         "unit": "zettajoules",
         "points": [10, 14, 19, 27, 38, 52, 71],
         "labels": ["2026", "2030", "2040", "2050", "2060", "2080",
                    "2100"]},
        {"type": "fact", "text": "90% of all ice on Earth sits in "
         "Antarctica alone"},
    ]
    os.makedirs("/tmp/visual_tests", exist_ok=True)
    for i, v in enumerate(tests):
        ok = make_visual_segment(
            v, 5.0, "/tmp/visual_tests/seg%d.mp4" % i)
        print(i, v["type"], ok)
