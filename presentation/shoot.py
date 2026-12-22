"""Drive headless Edge through the Chrome DevTools protocol: ask Rezno one question, then save screenshots."""
import base64
import json
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9333
QUESTION = sys.argv[1] if len(sys.argv) > 1 else "training-free open-vocabulary segmentation with CLIP"
OUT = sys.argv[2] if len(sys.argv) > 2 else "shot"
W, H = 1440, 900

prof = tempfile.mkdtemp(prefix="rz_edge_")
proc = subprocess.Popen(
    [EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}", f"--window-size={W},{H}", "--hide-scrollbars", "about:blank"],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
try:
    ws_url = None
    for _ in range(40):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
            ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
            break
        except Exception:
            time.sleep(0.5)
    assert ws_url, "edge did not start"
    ws = websocket.create_connection(ws_url, timeout=30, suppress_origin=True)
    _id = 0

    def call(method, **params):
        global _id
        _id += 1
        ws.send(json.dumps({"id": _id, "method": method, "params": params}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == _id:
                return msg.get("result", {})

    def js(expr):
        r = call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def shot(name):
        r = call("Page.captureScreenshot", format="png")
        open(f"{name}.png", "wb").write(base64.b64decode(r["data"]))
        print("saved", name)

    call("Page.enable")
    call("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2, mobile=False)
    call("Page.navigate", url="http://127.0.0.1:5173/")
    time.sleep(4)
    shot(f"{OUT}_empty")
    # type the question the way React expects it
    js(
        """(() => {
          const t = document.querySelector('textarea[aria-label="Research question"], input[aria-label="Research question"]');
          const proto = t.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(proto, 'value').set.call(t, %s);
          t.dispatchEvent(new Event('input', {bubbles: true}));
          return true; })()"""
        % json.dumps(QUESTION)
    )
    time.sleep(0.5)
    js("document.querySelector('button[aria-label=\"Send question\"]').click()")
    t0 = time.time()
    while time.time() - t0 < 150:
        time.sleep(3)
        done = js("!!document.querySelector('button[aria-label=\"Copy response\"]')")
        if done:
            break
    print("answered after", round(time.time() - t0), "s")
    time.sleep(3)
    shot(f"{OUT}_answer")
finally:
    proc.terminate()
