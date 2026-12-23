"""Read and write iCalendar (RFC 5545) files, with only the standard library.

Reading: unfolds lines, unescapes text, and turns DTSTART/DTEND (UTC, TZID=..., or all-day) into UTC datetimes.
Writing: the board's own calendars (talks.ics and one per field), for Google, Outlook, and Apple Calendar.
"""
import datetime as dt
import re
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = dt.timezone.utc


def _unfold(text: str) -> List[str]:
    lines: List[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _split(line: str) -> Tuple[str, Dict[str, str], str]:
    """'DTSTART;TZID=America/New_York:20260101T100000' -> ('DTSTART', {'TZID': ...}, '20260101T100000')."""
    # A value is quoted or unquoted, never both, so the pattern can't backtrack badly (CodeQL: inefficient regex)
    m = re.match(r'([^:;]+)((?:;[^:;=]+=(?:"[^"]*"|[^:;"]*))*):(.*)', line)
    if not m:
        return "", {}, ""
    params = dict((k.upper(), v.strip('"')) for k, v in re.findall(r';([^=;]+)=("[^"]*"|[^;]*)', m.group(2)))
    return m.group(1).upper(), params, m.group(3)


def unescape(value: str) -> str:
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def parse_time(value: str, params: Dict[str, str], default_tz: str = "UTC") -> Optional[dt.datetime]:
    """A DTSTART/DTEND value as an aware UTC datetime (all-day dates become midnight in default_tz)."""
    value = value.strip()
    try:
        if re.fullmatch(r"\d{8}", value) or params.get("VALUE") == "DATE":
            d = dt.datetime.strptime(value[:8], "%Y%m%d")
            return d.replace(tzinfo=_zone(default_tz)).astimezone(UTC)
        if value.endswith("Z"):
            return dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
        local = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
        return local.replace(tzinfo=_zone(params.get("TZID") or default_tz)).astimezone(UTC)
    except ValueError:
        return None


def _zone(name: str):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def events(text: str, default_tz: str = "UTC") -> List[dict]:
    """Every VEVENT as {'uid', 'summary', 'description', 'url', 'location', 'start', 'end', 'status'}."""
    out, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {}
            continue
        if line == "END:VEVENT":
            if cur is not None and cur.get("start"):
                out.append(cur)
            cur = None
            continue
        if cur is None:
            continue
        name, params, value = _split(line)
        if name in ("DTSTART", "DTEND"):
            cur["start" if name == "DTSTART" else "end"] = parse_time(value, params, default_tz)
        elif name in ("SUMMARY", "DESCRIPTION", "LOCATION", "UID", "STATUS"):
            cur[name.lower()] = unescape(value).strip()
        elif name == "URL":
            cur["url"] = value.strip()
    return out


# ---------- writing ----------

def _escape(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines longer than 75 octets are folded, as RFC 5545 asks."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 74:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def _stamp(t: dt.datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def calendar(name: str, items: List[dict], now: dt.datetime, about: str = "") -> str:
    """A calendar of talks. Each item needs id, title, start (ISO, UTC), and may have end, url, summary."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//STEMEd+ Commons//STEMEd+ Talks//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{_escape(name)}", "X-PUBLISHED-TTL:PT12H",
             "REFRESH-INTERVAL;VALUE=DURATION:PT12H"]
    if about:
        lines.append(f"X-WR-CALDESC:{_escape(about)}")
    for i in items:
        start = dt.datetime.fromisoformat(i["start"])
        end = dt.datetime.fromisoformat(i["end"]) if i.get("end") else start + dt.timedelta(hours=1)
        who = ", ".join(s["name"] for s in i.get("speakers", []))
        desc = "\n".join(x for x in [
            who, i.get("series_name", ""),
            "Registration required: see the talk page." if i.get("registration") == "required" else "",
            i.get("summary", ""), i.get("page", "")] if x)
        lines += ["BEGIN:VEVENT", f"UID:{_escape(i['id'])}@stemedplus-talks", f"DTSTAMP:{_stamp(now)}",
                  f"DTSTART:{_stamp(start)}", f"DTEND:{_stamp(end)}",
                  f"SUMMARY:{_escape(i['title'] + (' (' + who + ')' if who else ''))}",
                  f"DESCRIPTION:{_escape(desc)}"]
        if i.get("page"):
            lines.append(f"URL:{i['page']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
