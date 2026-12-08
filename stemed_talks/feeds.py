"""RSS of talks first listed most recently."""
import datetime as dt
from email.utils import format_datetime
from pathlib import Path
from typing import List
from xml.etree import ElementTree as ET


def write_rss(path: Path, items: List[dict], site: dict, now: dt.datetime) -> None:
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = f"{site['title']}: newly listed"
    ET.SubElement(ch, "link").text = site["site_url"]
    ET.SubElement(ch, "description").text = site["tagline"]
    ET.SubElement(ch, "lastBuildDate").text = format_datetime(now)
    newest = sorted(items, key=lambda i: (i["first_seen"], i["start"]), reverse=True)[: site.get("feed_size", 100)]
    for item in newest:
        e = ET.SubElement(ch, "item")
        ET.SubElement(e, "title").text = item["title"]
        ET.SubElement(e, "link").text = item.get("page") or item.get("recording") or site["site_url"]
        ET.SubElement(e, "guid", isPermaLink="false").text = item["id"]
        who = ", ".join(s["name"] for s in item["speakers"])
        when = dt.datetime.fromisoformat(item["start"]).strftime("%d %b %Y, %H:%M UTC")
        ET.SubElement(e, "description").text = " · ".join(
            x for x in [who, item.get("series_name", ""), "" if item.get("date_is_upload") else when, item["summary"]] if x)
        day = dt.datetime.fromisoformat(item["first_seen"]).replace(tzinfo=dt.timezone.utc)
        ET.SubElement(e, "pubDate").text = format_datetime(day)
        for c in [item["kind"]] + item["disciplines"]:
            ET.SubElement(e, "category").text = c
    ET.indent(rss)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(rss, encoding="utf-8") + b"\n")
