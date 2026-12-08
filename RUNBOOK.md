# Runbook

**Add a shared talk.** Copy a file in `talks/`, name it `YYYY-MM-DD-short-name.yml`, fill it in from the
issue, and commit. `python -m stemed_talks --validate` checks it. Never put a meeting join link in `page`.

**Add a series.** Add it to `config/series.yml`. With a calendar feed or YouTube channel its talks appear by
themselves; without one, add a `status:` note and ask the organizers for a feed.

**A series shows "could not be read".** Nothing to do if it is once; its last good talks stay up. If it lasts,
open the feed address in a browser and update it in `config/series.yml`.

**Whole YouTube playlists.** Add a `YOUTUBE_API_KEY` secret (Settings > Secrets and variables > Actions).

**The first publish.** Settings > Pages > Source: GitHub Actions, once.
