"""The whole build against stand-in feeds (no network)."""
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path

from stemed_talks import build, ics, sources

NOW = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc)

ESME = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:researchseminars.org",
    "BEGIN:VEVENT", "SUMMARY:Ana Lee (State University)", "DTSTART:20261215T160000Z", "DTEND:20261215T170000Z",
    "UID:ESME/80",
    'DESCRIPTION:Title: <a href="https://researchseminars.org/talk/ESME/80/">Proof in first-year calculus</a>\\nby Ana',
    " Lee (State University) as part of Online Seminar\\n\\n\\nAbstract\\nHow students learn to write proofs. Zoom link: https://cornell.zoom.us/j/9",
    "LOCATION:https://researchseminars.org/talk/ESME/80/", "URL:https://cornell.zoom.us/j/123", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:Bo Chen (Tech)", "DTSTART:20261001T160000Z", "UID:ESME/79",
    'DESCRIPTION:Title: <a href="https://researchseminars.org/talk/ESME/79/">Active learning in linear algebra</a>\\nby Bo Chen\\n\\nAbstract\\nTBA',
    "LOCATION:https://researchseminars.org/talk/ESME/79/", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:A two-year course", "DTSTART:20250801T000000Z", "DTEND:20270801T000000Z", "UID:ESME/90", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:Cancelled talk", "DTSTART;TZID=America/New_York:20261220T110000", "UID:ESME/81",
    "STATUS:CANCELLED", "END:VEVENT",
    "END:VCALENDAR", ""])

YT = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"
 xmlns:media="http://search.yahoo.com/mrss/">
 <entry><yt:videoId>abc123</yt:videoId><title>Active learning in linear algebra (Bo Chen)</title><published>2026-10-05T10:00:00+00:00</published>
 <media:group><media:description>Recording.</media:description></media:group></entry>
 <entry><yt:videoId>zzz999</yt:videoId><title>Panel: Teaching statistics with data</title><published>2026-09-01T10:00:00+00:00</published>
 <media:group><media:description>A panel.</media:description></media:group></entry>
</feed>"""

PEOPLE = {"people": [{"name": "Dr. Ana Lee", "profile": "https://stemedplus.profile.hcommons.org/members/alee/"},
                     {"name": "Kim Park", "profile": "https://stemedplus.profile.hcommons.org/members/kp1/"},
                     {"name": "Kim Park", "profile": "https://stemedplus.profile.hcommons.org/members/kp2/"}]}


class Fake:
    def __init__(self, fail=()):
        self.fail = set(fail)

    def __call__(self, req, timeout=None):
        url = req.full_url
        if any(f in url for f in self.fail):
            raise OSError("down")
        if url.endswith("/ESME/ics"):
            return io.BytesIO(ESME.encode())
        if "youtube.com/feeds" in url:
            return io.BytesIO(YT.encode())
        if "collaborators.json" in url:
            return io.BytesIO(json.dumps(PEOPLE).encode())
        raise OSError(f"unexpected {url}")


SERIES = [
    {"id": "esme", "name": "Online Seminar on Undergraduate Mathematics Education", "host": "MIT", "url": "https://researchseminars.org/seminar/ESME",
     "kind": "seminar", "registration": "varies", "disciplines": ["Mathematics"],
     "feeds": [{"url": "https://researchseminars.org/seminar/ESME/ics", "style": "researchseminars"}],
     "youtube": {"playlist": "PLxyz"}},
    {"id": "dber-all", "name": "DBER-ALL", "host": "STEM DBER Alliance", "url": "https://sites.google.com/view/stemdberalliance",
     "kind": "webinar", "registration": "required", "status": "Ask for a feed."},
]


class BuildTests(unittest.TestCase):
    def setUp(self):
        sources.time.sleep = lambda s: None
        self._series = build.load_series
        mine = {x["id"] for x in SERIES}
        extra = [x for x in self._series() if x["id"] not in mine and not (x.get("feeds") or x.get("youtube"))]
        build.load_series = lambda: SERIES + extra

    def tearDown(self):
        build.load_series = self._series

    def run_build(self, fake, previous=None, now=NOW):
        out = Path(tempfile.mkdtemp())
        return out, build.run(out, previous, now, opener=fake)

    def test_talks_from_feeds_youtube_and_the_form(self):
        out, d = self.run_build(Fake())
        by = {i["id"]: i for i in d["items"]}
        t = by["esme:ESME/80"]
        self.assertEqual(t["title"], "Proof in first-year calculus")
        self.assertEqual(t["speakers"][0]["name"], "Ana Lee")
        self.assertTrue(t["member"] and t["speakers"][0]["profile"].endswith("/alee/"))   # matched to People to Meet
        self.assertEqual(t["page"], "https://researchseminars.org/talk/ESME/80/")          # never the Zoom link
        self.assertNotIn("zoom", json.dumps(d))
        self.assertEqual(t["status"], "upcoming")
        self.assertIn("Mathematics", t["disciplines"])
        self.assertNotIn("esme:ESME/81", by)                                                # cancelled
        self.assertNotIn("esme:ESME/90", by)                                                # a course, not a talk
        past = by["esme:ESME/79"]
        self.assertEqual(past["recording"], "https://www.youtube.com/watch?v=abc123")      # video matched to its talk
        self.assertEqual(past["summary"], "")                                               # "TBA" dropped
        self.assertIn("esme:yt:zzz999", by)                                                 # unmatched video listed alone
        self.assertTrue(by["esme:yt:zzz999"]["date_is_upload"])
        dber = [i for i in d["items"] if i["series"] == "dber-all"]
        self.assertTrue(dber and all(i["registration"] == "required" for i in dber))
        mathis = next(i for i in dber if any(s["name"] == "Clausell Mathis" for s in i["speakers"]))
        self.assertIn("Physics", mathis["disciplines"])
        self.assertTrue(any("Ask for a feed." in r for r in d["review"]))
        cal = (out / "talks.ics").read_text()
        self.assertIn("Proof in first-year calculus", cal)
        self.assertNotIn("zzz999", cal)                                       # recordings are not calendar events
        self.assertTrue((out / "feeds" / "mathematics.ics").exists())
        self.assertEqual(len(ics.events(cal)), cal.count("BEGIN:VEVENT"))  # our own calendar reads back
        self.assertTrue((out / "talks.js").exists() and (out / "feeds" / "new.xml").exists())

    def test_a_failed_feed_keeps_yesterday_and_past_talks_stay(self):
        out, first = self.run_build(Fake())
        _, d = self.run_build(Fake(fail={"ESME/ics"}), previous=str(out / "talks.json"))
        ids = {i["id"] for i in d["items"]}
        self.assertIn("esme:ESME/80", ids)
        self.assertTrue(any("could not be read" in r for r in d["review"]))
        # The next day the feed no longer lists the past talk: it stays in the archive.
        global ESME
        saved = ESME
        try:
            ESME = ESME.replace("UID:ESME/79", "UID:ESME/79-gone").replace("Active learning", "Gone")
            _, d2 = self.run_build(Fake(), previous=str(out / "talks.json"))
            self.assertIn("esme:ESME/79", {i["id"] for i in d2["items"]})
        finally:
            ESME = saved

    def test_join_links_are_removed_from_text(self):
        t = sources.clip("Great talk. To join the seminar, go to https://cornell.zoom.us/j/169462410 Passcode: 1234. More.")
        self.assertNotIn("zoom", t)
        self.assertNotIn("1234", t)
        self.assertIn("see the talk page to join", t)
        self.assertIn("More.", t)

    def test_a_campus_calendar_keeps_only_its_series(self):
        cal = "BEGIN:VEVENT\nSUMMARY:STEMEd Speaker Series: Dr. A\nDTSTART:20270201T170000Z\nUID:1\nEND:VEVENT\n" \
              "BEGIN:VEVENT\nSUMMARY:Football game\nDTSTART:20270202T170000Z\nUID:2\nEND:VEVENT\n"
        opener = lambda req, timeout=None: io.BytesIO(cal.encode())
        got = sources.from_calendar({"id": "x", "url": ""}, {"url": "https://example.edu/c.ics", "match": "STEMEd Speaker"}, opener)
        self.assertEqual([t["title"] for t in got], ["STEMEd Speaker Series: Dr. A"])

    def test_nsf_events_rss(self):
        rss = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Accelerated Bachelor's to PhD Informational Webinar</title>
<link>https://www.nsf.gov/events/accelerated-bachelors-phd-informational-webinar/2027-01-15</link>
<pubDate>Fri, 15 Jan 2027 16:00:00 -0500</pubDate>
<description><![CDATA[ <p>Jan 15 2027 4:00PM to Jan 15 2027 5:00PM EST</p> The NSF AccelPhD program will host a webinar.]]></description></item>
<item><title>NSF DMREF webinar</title><link>https://www.nsf.gov/events/dmref/2027-01-16</link>
<pubDate>Sat, 16 Jan 2027 14:00:00 -0500</pubDate><description>Jan 16 2027 2:00PM to Jan 16 2027 3:00PM EST Materials.</description></item>
</channel></rss>"""
        opener = lambda req, timeout=None: io.BytesIO(rss.encode())
        got = sources.from_events_rss({"id": "nsf", "url": ""}, {"url": "https://example.gov/rss.xml", "match": "BACHELOR|EDUCATION"}, opener)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["start"], "2027-01-15T21:00:00+00:00")
        self.assertEqual(got[0]["end"], "2027-01-15T22:00:00+00:00")
        self.assertEqual(got[0]["summary"], "The NSF AccelPhD program will host a webinar.")

    def test_names_and_links(self):
        self.assertEqual(sources.name_key("Dr. José  Pérez-López, PhD"), "jose perez lopez")
        self.assertEqual(sources.safe_link("https://us02web.zoom.us/j/1"), "")
        self.assertEqual(sources.speaker("Ana Lee (State U)"), {"name": "Ana Lee", "affiliation": "State U"})

    def test_ics_times(self):
        e = ics.events("BEGIN:VEVENT\nDTSTART;TZID=America/Detroit:20261210T140000\nSUMMARY:x\nEND:VEVENT\n")[0]
        self.assertEqual(e["start"], dt.datetime(2026, 12, 10, 19, 0, tzinfo=dt.timezone.utc))

    def test_shared_talks_are_checked(self):
        errs = build.check_talk({"title": "x", "start": "2026-01-01T10:00", "speakers": [{"name": "A"}],
                                 "page": "https://zoom.us/j/1"}, "t.yml", set())
        self.assertTrue(any("meeting join link" in e for e in errs))
        self.assertEqual(self._series_ok(), [])

    def test_calendar_title_match_and_since(self):
        cal = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:a\nDTSTART:20130101T150000Z\nSUMMARY:Teaching students about tides\nEND:VEVENT\n"
               "BEGIN:VEVENT\nUID:b\nDTSTART:20260301T150000Z\nSUMMARY:Storm surge models\nDESCRIPTION:Students welcome\nEND:VEVENT\n"
               "BEGIN:VEVENT\nUID:c\nDTSTART:20260401T150000Z\nSUMMARY:Ocean literacy in the classroom\nEND:VEVENT\nEND:VCALENDAR\n")
        feed = {"url": "https://example.org/c.ics", "match": "STUDENT|CLASSROOM", "match_title": True, "since": "2024-01-01"}
        got = sources.from_calendar({"id": "n", "url": "https://example.org"}, feed, lambda req, timeout=0: io.BytesIO(cal.encode()))
        self.assertEqual([t["title"] for t in got], ["Ocean literacy in the classroom"])

    def test_graduate_defense_is_a_talk_type(self):
        talk = {"title": "x", "start": "2027-02-12T14:00", "speakers": [{"name": "A"}], "page": "https://example.org/d"}
        for kind in ("graduate defense", "Graduate defense", "defense", "Dissertation defense"):
            self.assertEqual(build.check_talk({**talk, "kind": kind}, "t.yml", set()), [], kind)
            self.assertEqual(build.kind_of(kind), "graduate defense")
        self.assertTrue(build.check_talk({**talk, "kind": "party"}, "t.yml", set()))

    def _series_ok(self):
        real = self._series()
        ids = {s["id"] for s in real}
        errs = []
        for p in sorted((build.ROOT / "talks").glob("*.yml")):
            import yaml
            errs += build.check_talk(yaml.safe_load(p.read_text()), p.name, ids)
        return errs


if __name__ == "__main__":
    unittest.main()
