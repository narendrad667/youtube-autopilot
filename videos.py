"""Copyright-free stock video clips for the YouTube autopilot.

Source: Pexels Videos API (api.pexels.com/v1/videos/search, free API key,
200 requests/hour, 20,000/month). One search per scene — not per slot —
keeps usage at 13 searches per video, ~78/day across all 6 jobs, far
inside the limit. A clip is used only when it is landscape, at least 3s
long, and a 720p-ish mp4 file exists; the assembler trims (or loops) it
to the slot length. Slots without a matching clip fall back to photos
(Openverse) in media.py, so a video never dies over one missing clip.
"""
import json
import subprocess
import time
import urllib.parse
import urllib.request
import urllib.error

PEXELS_VIDEO_SEARCH = ("https://api.pexels.com/v1/videos/search"
                       "?query={q}&per_page={n}&orientation=landscape"
                       "&size=medium")
USER_AGENT = "FreeAiTools-YT-Autopilot/1.0"


def _best_file(video):
    """Pick the mp4 file closest to 1280px wide (720p). Skip HLS entries
    (width null) and anything narrower than 640px."""
    best = None
    for f in video.get("video_files") or []:
        if f.get("file_type") != "video/mp4":
            continue
        w = f.get("width") or 0
        link = f.get("link")
        if not link or w < 640:
            continue
        score = abs(w - 1280)
        if best is None or score < best[0]:
            best = (score, link)
    return best[1] if best else None


def search_pexels_videos(query, api_key, per_page=8, timeout=30):
    """Return a list of {link, duration} clips for a query."""
    url = PEXELS_VIDEO_SEARCH.format(
        q=urllib.parse.quote(query), n=per_page)
    req = urllib.request.Request(
        url, headers={"Authorization": api_key, "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print("Pexels video search failed (%s): %s" % (query, e))
        return []
    clips = []
    for v in data.get("videos") or []:
        dur = v.get("duration") or 0
        if dur < 3:
            continue
        link = _best_file(v)
        if link:
            clips.append({"link": link, "duration": dur})
    return clips


def probe_video(path):
    """Video duration in seconds via ffprobe (0.0 if unreadable)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def download_clip(url, out_path, timeout=180):
    """Download one clip file. True if it is a real video (>100 KB,
    ffprobe reads a duration)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            blob = resp.read()
        if len(blob) < 100000:
            print("Clip too small (%d bytes)" % len(blob))
            return False
        with open(out_path, "wb") as f:
            f.write(blob)
        if probe_video(out_path) <= 0:
            print("Clip unreadable by ffprobe: %s" % out_path)
            return False
        return True
    except Exception as e:
        print("Clip download failed: %s" % e)
        return False


def fetch_scene_clips(scene, out_dir, scene_idx, api_key, slots=4):
    """One Pexels search per scene; up to `slots` distinct clips.
    Returns a list of paths (or None per slot without a clip)."""
    import os
    from images import _query_variants
    clips = [None] * slots
    if not api_key:
        return clips
    queries = _query_variants(scene["image_prompts"][0])
    found = []
    for q in queries:
        found = search_pexels_videos(q, api_key)
        if found:
            break
        time.sleep(1)
    for i, clip in enumerate(found[:slots]):
        path = os.path.join(out_dir, "scene_%02d_clip%d.mp4" % (scene_idx, i))
        if download_clip(clip["link"], path):
            clips[i] = path
            print("Scene %02d clip %d: pexels video (%.0fs)"
                  % (scene_idx, i, clip["duration"]))
    return clips


if __name__ == "__main__":
    import os
    import sys
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        print("Set PEXELS_API_KEY to test.")
        sys.exit(1)
    found = search_pexels_videos("ocean waves", key, per_page=3)
    print("found %d clips" % len(found))
    for c in found:
        print("  %.0fs %s" % (c["duration"], c["link"][:80]))
