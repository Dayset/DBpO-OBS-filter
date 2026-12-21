"""The watch page (../../watch-page/index.html) in headless Chromium.

Plays an HLS copy of the atlas test clip through the page (hls.js, config passed as ?fsq=) and
compares the unsquish canvas with the reference viewer, the same check as e2e_userscript.py.
Needs network access for hls.js (cdn.jsdelivr.net).

Usage: python3 viewer/unsquish-extension/tests/e2e_watch_page.py
"""
import http.server
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse

import _links
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e2e_atlas as ea  # noqa: E402

VIEWER = os.path.abspath(os.path.join(HERE, "..", ".."))


def main():
    tmp = tempfile.mkdtemp()
    for d in ("watch-page/s", "userscript"):
        os.makedirs(os.path.join(tmp, d))
    _links.link(os.path.join(VIEWER, "watch-page", "index.html"), os.path.join(tmp, "watch-page", "index.html"))
    _links.link(os.path.join(VIEWER, "userscript", "dbpo-unsquish.user.js"),
                os.path.join(tmp, "userscript", "dbpo-unsquish.user.js"))
    frame, _ = ea.am.squish_frame_with_atlas(ea.source(), ea.CFG, ea.OUT_W, ea.OUT_H, blank_duplicate=True)
    Image.fromarray((np.clip(frame, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(tmp, "f.png"))
    hls = os.path.join(tmp, "watch-page", "s")
    # VP9 4:4:4 in fMP4 segments: Playwright's Chromium has no H.264, and 4:4:4 keeps chroma out of the comparison.
    # Tagged BT.709 (as OBS streams are): untagged fMP4 is read as 709 by the browser and as 601 by ffmpeg.
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-i", os.path.join(tmp, "f.png"), "-t", "6",
                    "-r", "30", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709",
                    "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libvpx-vp9", "-crf", "4", "-b:v", "0", "-pix_fmt", "yuv444p", "-g", "30",
                    "-f", "hls", "-hls_time", "1", "-hls_playlist_type", "vod", "-hls_segment_type", "fmp4",
                    os.path.join(hls, "stream.m3u8")], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", os.path.join(hls, "stream.m3u8"), "-frames:v", "1",
                    os.path.join(tmp, "dec.png")], check=True)

    from playwright.sync_api import sync_playwright

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: Quiet(*a, directory=tmp))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = (f"http://127.0.0.1:{srv.server_port}/watch-page/index.html?src=s/stream.m3u8&fsq="
           + urllib.parse.quote(ea.CFG))
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--use-gl=angle",
                                    "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = b.new_page(viewport={"width": ea.OUT_W, "height": ea.OUT_H}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_function("document.querySelector('canvas[data-dbpo-unsquish]') !== null", timeout=30000)
        page.wait_for_timeout(1500)
        # Opening the settings panel refreshes it; the config auto-detected from ?fsq= must show there.
        page.evaluate("window.__dbpoPanel.getElementById('gear').click()")
        page.wait_for_function("window.__dbpoPanel.getElementById('status').textContent.includes('sharp areas')",
                               timeout=10000)
        data = page.evaluate("""() => {
            const c = document.querySelector('canvas[data-dbpo-unsquish]');
            const gl = c.getContext('webgl');
            const px = new Uint8Array(c.width * c.height * 4);
            gl.readPixels(0, 0, c.width, c.height, gl.RGBA, gl.UNSIGNED_BYTE, px);
            const root = window.__dbpoPanel;
            return { w: c.width, h: c.height, px: Array.from(px), chatHidden: document.getElementById('chat').hidden,
                     status: root ? root.getElementById('status').textContent : '' };
        }""")
        b.close()
    srv.shutdown()
    out = np.array(data["px"], np.uint8).reshape(data["h"], data["w"], 4)[::-1, :, :3] / 255.0
    dec = np.asarray(Image.open(os.path.join(tmp, "dec.png")).convert("RGB"), np.float64) / 255
    ref = ea.am.unsquish_with_atlas(dec, ea.CFG, ea.OUT_W, ea.OUT_H, ea.SRC_W, ea.SRC_H)
    err = np.abs(out - ref).mean() * 255
    per_channel = ", ".join(f"{e:.2f}" for e in np.abs(out - ref).mean(axis=(0, 1)) * 255)
    print(f"watch page canvas {data['w']}x{data['h']}, vs reference viewer {err:.2f}/255 (RGB {per_channel}); "
          f"status: {data['status'][:70]!r}; page errors: {errors or 'none'}")
    ok = (data["w"], data["h"]) == (ea.OUT_W, ea.OUT_H) and err < 1.0 and not errors and data["chatHidden"] \
        and "2 sharp areas" in data["status"]
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
