"""Serve the dashboard and forward its Azan light state to a Philips display."""

import argparse
import socket
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
from pathlib import Path
from threading import Lock, Timer


ROOT = Path(__file__).resolve().parents[1]
# Philips 10BDL4551T SICP LED commands for monitor ID 1.
LED_COMMAND = {
    b"green": bytes.fromhex("09 01 00 F3 01 00 FF 00 05"),
    b"off": bytes.fromhex("09 01 00 F3 00 FF 00 00 04"),
}


class DisplayLights:
    def __init__(self, address):
        self.address = address
        self.lock = Lock()
        self.watchdog = None

    def send(self, state):
        with socket.create_connection(self.address, timeout=3) as connection:
            connection.sendall(LED_COMMAND[state])

    def set(self, state):
        with self.lock:
            if state == b"green":
                if self.watchdog:
                    self.watchdog.cancel()
                timer = Timer(360, lambda: self.expire(timer))
                timer.daemon = True
                self.watchdog = timer
                timer.start()
            self.send(state)
            if state == b"off" and self.watchdog:
                self.watchdog.cancel()
                self.watchdog = None

    def expire(self, timer):
        with self.lock:
            if self.watchdog is not timer:
                return
            self.watchdog = None
            try:
                self.send(b"off")
            except OSError as error:
                print(f"Unable to switch off the Philips LEDs: {error}", flush=True)


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, lights, **kwargs):
        self.lights = lights
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_POST(self):
        if self.path != "/api/azan-light":
            self.send_error(404)
            return
        if self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            self.send_error(403)
            return
        if self.headers.get("Content-Length") not in {"3", "5"}:
            self.send_error(400)
            return
        state = self.rfile.read(int(self.headers["Content-Length"]))
        if state not in LED_COMMAND:
            self.send_error(400)
            return
        try:
            self.lights.set(state)
        except OSError:
            self.send_error(502, "Philips display could not be reached")
            return
        self.send_response(204)
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("display_ip", type=IPv4Address, help="Philips display LAN IPv4 address")
    parser.add_argument("--bind", default="0.0.0.0", help="Dashboard server bind address")
    parser.add_argument("--port", type=int, default=8000, help="Dashboard HTTP port")
    parser.add_argument("--sicp-port", type=int, default=5000, help="Display SICP TCP port")
    args = parser.parse_args()
    lights = DisplayLights((str(args.display_ip), args.sicp_port))
    with ThreadingHTTPServer((args.bind, args.port), partial(DashboardHandler, lights=lights)) as server:
        print(f"Dashboard listening on {args.bind}:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            if lights.watchdog:
                lights.expire(lights.watchdog)


if __name__ == "__main__":
    main()
