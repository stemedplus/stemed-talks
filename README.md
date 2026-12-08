# STEMEd+ Talks

**https://stemedplus.github.io/stemed-talks/**

Seminars, webinars, colloquia, and graduate defenses in STEM+ education, upcoming and recorded, in one
calendar. It gives junior faculty, graduate students, and everyone else a wider audience, and keeps a
searchable record of the field's talks. Part of [STEMEd+ Commons](https://stemedplus.org/).

## One calendar to subscribe to

**https://stemedplus.github.io/stemed-talks/talks.ics** holds every talk from every series (upcoming and
the past 30 days), updated daily. The STEMEd+ Talks & Seminars group subscribes to it, and anyone can add it
to Google, Outlook, or Apple Calendar. There is also one calendar per STEMEd+ field in `feeds/`.

## Where talks come from

We do not scrape the web.

- **Calendar feeds** that series publish for subscribers (`feeds:` in `config/series.yml`), such as each
  researchseminars.org series' `ics` export or a university events calendar.
- **YouTube** recordings from a series' channel or playlist (`youtube:`). Without a key the public feed gives
  the newest 15 videos, and the board keeps every video it has seen. With a `YOUTUBE_API_KEY` repository
  secret (YouTube Data API v3), it reads whole playlists. A video whose title matches a past talk becomes that
  talk's recording.
- **Talks people share**, through the [Share a talk](https://github.com/stemedplus/stemed-talks/issues/new?template=share_talk.yml)
  form, added by a maintainer as `talks/*.yml` (copy one that is there).
- **STEMEd+ members**: a speaker whose name matches exactly one public profile on
  [People to Meet](https://stemedplus.github.io/stemed-collaborators/) is marked as a member and linked.

**Meeting links are never shown.** Zoom, Teams, Meet, and Webex links are dropped; each talk links to its
organizer's page, where people register or find how to join.

## Accounts

Browsing, searching, subscribing, and sharing a talk need no account. With a free STEMEd+ account, speakers
get their talks linked to their profile, can add a recorded talk to the STEMEd+ Library with its link and get a
DOI, and can offer talks on their profile so organizers find them.

## Run it yourself

```
pip install -r requirements.txt
python -m stemed_talks --validate
python -m unittest discover -s tests -t .
python -m stemed_talks --out output
```

## License

Code: MIT. Talk details belong to their organizers and speakers and are shown with links to their pages.
