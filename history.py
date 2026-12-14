"""Persistent topic history — the no-repeat guarantee.

Root cause of the Dec 2026 repeats: the plan job only checked new
topics against the 102-topic pool. It had NO memory of topics already
published, and GitHub runners are stateless, so Gemini re-picked the
same/similar trending topics day after day.

Fix: used_topics.json lives in the repo. The plan job appends every
chosen topic and commits the file back (see daily.yml), so history
survives across runs forever. New topics are rejected when they are
exact OR near duplicates (shared keywords / high similarity) of any
history entry or pool topic. As a bonus, if YouTube API read access
works with the existing OAuth token, the channel's actual uploaded
titles are merged into the history each run (fails silently if the
upload-only scope cannot read — the committed file still protects).
"""
import datetime
import difflib
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
USED_FILE = os.path.join(BASE_DIR, "used_topics.json")

STOPWORDS = {
    "what", "if", "the", "a", "an", "of", "to", "in", "on", "for",
    "and", "or", "is", "are", "was", "were", "be", "been", "it",
    "its", "this", "that", "with", "without", "from", "by", "at",
    "as", "into", "than", "then", "so", "all", "every", "each",
    "suddenly", "actually", "really", "just", "completely",
    "entire", "whole", "world", "earth", "planet", "happen",
    "happened", "happens", "would", "could", "will",
}


SYNONYMS = {
    "living": "alive", "sentient": "alive", "conscious": "alive",
    "vanished": "disappeared", "gone": "disappeared",
    "vanish": "disappeared", "disappear": "disappeared",
    "froze": "frozen", "freezing": "frozen", "freeze": "frozen",
    "thawed": "melted", "melting": "melted", "melt": "melted",
    "exploded": "explosion", "erupted": "eruption",
    "erupting": "eruption", "hotter": "heat", "heating": "heat",
    "colder": "cold", "cooling": "cold", "faster": "speed",
    "slower": "speed", "stopped": "stop", "stopping": "stop",
    "spinning": "spin", "rotating": "spin", "rotation": "spin",
    "oceans": "ocean", "seas": "ocean", "rivers": "river",
    "volcanoes": "volcano", "forests": "forest", "trees": "tree",
    "animals": "animal", "humans": "human", "people": "human",
    "plates": "plate", "tectonic": "plate",
}


def _tokens(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {SYNONYMS.get(w, w) for w in words
            if w not in STOPWORDS and len(w) > 2}


def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def is_near_duplicate(topic, used_topics):
    """True if topic repeats or closely resembles any used topic.

    Catches reworded repeats like 'What If the Universe Is Actually
    Alive?' vs 'What If the Universe Itself Is Actually Alive?' —
    exact-match checking missed those.
    """
    t_norm = _norm(topic)
    t_tokens = _tokens(topic)
    if not t_tokens:
        return True
    for used in used_topics:
        u_norm = _norm(used)
        if t_norm == u_norm:
            return True
        u_tokens = _tokens(used)
        if not u_tokens:
            continue
        shared = t_tokens & u_tokens
        jaccard = len(shared) / len(t_tokens | u_tokens)
        # Same core subject + same angle: most content words shared.
        if jaccard >= 0.45:
            return True
        if len(shared) >= 3 and len(shared) >= 0.7 * min(
                len(t_tokens), len(u_tokens)):
            return True
        if difflib.SequenceMatcher(None, t_norm, u_norm).ratio() >= 0.78:
            return True
    return False


def load_used_file():
    """Topics recorded in used_topics.json (list of strings)."""
    try:
        with open(USED_FILE) as f:
            data = json.load(f)
        topics = []
        for entry in data:
            if isinstance(entry, dict):
                t = entry.get("topic") or entry.get("title")
            else:
                t = entry
            if t:
                topics.append(str(t))
        return topics
    except Exception:
        return []


def fetch_channel_titles(limit=300):
    """Best-effort: titles already on the channel via YouTube API.

    Uses the same OAuth env as upload.py. The token's scope is
    youtube.upload, which may not allow reads — any failure returns
    [] and the committed history file remains the protection.
    """
    if not all(os.environ.get(k) for k in
               ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        return []
    try:
        from upload import get_service
        service = get_service()
        resp = service.channels().list(
            part="snippet,contentDetails", mine=True).execute()
        items = resp.get("items") or []
        if not items:
            return []
        channel = items[0]
        title = channel.get("snippet", {}).get("title", "")
        uploads = (channel.get("contentDetails", {})
                   .get("relatedPlaylists", {}).get("uploads"))
        print("History: channel '%s' uploads playlist %s"
              % (title, uploads))
        if "reality" not in title.lower() or not uploads:
            print("History: channel title mismatch, ignoring API titles")
            return []
        titles, page_token = [], None
        while len(titles) < limit:
            req = service.playlistItems().list(
                part="snippet", playlistId=uploads, maxResults=50,
                pageToken=page_token)
            page = req.execute()
            for item in page.get("items") or []:
                t = item.get("snippet", {}).get("title")
                if t:
                    titles.append(t)
            page_token = page.get("nextPageToken")
            if not page_token:
                break
        print("History: %d titles already on channel" % len(titles))
        return titles
    except Exception as e:
        print("History: channel title fetch skipped (%s)" % e)
        return []


def load_history(pool=None):
    """All topics that must never repeat: pool + recorded + channel."""
    history = []
    seen = set()
    for t in (pool or []) + load_used_file() + fetch_channel_titles():
        key = _norm(t)
        if key and key not in seen:
            seen.add(key)
            history.append(t)
    print("History: %d used topics loaded (no-repeat list)" % len(history))
    return history


def record_topics(topics):
    """Append chosen topics to used_topics.json (plan job commits it)."""
    try:
        with open(USED_FILE) as f:
            data = json.load(f)
        if not isinstance(data, list):
            data = []
    except Exception:
        data = []
    existing = {_norm(e.get("topic") if isinstance(e, dict) else e)
                for e in data}
    today = datetime.date.today().isoformat()
    added = 0
    for t in topics:
        if _norm(t) not in existing:
            data.append({"topic": t, "date": today})
            existing.add(_norm(t))
            added += 1
    with open(USED_FILE, "w") as f:
        json.dump(data, f, indent=2)
    print("History: recorded %d new topics (%d total in file)"
          % (added, len(data)))
    return added
