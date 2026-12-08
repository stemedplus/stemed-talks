"""Where talks come from. Nothing is scraped.

* Calendar feeds (iCalendar) that series publish for subscribers, such as researchseminars.org's per-series
  export or a university events calendar.
* YouTube's public feed for a channel or playlist (the newest 15 videos), or, if YOUTUBE_API_KEY is set,
  the YouTube Data API for a whole playlist.
* talks/*.yml: talks shared through the "Share a talk" form and added by a maintainer.
* STEMEd+ People to Meet's public collaborators.json, to mark speakers who are STEMEd+ members.
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from typing import Callable, Dict, List, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import ics

USER_AGENT = "STEMEd+ Talks (https://stemedplus.github.io/stemed-talks/; a daily update)"
SUMMARY_CHARS = 700
# Join links are never shown: people go to the organizer's page, where they register or find the link.
JOIN_LINK = re.compile(r"zoom\.us|zoomgov\.com|teams\.microsoft|teams\.live|meet\.google|webex\.com|bluejeans|"
                       r"gotomeeting|gotowebinar|whereby\.com|jit\.si", re.I)
Opener = Callable


class SourceError(Exception):
    pass


def fetch(url: str, opener: Opener = urlopen, tries: int = 3) -> bytes:
    last = None
    for attempt in range(tries):
        try:
            with opener(Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - retried, then reported
            last = exc
            time.sleep(2 * (attempt + 1))
    raise SourceError(f"{url.split('?')[0]}: {last}")


def text_of(markup: str) -> str:
    markup = re.sub(r"<br\s*/?>|</p>", "\n", markup or "", flags=re.I)
    markup = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", markup)).strip()


def scrub(text: str) -> str:
    """Remove meeting join links (and passcodes or meeting IDs given with them) from free text."""
    text = re.sub(r"(?i)(passcode|password|meeting id|webinar id)\s*[:#]?\s*[\w-]+", "", text or "")
    text = re.sub(r"(?i)(to join[^.:\n]*[:,]?\s*)?(go to\s*)?\S*(" + JOIN_LINK.pattern + r")\S*",
                  "(see the talk page to join)", text)
    return re.sub(r"(\(see the talk page to join\)\s*)+", "(see the talk page to join) ", text)


def clip(text: str, n: int = SUMMARY_CHARS) -> str:
    text = re.sub(r"\s+", " ", scrub(text)).strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def safe_link(url: str) -> str:
    """A link we may show: http(s), and not a meeting join link."""
    url = (url or "").strip()
    return url if url.startswith(("http://", "https://")) and not JOIN_LINK.search(url) else ""


def speaker(text: str) -> dict:
    """'Ana Lee (State University)' -> {'name': 'Ana Lee', 'affiliation': 'State University'}."""
    m = re.match(r"\s*(.+?)\s*\((.+)\)\s*$", text or "")
    return {"name": m.group(1), "affiliation": m.group(2)} if m else {"name": (text or "").strip(), "affiliation": ""}


def talk_id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


# ---------- calendar feeds ----------

def from_calendar(series: dict, feed: dict, opener: Opener = urlopen) -> List[dict]:
    raw = fetch(feed["url"], opener).decode("utf-8", "replace")
    out = []
    for e in ics.events(raw, feed.get("timezone", "UTC")):
        if (e.get("status") or "").upper() == "CANCELLED":
            continue
        if e.get("end") and (e["end"] - e["start"]).total_seconds() > feed.get("max_hours", 12) * 3600:
            continue   # courses, institutes, and conferences that run for days are not talks
        if feed.get("since") and e["start"].date().isoformat() < str(feed["since"]):
            continue   # an old archive: keep only talks from this date on
        desc = e.get("description", "")
        where = e.get("summary", "") if feed.get("match_title") else e.get("summary", "") + " " + desc
        if feed.get("match") and not re.search(feed["match"], where, re.I):
            continue   # a campus calendar: keep only this series' talks
        page = safe_link(e.get("location", "")) or safe_link(e.get("url", "")) or series.get("url", "")
        if feed.get("style") == "researchseminars":
            # SUMMARY: speaker (affiliation); DESCRIPTION: Title: <a href=...>title</a> by ... Abstract ...
            m = re.search(r'Title:\s*<a href="([^"]+)">(.*?)</a>', desc, re.S)
            title = text_of(m.group(2)) if m else "To be announced"
            page = safe_link(m.group(1)) if m else page
            abstract = desc.split("Abstract", 1)[1] if "Abstract" in desc else ""
            abstract = re.sub(r"^\s*:?\s*", "", text_of(abstract))
            speakers = [speaker(e.get("summary", ""))]
        else:
            title = text_of(e.get("summary", ""))
            abstract = text_of(desc)
            m = re.search(r"(?im)^\s*(?:speakers?|presenters?|presented by)\s*:\s*(.+)$", abstract)
            speakers = [speaker(s) for s in re.split(r";| and ", m.group(1))] if m else []
        if abstract.upper().startswith("TBA"):
            abstract = ""
        out.append({
            "id": f"{series['id']}:{e.get('uid') or talk_id(title, e['start'].isoformat())}",
            "title": title or "To be announced", "speakers": [s for s in speakers if s["name"]],
            "start": e["start"].isoformat(), "end": e["end"].isoformat() if e.get("end") else "",
            "page": page, "summary": clip(abstract), "source": "calendar"})
    return out


# ---------- event RSS (NSF and others: pubDate is the start; the description starts "Dec 8 2026 2:30PM to ...") ----------
WHEN = re.compile(r"([A-Z][a-z]{2} \d{1,2} \d{4} \d{1,2}:\d{2}[AP]M) to ([A-Z][a-z]{2} \d{1,2} \d{4} \d{1,2}:\d{2}[AP]M)")


def from_events_rss(series: dict, feed: dict, opener: Opener = urlopen) -> List[dict]:
    from email.utils import parsedate_to_datetime
    root = ET.fromstring(fetch(feed["url"], opener))
    zone = ics._zone(feed.get("timezone", "America/New_York"))
    out = []
    for it in root.iter("item"):
        title = text_of(it.findtext("title", ""))
        desc = text_of(it.findtext("description", ""))
        link = safe_link(it.findtext("link", ""))
        if feed.get("match") and not re.search(feed["match"], title, re.I):
            continue   # titles name the program; descriptions mention students and STEM in passing
        m = WHEN.search(desc)
        try:
            if m:
                start = dt.datetime.strptime(m.group(1), "%b %d %Y %I:%M%p").replace(tzinfo=zone)
                end = dt.datetime.strptime(m.group(2), "%b %d %Y %I:%M%p").replace(tzinfo=zone)
            else:
                start, end = parsedate_to_datetime(it.findtext("pubDate", "")), None
        except (TypeError, ValueError):
            continue
        if end and (end - start).total_seconds() > feed.get("max_hours", 12) * 3600:
            continue
        summary = WHEN.sub("", desc, count=1).strip(" -")
        summary = re.sub(r"^\s*(E[SD]T|C[SD]T|M[SD]T|P[SD]T)\s*", "", summary)
        out.append({
            "id": f"{series['id']}:{talk_id(link or title, start.isoformat())}",
            "title": title, "speakers": [], "start": start.astimezone(dt.timezone.utc).isoformat(),
            "end": end.astimezone(dt.timezone.utc).isoformat() if end else "",
            "page": link or series.get("url", ""), "summary": clip(summary), "source": "rss"})
    return out


# ---------- YouTube ----------
YT_NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
         "media": "http://search.yahoo.com/mrss/"}


def from_youtube(series: dict, opener: Opener = urlopen, api_key: Optional[str] = None) -> List[dict]:
    yt = series["youtube"]
    if api_key and yt.get("playlist"):
        return _youtube_api(series, yt["playlist"], api_key, opener)
    key = "playlist_id" if yt.get("playlist") else "channel_id"
    url = "https://www.youtube.com/feeds/videos.xml?" + urlencode({key: yt.get("playlist") or yt.get("channel")})
    root = ET.fromstring(fetch(url, opener))
    out = []
    for e in root.findall("a:entry", YT_NS):
        vid = e.findtext("yt:videoId", "", YT_NS)
        title = e.findtext("a:title", "", YT_NS)
        if yt.get("match") and not re.search(yt["match"], title, re.I):
            continue
        out.append(_video(series, vid, title, e.findtext("a:published", "", YT_NS),
                          e.findtext("media:group/media:description", "", YT_NS)))
    return out


def _youtube_api(series: dict, playlist: str, key: str, opener: Opener) -> List[dict]:
    out, token = [], ""
    while True:
        q = {"part": "snippet,contentDetails", "playlistId": playlist, "maxResults": 50, "key": key}
        if token:
            q["pageToken"] = token
        data = json.loads(fetch("https://www.googleapis.com/youtube/v3/playlistItems?" + urlencode(q), opener))
        for it in data.get("items", []):
            sn, cd = it.get("snippet", {}), it.get("contentDetails", {})
            title = sn.get("title", "")
            if title in ("Private video", "Deleted video"):
                continue
            if series["youtube"].get("match") and not re.search(series["youtube"]["match"], title, re.I):
                continue
            out.append(_video(series, cd.get("videoId") or sn.get("resourceId", {}).get("videoId", ""), title,
                              cd.get("videoPublishedAt") or sn.get("publishedAt", ""), sn.get("description", "")))
        token = data.get("nextPageToken", "")
        if not token:
            return out


def _video(series: dict, vid: str, title: str, published: str, description: str) -> dict:
    when = dt.datetime.fromisoformat(published.replace("Z", "+00:00")) if published else dt.datetime.now(dt.timezone.utc)
    return {"id": f"{series['id']}:yt:{vid}", "title": title.strip(), "speakers": [],
            "start": when.astimezone(dt.timezone.utc).isoformat(), "end": "", "page": "",
            "recording": f"https://www.youtube.com/watch?v={vid}", "summary": clip(description),
            "source": "youtube", "date_is_upload": True}


# ---------- STEMEd+ members ----------

def name_key(name: str) -> str:
    """'Dr. José  Pérez-López, PhD' -> 'jose perez lopez'."""
    n = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(dr|prof|professor|mr|ms|mrs|mx|phd|edd|md)\b\.?", " ", n)
    return " ".join(re.sub(r"[^a-z ]+", " ", n).split())


def members(opener: Opener = urlopen, url: str = "https://stemedplus.github.io/stemed-collaborators/collaborators.json") -> Dict[str, str]:
    """{name key: profile URL} for STEMEd+ members whose name is unique on People to Meet."""
    try:
        people = json.loads(fetch(url, opener)).get("people", [])
    except Exception as exc:  # noqa: BLE001 - the board works without it
        print(f"Note: STEMEd+ members not read ({exc}).")
        return {}
    seen: Dict[str, List[str]] = {}
    for p in people:
        if p.get("name") and p.get("profile"):
            seen.setdefault(name_key(p["name"]), []).append(p["profile"])
    return {k: v[0] for k, v in seen.items() if len(v) == 1 and len(k.split()) >= 2}
