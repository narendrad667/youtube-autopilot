"""Burned-in captions for the YouTube autopilot.

The captions come from the script itself (the exact words that are
narrated), so the text is 100% accurate — unlike YouTube auto-captions.
Timing is ESTIMATED from word counts within each scene (steady TTS pace),
not word-level forced alignment, so a cue can be a fraction of a second
early or late. The .srt is also saved alongside the video so it can be
uploaded to YouTube Studio separately if ever needed.
Style: white DejaVu Sans with a black outline, bottom-centre.
"""
import re

MAX_CHARS_PER_LINE = 42
MAX_LINES_PER_CUE = 2
MIN_CUE_S = 1.2
MAX_CUE_S = 5.0


def _fmt(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def _split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _wrap_words(words, max_chars):
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if len(trial) <= max_chars:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _cues_for_scene(narration, start, duration):
    """Split one scene's narration into (start, end, text) cues."""
    words = narration.split()
    if not words or duration <= 0:
        return []
    wps = len(words) / duration  # words per second (steady TTS pace)
    chunks = []
    for sent in _split_sentences(narration):
        lines = _wrap_words(sent.split(), MAX_CHARS_PER_LINE)
        for i in range(0, len(lines), MAX_LINES_PER_CUE):
            chunks.append(lines[i:i + MAX_LINES_PER_CUE])
    timed, t = [], start
    for chunk in chunks:
        text = "\n".join(chunk)
        n = len(text.split())
        dur = max(MIN_CUE_S, min(MAX_CUE_S, n / wps)) if wps > 0 else 2.0
        end = min(t + dur, start + duration)
        if end - t < 0.5:
            end = min(t + 0.5, start + duration)
        timed.append((t, end, text))
        t = end
    if timed and timed[-1][1] < start + duration - 0.2:
        s, _, tx = timed[-1]
        timed[-1] = (s, start + duration, tx)
    return timed


def write_srt(scenes, timings, out_path):
    """Write an .srt from scenes + per-scene durations. Returns path."""
    cues, t = [], 0.0
    for scene, timing in zip(scenes, timings):
        cues += _cues_for_scene(scene["narration"], t, timing["duration"])
        t += timing["duration"]
    with open(out_path, "w", encoding="utf-8") as f:
        for i, (s, e, text) in enumerate(cues, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (i, _fmt(s), _fmt(e), text))
    print("Wrote %s (%d cues)" % (out_path, len(cues)))
    return out_path


def _fmt_ass(t):
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return "%d:%02d:%02d.%02d" % (h, m, s, cs)


def write_ass(scenes, timings, out_path):
    """Karaoke .ass captions: words highlight yellow as narrated.

    Word timing estimated from word length within each cue (steady
    TTS pace). libass renders this via FFmpeg's subtitles filter —
    a big retention upgrade over static captions, zero quota."""
    cues, t = [], 0.0
    for scene, timing in zip(scenes, timings):
        cues += _cues_for_scene(scene["narration"], t, timing["duration"])
        t += timing["duration"]
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\n"
        "PlayResY: 720\nWrapStyle: 0\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, "
        "SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, "
        "MarginV, Encoding\n"
        "Style: Default,DejaVu Sans,46,&H0000D1FF,&H00FFFFFF,"
        "&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,"
        "42,1\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n")
    lines = [header]
    for s, e, text in cues:
        words = text.replace("\n", " \\N ").split(" ")
        plain = [w for w in words if w != "\\N"]
        total_chars = sum(len(w) + 1 for w in plain) or 1
        dur_cs = max(1, int(round((e - s) * 100)))
        parts = []
        for w in words:
            if w == "\\N":
                parts.append("\\N")
                continue
            k = max(8, int(round(dur_cs * (len(w) + 1) / total_chars)))
            parts.append("{\\k%d}%s" % (k, w))
        lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n"
                     % (_fmt_ass(s), _fmt_ass(e), " ".join(parts)))
    with open(out_path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    print("Wrote %s (%d karaoke cues)" % (out_path, len(cues)))
    return out_path


if __name__ == "__main__":
    import json
    import sys
    scenes = json.load(open(sys.argv[1]))["scenes"]
    timings = json.load(open(sys.argv[2]))
    write_srt(scenes, timings, sys.argv[3])
