"""Thumbnail — viral science style (Kurzgesagt-inspired, user-locked).

1280x720. ONE huge dramatic subject filling the frame, high contrast,
clean composition. Text: 2-3 huge words max (or none), white/yellow
with thick black outline, top-left. NO banner strips, NO split-screen
divider, NO red circle/arrow, NO clutter. Shocked face only if it is
part of the scene image itself, not a pasted cutout.
Font: DejaVuSans-Bold.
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


def _vivid(img):
    img = ImageEnhance.Color(img).enhance(1.5)
    img = ImageEnhance.Contrast(img).enhance(1.22)
    img = ImageEnhance.Sharpness(img).enhance(1.35)
    img = ImageEnhance.Brightness(img).enhance(1.04)
    return img


def _vignette(img):
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([-W * 0.3, -H * 0.4, W * 1.3, H * 1.4], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(110))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(img, black, mask)


def _cover(path):
    """Resize+crop to fill 1280x720 without distortion."""
    img = Image.open(path).convert("RGB")
    scale = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1))
    x = (img.width - W) // 2
    y = (img.height - H) // 2
    return img.crop((x, y, x + W, y + H))


def make_thumbnail(bg_image, text, out_path, person_image=None):
    # person_image kept for API compatibility; viral style uses ONE
    # huge subject scene only — no pasted cutout, no divider.
    img = _vivid(_cover(bg_image))
    img = _vignette(img)
    words = (text or "").upper().split()[:3]  # locked: 2-3 words max
    if words:
        draw = ImageDraw.Draw(img)
        # One word per line, huge, top-left, thick outline.
        size = 170
        while size > 70:
            font = _font(size)
            if all(draw.textlength(w, font=font) <= W * 0.62 for w in words):
                break
            size -= 10
        font = _font(size)
        y = 36
        for i, w in enumerate(words):
            fill = (255, 214, 0) if i == len(words) - 1 else (255, 255, 255)
            draw.text((44, y), w, font=font, fill=fill,
                      stroke_width=max(8, size // 12), stroke_fill=(0, 0, 0))
            y += int(size * 1.08)
    img.save(out_path, "JPEG", quality=92)
    print("Wrote thumbnail %s" % out_path)
    return out_path


if __name__ == "__main__":
    import sys
    person = sys.argv[4] if len(sys.argv) > 4 else None
    make_thumbnail(sys.argv[1], sys.argv[2], sys.argv[3], person)
