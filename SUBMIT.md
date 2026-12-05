# Submit Morning Brief to Apple + Spotify

Public RSS (share / submit this):

https://brief.mydailybrief.us/feed.xml

Anyone can find it after the directories approve. No token.

## Apple Podcasts

1. Go to https://podcastsconnect.apple.com (Apple ID).
2. Add a show → enter the RSS URL above.
3. Apple validates the feed (cover, episodes, tags).
4. Review can take about a day or a few days.
5. After approval, people search **Morning Brief** in Apple Podcasts.

## Spotify (aka Spotify for Creators)

Same product — they renamed “Spotify for Podcasters” to **Spotify for Creators**.
`podcasters.spotify.com` redirects there. You’re in the right place.

1. Open https://creators.spotify.com (or the redirect you already hit).
2. Add / submit a show that’s **hosted elsewhere** (your own RSS), not “host with Spotify.”
3. Paste: https://brief.mydailybrief.us/feed.xml
4. Spotify usually lists it faster than Apple.

## Notes

- Keep publishing with `python brief.py publish --date YYYY-MM-DD` so the feed stays fresh.
- Don’t change the RSS URL after submission; directories hate moves.
- Cover is `assets/cover.jpg` (3000×3000). Swap the file and republish if you want new art.
