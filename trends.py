"""Daily topic planner — trending-first, never-repeat (v2, Dec 2026).

Free, no keys except Gemini. Trending sources (all public RSS, no
key, no YouTube quota — every endpoint verified live 2026-12-14):
- Google Trends "Trending now" RSS (US) — what America searches today.
- Competitor YouTube RSS (15 newest each): What If, Kurzgesagt,
  RealLifeLore, Veritasium, SciShow, AsapSCIENCE.
- Google News RSS science searches + ScienceDaily Earth + Phys.org
  Earth + NASA breaking news.
Gemini picks 3 topics tied to today's strongest signals, ranked by
viral potential for a US audience. NO-REPEAT: every pick is checked
against the full history (102-topic pool + used_topics.json committed
in the repo + channel titles when readable) with near-duplicate
rejection — reworded repeats are rejected and Gemini retries with
the rejected list. Chosen topics are recorded into used_topics.json;
the plan job commits that file back so history survives stateless
GitHub runners. Pool fallback also skips anything already used.
"""
import datetime
import html
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from history import is_near_duplicate, load_history, record_topics
from script_gen import _call_gemini, DEFAULT_MODEL

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOPICS_FILE = os.path.join(BASE_DIR, "topics.json")
TODAY_FILE = os.path.join(BASE_DIR, "topics_today.json")
START_ORDINAL = datetime.date(2026, 11, 16).toordinal()

COMPETITORS = [
    ("What If", "https://www.youtube.com/feeds/videos.xml?channel_id=UCphTF9wHwhCt-BzIq-s4V-g"),
    ("Kurzgesagt", "https://www.youtube.com/feeds/videos.xml?channel_id=UCsXVk37bltHxD1rDPwtNM8Q"),
    ("RealLifeLore", "https://www.youtube.com/feeds/videos.xml?channel_id=UCP5tjEmvPItGyLhmjdwP7Ww"),
    ("Veritasium", "https://www.youtube.com/feeds/videos.xml?channel_id=UCHnyfMqiRRG1u-2MsSQLbXA"),
    ("SciShow", "https://www.youtube.com/feeds/videos.xml?channel_id=UCZYTClx2T1of7BRZ86-8fow"),
    ("AsapSCIENCE", "https://www.youtube.com/feeds/videos.xml?channel_id=UCC552Sd-3nyi_tk2BudLUzA"),
]
NEWS_FEEDS = [
    "https://news.google.com/rss/search?q=earth%20nature%20science&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=climate%20ocean%20volcano%20space&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=wildlife%20animals%20discovery&hl=en-US&gl=US&ceid=US:en",
    "https://www.sciencedaily.com/rss/earth_climate.xml",
    "https://phys.org/rss-feed/earth-news/",
    "https://www.nasa.gov/rss/dyn/breaking_news.rss",
]
TRENDS_RSS = "https://trends.google.com/trending/rss?geo=US"
USER_AGENT = "FreeAiTools-YT-Autopilot/1.0"


def pick_topic(index, used=None):
    """Pool rotation slot for today, skipping anything already used.

    Scans forward from today's slot until it finds a pool topic that
    is not a near-duplicate of history. Returns (topic, cycle);
    cycle >= 1 means the whole pool is used up (caller asks Gemini
    for a fresh topic instead of repeating)."""
    with open(TOPICS_FILE) as f:
        topics = json.load(f)
    days = max(0, datetime.date.today().toordinal() - START_ORDINAL)
    slot = days * 3 + index
    used = used or []
    for step in range(len(topics)):
        t = topics[(slot + step) % len(topics)]
        if not is_near_duplicate(t, used):
            return t, 0
    return topics[slot % len(topics)], 1


def fetch_titles(url, limit=8):
    """Titles from an RSS/Atom feed (one per item/entry, no duplicates).
    Empty list on any failure."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        root = ET.fromstring(data)
        titles, seen = [], set()
        for item in root.iter():
            if not (item.tag.endswith("entry") or item.tag.endswith("item")):
                continue
            for child in item:
                if child.tag.endswith("title") and child.text:
                    title = html.unescape(child.text.strip())
                    if title and title not in seen:
                        seen.add(title)
                        titles.append(title)
                    break
        return titles[:limit]
    except Exception as e:
        print("Feed failed (%s): %s" % (url[:60], e))
        return []


def gather_signals():
    """Google Trends + competitor titles + science headlines."""
    signals = {"trends": [], "competitors": {}, "news": []}
    signals["trends"] = fetch_titles(TRENDS_RSS, limit=15)
    print("Google Trends US: %d" % len(signals["trends"]))
    for name, url in COMPETITORS:
        titles = fetch_titles(url, limit=6)
        signals["competitors"][name] = titles
        print("%s: %d recent videos" % (name, len(titles)))
    seen = set()
    for url in NEWS_FEEDS:
        for t in fetch_titles(url, limit=6):
            if t.lower() not in seen:
                seen.add(t.lower())
                signals["news"].append(t)
    print("News headlines: %d" % len(signals["news"]))
    return signals


def pick_trending_topics(api_key, signals, used, count=3):
    """Ask Gemini for `count` fresh trending What If topics.

    Every candidate is near-duplicate-checked against full history;
    rejected candidates are fed back and Gemini retries (max 3
    rounds) until `count` clean topics are collected."""
    comp_lines = []
    for name, titles in signals["competitors"].items():
        for t in titles:
            comp_lines.append("- [%s] %s" % (name, t))
    # Cap the used list in the prompt (most recent last in history);
    # the code-side near-duplicate check always uses the FULL list.
    used_prompt = used[-250:]
    chosen, rejected = [], []
    for attempt in (1, 2, 3):
        need = count - len(chosen)
        if need <= 0:
            break
        prompt = (
            "You plan YouTube videos for a 'What If — Earth & Nature' "
            "channel with a USA audience.\n"
            "GOOGLE TRENDS — what America is searching right now:\n"
            + "\n".join("- " + t for t in signals["trends"]) +
            "\nRECENT COMPETITOR VIDEOS:\n" + "\n".join(comp_lines) +
            "\nTRENDING SCIENCE HEADLINES TODAY:\n"
            + "\n".join("- " + t for t in signals["news"][:20]) +
            "\n\nPick %d fresh 'What If' video topics about Earth or "
            "nature with the highest viral potential TODAY. Rules:\n"
            "1. Tie each topic to a real signal above when possible "
            "(a trending search, headline, or competitor theme) — "
            "timely beats evergreen.\n"
            "2. Never copy a competitor's title.\n"
            "3. NEVER repeat or reword any already-used topic. "
            "Already used: %s\n"
            "4. The 3 topics must be about completely different "
            "subjects from each other.\n"
            "5. Every topic starts with 'What If' and ends with '?'.\n"
            % (need, "; ".join(used_prompt))
        )
        if rejected:
            prompt += ("These were REJECTED as repeats, do not suggest "
                       "anything similar: %s\n" % "; ".join(rejected))
        if chosen:
            prompt += ("Already chosen today, pick different subjects: "
                       "%s\n" % "; ".join(chosen))
        prompt += ("Return ONLY a JSON array of %d strings, no other "
                   "text." % need)
        text = _call_gemini(prompt, api_key, DEFAULT_MODEL)
        if not text:
            continue
        start, end = text.find("["), text.rfind("]")
        if start < 0 or end <= start:
            continue
        try:
            candidates = json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            continue
        for t in candidates:
            t = str(t).strip().strip('"')
            if not (t.lower().startswith("what if") and t.endswith("?")):
                continue
            if is_near_duplicate(t, used + chosen):
                print("Rejected repeat: %s" % t)
                rejected.append(t)
                continue
            chosen.append(t)
            if len(chosen) >= count:
                break
        print("Topic attempt %d: %d/%d clean" % (attempt, len(chosen), count))
    return chosen[:count]


def main():
    api_key = os.environ["GEMINI_API_KEY"]
    with open(TOPICS_FILE) as f:
        pool = json.load(f)
    recorded = load_history()          # published/recorded topics
    history = pool + [t for t in recorded if t not in pool]
    signals = gather_signals()
    topics = pick_trending_topics(api_key, signals, history, count=3)
    print("Gemini trending topics: %d" % len(topics))
    # Fill missing slots from the pool, skipping anything published.
    i = 0
    while len(topics) < 3 and i < 12:
        t, cycle = pick_topic(i, used=recorded + topics)
        if cycle == 0 and t not in topics:
            topics.append(t)
        i += 1
    while len(topics) < 3:
        # Last resort (pool exhausted): Gemini fresh topic, checked.
        from script_gen import generate_fresh_topic
        fresh = generate_fresh_topic(api_key, history + topics)
        if fresh and not is_near_duplicate(fresh, history + topics):
            topics.append(fresh)
        else:
            break
    if len(topics) < 3:
        raise SystemExit("Could not find 3 non-repeat topics today")
    record_topics(topics)
    with open(TODAY_FILE, "w") as f:
        json.dump(topics, f, indent=2)
    print("Wrote %s:" % TODAY_FILE)
    for t in topics:
        print(" - %s" % t)


if __name__ == "__main__":
    main()
