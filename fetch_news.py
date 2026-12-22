#!/usr/bin/env python3
"""Scrolling feed builder.

Fetches RSS/JSON sources twice a day (GitHub Action) and writes news.json:
fresh news cards + photo cards that index.html mixes into the deck.
Stdlib only. No API keys. Filters out war / sad / political-complainy items.
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (compatible; ScrollingFeed/1.0; +https://orlandochaidez.com/scrolling/)"}
OUT = Path(__file__).with_name("news.json")

# (category, source name, url, cap, max age days, include-keywords or None)
FEEDS = [
    ("ai", "OpenAI", "https://openai.com/news/rss.xml", 4, 7, None),
    ("ai", "MIT Tech Review", "https://www.technologyreview.com/feed/", 3, 7, None),
    ("ai", "DeepMind", "https://deepmind.google/blog/rss.xml", 3, 14, None),
    ("science", "Quanta Magazine", "https://www.quantamagazine.org/feed/", 3, 14, None),
    ("science", "ScienceDaily", "https://www.sciencedaily.com/rss/top/science.xml", 4, 4, None),
    ("science", "Live Science", "https://www.livescience.com/feeds/all", 3, 4, None),
    ("space", "Universe Today", "https://www.universetoday.com/feed/", 3, 7, None),
    ("money", "CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html", 5, 3, None),
    ("money", "BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", 4, 3, None),
    ("money", "Marginal Revolution", "https://marginalrevolution.com/feed", 3, 7, None),
    ("money", "Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", 2, 14,
     ["fomc", "federal funds", "interest rate", "monetary policy"]),
    ("world", "BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", 4, 3, None),
    ("weed", "Marijuana Moment", "https://www.marijuanamoment.net/feed/", 3, 7, None),
    ("weed", "MJBizDaily", "https://mjbizdaily.com/feed/", 3, 7, None),
    ("history", "Smithsonian", "https://www.smithsonianmag.com/rss/history/", 3, 21, None),
    ("history", "Atlas Obscura", "https://www.atlasobscura.com/feeds/latest", 3, 14, None),
    ("tech", "Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", 4, 4, None),
    ("tech", "Y Combinator", "https://www.ycombinator.com/blog/rss", 2, 21, None),
    ("tech", "Product Hunt", "https://www.producthunt.com/feed", 3, 3, None),
]

# War / sad / disaster — never in the feed, any category.
HARD_BLOCK = [
    "war", "killed", "killing", "massacre", "airstrike", "air strike", "missile",
    "bombing", "bombed", "shooting", "shot dead", "gunman", "terror", "hostage",
    "gaza", "ukraine", "invasion", "invades", "troops", "soldiers dead",
    "refugee", "genocide", "hezbollah", "protest", "lose power", "winter storm", "addiction", "seized", "annex", "earthquake", "tsunami", "hurricane kills",
    "plane crash", "crashes killing", "deadly", "death toll", "dies at",
    "found dead", " dead ", " dies ", "flood", "cash on hand", "murder", "homicide", "suicide", "overdose deaths",
    "you won't believe", "shocking truth", "one weird trick",
]
# Political-complainy — blocked except where policy IS the topic (weed, Fed).
POLITICS_BLOCK = [
    "trump", "biden", "congress", "senate", "house republicans", "house democrats",
    "election", "campaign", "democrat", "republican", "governor", "impeach",
    "white house", "supreme court", "government", "prime minister", "tariff", "abortion", "immigration crackdown",
]
POLITICS_OK_CATS = {"weed"}


def blocked(cat, text):
    t = " " + text.lower() + " "
    for w in HARD_BLOCK:
        if w in t:
            return True
    if cat not in POLITICS_OK_CATS:
        for w in POLITICS_BLOCK:
            if w in t:
                return True
    return False


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(s, limit=240):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(Continue reading.*|Read more.*)$", "", s).strip()
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def parse_date(s):
    if not s:
        return None
    try:
        return parsedate_to_datetime(s)
    except Exception:
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def local(tag):
    return tag.rsplit("}", 1)[-1]


def child_text(el, names):
    for ch in el:
        if local(ch.tag) in names and ch.text and ch.text.strip():
            return ch.text.strip()
    return ""


def child_link(el):
    for ch in el:
        if local(ch.tag) == "link":
            href = ch.get("href")
            if href:
                return href.strip()
            if ch.text and ch.text.strip():
                return ch.text.strip()
    return ""


def child_image(el):
    for ch in el.iter():
        name = local(ch.tag)
        if name in ("content", "thumbnail") and ch.get("url"):
            return ch.get("url")
        if name == "enclosure" and ch.get("url") and "image" in (ch.get("type") or "image"):
            return ch.get("url")
    desc = child_text(el, {"description", "summary", "content"})
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', desc or "")
    return m.group(1) if m else ""


def parse_feed(data):
    root = ET.fromstring(data)
    items = []
    for el in root.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        title = clean(child_text(el, {"title"}), 180)
        link = child_link(el)
        summary = clean(child_text(el, {"description", "summary", "content"}))
        date = parse_date(child_text(el, {"pubDate", "published", "updated", "date"}))
        image = child_image(el)
        if title and link:
            items.append({"title": title, "url": link, "summary": summary,
                          "date": date, "image": image})
    return items


def hn_items(now):
    out = []
    try:
        data = json.loads(fetch("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=30"))
        for hit in data.get("hits", []):
            title = clean(hit.get("title") or "", 180)
            if not title or blocked("hn", title):
                continue
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            out.append({
                "t": "news", "c": "hn", "title": title, "url": url,
                "summary": f"{hit.get('points', 0)} points · {hit.get('num_comments', 0)} comments on Hacker News",
                "source": "Hacker News",
                "published": hit.get("created_at") or now.isoformat(),
            })
            if len(out) >= 10:
                break
    except Exception as e:
        print(f"HN failed: {e}", file=sys.stderr)
    return out


def nasa_photo_items(now):
    out = []
    try:
        items = parse_feed(fetch("https://www.nasa.gov/rss/dyn/lg_image_of_the_day.rss"))
        for it in items[:6]:
            if not it["image"] or blocked("earth", it["title"]) or any(b in it["title"].lower() for b in PHOTO_BLOCK):
                continue
            out.append({
                "t": "photo", "c": "earth", "title": it["title"], "url": it["url"],
                "image": it["image"], "credit": "NASA", "source": "NASA",
                "published": (it["date"] or now).isoformat(),
            })
            if len(out) >= 3:
                break
    except Exception as e:
        print(f"NASA photos failed: {e}", file=sys.stderr)
    return out


PHOTO_QUERIES = {
    "food": (["bacon cheeseburger", "tacos", "pizza", "grilled steak", "fried chicken", "ice cream sundae"], 40),
    "car": (["Lamborghini Huracan", "Bugatti Chiron", "Ferrari LaFerrari", "Koenigsegg", "Pagani Huayra"], 14),
    "jet": (["F-22 Raptor", "F-35 Lightning", "F/A-18 Hornet", "Eurofighter Typhoon"], 12),
    "animal": (["lion", "tiger", "elephant", "wolf"], 10),
    # Famous art, public domain, with title + credit info on the card.
    "art": (["Van Gogh painting", "Claude Monet", "Johannes Vermeer",
             "Hokusai", "Rembrandt painting", "Gustav Klimt"], 14),
}
PHOTO_BLOCK = ["nude", "naked", "porn", "erotic", "explicit", "topless", "fetish",
               "diagram", "map of", "logo", "screenshot", "line drawing",
               "portrait of", "painting", "museum", "statue", "sculpture",
               "illustration", "ariane", "prelaunch", "rollout", "festivities", "solar array", "window frame", "kc-46", "tanker", "boeing", "ettore", "oven", "kitchen", "menu", "león ferrari", "leon ferrari", "musk", "elon", "conference", "keynote",
               "briefing", "interview", "symposium", "consortium", "press event",
               "media day", "town hall", "speech", "address at", "bife", "argentino",
               "a la plancha", "tattoo", "inked", "body art", "franz marc", "durga", "marc tiger"]
PHOTO_BLOCK_ART = ["nude", "naked", "porn", "erotic", "explicit", "diagram", "map of", "logo"]
# ladies slot blocks drawings/paintings — real photos only
PHOTO_BLOCK_PINUP = ["nude", "naked", "porn", "erotic", "explicit", "topless", "fetish",
                     "nsdap", "badge", "catalog", "metal", "coin", "stamp",
                     "child", "children", "teen", "minor", "young girl",
                     "little girl", "schoolgirl", "baby", "toddler",
                     "portrait of old", "painting", "museum", "drawing", "illustration",
                     "poster", "elvgren", "nose art", "vintage", "cartoon", "anime",
                     "naturist", "nudist", "fortepan", "mother", "kid", "newborn",
                     "puvis", "chavannes", "army", "gallery", "museum", "fat jew", "balaclava", "david jones", "jones-roberts", "eva rinaldi", "smog", "te papa", "glimpse", "minolta", "goggles"]


def _commons_search(query, rng, limit=24):
    import time
    import urllib.parse
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": query + " filetype:bitmap", "gsrnamespace": 6,
        "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 1080,
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            data = json.loads(fetch(url))
            if "error" in data:  # cirrussearch-too-busy etc. — retry
                time.sleep(1 + attempt)
                continue
            pages = list((data.get("query") or {}).get("pages", {}).values())
            return pages
        except Exception:
            time.sleep(1 + attempt)
    return []


def _clean_file_title(title):
    t = re.sub(r"^File:", "", title or "")
    t = re.sub(r"\.(jpe?g|png|webp|tiff?)$", "", t, flags=re.I)
    t = t.replace("_", " ").strip()
    t = re.sub(r"\s+\d{6,}$", "", t)
    t = re.sub(r"\s+by\s+[^,]+$", "", t)
    t = re.sub(r"\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}.*$", "", t)
    return clean(t, 90)


def _commons_photos(cat, queries, cap, now, rng):
    out, seen_titles = [], set()
    pool = []
    for qi, q in enumerate(queries):
        for page in _commons_search(q, rng):
            info = (page.get("imageinfo") or [{}])[0]
            w, h = info.get("width") or 0, info.get("height") or 0
            title = _clean_file_title(page.get("title"))
            low = title.lower()
            if max(w, h) < 1000 or not info.get("thumburl"):
                continue
            blocks = (PHOTO_BLOCK_PINUP if cat == "pinup"
                      else PHOTO_BLOCK_ART if cat == "art" else PHOTO_BLOCK)
            if any(b in low for b in blocks) or low in seen_titles:
                continue
            seen_titles.add(low)
            meta = info.get("extmetadata") or {}
            license_name = clean((meta.get("LicenseShortName") or {}).get("value", ""), 30)
            artist = clean((meta.get("Artist") or {}).get("value", ""), 40)
            credit = " · ".join(x for x in [artist, license_name, "Wikimedia Commons"] if x)
            pool.append({
                "_pd": 1 if "public domain" in license_name.lower() or license_name.upper() == "CC0" else 0,
                "_q": qi,
                "t": "photo", "c": cat, "title": title,
                "url": info.get("descriptionurl") or "",
                "image": info["thumburl"], "credit": credit,
                "source": "Wikimedia Commons", "published": now.isoformat(),
                "_portrait": 1 if h > w else 0,
            })
    rng.shuffle(pool)
    pool.sort(key=lambda x: -x["_portrait"])
    # round-robin across queries so one query can't fill the whole slot
    picked, per_q = [], {}
    for it in pool:
        if per_q.get(it["_q"], 0) >= max(2, -(-cap // max(1, len(queries)))):
            continue
        per_q[it["_q"]] = per_q.get(it["_q"], 0) + 1
        picked.append(it)
        if len(picked) >= cap:
            break
    if len(picked) < cap:
        for it in pool:
            if it not in picked:
                picked.append(it)
            if len(picked) >= cap:
                break
    for it in picked[:cap]:
        it.pop("_portrait", None); it.pop("_pd", None); it.pop("_q", None)
        out.append(it)
    return out


def _nasa_photos(cat, query, cap, now, rng):
    import urllib.parse
    out = []
    try:
        url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode(
            {"q": query, "media_type": "image", "page_size": 40, "year_start": 2012})
        data = json.loads(fetch(url))
        pool = []
        for item in (data.get("collection") or {}).get("items", []):
            meta = (item.get("data") or [{}])[0]
            links = item.get("links") or []
            if not links or not meta.get("title"):
                continue
            link = links[0]
            w, h = link.get("width") or 0, link.get("height") or 0
            if max(w, h) < 800:
                continue
            title = clean(meta["title"], 90)
            if any(b in title.lower() for b in PHOTO_BLOCK):
                continue
            if len(title) < 14 or re.match(r"^[A-Z]{2,}[- ]?\d", title):
                continue
            pool.append({
                "t": "photo", "c": cat, "title": title,
                "url": "https://images.nasa.gov/details/" + (meta.get("nasa_id") or ""),
                "image": (link.get("href") or "").replace("http://", "https://"),
                "credit": "NASA", "source": "NASA",
                "published": meta.get("date_created") or now.isoformat(),
                "_portrait": 1 if h > w else 0,
            })
        rng.shuffle(pool)
        pool.sort(key=lambda x: -x["_portrait"])
        for it in pool[:cap]:
            it.pop("_portrait", None)
            out.append(it)
    except Exception as e:
        print(f"NASA {cat} photos failed: {e}", file=sys.stderr)
    return out


def _unsplash_babes(rng, cap=40):
    """Babes come ONLY from the hand-harvested Unsplash bikini pool
    (babes_pool.json, free license, photographer credited). No Wikimedia
    ladies — Orlando killed that Dec 22 after fashion-model junk."""
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "babes_pool.json")
    try:
        pool = json.load(open(path))
    except Exception as e:
        print(f"babes pool failed: {e}", file=sys.stderr)
        return []
    rng.shuffle(pool)
    return [{"t": "photo", "c": "pinup", "title": p["title"], "image": p["image"],
             "url": p["url"], "credit": p["photographer"] + " · Unsplash",
             "source": "Unsplash"} for p in pool[:cap]]


def photo_items(now):
    """Free photos: NASA (rockets/Earth) + Wikimedia Commons (food, cars,
    jets, animals, vintage pin-up posters). Picks rotate each run."""
    import random
    rng = random.Random(now.strftime("%Y-%m-%d") + str(now.hour // 12))
    out = []
    out += _nasa_photos("rocket", "rocket launch", 5, now, rng)
    out += _nasa_photos("rocket", "SpaceX Falcon launch", 3, now, rng)
    out += _nasa_photos("earth", "Earth from ISS", 4, now, rng)
    out += _nasa_photos("earth", "nebula Hubble", 4, now, rng)
    out += _nasa_photos("earth", "galaxy James Webb", 4, now, rng)
    out += _nasa_photos("earth", "Pillars of Creation", 2, now, rng)
    babes = _unsplash_babes(rng, cap=50)
    print(f"photos pinup (Unsplash pool): {len(babes)}")
    out += babes
    for cat, (queries, cap) in PHOTO_QUERIES.items():
        try:
            got = _commons_photos(cat, queries, cap, now, rng)
            print(f"photos {cat}: {len(got)}")
            out += got
        except Exception as e:
            print(f"photos {cat} failed: {e}", file=sys.stderr)
    return out


def main():
    now = datetime.now(timezone.utc)
    items = []
    seen = set()

    # Fuzzy photo dedupe: same subject twice (two Andromedas, two Carinas,
    # two Koenigseggs) reads as a dupe even with different titles/files.
    GENERIC = {"nebula","galaxy","launch","rocket","earth","hubble",
               "webb","james","telescope","spacex","falcon","heavy","lion","tiger",
               "elephant","painting","portrait","image","photo","view","sees",
               "taken","crew","expedition","station","space","famous","google",
               "project","museum","woman","holding","during","german","indian"}
    FUZZY_CATS = {"earth","rocket","car","jet","animal","art"}
    kept_subjects = {}  # cat -> list of distinctive-word sets
    def distinctive(title):
        words = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
        return {w for w in words if len(w) >= 6 and w not in GENERIC and not w.isdigit()}

    def add(it):
        key = (it.get("url") or it["title"]).lower().split("?")[0]
        tkey = "title:" + re.sub(r"[^a-z0-9]+", " ", it["title"].lower()).strip()
        if key in seen or tkey in seen:
            return False
        if it.get("t") == "photo" and it.get("c") in FUZZY_CATS:
            subj = distinctive(it["title"])
            for prev in kept_subjects.get(it["c"], []):
                if subj & prev:
                    return False
            kept_subjects.setdefault(it["c"], []).append(subj)
        seen.add(key); seen.add(tkey)
        items.append(it)
        return True

    for it in hn_items(now):
        add(it)

    for cat, source, url, cap, max_age, include in FEEDS:
        try:
            try:
                raw = parse_feed(fetch(url))
            except Exception:
                raw = parse_feed(fetch(url))
        except Exception as e:
            print(f"{source} failed: {e}", file=sys.stderr)
            continue
        kept = 0
        for it in raw:
            if kept >= cap:
                break
            if it["date"] and it["date"] < now - timedelta(days=max_age):
                continue
            text = it["title"] + " " + it["summary"]
            if blocked(cat, text):
                continue
            if include and not any(k in text.lower() for k in include):
                continue
            if add({
                "t": "news", "c": cat, "title": it["title"], "url": it["url"],
                "summary": it["summary"], "source": source,
                "published": (it["date"] or now).isoformat(),
            }):
                kept += 1
        print(f"{source}: kept {kept}")

    for it in nasa_photo_items(now) + photo_items(now):
        add(it)

    payload = {"generated_at": now.isoformat(), "items": items}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    from collections import Counter
    print("TOTAL", len(items), dict(Counter(i["c"] for i in items)))


if __name__ == "__main__":
    main()
