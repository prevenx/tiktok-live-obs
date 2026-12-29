#!/usr/bin/env python3
"""
Create and end a TikTok LIVE room using TikTok Studio Rust's own bridge, without its window.
Runs on Windows directly, and on Linux through Wine.

    python3 tiktok_core.py status     # is the saved login still valid? (creates nothing)
"""
import base64
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time

import qrcode_png

WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flashes on Windows
APP_EXE = "TikTok-Studio-Rust-by-jiwandev.exe"
RUNTIME_EXE = "TikTok LIVE Studio.exe"
HOST_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "host.js")
PING_SECONDS = 10  # not taken from the original app; to be confirmed on a real LIVE


_chosen_dir = ""


def set_app_dir(path):
    """The TikTok Studio Rust folder picked in OBS; empty = look in the usual places."""
    global _chosen_dir
    _chosen_dir = path or ""


def _usual_dirs():
    if os.environ.get("TIKTOK_STUDIO_DIR"):
        yield os.environ["TIKTOK_STUDIO_DIR"]
    if not WINDOWS:
        yield os.path.expanduser("~/.local/share/tiktok-studio-rust/app")
        return
    env = os.environ.get
    local, home = env("LOCALAPPDATA", ""), env("USERPROFILE", "")
    bases = [local, os.path.join(local, "Programs"), env("ProgramFiles", ""), "C:\\", "D:\\",
             os.path.join(home, "Desktop"), os.path.join(home, "Downloads")]
    for base in filter(None, bases):
        for name in ("TikTok Studio Rust", "TikTok-Studio-Rust", "TikTok-Studio-Rust-by-jiwandev"):
            yield os.path.join(base, name)


def app_dir():
    """The folder of TikTok Studio Rust, with its engine installed."""
    found = _chosen_dir or next(
        (d for d in _usual_dirs() if os.path.isfile(os.path.join(d, APP_EXE))), "")
    if not found:
        raise RuntimeError("Folder TikTok Studio Rust belum ketemu. Pilih di Tools > Scripts, lalu klik Cek.")
    if not os.path.isfile(os.path.join(found, ".runtime", RUNTIME_EXE)):
        raise RuntimeError("Engine TikTok tidak ada di folder itu. Buka TikTok Studio Rust, unduh engine, lalu tutup.")
    return found


def studio_running():
    if WINDOWS:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {APP_EXE}", "/NH"],
                             capture_output=True, creationflags=NO_WINDOW).stdout
        return b"TikTok-Studio-Rust" in out  # tasklist cuts long names short
    return subprocess.run(["pgrep", "-f", "TikTok-Studio-Rust-by-jiwandev"],
                          capture_output=True).returncode == 0


def windows_path(path):
    """The path as the TikTok runtime sees it."""
    return path if WINDOWS else "Z:" + path.replace("/", "\\")


class Bridge:
    def __init__(self, userdata=None, on_event=None):
        self.userdata = userdata
        self.on_event = on_event
        self.proc = None
        self.conn = None
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.pending = {}
        self.last_id = 0
        self.info = {}

    def start(self, timeout=90):
        if self.userdata is None and studio_running():
            raise RuntimeError("Tutup TikTok Studio dulu (sesi login dipakai bergantian).")
        root = app_dir()
        runtime = os.path.join(root, ".runtime")
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(timeout)
        token = secrets.token_hex(24)
        env = dict(os.environ, ELECTRON_RUN_AS_NODE="1", TT_CTL_PORT=str(server.getsockname()[1]),
                   TT_CTL_TOKEN=token)
        for name in ("TT_NATIVE_PORT", "TT_NATIVE_TOKEN", "LD_PRELOAD", "LD_LIBRARY_PATH"):
            env.pop(name, None)
        if self.userdata:
            env["TTL_USERDATA_DIR"] = windows_path(self.userdata)
        command = [os.path.join(runtime, RUNTIME_EXE), windows_path(HOST_JS)]
        if not WINDOWS:
            command.insert(0, "wine")
            env["WINEDEBUG"] = "-all"
            prefix = os.path.join(os.path.dirname(root), "prefix")
            if os.path.isdir(prefix):
                env["WINEPREFIX"] = prefix
        try:
            self.proc = subprocess.Popen(
                command, cwd=runtime, env=env, creationflags=NO_WINDOW,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            server.close()
            raise RuntimeError(f"Engine TikTok tidak bisa dijalankan: {e}") from None
        try:
            conn, _ = server.accept()
            conn.settimeout(timeout)
            reader = conn.makefile("r", encoding="utf-8", errors="replace")
            hello = json.loads(reader.readline() or "{}")
            if not hmac.compare_digest(str(hello.get("token", "")).encode(), token.encode()):
                raise RuntimeError("Pembantu tidak dikenali.")
            conn.settimeout(None)
            self.conn = conn
            threading.Thread(target=self._read, args=(reader,), daemon=True).start()
            if not self.ready.wait(timeout) or self.conn is None:
                raise RuntimeError("Bridge TikTok tidak siap.")
        except (OSError, ValueError) as e:
            self.close()
            raise RuntimeError(f"Bridge TikTok gagal dijalankan: {e}") from None
        except RuntimeError:
            self.close()
            raise
        finally:
            server.close()

    def _read(self, reader):
        try:
            for line in reader:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("event") == "bridge.ready":
                    self.info = msg.get("data") or {}
                    self.ready.set()
                elif "id" in msg and msg["id"] in self.pending:
                    slot = self.pending[msg["id"]]
                    slot["reply"] = msg
                    slot["done"].set()
                elif msg.get("event") and self.on_event:
                    try:
                        self.on_event(msg["event"], msg.get("data") or {})
                    except Exception:
                        pass  # a bad chat message must not stop the RPC reader
        except OSError:
            pass
        self.conn = None
        self.ready.set()
        for slot in list(self.pending.values()):
            slot["done"].set()

    def call(self, method, params=None, timeout=30):
        with self.lock:
            if self.conn is None:
                raise RuntimeError("Bridge TikTok tidak berjalan.")
            self.last_id += 1
            call_id = self.last_id
            slot = self.pending[call_id] = {"done": threading.Event(), "reply": None}
            self.conn.sendall((json.dumps(
                {"id": call_id, "method": method, "params": params or {}}) + "\n").encode())
        slot["done"].wait(timeout)
        self.pending.pop(call_id, None)
        reply = slot["reply"]
        if reply is None:
            raise RuntimeError(f"{method}: tidak ada jawaban.")
        if not reply.get("ok"):
            raise RuntimeError(f"{method}: {reply.get('error')}")
        return reply.get("result")

    def close(self):
        """Disconnect; the bridge ends its LIVE room by itself and exits."""
        conn, self.conn = self.conn, None
        if conn is not None:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()
        if self.proc is not None:
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None


def qr_image(url):
    """The login QR code as a data: URL, drawn on this computer."""
    return "data:image/png;base64," + base64.b64encode(qrcode_png.png(url.encode())).decode()


def login(report, cancel, switch=False, window=False, userdata=None):
    """Log an account in with the app's own login. Returns the final auth status.

    report(dict) receives progress for the panel; cancel is a threading.Event.
    switch logs the saved account out first (TikTok Studio shares that session).
    """
    client = Bridge(userdata)
    client.start()
    try:
        if switch:
            report({"note": "Mengeluarkan akun lama..."})
            client.call("auth.logout", timeout=60)
        else:
            status = client.call("auth.getStatus")
            if status.get("loggedIn"):
                return status
        return (_login_window if window else _login_qr)(client, report, cancel)
    finally:
        client.close()


def _login_qr(client, report, cancel):
    report({"note": "Meminta kode QR ke TikTok..."})
    deadline = time.monotonic() + 180
    qr = None
    while time.monotonic() < deadline:
        if qr is None:
            data = (client.call("auth.getQrCode", timeout=40) or {}).get("data") or {}
            url, token, secret = (data.get(k) for k in ("qrcode_index_url", "token", "clientSecret"))
            if not (url and token and secret):
                raise RuntimeError("TikTok tidak memberi kode QR. Coba lagi, atau login lewat jendela.")
            qr = qr_image(url)
            report({"qr": qr, "note": "Scan dengan aplikasi TikTok di HP."})
        if cancel.wait(2):
            return {"loggedIn": False}
        try:
            reply = client.call("auth.checkQrConnect", {"token": token, "clientSecret": secret}, timeout=30)
        except RuntimeError:
            continue  # one slow answer is not the end of the login
        status = (reply.get("data") or {}).get("status")
        if status == "scanned":
            report({"qr": qr, "note": "Sudah dipindai. Sekarang konfirmasi di HP."})
        elif status == "confirmed":
            return reply.get("auth") or client.call("auth.getStatus")
        elif status == "expired":
            qr = None
    raise RuntimeError("Waktu scan habis. Klik Login dengan QR lagi.")


def _login_window(client, report, cancel):
    report({"note": "Login di jendela TikTok yang terbuka."})
    done = threading.Event()

    def ask():  # answers when you have logged in or closed the window
        try:
            client.call("auth.openBrowserLogin", timeout=600)
        except RuntimeError:
            pass
        done.set()

    threading.Thread(target=ask, daemon=True).start()
    while not done.wait(0.5):
        if cancel.is_set():
            return {"loggedIn": False}  # closing the bridge closes the window
    return client.call("auth.getStatus")


def parse_room(response):
    """(room_id, stream_id, rtmp_server, stream_key) from a room-create response."""
    data = (response or {}).get("data") or {}
    if (response or {}).get("status_code") != 0:
        reason = data.get("prompts") or data.get("message") or f"kode {(response or {}).get('status_code')}"
        raise RuntimeError(f"TikTok menolak membuat room: {reason}")
    room = str(data.get("id_str") or data.get("id") or data.get("room_id") or "")
    stream = data.get("stream_url") or {}
    url = stream.get("rtmp_push_url") or next(iter(stream.get("push_urls") or []), "")
    stream_id = str(stream.get("stream_id_str") or data.get("stream_id_str") or stream.get("id_str") or "")
    if not room or not str(url).startswith(("rtmp://", "rtmps://")):
        raise RuntimeError("Jawaban TikTok tidak berisi alamat stream "
                           f"(isi stream_url: {', '.join(sorted(stream)) or 'kosong'}).")
    server, _, key = str(url).rpartition("/")
    return room, stream_id, server, key


class Live:
    """One LIVE: create the room, keep it alive, end it."""

    def __init__(self, on_event=None, on_account=None):
        self.bridge = None
        self.stop_ping = threading.Event()
        self.on_event = on_event
        self.on_account = on_account
        self.room_ok = None  # TikTok's answer to the last keep-alive
        self.note = ""  # something the user should know about the room just created

    def create(self, title, is_game=True, game_id="", adult=False):
        self.bridge = Bridge(on_event=self.on_event)
        self.room_ok = None
        self.bridge.start()
        try:
            status = self.bridge.call("auth.getStatus", timeout=30)
            if self.on_account:
                self.on_account(status)
            if not status.get("loggedIn"):
                raise RuntimeError("Belum login. Pakai tombol login di panel.")
            self.bridge.call("mediasdk.init", {"width": 1080, "height": 1920, "fps": 30}, timeout=60)
            settings = {"title": title, "isGameTopic": is_game, "ageRestricted": adult}
            if is_game and game_id:
                settings["gameTagId"] = game_id
            response = self.bridge.call("webcast.createRoom", settings, timeout=40)
            room, stream_id, server, key = parse_room(response)
            self.note = ("TikTok menolak tag game itu; LIVE dibuat tanpa tag game."
                         if response.get("studioGameTagOmitted") else "")
        except Exception:
            self.end()
            raise
        self.room, self.stream_id = room, stream_id
        try:
            self.bridge.call("im.start", {"roomId": room}, timeout=15)  # chat and gifts
        except RuntimeError:
            pass  # the LIVE works without the chat list
        return server, key

    def keep_alive(self):
        """Call once video is being sent."""
        self.stop_ping.clear()

        def run():
            while True:
                try:
                    reply = self.bridge.call("webcast.pingAnchor", {
                        "roomId": self.room, "streamId": self.stream_id, "status": 2}, timeout=10)
                    self.room_ok = (reply or {}).get("status_code") == 0
                except (RuntimeError, AttributeError):
                    self.room_ok = False
                if self.stop_ping.wait(PING_SECONDS):
                    return

        threading.Thread(target=run, daemon=True).start()

    def end(self):
        self.stop_ping.set()
        bridge, self.bridge = self.bridge, None
        if bridge is None:
            return
        try:
            bridge.call("webcast.finishRoom", timeout=15)
        except RuntimeError:
            pass
        bridge.close()


if __name__ == "__main__":
    if sys.argv[1:2] != ["status"]:
        sys.exit(__doc__)
    client = Bridge(userdata=sys.argv[2] if len(sys.argv) > 2 else None)
    try:
        client.start()
        status = client.call("auth.getStatus")
        print(f"siap: metaSec={client.info.get('metaSecReady')} ttnet={client.info.get('ttnetReady')}")
        print(f"login: {'ya' if status.get('loggedIn') else 'tidak'} {status.get('nickname', '')}")
    except RuntimeError as e:
        sys.exit(str(e))
    finally:
        client.close()
