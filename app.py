"""Web version. Run:  python app.py   then open http://127.0.0.1:8000"""
import base64, json, os, tempfile, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from pathlib import Path

import detector

BASE = Path(__file__).parent
PAGES = {"/": ("index.html", "text/html"),
         "/style.css": ("style.css", "text/css"),
         "/script.js": ("script.js", "text/javascript")}


def analyze(folder, question):
    template = set(detector.chunks(detector.split_words(question)))
    docs, skipped = detector.load(folder, template)
    pairs = sorted((detector.compare(a, b) for a, b in combinations(docs, 2)),
                   key=lambda p: p["score"], reverse=True)
    result = []
    for n, p in enumerate(pairs):
        item = {"a": p["a"]["name"], "b": p["b"]["name"], "score": round(p["score"], 1)}
        if n < detector.TOP and p["score"] > 0:
            item["htmlA"] = detector.highlight(p["a"], p["pa"])
            item["htmlB"] = detector.highlight(p["b"], p["pb"])
        result.append(item)
    return {"files": len(docs), "pairs": result,
            "skipped": [{"name": n, "reason": r} for n, r in skipped]}


def analyze_upload(files, question):
    """Save the uploaded files in a temporary folder, then analyze that folder."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        for f in files:
            target = (root / f["name"]).resolve()
            if not target.is_relative_to(root):     # block names like ../../x
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(base64.b64decode(f["data"]))
        return analyze(root, question)


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in PAGES:
            return self.send(b"Not found", "text/plain", 404)
        name, kind = PAGES[self.path]
        self.send((BASE / "web" / name).read_bytes(), kind)

    def do_POST(self):
        if self.path != "/analyze":
            return self.send(b"Not found", "text/plain", 404)
        try:
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            question = data.get("question", "")
            if data.get("sample"):
                result = analyze(BASE / "submissions", question)
            else:
                result = analyze_upload(data["files"], question)
            self.send(json.dumps(result).encode(), "application/json")
        except Exception as error:
            self.send(json.dumps({"error": str(error)}).encode(), "application/json", 500)


if __name__ == "__main__":
    online = "PORT" in os.environ          # a hosting site sets PORT
    port = int(os.environ.get("PORT", 8000))
    server = ThreadingHTTPServer(("0.0.0.0" if online else "127.0.0.1", port), Handler)
    print(f"Running on http://127.0.0.1:{port}  (press Ctrl+C to stop)")
    if not online:
        webbrowser.open(f"http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
