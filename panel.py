"""Local web panel shown as an OBS dock: account, LIVE status, chat and gifts."""
import collections
import hmac
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse

PORT = 47815
CONFIG = (os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "tiktok-obs")
          if os.name == "nt" else os.path.expanduser("~/.config/tiktok-obs"))
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dock.html")


def load_token():
    path = os.path.join(CONFIG, "panel-token")
    try:
        with open(path) as f:
            token = f.read().strip()
        if len(token) >= 32:
            return token
    except OSError:
        pass
    os.makedirs(CONFIG, mode=0o700, exist_ok=True)
    token = secrets.token_hex(24)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(token)
    return token


class State:
    """Everything the panel shows. Safe to update from any thread."""

    def __init__(self):
        self.lock = threading.Lock()
        self.items = collections.deque(maxlen=300)
        self.seq = 0
        self.data = {"account": {"state": "checking"}, "phase": "idle", "message": "Siap.",
                     "liveSince": None, "kbps": 0, "dropped": 0, "roomOk": None,
                     "chat": "", "warning": "", "viewers": 0, "likes": 0, "diamonds": 0, "session": 0}
        self.combos = {}
        self.games = []

    def set_games(self, games):
        games = [{"id": str(g["id"]), "name": str(g["name"])[:100]} for g in games]
        with self.lock:
            if games and games != self.games:
                self.games = games
                self.data["gamesVersion"] = self.data.get("gamesVersion", 0) + 1

    def set(self, **values):
        with self.lock:
            self.data.update(values)

    def new_session(self):
        with self.lock:
            self.items.clear()
            self.combos.clear()
            self.data.update(viewers=0, likes=0, diamonds=0, kbps=0, dropped=0, roomOk=None,
                             chat="", warning="", session=self.data["session"] + 1)

    def event(self, name, data):
        """A message from TikTok's bridge."""
        with self.lock:
            if name == "im.status":
                self.data["chat"] = str(data.get("state") or "")
            elif name == "im.hostNotice":
                text = data.get("text") or data.get("tips") or data.get("punishReason") or "Peringatan dari TikTok"
                self.data["warning"] = str(text)[:400]
            elif name == "im.events":
                if isinstance(data.get("viewerCount"), int):
                    self.data["viewers"] = data["viewerCount"]
                if isinstance(data.get("totalLikes"), int):
                    self.data["likes"] = data["totalLikes"]
                for ev in data.get("events") or []:
                    self._add(ev)

    def _add(self, ev):
        kind = ev.get("kind")
        if kind not in ("chat", "gift", "follow", "share", "join", "subscribe"):
            return
        self.seq += 1
        item = {"seq": self.seq, "id": self.seq, "kind": kind,
                "name": str(ev.get("username") or ev.get("displayId") or "Penonton")[:80],
                "text": str(ev.get("text") or "")[:500]}
        if kind == "gift":
            count = int(ev.get("count") or 1)
            diamonds = int(ev.get("diamonds") or 0)
            item.update(gift=str(ev.get("giftName") or "Gift")[:80], count=count, diamonds=diamonds)
            combo = bool(ev.get("isCombo"))
            if combo:  # one growing line per combo, counted once when it ends
                key = (ev.get("userId"), ev.get("giftId"), ev.get("groupId"))
                if key in self.combos:
                    item["id"] = self.combos[key]
                    for old in list(self.items):
                        if old["id"] == item["id"]:
                            self.items.remove(old)
                self.combos[key] = item["id"]
                if ev.get("repeatEnd"):
                    self.combos.pop(key, None)
            if not combo or ev.get("repeatEnd"):
                self.data["diamonds"] += diamonds
        self.items.append(item)

    def snapshot(self, since):
        with self.lock:
            return dict(self.data, seq=self.seq, now=time.time(),
                        items=[i for i in self.items if i["seq"] > since])


def serve(state, on_action, port=PORT):
    """Start the panel server. on_action(name, settings) is called for button presses."""
    token = load_token()
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body=b"", kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def trusted(self):
            """Only this panel may read or command: other web pages do not know the token."""
            origin = self.headers.get("Origin")
            return (self.headers.get("Host") in hosts
                    and (origin is None or origin.split("//")[-1] in hosts)
                    and hmac.compare_digest(self.headers.get("X-Token", "").encode("latin-1", "replace"),
                                            token.encode()))

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            if url.path == "/" and self.headers.get("Host") in hosts:
                with open(PAGE, "rb") as f:
                    return self.reply(200, f.read(), "text/html; charset=utf-8")
            if url.path == "/state" and self.trusted():
                try:
                    since = int(urllib.parse.parse_qs(url.query).get("since", ["0"])[0])
                except ValueError:
                    since = 0
                return self.reply(200, json.dumps(state.snapshot(since)).encode())
            if url.path == "/games" and self.trusted():
                return self.reply(200, json.dumps(state.games).encode())
            self.reply(403)

        def do_POST(self):
            if self.path != "/action" or not self.trusted():
                return self.reply(403)
            try:
                size = min(int(self.headers.get("Content-Length", 0)), 4096)
                body = json.loads(self.rfile.read(size))
                name = str(body["action"])
                game_id = str(body.get("gameId", ""))[:20]
                settings = {"title": str(body.get("title", ""))[:120],
                            "is_game": body.get("isGame", True) is not False,
                            "game_id": game_id if game_id.isdigit() else "",
                            "adult": body.get("adult") is True}
            except (ValueError, KeyError, TypeError):
                return self.reply(400)
            if name not in ("start", "stop", "check", "login", "window", "switch", "cancel"):
                return self.reply(400)
            on_action(name, settings)
            self.reply(200, b"{}")

    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = os.name != "nt"  # on Windows this would let two programs share the port

    server = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}/#{token}"
