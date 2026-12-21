"""The watch page's WebRTC (WHEP) playback in headless Chromium.

A second page in the same browser plays the server: it sends the squished atlas frame from a canvas
over WebRTC and answers the watch page's WHEP offer (routed to it). The watch page must play it and
unfold it. WebRTC compresses the picture, so the check is looser than the HLS test: closer to the
reference viewer than to the squished frame itself, by a wide margin.

Usage: python3 viewer/unsquish-extension/tests/e2e_watch_page_webrtc.py
"""
import http.server
import os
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

PUBLISHER = """<!doctype html><canvas id="c"></canvas><script>
const c = document.getElementById("c"), img = new Image();
img.onload = () => { c.width = img.width; c.height = img.height; (function f() { c.getContext("2d").drawImage(img, 0, 0); requestAnimationFrame(f); })(); };
img.src = "f.png";
window.answer = async (offer) => {
  const pc = new RTCPeerConnection();
  await pc.setRemoteDescription({ type: "offer", sdp: offer });
  // Answer on the offer's own video m-line (a transceiver added before would be a separate, unused one).
  const tr = pc.getTransceivers().find((t) => t.receiver.track.kind === "video");
  await tr.sender.replaceTrack(c.captureStream(30).getVideoTracks()[0]);
  tr.direction = "sendonly";
  await pc.setLocalDescription(await pc.createAnswer());
  const p = tr.sender.getParameters();
  p.degradationPreference = "maintain-resolution";
  if (p.encodings && p.encodings.length) p.encodings[0].maxBitrate = 20000000;
  await tr.sender.setParameters(p).catch(() => {});
  await new Promise((done) => { pc.onicegatheringstatechange = () => pc.iceGatheringState === "complete" && done(); setTimeout(done, 1000); });
  return pc.localDescription.sdp;
};
</script>"""


def main():
    tmp = tempfile.mkdtemp()
    for d in ("watch-page", "userscript"):
        os.makedirs(os.path.join(tmp, d))
    _links.link(os.path.join(VIEWER, "watch-page", "index.html"), os.path.join(tmp, "watch-page", "index.html"))
    _links.link(os.path.join(VIEWER, "userscript", "dbpo-unsquish.user.js"),
                os.path.join(tmp, "userscript", "dbpo-unsquish.user.js"))
    frame, _ = ea.am.squish_frame_with_atlas(ea.source(), ea.CFG, ea.OUT_W, ea.OUT_H, blank_duplicate=True)
    frame = np.clip(frame, 0, 1)[..., :3]
    Image.fromarray((frame * 255 + 0.5).astype(np.uint8)).save(os.path.join(tmp, "f.png"))
    with open(os.path.join(tmp, "publisher.html"), "w") as f:
        f.write(PUBLISHER)

    from playwright.sync_api import sync_playwright

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: Quiet(*a, directory=tmp))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--use-gl=angle",
                                    "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                    "--disable-features=WebRtcHideLocalIpsWithMdns"])
        ctx = b.new_context(viewport={"width": ea.OUT_W, "height": ea.OUT_H}, device_scale_factor=1)
        pub = ctx.new_page()
        pub.goto(f"{base}/publisher.html")
        pub.wait_for_function("document.getElementById('c').width > 0")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        offers = []

        def whep(route):
            offers.append(route.request.post_data)
            route.fulfill(status=201, content_type="application/sdp",
                          body=pub.evaluate("(o) => window.answer(o)", route.request.post_data))

        page.route("**/live/whep", whep)
        page.goto(f"{base}/watch-page/index.html?src=/live/whep&fsq=" + urllib.parse.quote(ea.CFG))
        try:
            page.wait_for_function("document.querySelector('canvas[data-dbpo-unsquish]') !== null", timeout=30000)
        except Exception:
            v = page.evaluate("(() => { const v = document.getElementById('v'); return { ready: v.readyState, "
                              "w: v.videoWidth, tracks: v.srcObject ? v.srcObject.getTracks().length : -1, "
                              "msg: document.getElementById('msg').textContent }; })()")
            print(f"no unsquish canvas: offers {len(offers)}, video {v}, page errors: {errors or 'none'}\nFAIL")
            sys.exit(1)
        page.wait_for_timeout(4000)  # let WebRTC's bitrate ramp up
        data = page.evaluate("""() => {
            const c = document.querySelector('canvas[data-dbpo-unsquish]');
            const gl = c.getContext('webgl');
            const px = new Uint8Array(c.width * c.height * 4);
            gl.readPixels(0, 0, c.width, c.height, gl.RGBA, gl.UNSIGNED_BYTE, px);
            const v = document.getElementById('v');
            return { w: c.width, h: c.height, px: Array.from(px), vw: v.videoWidth, vh: v.videoHeight };
        }""")
        b.close()
    srv.shutdown()
    out = np.array(data["px"], np.uint8).reshape(data["h"], data["w"], 4)[::-1, :, :3] / 255.0
    ref = ea.am.unsquish_with_atlas(frame, ea.CFG, ea.OUT_W, ea.OUT_H, ea.SRC_W, ea.SRC_H)
    err = np.abs(out - ref).mean() * 255
    err_plain = np.abs(out - frame).mean() * 255
    print(f"watch page over WebRTC: offers {len(offers)}, video {data['vw']}x{data['vh']}, canvas "
          f"{data['w']}x{data['h']}; vs reference viewer {err:.2f}/255, vs the squished frame {err_plain:.2f}/255; "
          f"page errors: {errors or 'none'}")
    ok = (data["w"], data["h"]) == (ea.OUT_W, ea.OUT_H) and err < 8 and err < err_plain / 2 and not errors
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
