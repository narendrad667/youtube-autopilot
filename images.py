"""Scene images for the YouTube autopilot — AI-generated first, free.

Primary (2026-12-12): Cloudflare Workers AI FLUX.1 [schnell] — free
tier 10,000 neurons/day (~170 images at 1024x576, 4 steps), no card.
3 videos/day x 52 images + 3 thumbnails = ~159/day fits the free tier.
Needs CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN env (GitHub secrets).
Fallback 1: Pexels (free API, needs PEXELS_API_KEY) — real stock photos.
Fallback 2: Openverse (api.openverse.org, free, no key) — real CC photos.
Fallback 3: Pollinations (image.pollinations.ai, FLUX). One try only —
it 402s/503s from GitHub runners. Its images have the bottom 7% cropped
off with Pillow to remove the stamped logo (verified: logo gone).

Never-fail rule: if every source fails for one image, the most recent
successfully downloaded image is reused for that slot instead of killing
the whole video — one bad image must never waste a 40-minute run.
"""
import base64
import hashlib
import json
import os
import shutil
import time
import urllib.request
import urllib.error

POLLINATIONS_URL = ("https://image.pollinations.ai/prompt/{prompt}"
                    "?width=1280&height=720&model=flux&seed={seed}&nologo=true")
OPENVERSE_URL = ("https://api.openverse.org/v1/images/?q={q}&page_size=5"
                 "&license_type=commercial&filter_dead=false")
USER_AGENT = "FreeAiTools-YT-Autopilot/1.0"
# Polite pacing between Openverse search calls (fast API, no generation).
OPENVERSE_PACE_S = 1
# Generic queries tried when no image has succeeded yet at all.
GENERIC_QUERIES = ["planet earth from space", "outer space stars",
                   "dramatic sky clouds"]


def _seed(prompt):
    return int(hashlib.md5(prompt.encode("utf-8")).hexdigest()[:8], 16) % 100000


def _crop_watermark(path):
    """Crop the bottom 7% off an image (removes the Pollinations logo
    stamped at the bottom-right). No-op if Pillow cannot read the file."""
    try:
        from PIL import Image
        img = Image.open(path).convert("RGB")
        w, h = img.size
        img.crop((0, 0, w, int(h * 0.93))).save(path, "JPEG", quality=90)
    except Exception as e:
        print("Watermark crop skipped (%s)" % e)


def _valid_image(path, min_bytes=5000):
    """True if the file is a readable image of reasonable size."""
    if not os.path.exists(path) or os.path.getsize(path) < min_bytes:
        return False
    try:
        from PIL import Image
        with Image.open(path) as img:
            img.verify()
        return True
    except Exception:
        return False


def _is_landscape(path):
    try:
        from PIL import Image
        with Image.open(path) as img:
            return img.size[0] >= img.size[1]
    except Exception:
        return False


# Set True after a quota/auth failure so the rest of the run goes
# straight to fallbacks instead of burning time on every slot.
_CF_DEAD = False
_CF_CALLS = 0
# Per-video cap: 52 scene images + 1 thumbnail + a few retries. Keeps
# 3 parallel jobs inside the 10,000 free neurons/day (~170 images).
_CF_MAX_CALLS = 58


def fetch_cloudflare(prompt, out_path, timeout=90):
    """Generate one image with Cloudflare Workers AI FLUX.1 [schnell].

    1024x576 (16:9) at 4 steps = ~57.6 neurons, so the free tier's
    10,000 neurons/day covers ~170 images. Upscaled to 1280x720 with
    Lanczos + mild sharpening so assemble.py gets HD-size input.
    True on success."""
    global _CF_DEAD, _CF_CALLS
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if _CF_DEAD or not account_id or not token:
        return False
    if _CF_CALLS >= _CF_MAX_CALLS:
        print("Cloudflare: per-video cap reached, using fallbacks")
        _CF_DEAD = True
        return False
    _CF_CALLS += 1
    url = ("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/"
           "@cf/black-forest-labs/flux-1-schnell" % account_id)
    # Workers AI flux-1-schnell accepts only prompt + steps (no
    # width/height — sending them returns HTTP 400). Output is
    # 1024x1024; we centre-crop to 16:9 below.
    body = json.dumps({
        "prompt": (prompt + ", cinematic photorealistic, dramatic "
                   "lighting, ultra detailed, 16:9, no text, no words, "
                   "no watermark")[:2048],
        "steps": 4,
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Authorization": "Bearer " + token,
                 "Content-Type": "application/json",
                 "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        b64 = (data.get("result") or {}).get("image")
        if not data.get("success") or not b64:
            print("Cloudflare bad reply: %s" % str(data)[:200])
            return False
        blob = base64.b64decode(b64)
        if len(blob) < 5000:
            print("Cloudflare image too small (%d bytes)" % len(blob))
            return False
        tmp = out_path + ".cf"
        with open(tmp, "wb") as f:
            f.write(blob)
        if not _valid_image(tmp):
            os.remove(tmp)
            return False
        from PIL import Image, ImageFilter
        img = Image.open(tmp).convert("RGB")
        # Centre-crop to 16:9 (source is square), then upscale to HD.
        w, h = img.size
        target_h = int(w * 9 / 16)
        if target_h < h:
            top = (h - target_h) // 2
            img = img.crop((0, top, w, top + target_h))
        img = img.resize((1280, 720), Image.LANCZOS)
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=60,
                                                  threshold=2))
        img.save(out_path, "JPEG", quality=92)
        os.remove(tmp)
        return True
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            detail = ""
        print("Cloudflare HTTP %s: %s" % (e.code, detail))
        if e.code in (401, 403, 429):
            # Bad token or daily neurons exhausted: stop for this run.
            _CF_DEAD = True
        return False
    except Exception as e:
        print("Cloudflare failed: %s" % e)
        return False


def fetch_pollinations(prompt, out_path, timeout=120):
    """Download one Pollinations image. One try, no retries. True on success."""
    url = POLLINATIONS_URL.format(
        prompt=urllib.parse.quote(prompt + ", cinematic photorealistic, "
                                  "16:9, no text, no watermark"),
        seed=_seed(prompt))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        ctype = resp.headers.get("Content-Type", "")
        if resp.status != 200 or not ctype.startswith("image/"):
            print("Pollinations bad reply: %s %s" % (resp.status, ctype))
            return False
        if len(data) < 5000:
            print("Pollinations image too small (%d bytes)" % len(data))
            return False
        with open(out_path, "wb") as f:
            f.write(data)
        _crop_watermark(out_path)
        return True
    except Exception as e:
        print("Pollinations failed: %s" % e)
        return False


def fetch_openverse(query, out_path, timeout=60):
    """Download a CC photo from Openverse (no key). Prefers a landscape
    photo; falls back to the first usable result. True on success."""
    url = OPENVERSE_URL.format(q=urllib.parse.quote(query))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results") or []
        first_good = None
        tried = 0
        for item in results:
            if tried >= 3:
                break
            img_url = item.get("url")
            if not img_url:
                continue
            tried += 1
            try:
                req2 = urllib.request.Request(
                    img_url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req2, timeout=timeout) as resp2:
                    blob = resp2.read()
                    ctype = resp2.headers.get("Content-Type", "")
                if resp2.status != 200 or not ctype.startswith("image/") \
                        or len(blob) <= 5000:
                    continue
                tmp = out_path + ".ov"
                with open(tmp, "wb") as f:
                    f.write(blob)
                if not _valid_image(tmp):
                    os.remove(tmp)
                    continue
                if first_good is None:
                    first_good = tmp
                if _is_landscape(tmp):
                    os.replace(tmp, out_path)
                    if first_good != tmp and os.path.exists(first_good):
                        os.remove(first_good)
                    return True
            except Exception:
                continue
        if first_good is not None:
            os.replace(first_good, out_path)
            return True
        return False
    except Exception as e:
        print("Openverse failed: %s" % e)
        return False


def fetch_pexels(query, out_path, api_key, timeout=60):
    """Download the first Pexels search result for a query. True on success."""
    url = ("https://api.pexels.com/v1/search?query="
           + urllib.parse.quote(query) + "&per_page=1&orientation=landscape"
           + "&size=large")
    req = urllib.request.Request(
        url, headers={"Authorization": api_key, "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        photos = data.get("photos") or []
        if not photos:
            return False
        img_url = photos[0]["src"]["large2x"] or photos[0]["src"]["large"]
        req2 = urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req2, timeout=timeout) as resp2:
            blob = resp2.read()
        with open(out_path, "wb") as f:
            f.write(blob)
        return len(blob) > 5000
    except Exception as e:
        print("Pexels failed: %s" % e)
        return False


def _download_image(url, out_path, timeout=60):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            blob = resp.read()
            ctype = resp.headers.get("Content-Type", "")
        if not ctype.startswith("image/") or len(blob) <= 5000:
            return False
        tmp = out_path + ".dl"
        with open(tmp, "wb") as f:
            f.write(blob)
        if not _valid_image(tmp):
            os.remove(tmp)
            return False
        os.replace(tmp, out_path)
        return True
    except Exception:
        return False


def fetch_nasa(query, out_path, timeout=60):
    """NASA Image Library (images-api.nasa.gov) — public domain,
    no key, no published rate limit. Superb for Earth/space scenes."""
    url = ("https://images-api.nasa.gov/search?q="
           + urllib.parse.quote(query)
           + "&media_type=image&page_size=8")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = data.get("collection", {}).get("items") or []
        for item in items:
            for link in item.get("links") or []:
                href = link.get("href") or ""
                if href and _download_image(href, out_path, timeout):
                    if _is_landscape(out_path):
                        return True
        return _valid_image(out_path)
    except Exception as e:
        print("NASA failed: %s" % e)
        return False


def fetch_wikimedia(query, out_path, timeout=60):
    """Wikimedia Commons — real photos/diagrams, free API, no key.
    Prefers landscape results; licence per file (mostly CC/PD)."""
    url = ("https://commons.wikimedia.org/w/api.php?action=query"
           "&generator=search&gsrsearch="
           + urllib.parse.quote(query + " filetype:bitmap")
           + "&gsrnamespace=6&prop=imageinfo&iiprop=url"
           "&iiurlwidth=1280&format=json&gsrlimit=8")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        pages = (data.get("query", {}).get("pages") or {}).values()
        for page in pages:
            info = (page.get("imageinfo") or [{}])[0]
            thumb = info.get("thumburl") or info.get("url")
            if thumb and _download_image(thumb, out_path, timeout):
                if _is_landscape(out_path):
                    return True
        return _valid_image(out_path)
    except Exception as e:
        print("Wikimedia failed: %s" % e)
        return False


def _query_variants(prompt):
    """Short keyword queries for a photo search, from an AI image prompt."""
    words = [w.strip(".,;:!?()\"'") for w in prompt.split()]
    words = [w for w in words if w and w.lower() not in
             ("a", "an", "the", "of", "in", "on", "with", "and")]
    variants = []
    if len(words) >= 4:
        variants.append(" ".join(words[:4]))
    if len(words) >= 2:
        variants.append(" ".join(words[:2]))
    return variants


def fetch_image(prompt, out_path, pexels_key=None):
    """Fetch one scene image: Cloudflare FLUX first (AI-generated, HD),
    then Pexels, Openverse, Pollinations (1 try). Returns (ok, engine)."""
    if fetch_cloudflare(prompt, out_path):
        return True, "cloudflare-flux"
    if pexels_key:
        for query in _query_variants(prompt):
            if fetch_pexels(query, out_path, pexels_key):
                return True, "pexels"
    for query in _query_variants(prompt):
        if fetch_openverse(query, out_path):
            return True, "openverse"
        time.sleep(OPENVERSE_PACE_S)
    for query in _query_variants(prompt):
        if fetch_nasa(query, out_path):
            return True, "nasa"
        if fetch_wikimedia(query, out_path):
            return True, "wikimedia"
    if fetch_pollinations(prompt, out_path):
        return True, "pollinations"
    return False, "none"


def fetch_scene_images(scenes, out_dir, pexels_key=None):
    """Fetch one image per image prompt (4 per scene = one every ~5s).
    Never fails the video on a single image: if all sources fail, the
    most recent downloaded image is reused for that slot.
    Returns a list of lists: scene_images[scene][image]."""
    os.makedirs(out_dir, exist_ok=True)
    all_images = []
    last_good = None
    for i, scene in enumerate(scenes):
        scene_paths = []
        for j, prompt in enumerate(scene["image_prompts"]):
            path = os.path.join(out_dir, "scene_%02d_img%d.jpg" % (i, j))
            ok, engine = fetch_image(prompt, path, pexels_key)
            if not ok:
                if last_good is None:
                    for gq in GENERIC_QUERIES:
                        if fetch_openverse(gq, path):
                            ok, engine = True, "openverse-generic"
                            break
                if not ok and last_good is not None:
                    shutil.copyfile(last_good, path)
                    ok, engine = True, "reuse"
                if not ok:
                    raise RuntimeError(
                        "Image failed: scene %d img %d (%s) — no source "
                        "returned any image" % (i, j, prompt[:60]))
            else:
                last_good = path
            print("Scene %02d img %d: %s" % (i, j, engine))
            scene_paths.append(path)
            time.sleep(OPENVERSE_PACE_S)
        all_images.append(scene_paths)
    return all_images


if __name__ == "__main__":
    ok, engine = fetch_image(
        "a massive volcano erupting at dusk, lava river, cinematic",
        "/tmp/img_smoke.jpg")
    print("ok=%s engine=%s" % (ok, engine))
