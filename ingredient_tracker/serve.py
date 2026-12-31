"""Shows the site at http://localhost:8770, on this computer only.

Python's own http.server drops requests when a page asks for more than 5 files at once, and this site does.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Server(ThreadingHTTPServer):
    request_queue_size = 128


if __name__ == "__main__":
    site = Path(__file__).parent.parent / "site"
    print("http://localhost:8770 (Control-C to stop)", flush=True)
    try:
        Server(("127.0.0.1", 8770), partial(SimpleHTTPRequestHandler, directory=str(site))).serve_forever()
    except KeyboardInterrupt:
        pass
