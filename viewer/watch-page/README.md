# DBpO watch page

A web page you send viewers to. It plays your squished stream unfolded (the same WebGL viewer as the
[DBpO Unsquish](../unsquish-extension/README.md) extension, including the viewer's look settings in the round
button at the lower left) with your Twitch chat beside it. Viewers install nothing.

## Why it needs a second copy of the stream

A page can only unfold video it is allowed to read. The Twitch player (embedded or on twitch.tv) comes from
Twitch's own site in a frame other pages can't read, and Twitch's embed rules forbid covering it. Twitch
extensions can't reach the video either. Pulling the stream from Twitch's private playback API would break
Twitch's developer rules. So the page plays a copy from a server of your own, and the chat stays on Twitch.

## The copy: WebRTC or HLS

The page plays either, picked from the address:

- **WebRTC (WHEP)**, any address that isn't an `.m3u8` playlist: under a second behind you, no player library.
  The picture runs a few seconds ahead of Twitch's chat, since Twitch's own video lags.
- **HLS**, an `.m3u8` address: a few seconds behind, played with hls.js (natively on iPhone).

### WebRTC with one upload: MediaMTX

[MediaMTX](https://github.com/bluenviron/mediamtx) (free, one program) receives your stream over WebRTC,
serves it to the page over WebRTC, and forwards it to Twitch, so OBS still sends one stream.

1. Run MediaMTX on a server with a public address (a small VPS). In `mediamtx.yml`, forward the path to Twitch.
   Video is copied as is; the audio is re-encoded because WebRTC carries Opus and Twitch takes AAC:
   ```yaml
   paths:
     live:
       runOnReady: >
         ffmpeg -i rtsp://localhost:$RTSP_PORT/$MTX_PATH -c:v copy -c:a aac -b:a 160k
         -f flv rtmp://live.twitch.tv/app/YOUR_TWITCH_STREAM_KEY
       runOnReadyRestart: yes
   ```
2. In OBS 30 or later: Settings > Stream > Service **WHIP**, Server `https://your-server:8889/live/whip`.
   OBS then sends H.264 and Opus, which is what browsers play over WebRTC.
3. The page's address for the copy is `https://your-server:8889/live/whep`.
4. The page is served over HTTPS, so the server's WebRTC address must be HTTPS too (MediaMTX's own
   certificate settings, or a reverse proxy in front of port 8889), and it must allow your page's
   origin (CORS).

Each viewer pulls the full stream from the server: 20 viewers of a 6 Mbit/s stream need about 120 Mbit/s of
upload there. Running it at home works for a few viewers, limited by your home upload.

### Other servers

- **Cloudflare Stream, WebRTC**: WHIP in, WHEP out, $1 per 1,000 minutes watched, no viewer limit. It can't
  forward a WebRTC input to Twitch, so OBS would have to send two streams (OBS has one Stream output; a
  second one needs a plugin) and your upload doubles.
- **Cloudflare Stream, HLS**: OBS sends RTMPS once and Cloudflare forwards it to Twitch (an output on the
  live input). Use the input's HLS manifest address. $1 per 1,000 minutes watched, the forward to Twitch
  included; recordings use paid storage.
- Anything else that serves WHEP or HLS with CORS for your page (Owncast for HLS, for example).

## Page settings

Fill in `DEFAULTS` at the top of the script in `index.html` (`src`: the copy's address, `channel`: your Twitch
name, `fsq`: the `FSQ1:…` string from the Foveated Squish filter), or pass them in the link:
`index.html?src=…&channel=…&fsq=…` (URL-encode the `fsq` value).

## Hosting

Any HTTPS host (Twitch's chat embed requires HTTPS). The page loads `../userscript/dbpo-unsquish.user.js`, so
keep the `viewer/` folder layout. With GitHub Pages on this repository (Settings > Pages > deploy from `main`),
the page is at `https://<user>.github.io/DBpO-OBS-filter/viewer/watch-page/`.

The `fsq:on:<n>` / `fsq:off:<n>` chat signal works here too: the page listens to the channel set in `channel`.

## Twitch's simulcast rules

Twitch allows streaming to other places at the same time, with conditions (check Twitch's own simulcasting
guidelines for the current text): the Twitch stream must be at least as good as the copy, and links to other
streaming destinations don't go in Twitch chat or on the stream (your channel's About panels are fine).

## Tests

In the extension's `tests/` folder (part of `run-tests.sh --e2e`):

- `e2e_watch_page.py` plays an HLS copy of the atlas clip through this page in headless Chromium and compares
  the picture with the reference viewer.
- `e2e_watch_page_webrtc.py` sends the same frame over WebRTC from a second page acting as the WHEP server and
  checks that the page plays and unfolds it.
