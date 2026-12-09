# Kindle Reader for FreshRSS

A tiny web reader for FreshRSS, built for the Kindle Scribe Colorsoft's e-ink browser.
Every page is plain server-rendered HTML with no JavaScript, no animations and no infinite scroll.

## What it does

- **Feeds**: unread counts grouped by category, plus "All unread" and "Starred". Feeds with nothing unread are hidden until you tap "Show all feeds".
- **Article list**: 10 per page with title, feed, time and a short snippet. Use "Older →" and "← Newer" to page. "Mark these 10 read" clears the page and shows the next batch; "Mark all … read" clears the whole feed or category.
- **Article view**: cleaned-up article text (scripts, styles, trackers and embeds removed; videos become plain links). Buttons for Star, Keep unread, Original, and Previous/Next within the list you came from.
- **Settings (Aa)**: text size (Small to Extra large) and images on or off, remembered on the device.
- **Sign-in**: one shared password (`APP_PASSWORD`), remembered for a year.

## Setup with Docker Compose (next to FreshRSS, behind Traefik)

1. In FreshRSS, go to **Settings → Authentication** and tick **Allow API access**. Then go to **Settings → Profile → API management** and set an API password.
2. Copy this folder to your server, for example `~/kindle-reader`.
3. `cp .env.example .env` and fill in `FRESHRSS_USER`, `FRESHRSS_API_PASSWORD`, `APP_PASSWORD`, and `APP_SECRET` (`openssl rand -hex 32`).
4. In `docker-compose.yml`, change `k.swiftlyunhinged.com` to the hostname you want, and point that DNS name at your server like you did for FreshRSS.
5. `docker compose up -d --build`
6. On the Kindle, open the browser, go to the hostname and sign in. Bookmark the page.

The container joins your external `proxy` network and reaches FreshRSS directly at `http://freshrss/api/greader.php`, so feed traffic never leaves the server. To use the public URL instead, set `FRESHRSS_API_URL=https://f.swiftlyunhinged.com/api/greader.php`.

## Settings (environment)

| Variable | Default | Meaning |
|---|---|---|
| `FRESHRSS_API_URL` | `https://f.swiftlyunhinged.com/api/greader.php` | Google Reader API endpoint |
| `FRESHRSS_USER` | (required) | FreshRSS username |
| `FRESHRSS_API_PASSWORD` | (required) | FreshRSS **API** password |
| `APP_PASSWORD` | empty (no sign-in) | Password for the reader itself |
| `APP_SECRET` | random per start | Signs the sign-in cookie. If unset you sign in again after each restart |
| `PAGE_SIZE` | `10` | Articles per list page |
| `MARK_READ_ON_OPEN` | `1` | Mark an article read when opened |
| `PORT` | `8080` | Listen port |

## Running without Docker

Python 3.9 or newer, no packages needed:

```
FRESHRSS_USER=john FRESHRSS_API_PASSWORD=... APP_PASSWORD=... python -m kindle_reader
```

## Tests

`python -m unittest discover tests` runs the reader against a fake FreshRSS API.
