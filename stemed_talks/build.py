"""Gather talks and write the website, the combined calendar, and the feeds.

    python -m stemed_talks --out output --previous https://<owner>.github.io/<repo>
    python -m stemed_talks --out output --offline --previous output/talks.json      # no network
    python -m stemed_talks --validate                                               # check talks/*.yml

Output (static, served by GitHub Pages):
    index.html        calendar, upcoming talks, recorded talks, series
    talks.json        every talk and series, for other sites and tools
    talks.ics         ONE calendar of every talk (upcoming and the past 30 days): what groups and people subscribe to
    feeds/<field>.ics the same calendar for one STEMEd+ field
    feeds/new.xml     RSS of talks listed most recently
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import yaml

from . import feeds, ics, plain_list, sources, stemed_tagging

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ("talks.js", "stemedplus-commons-logo.png", "stemedplus-commons-logo-white.png",
          "stemedplus-theme.css", "manrope.woff")
KINDS = ("seminar", "webinar", "colloquium", "graduate defense", "panel", "workshop", "keynote", "funding webinar")
KIND_ALIASES = {"defense": "graduate defense", "defence": "graduate defense", "graduate defence": "graduate defense",
                "thesis defense": "graduate defense", "dissertation defense": "graduate defense"}



def _is_commons(url: str) -> bool:
    """A Knowledge Commons profile: its host is hcommons.org or a subdomain (not just containing the name)."""
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    return host == "hcommons.org" or host.endswith(".hcommons.org")

def kind_of(value):
    """A talk type as the board writes it: lower case, any of its other spellings mapped to the one in KINDS."""
    k = " ".join(str(value or "").lower().split())
    return KIND_ALIASES.get(k, k)
CALENDAR_PAST_DAYS = 30
UTC = dt.timezone.utc


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_site() -> dict:
    return json.loads((ROOT / "config" / "site.json").read_text(encoding="utf-8"))


def load_series() -> List[dict]:
    return yaml.safe_load((ROOT / "config" / "series.yml").read_text(encoding="utf-8"))["series"]


# ---------- talks shared through the form (talks/*.yml) ----------

def check_talk(t: dict, name: str, series_ids: set) -> List[str]:
    errs = []
    for key in ("title", "start"):
        if not t.get(key):
            errs.append(f"{name}: needs {key}")
    if t.get("series") and t["series"] not in series_ids:
        errs.append(f"{name}: series '{t['series']}' is not in config/series.yml")
    if t.get("kind") and kind_of(t["kind"]) not in KINDS:
        errs.append(f"{name}: kind must be one of {', '.join(KINDS)}")
    if t.get("registration") not in (None, "required", "open"):
        errs.append(f"{name}: registration must be required or open")
    for link in ("page", "recording", "registration_url"):
        if t.get(link) and not sources.safe_link(t[link]):
            errs.append(f"{name}: {link} must be a web page, not a meeting join link")
    try:
        if t.get("start"):
            dt.datetime.fromisoformat(str(t["start"]))
        ZoneInfo(t.get("timezone", "UTC"))
    except Exception as exc:  # noqa: BLE001
        errs.append(f"{name}: start or timezone not understood ({exc})")
    for s in t.get("speakers") or []:
        if not isinstance(s, dict) or not s.get("name"):
            errs.append(f"{name}: each speaker needs a name")
    return errs


def load_shared(series_ids: set) -> List[dict]:
    out, errs = [], []
    for path in sorted((ROOT / "talks").glob("*.yml")):
        t = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        e = check_talk(t, path.name, series_ids)
        if e:
            errs += e
            continue
        start = dt.datetime.fromisoformat(str(t["start"]))
        if start.tzinfo is None:
            start = start.replace(tzinfo=ZoneInfo(t.get("timezone", "UTC")))
        end = start + dt.timedelta(minutes=int(t.get("duration_minutes", 60)))
        out.append({
            "id": f"shared:{path.stem}", "title": t["title"].strip(), "series": t.get("series", ""),
            "kind": kind_of(t.get("kind")), "host": t.get("host", ""),
            "speakers": [{k: str(v).strip() for k, v in s.items() if k in ("name", "affiliation", "stage", "profile", "talk")}
                         for s in (t.get("speakers") or [])],
            "start": start.astimezone(UTC).isoformat(), "end": end.astimezone(UTC).isoformat(),
            "page": t.get("page", ""), "registration": t.get("registration", ""),
            "registration_url": t.get("registration_url", ""), "recording": t.get("recording", ""),
            "doi": t.get("doi", ""), "summary": sources.clip(t.get("summary", "")),
            "extra_disciplines": t.get("disciplines") or [], "source": "shared"})
    if errs:
        raise ValueError("\n".join(errs))
    return out


# ---------- gathering ----------

def gather(series: List[dict], opener=urlopen) -> Dict[str, object]:
    """{series id: [talks]} for every series fetched, or the SourceError it raised."""
    key = os.environ.get("YOUTUBE_API_KEY") or None
    out: Dict[str, object] = {}
    for s in series:
        talks: List[dict] = []
        try:
            for f in s.get("feeds") or []:
                read = sources.from_events_rss if f.get("type") == "rss" else sources.from_calendar
                talks += read(s, f, opener)
            if s.get("youtube"):
                talks += attach_recordings(talks, sources.from_youtube(s, opener, key))
        except (sources.SourceError,) + ET_ERRORS as exc:
            out[s["id"]] = sources.SourceError(str(exc))
            continue
        out[s["id"]] = talks
    return out


try:
    from xml.etree.ElementTree import ParseError
    ET_ERRORS = (ParseError, ValueError)
except ImportError:  # pragma: no cover
    ET_ERRORS = (ValueError,)


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]{4,}", (text or "").lower())}


def attach_recordings(talks: List[dict], videos: List[dict]) -> List[dict]:
    """Give a calendar talk its recording when a video's title shares most of the talk's title words.
    Returns the videos that matched no talk, to be listed as recorded talks of their own."""
    left = []
    for v in videos:
        vw = _words(v["title"])
        best, score = None, 0.0
        for t in talks:
            tw = _words(t["title"])
            if tw:
                s = len(tw & vw) / len(tw)
                if s > score:
                    best, score = t, s
        if best is not None and score >= 0.7 and not best.get("recording"):
            best["recording"] = v["recording"]
        else:
            left.append(v)
    return left


# ---------- finishing each talk ----------

def finish(t: dict, s: Optional[dict], now: dt.datetime, first_seen: Dict[str, str], members: Dict[str, str]) -> dict:
    t = dict(t)
    s = s or {}
    speakers = []
    for sp in t.get("speakers", []):
        sp = dict(sp)
        prof = sp.get("profile", "")
        if prof and not sources.safe_link(prof):
            prof = ""
        if not prof:
            prof = members.get(sources.name_key(sp["name"]), "")
        sp["profile"] = prof
        sp["member"] = bool(prof and _is_commons(prof))
        speakers.append(sp)
    text = " ".join([t["title"], t.get("summary", ""), " ".join(sp.get("talk", "") for sp in speakers)])
    disciplines = list(dict.fromkeys((s.get("disciplines") or []) + t.pop("extra_disciplines", []) +
                                     stemed_tagging.discipline_labels_for(text)))
    start = dt.datetime.fromisoformat(t["start"])
    end = dt.datetime.fromisoformat(t["end"]) if t.get("end") else start + dt.timedelta(hours=1)
    t.update({
        "summary": sources.clip(t.get("summary", "")),   # also cleans talks carried over from earlier days
        "title": sources.scrub(t["title"]),
        "speakers": speakers,
        "series": t.get("series") or s.get("id", ""),
        "series_name": s.get("name", ""),
        "host": t.get("host") or s.get("host", ""),
        "kind": kind_of(t.get("kind") or s.get("kind", "seminar")),
        "registration": t.get("registration") or ("required" if s.get("registration") == "required" else
                                                    "open" if s.get("registration") == "open" else ""),
        "page": sources.safe_link(t.get("page", "")) or s.get("url", ""),
        "registration_url": sources.safe_link(t.get("registration_url", "")),
        "recording": sources.safe_link(t.get("recording", "")),
        "doi": t.get("doi", ""),
        "disciplines": disciplines,
        "topics": stemed_tagging.topic_ids_for(text),
        "member": any(sp["member"] for sp in speakers),
        "status": "upcoming" if end >= now else "past",
        "first_seen": first_seen.get(t["id"], now.date().isoformat()),
    })
    return t


# ---------- the build ----------

def load_previous(previous: Optional[str]) -> dict:
    if not previous:
        return {}
    try:
        if previous.startswith(("http://", "https://")):
            req = Request(previous.rstrip("/") + "/talks.json", headers={"User-Agent": sources.USER_AGENT})
            with urlopen(req, timeout=60) as resp:
                return json.load(resp)
        return json.loads(Path(previous).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - a fresh start
        print(f"Note: nothing carried over from {previous} ({exc}).")
        return {}


def run(out: Path, previous: Optional[str], now: dt.datetime, opener=urlopen, offline: bool = False) -> dict:
    site, series = load_site(), load_series()
    by_id = {s["id"]: s for s in series}
    shared = load_shared(set(by_id))
    prev = load_previous(previous)
    first_seen = {i["id"]: i.get("first_seen") for i in prev.get("items", []) if i.get("first_seen")}
    members = {} if offline else sources.members(opener)
    if not members:   # keep yesterday's member marks if People to Meet could not be read
        members = {sources.name_key(sp["name"]): sp["profile"] for i in prev.get("items", [])
                   for sp in i.get("speakers", []) if sp.get("member")}
    fetched = {} if offline else gather(series, opener)

    review, raw = [], []
    for s in series:
        got = fetched.get(s["id"])
        if not (s.get("feeds") or s.get("youtube")):
            continue
        if offline or isinstance(got, Exception) or got is None:
            if isinstance(got, Exception):
                review.append(f"{s['name']}: could not be read today ({str(got)[:160]}); showing the last good copy.")
            raw += [i for i in prev.get("items", []) if i.get("series") == s["id"] and i.get("source") != "shared"]
        else:
            fresh_ids = {t["id"] for t in got}
            raw += [dict(t, series=s["id"]) for t in got]
            # Past talks a feed has dropped stay in the archive; upcoming ones it dropped were cancelled.
            raw += [i for i in prev.get("items", []) if i.get("series") == s["id"] and i.get("source") != "shared"
                    and i["id"] not in fresh_ids and i.get("status") == "past"]
            if not got:
                review.append(f"{s['name']}: its feed has no talks today.")
        if s.get("status"):
            review.append(f"{s['name']}: {s['status']}")
    for s in series:
        if s.get("status") and not (s.get("feeds") or s.get("youtube")):
            review.append(f"{s['name']}: {s['status']}")
    raw += shared

    items, seen = [], set()
    for t in raw:
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        items.append(finish(t, by_id.get(t.get("series", "")), now, first_seen, members))
    items.sort(key=lambda i: i["start"])

    counts = {s["id"]: sum(1 for i in items if i["series"] == s["id"]) for s in series}
    payload = {
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "site": site,
        "disciplines": [d["label"] for d in stemed_tagging.disciplines()],
        "topics": [{"id": t["id"], "label": t["label"]} for t in stemed_tagging.topics()],
        "series": [{"id": s["id"], "name": s["name"], "host": s.get("host", ""), "url": s.get("url", ""),
                    "kind": kind_of(s.get("kind")), "about": s.get("about", ""), "registration": s.get("registration", ""),
                    "count": counts[s["id"]], "has_feed": bool(s.get("feeds") or s.get("youtube"))} for s in series],
        "review": review,
        "items": items,
    }
    write(out, payload, now)
    up = sum(1 for i in items if i["status"] == "upcoming")
    print(f"Wrote {len(items)} talks ({up} upcoming) from {len(series)} series and {len(shared)} shared talks.")
    for r in review:
        print("  REVIEW:", r)
    return payload


def write(out: Path, payload: dict, now: dt.datetime) -> None:
    site, items = payload["site"], payload["items"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "talks.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    cutoff = (now - dt.timedelta(days=CALENDAR_PAST_DAYS)).isoformat()
    in_calendar = [i for i in items if i["start"] >= cutoff and not i.get("date_is_upload")]
    (out / "talks.ics").write_text(ics.calendar("STEMEd+ Talks", in_calendar, now,
                                                "Talks in STEM+ education, gathered by STEMEd+ Commons. " + site["site_url"]),
                                   encoding="utf-8", newline="")
    for d in payload["disciplines"]:
        mine = [i for i in in_calendar if d in i["disciplines"]]
        if mine:
            (out / "feeds").mkdir(exist_ok=True)
            (out / "feeds" / f"{slug(d)}.ics").write_text(ics.calendar(f"STEMEd+ Talks: {d}", mine, now), encoding="utf-8", newline="")
    index_html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    upcoming = [i for i in items if i["status"] == "upcoming"][:200]
    listed = upcoming + [i for i in reversed(items) if i["status"] == "past"][:200]
    (out / "index.html").write_text(plain_list.fill(index_html, [
        {"title": i["title"], "url": i["page"] or i.get("recording") or site["site_url"],
         "sponsor": ", ".join(s["name"] for s in i["speakers"]) or i["series_name"]} for i in listed]), encoding="utf-8")
    for name in ASSETS:
        shutil.copyfile(ROOT / "site" / name, out / name)
    feeds.write_rss(out / "feeds" / "new.xml", items, site, now)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("output"))
    ap.add_argument("--previous", help="URL of the published site, or a local talks.json")
    ap.add_argument("--offline", action="store_true", help="no network: rebuild from --previous")
    ap.add_argument("--validate", action="store_true", help="only check talks/*.yml and config/series.yml")
    args = ap.parse_args(argv)
    if args.validate:
        series = load_series()
        ids = [s["id"] for s in series]
        assert len(ids) == len(set(ids)), "series ids must be unique"
        n = len(load_shared(set(ids)))
        print(f"OK: {len(series)} series, {n} shared talks.")
        return 0
    run(args.out, args.previous, dt.datetime.now(UTC), offline=args.offline)
    return 0


if __name__ == "__main__":
    sys.exit(main())
