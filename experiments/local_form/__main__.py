"""Serve the local copy on this machine only."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from experiments.local_form import CHANGES, PATH, PORT, render


def make_server(changes=(), port: int = PORT) -> ThreadingHTTPServer:
    """A server for the form with ``changes``, bound to 127.0.0.1. Nothing is accepted by POST."""
    page = render(changes).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.split("?")[0] != PATH:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(prog="experiments.local_form")
    parser.add_argument("--change", action="append", default=[], choices=sorted(CHANGES))
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    server = make_server(args.change, args.port)
    print(f"LOCAL COPY at http://127.0.0.1:{server.server_port}{PATH} changes: {args.change or 'none'}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
