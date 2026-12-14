"""Scene media for the YouTube autopilot — video clips first, photos next.

Per scene: one Pexels video search gives up to 4 clips (one per slot).
Slots without a matching clip get a photo (Openverse primary, see
images.py). If everything fails for a slot, the last good media file is
reused — a video must never die over one missing visual.
Returns a list of lists of {"kind": "video"|"image", "path": ...}.
"""
import os
import shutil

from images import fetch_image, fetch_openverse, GENERIC_QUERIES
from videos import fetch_scene_clips
from visuals import make_visual_segment


def fetch_scene_media(scenes, out_dir, pexels_key=None, durations=None):
    """Fetch one visual per slot (4 per scene = one every ~5s).

    Scenes with a script "visual" (stat/comparison/timeline/chart/
    fact) get a code-animated diagram segment in slot 1 — rendered
    free by Pillow/Matplotlib, no FLUX quota. Any visual failure
    falls back to the normal image path for that slot."""
    os.makedirs(out_dir, exist_ok=True)
    all_media = []
    last_good = None  # (path, kind)
    for i, scene in enumerate(scenes):
        clip_paths = fetch_scene_clips(scene, out_dir, i, pexels_key)
        scene_media = []
        for j, prompt in enumerate(scene["image_prompts"]):
            if j == 1 and scene.get("visual"):
                seg_dur = (durations[i] / 4.0) if durations else 5.0
                seg_path = os.path.join(
                    out_dir, "scene_%02d_visual.mp4" % i)
                if make_visual_segment(scene["visual"], seg_dur,
                                       seg_path):
                    item = {"kind": "video", "path": seg_path}
                    last_good = (seg_path, "video")
                    print("Scene %02d slot %d: code visual (%s)"
                          % (i, j, scene["visual"].get("type")))
                    scene_media.append(item)
                    continue
            clip = clip_paths[j] if j < len(clip_paths) else None
            if clip:
                item = {"kind": "video", "path": clip}
                last_good = (clip, "video")
            else:
                path = os.path.join(out_dir, "scene_%02d_img%d.jpg" % (i, j))
                ok, engine = fetch_image(prompt, path, pexels_key)
                if ok:
                    item = {"kind": "image", "path": path}
                    last_good = (path, "image")
                elif last_good is not None:
                    ext = os.path.splitext(last_good[0])[1]
                    reuse_path = os.path.join(
                        out_dir, "scene_%02d_slot%d_reuse%s" % (i, j, ext))
                    shutil.copyfile(last_good[0], reuse_path)
                    item = {"kind": last_good[1], "path": reuse_path}
                    print("Scene %02d slot %d: reusing last %s"
                          % (i, j, last_good[1]))
                else:
                    got = False
                    for gq in GENERIC_QUERIES:
                        if fetch_openverse(gq, path):
                            item = {"kind": "image", "path": path}
                            last_good = (path, "image")
                            got = True
                            break
                    if not got:
                        raise RuntimeError(
                            "Media failed: scene %d slot %d (%s) — no source "
                            "returned any visual" % (i, j, prompt[:60]))
            print("Scene %02d slot %d: %s" % (i, j, item["kind"]))
            scene_media.append(item)
        all_media.append(scene_media)
    return all_media


if __name__ == "__main__":
    import json
    scenes = json.load(open("test_script.json"))["scenes"][:1]
    media = fetch_scene_media(
        scenes, "/tmp/media_smoke", pexels_key=os.environ.get("PEXELS_API_KEY"))
    print([(m["kind"], os.path.basename(m["path"])) for m in media[0]])
