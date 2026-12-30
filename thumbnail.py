"""Thumbnail for the YouTube autopilot — viral style, Pillow only.

1280x720. Two FLUX images composited so the composition is guaranteed:
the topic's main subject huge and clearly visible on the left, a
shocked man's face close-up on the right, diagonal white divider,
vivid saturation, dark vignette, huge bold text on red/yellow banner
strips at the bottom. No red circle/arrow (fixed position can land
anywhere). Font: DejaVuSans-Bold (Ubuntu runners and this VM).
"""
import os
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W, H = 1280, 720
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def _wrap(text, font, draw, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _vivid(img):
    img = ImageEnhance.Color(img).enhance(1.45)
    img = ImageEnhance.Contrast(img).enhance(1.18)
    img = ImageEnhance.Sharpness(img).enhance(1.3)
    return img


def _vignette(img):
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([-W * 0.25, -H * 0.35, W * 1.25, H * 1.35], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(120))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(img, black, mask)


def _banner(img, text, y, bg, fg):
    """One tilted banner strip with huge bold text. Returns strip height."""
    draw = ImageDraw.Draw(img)
    font = _font(118)
    while draw.textlength(text, font=font) > W - 140 and font.size > 56:
        font = _font(font.size - 6)
    tw = draw.textlength(text, font=font)
    th = draw.textbbox((0, 0), text, font=font)[3]
    strip_h = th + 36
    strip = Image.new("RGBA", (W, strip_h + 60), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strip)
    x0 = (W - tw) / 2 - 34
    sd.rectangle([x0, 30, x0 + tw + 68, 30 + strip_h], fill=bg + (255,))
    sd.text(((W - tw) / 2, 30 + 12), text, font=font, fill=fg + (255,))
    strip = strip.rotate(1.6, resample=Image.BICUBIC, expand=False)
    img.paste(strip, (0, y - 30), strip)
    return strip_h


def _composite(scene_path, person_path):
    """Topic subject left (big, clear), shocked face right, diagonal split."""
    scene = Image.open(scene_path).convert("RGB").resize((W, H))
    person = Image.open(person_path).convert("RGB").resize((W, H))
    # Person occupies the right ~45%, split runs diagonally.
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(760, 0), (W, 0), (W, H), (640, H)], fill=255)
    img = Image.composite(person, scene, mask)
    d = ImageDraw.Draw(img)
    # Glow outline around shocked cutout side (locked viral style)
    for wdt, col in [(34,(255,205,0)),(22,(255,120,0)),(12,(255,255,255))]:
        d.line([(760, 0), (640, H)], fill=col, width=wdt)
    return img


def make_thumbnail(bg_image, text, out_path, person_image=None):
    if person_image and os.path.exists(person_image):
        img = _composite(bg_image, person_image)
    else:
        img = Image.open(bg_image).convert("RGB").resize((W, H))
    img = _vivid(img)
    img = _vignette(img)
    draw = ImageDraw.Draw(img)
    font = _font(118)
    words = text.upper().split()[:5]  # locked: 2-5 huge words only
    lines = _wrap(" ".join(words), font, draw, W - 140)
    while len(lines) > 2 and font.size > 64:
        font = _font(font.size - 8)
        words = text.upper().split()[:5]  # locked: 2-5 huge words only
    lines = _wrap(" ".join(words), font, draw, W - 140)
    lines = lines[:2]
    styles = [((220, 15, 15), (255, 255, 255)),
              ((255, 205, 0), (10, 10, 10))]
    heights = []
    probe = ImageDraw.Draw(img)
    for line in lines:
        f = _font(118)
        while probe.textlength(line, font=f) > W - 140 and f.size > 56:
            f = _font(f.size - 6)
        heights.append(probe.textbbox((0, 0), line, font=f)[3] + 36)
    y = H - sum(heights) - 26 - 12 * (len(lines) - 1)
    for i, line in enumerate(lines):
        bg, fg = styles[i % 2]
        y += _banner(img, line, y, bg, fg) + 12
    img.save(out_path, "JPEG", quality=92)
    print("Wrote thumbnail %s" % out_path)
    return out_path


if __name__ == "__main__":
    import sys
    person = sys.argv[4] if len(sys.argv) > 4 else None
    make_thumbnail(sys.argv[1], sys.argv[2], sys.argv[3], person)
