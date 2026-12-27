"""Study Notes: write on your phone, see it on your laptop, saved as files.
Run:  python study_notes.py     (no extra installs needed)
"""
import base64, json, re, secrets, socket
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PORT = 8000
FOLDER = Path.home() / "StudyNotes"
KEY = secrets.token_hex(3)          # stops others on the Wi-Fi from writing
latest = {"version": 0}

STYLE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Study notes</title><style>
body{margin:0;padding:12px;font:16px system-ui,sans-serif;background:#1f4e46;color:#fff}
input,textarea,button{font:inherit;border:0;border-radius:6px;padding:10px}
input,textarea{width:100%;box-sizing:border-box;margin-bottom:8px}
button{background:#ffd45c;color:#14332e;margin:0 6px 8px 0}
canvas,img{width:100%;max-width:700px;display:block;background:#fff;border-radius:6px}
canvas{touch-action:none}
pre{white-space:pre-wrap;font:inherit;background:#fff;color:#14332e;padding:12px;border-radius:6px}
main{max-width:700px;margin:auto}
</style><main>"""

PHONE = STYLE + """
<input id="topic" placeholder="Topic, for example: Python loops">
<textarea id="text" rows="3" placeholder="Type here, or write below with your finger"></textarea>
<button id="undo">Undo</button><button id="fresh">New page</button> <span id="status">Ready</span>
<canvas id="pad" width="900" height="1300"></canvas></main>
<script>
const $ = id => document.getElementById(id), pad = $("pad"), g = pad.getContext("2d");
let strokes = [], line = null, timer, queue = Promise.resolve();
const newId = () => new Date().toTimeString().slice(0,8).replaceAll(":","-");
let id = newId();
function draw() {
  g.fillStyle = "#fff"; g.fillRect(0,0,900,1300);
  g.strokeStyle = "#14332e"; g.lineWidth = 5; g.lineCap = g.lineJoin = "round";
  for (const s of strokes) {
    g.beginPath(); g.moveTo(...s[0]);
    for (const p of s) g.lineTo(...p);
    g.stroke();
  }
}
const point = e => { const r = pad.getBoundingClientRect();
  return [(e.clientX-r.left)*900/r.width, (e.clientY-r.top)*1300/r.height]; };
pad.onpointerdown = e => { pad.setPointerCapture(e.pointerId); line = [point(e)]; strokes.push(line); draw(); };
pad.onpointermove = e => { if (line) { line.push(point(e)); draw(); } };
pad.onpointerup = pad.onpointercancel = () => { line = null; save(); };
function send() {
  const body = JSON.stringify({id, topic: $("topic").value, text: $("text").value, image: pad.toDataURL()});
  queue = queue.then(async () => {
    try {
      const r = await fetch("/save" + location.search, {method: "POST", body});
      $("status").textContent = r.ok ? "Saved on laptop" : "Not saved. Open the new phone link.";
    } catch { $("status").textContent = "Not saved. Check the laptop and Wi-Fi."; }
  });
}
function save() { clearTimeout(timer); $("status").textContent = "Saving..."; timer = setTimeout(send, 700); }
$("topic").oninput = $("text").oninput = save;
$("undo").onclick = () => { strokes.pop(); draw(); save(); };
$("fresh").onclick = () => {
  clearTimeout(timer); send();
  strokes = []; $("topic").value = $("text").value = ""; id = newId(); draw();
};
draw();
</script>"""

LAPTOP = STYLE + """<h2 id="topic">Waiting for your phone</h2><pre id="text"></pre><img id="img" alt=""></main>
<script>
let seen = 0;
setInterval(async () => {
  const n = await (await fetch("/latest" + location.search)).json();
  if (n.version === seen) return;
  seen = n.version;
  document.getElementById("topic").textContent = n.topic || "Untitled note";
  document.getElementById("text").textContent = n.text;
  document.getElementById("img").src = n.image;
}, 1000);
</script>"""


def save_note(note):
    global latest
    day = FOLDER / date.today().isoformat()
    day.mkdir(parents=True, exist_ok=True)
    note_id = re.sub(r"[^0-9-]", "", note["id"]) or "note"
    topic = re.sub(r"[^\w -]", "", note["topic"]).strip()[:40]
    name = f"{note_id}_{topic or 'note'}"
    for old in day.glob(f"{note_id}_*"):   # topic was renamed
        old.unlink()
    (day / f"{name}.png").write_bytes(base64.b64decode(note["image"].split(",")[1]))
    (day / f"{name}.txt").write_text(f"{note['topic']}\n\n{note['text']}", encoding="utf-8")
    latest = {**note, "version": latest["version"] + 1}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, kind="text/html", code=200):
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def allowed(self):
        return parse_qs(urlparse(self.path).query).get("key") == [KEY]

    def do_GET(self):
        path = urlparse(self.path).path
        if not self.allowed():
            return self.reply("Use the link shown on the laptop.", code=403)
        if path == "/latest":
            return self.reply(json.dumps(latest), "application/json")
        self.reply(LAPTOP if path == "/view" else PHONE)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if not self.allowed() or size > 10_000_000:
            return self.reply("Refused", code=403)
        save_note(json.loads(self.rfile.read(size)))
        self.reply("ok")


def my_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    print(f"\nPhone:  http://{my_ip()}:{PORT}/?key={KEY}")
    print(f"Laptop: http://localhost:{PORT}/view?key={KEY}")
    print(f"Notes are saved in {FOLDER}\nPress Ctrl+C to stop.")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
