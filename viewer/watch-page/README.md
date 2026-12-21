# DBpO watch page

A web page you send viewers to. It plays your squished stream unfolded (the same WebGL viewer as the
[DBpO Unsquish](../unsquish-extension/README.md) extension, including the viewer's look settings in the round
button at the lower left) with your Twitch chat beside it. Viewers install nothing.

## Why it needs a second copy of the stream

A page can only unfold video it is allowed to read. The Twitch player (embedded or on twitch.tv) comes from
Twitch's own site in a frame other pages can't read, and Twitch's embed rules forbid covering it. Twitch
extensions can't reach the video either. Pulling the stream from Twitch's private playback API would break
Twitch's developer rules. So the page plays a copy you send to a server of your own, and the chat stays on Twitch.

## Setup

1. **A server for the copy.** Any service that serves HLS (`.m3u8`) with CORS allowed for your page works.
   With Cloudflare Stream: create a live input, point OBS at its RTMPS address, and add Twitch as one of the
   input's outputs so you upload once and Cloudflare forwards the same stream to Twitch. Copy the input's
   HLS manifest address (`https://customer-….cloudflarestream.com/<input id>/manifest/video.m3u8`).
   Cloudflare bills $1 per 1,000 minutes watched (the forward to Twitch counts too) and recordings use paid storage.
   A self-hosted server (MediaMTX, Owncast) costs only its own hosting and bandwidth.
2. **The page's settings.** Fill in `DEFAULTS` at the top of the script in `index.html` (`src`: the HLS address,
   `channel`: your Twitch name, `fsq`: the `FSQ1:…` string from the Foveated Squish filter), or pass them in the
   link: `index.html?src=…&channel=…&fsq=…` (URL-encode the `fsq` value).
3. **Hosting.** Any HTTPS host (Twitch's chat embed requires HTTPS). The page loads
   `../userscript/dbpo-unsquish.user.js`, so keep the `viewer/` folder layout. With GitHub Pages on this
   repository (Settings > Pages > deploy from `main`), the page is at
   `https://<user>.github.io/DBpO-OBS-filter/viewer/watch-page/`.

The `fsq:on:<n>` / `fsq:off:<n>` chat signal works here too: the page listens to the channel set in `channel`.

## Twitch's simulcast rules

Twitch allows streaming to other places at the same time, with conditions (check Twitch's own simulcasting
guidelines for the current text): the Twitch stream must be at least as good as the copy, and links to other
streaming destinations don't go in Twitch chat or on the stream (your channel's About panels are fine).

## Test

`tests/e2e_watch_page.py` in the extension folder plays an HLS copy of the atlas clip through this page in
headless Chromium and compares the picture with the reference viewer (part of `run-tests.sh --e2e`).
