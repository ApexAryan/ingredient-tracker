"""Local page for labeling the sample: python3 -m ingredient_tracker.label

Standard library only, so it runs without Docker. Every click is saved to
labels/labels.csv immediately. The page never shows the parser's answer.
"""
import csv
import json
import os
import sys
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .evaluate import SAMPLE, read_labels

PAGE = Path(__file__).with_name("label.html")
CHOICES = {"real", "not_real", "unsure"}


def append_label(path: Path, item_id: str, label: str) -> None:
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["id", "label", "labeled_at"])
        w.writerow([item_id, label, datetime.now(timezone.utc).isoformat(timespec="seconds")])


def make_handler(sample_path: Path, labels_path: Path, limit: int | None = None):
    with sample_path.open(newline="", encoding="utf-8") as f:
        # The tune/test split stays on the server so it cannot influence labeling.
        items = [{k: v for k, v in r.items() if k != "split"} for r in csv.DictReader(f)][:limit]
    ids = {i["id"] for i in items}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/items":
                self.reply(200, json.dumps({"items": items, "labels": read_labels(labels_path)}).encode())
            else:
                self.reply(404, b"{}")

        def do_POST(self):
            # Requiring JSON stops other websites from posting here through the browser.
            if self.path != "/label" or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, b"{}")
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                item_id, label = data["id"], data["label"]
            except (ValueError, KeyError, TypeError):
                return self.reply(400, b"{}")
            if item_id not in ids or label not in CHOICES:
                return self.reply(400, b"{}")
            append_label(labels_path, item_id, label)
            self.reply(200, b"{}")

        def log_message(self, *args):
            pass

    return Handler


def main() -> None:
    port = int(os.environ.get("PORT", 8765))
    # "final" shows the first 50 of the final sample; they are already in random order.
    final = sys.argv[1:] == ["final"]
    sample = Path("labels/final/sample.csv") if final else SAMPLE
    labels = Path(os.environ.get("LABELS", sample.with_name("labels.csv")))
    server = HTTPServer(("127.0.0.1", port), make_handler(sample, labels, 50 if final else None))
    url = f"http://127.0.0.1:{port}"
    print(f"Labeling page: {url}\nSaving to {labels}. Press Control-C to stop.")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Your labels are saved.")


if __name__ == "__main__":
    main()
