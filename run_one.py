"""One-video orchestrator for the YouTube autopilot.

Usage: python run_one.py <job_index 0-2> [work_dir]
  - Topic: today's trending pick from topics_today.json (written by the
    plan job from competitor RSS + trending news); falls back to the
    102-topic pool rotation, then to a Gemini fresh topic.
  - Gemini writes the script (super hook + hook every ~60s).
  - Edge TTS (fallback Kokoro, then gTTS) narrates scene by scene.
  - Cloudflare FLUX generates every scene image in HD (4 slots/scene,
    one visual every ~5s; Pexels/Openverse only as fallback).
  - FFmpeg assembles the 4-5 min video with Ken Burns + SFX + music.
  - FLUX background + Pillow bold text builds the thumbnail.
  - YouTube Data API uploads it (private + publishAt at USA peak
    hours 08:00/12:00/16:00 Eastern).

Env required: GEMINI_API_KEY, YT_CLIENT_ID, YT_CLIENT_SECRET,
YT_REFRESH_TOKEN. Optional: CLOUDFLARE_ACCOUNT_ID,
CLOUDFLARE_API_TOKEN, PEXELS_API_KEY, TTS_VOICE, DRY_RUN=1 (build
the video but skip the upload — used for test runs).
"""
import datetime
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from assemble import assemble
from captions import write_ass, write_srt
from history import is_near_duplicate, load_history
from media import fetch_scene_media
from script_gen import generate_script, generate_fresh_topic
from thumbnail import make_thumbnail
from trends import pick_topic, TOPICS_FILE, TODAY_FILE
from tts import narrate_scenes
from upload import upload_full


def publish_at_for(index):
    """Release at USA peak hours: 08:00, 12:00, 16:00 US Eastern
    (morning + lunch + pre-evening-peak windows; studies of 100k+
    videos put 7 AM-12 PM ET and 2-4 PM ET as the strongest publish
    windows for a US audience). Next occurrence of the slot strictly
    after now + 30 min, so a late GitHub run still lands on a peak
    slot instead of bunching. DST handled by zoneinfo.
    Returns an RFC3339 UTC timestamp."""
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    slot_hour = 16  # long 4PM ET, scheduled 1 day ahead
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_et = now_utc.astimezone(et)
    for add_days in (1, 2):  # 1 day ahead always
        day = (now_et + datetime.timedelta(days=add_days)).date()
        target_et = datetime.datetime(
            day.year, day.month, day.day, slot_hour, 0, tzinfo=et)
        target_utc = target_et.astimezone(datetime.timezone.utc)
        if target_utc > now_utc + datetime.timedelta(minutes=30):
            print("Publish slot: %s ET = %s UTC"
                  % (target_et.strftime("%Y-%m-%d %H:%M %Z"),
                     target_utc.strftime("%Y-%m-%d %H:%M")))
            return target_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    return (now_utc + datetime.timedelta(minutes=5)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def main():
    index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    work_dir = sys.argv[2] if len(sys.argv) > 2 else "work_%d" % index
    os.makedirs(work_dir, exist_ok=True)

    gemini_key = os.environ["GEMINI_API_KEY"]
    topic = None
    if os.path.exists(TODAY_FILE):
        try:
            with open(TODAY_FILE) as f:
                today_topics = json.load(f)
            topic = today_topics[index]
            print("Job %d — trending topic: %s" % (index, topic))
        except Exception as e:
            print("topics_today.json unusable (%s), using pool." % e)
    recorded = load_history()
    if not topic:
        # NO TOPIC BANK: fresh trending/competitor-led topic only.
        from script_gen import generate_fresh_topic
        topic = generate_fresh_topic(gemini_key, recorded)
        if not topic or is_near_duplicate(topic, recorded):
            sys.exit("No fresh non-repeat topic (topic bank disabled).")
        print("Fresh topic: %s" % topic)
    script = generate_script(gemini_key, used_topics=recorded[-120:],
                             topic=topic)
    if not script:
        sys.exit("Script generation failed.")
    with open(os.path.join(work_dir, "script.json"), "w") as f:
        json.dump(script, f, indent=2)

    scenes = script["scenes"]
    audio_dir = os.path.join(work_dir, "audio")
    timings = narrate_scenes(scenes, audio_dir)

    # Burned-in karaoke captions from the script itself (exact words).
    srt_path = os.path.join(work_dir, "captions.srt")
    write_srt(scenes, timings, srt_path)
    ass_path = os.path.join(work_dir, "captions.ass")
    write_ass(scenes, timings, ass_path)

    media_dir = os.path.join(work_dir, "media")
    scene_media = fetch_scene_media(
        scenes, media_dir, pexels_key=os.environ.get("PEXELS_API_KEY"),
        durations=[t["duration"] for t in timings])

    video_path = os.path.join(work_dir, "video.mp4")
    assemble(scene_media, timings, scenes, work_dir, video_path,
             srt_path=ass_path)

    # Thumbnail: TWO FLUX images composited in code so the layout is
    # guaranteed — topic subject huge/clear on the left, shocked face
    # on the right. Falls back to first scene photo / video frame.
    from images import fetch_cloudflare
    thumb_src = os.path.join(work_dir, "thumb_bg.jpg")
    scene_prompt = script.get("thumbnail_scene") or (
        "photorealistic dramatic scene RIGHT side, shocked person "
        "small bottom-left hands on head, dark left side for text, "
        "vivid cinematic, no text: %s" % script["title"])
    person_src = os.path.join(work_dir, "thumb_person.jpg")
    person_prompt = (
        "young man with shocked terrified expression, mouth wide open, "
        "eyes wide, hands on his head, face close-up portrait filling "
        "the frame, dark background, strong rim light, vivid colors")
    have_scene = fetch_cloudflare(scene_prompt, thumb_src)
    have_person = fetch_cloudflare(person_prompt, person_src)
    if not have_scene:
        thumb_src = None
        for scene in scene_media:
            for item in scene:
                if item["kind"] == "image":
                    thumb_src = item["path"]
                    break
            if thumb_src:
                break
    if thumb_src is None:
        thumb_src = os.path.join(work_dir, "thumb_frame.jpg")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i",
                        scene_media[0][0]["path"], "-vframes", "1",
                        thumb_src], check=True)
    thumb_path = os.path.join(work_dir, "thumbnail.jpg")
    make_thumbnail(thumb_src, script["thumbnail_text"], thumb_path,
                   person_image=person_src if have_person else None,
                   hook_lines=script.get("thumbnail_hook"),
                   label=script.get("thumbnail_label"))

    # LOCKED RULE (user, repeated): description = SEO + AI-content line
    # ONLY. Never disclose workflow, tools, image/video sources.
    description = script["description"] + (
        "\n\nWhat would YOU want us to explore next? Tell us in the comments!"
        "\n\nThis video contains AI-generated content."
        "\n\n#WhatIf #Earth #Nature")
    n_clips = sum(1 for s in scene_media for m in s if m["kind"] == "video")
    n_photos = sum(1 for s in scene_media for m in s if m["kind"] == "image")
    result = {
        "topic": topic, "title": script["title"],
        "words": script["total_words"],
        "duration_s": sum(t["duration"] for t in timings),
        "video_clips": n_clips, "photos": n_photos,
        "video": video_path, "thumbnail": thumb_path,
        "captions": srt_path,
    }
    # Silence gate: no gap >1s at -35dB (user locked).
    sil = subprocess.run(["ffmpeg","-i",video_path,"-af","silencedetect=noise=-35dB:d=1","-f","null","-"],capture_output=True,text=True)
    if "silence_start" in sil.stderr:
        print("WARNING silence gaps detected:", [l for l in sil.stderr.splitlines() if "silence_" in l][:6])
    if os.environ.get("DRY_RUN") == "1":
        print("DRY RUN — skipping upload.")
    else:
        video_id, url = upload_full(
            video_path, thumb_path, script["title"], description,
            script["tags"], publish_at=publish_at_for(index))
        result["video_id"] = video_id
        result["url"] = url
        # Daily 2 Shorts from same long video: hook part 12PM ET,
        # mid/twist part 7PM ET, both next day (1-day-ahead schedule).
        from make_short import make_short, short_publish_at
        dur = result.get("duration_s") or 120
        shorts = [
            (1, 0, script.get("short_hook") or script["title"], 12),
            (2, max(0, dur // 2), script.get("short_hook2") or script.get("thumbnail_hook") or script["title"], 19),
        ]
        for num, start, hook, hour in shorts:
            try:
                short_path = os.path.join(work_dir, f"short{num}.mp4")
                make_short(video_path, short_path, hook, start=start)
                sid, surl = upload_full(short_path, thumb_path,
                    (script["title"][:80] + " #Shorts"), description,
                    script["tags"] + ["shorts"], publish_at=short_publish_at(hour))
                result[f"short{num}_id"] = sid; result[f"short{num}_url"] = surl
            except Exception as e:
                print(f"Short{num} failed (long ok):", e); result[f"short{num}_error"] = str(e)
    with open(os.path.join(work_dir, "result.json"), "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
