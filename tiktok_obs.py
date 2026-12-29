"""OBS script: TikTok LIVE from OBS, with a dock for account, status, chat and gifts."""
import os
import queue
import subprocess
import sys
import threading
import time

import obspython as obs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel  # noqa: E402
import tiktok_core  # noqa: E402

ui = panel.State()
live = tiktok_core.Live(on_event=ui.event, on_account=lambda s: show_account(s))
todo = queue.Queue()  # work handed from background threads to OBS
bridge_lock = threading.Lock()  # one hidden bridge at a time: they share the login session
login_busy = threading.Lock()  # held while a login is in progress
login_cancel = threading.Event()
state = {"phase": "idle", "title": "", "app_dir": "", "loaded": False, "previous": None, "ticks": 0,
         "bytes": 0, "at": 0.0, "server": None}


def say(text, level=None):
    ui.set(message=text)
    obs.script_log(obs.LOG_INFO if level is None else level, text)


def set_phase(phase):
    state["phase"] = phase
    ui.set(phase=phase)


def notify(text):
    if tiktok_core.WINDOWS:
        return  # the dock shows the status
    try:
        subprocess.Popen(["notify-send", "-a", "OBS", "TikTok LIVE", text])
    except OSError:
        pass


def show_account(status):
    if status.get("loggedIn"):
        ui.set(account={"state": "ok", "nickname": status.get("nickname") or status.get("uid") or "?",
                        "avatar": status.get("avatarUrl") or ""})
    else:
        ui.set(account={"state": "none", "message": "Pilih cara login di bawah."})


def load_games(client):
    try:
        ui.set_games(client.call("webcast.getGameTags", timeout=40).get("tags") or [])
    except Exception as e:  # the list is a convenience; LIVE works without it
        obs.script_log(obs.LOG_WARNING, f"Daftar game belum bisa diambil: {e}")


def check_account():
    """Ask TikTok which account the saved session belongs to. Creates nothing."""
    with bridge_lock:
        if live.bridge is not None:
            return
        ui.set(account={"state": "checking"})
        client = tiktok_core.Bridge()
        try:
            client.start()
            status = client.call("auth.getStatus")
            show_account(status)
            if status.get("loggedIn"):
                load_games(client)
        except Exception as e:
            ui.set(account={"state": "none", "message": str(e)})
        finally:
            client.close()


def login(how):
    try:
        with bridge_lock:
            if live.bridge is not None:
                return
            progress = lambda info: ui.set(account={"state": "login", **info})
            progress({"note": "Menyiapkan..."})
            try:
                show_account(tiktok_core.login(progress, login_cancel, switch=how == "switch",
                                               window=how == "window"))
            except Exception as e:  # shown in the panel
                ui.set(account={"state": "none", "message": str(e)})
    finally:
        ui.set(message="Siap.")  # drop any "finish the login first" note
        login_busy.release()


def worker(settings):
    try:
        with bridge_lock:
            todo.put(("start", *live.create(**settings)))
    except Exception as e:  # anything here must end up visible in OBS
        todo.put(("failed", str(e)))


def request_start(settings):
    if state["phase"] != "idle" or obs.obs_frontend_streaming_active():
        say("Masih ada proses atau streaming yang berjalan.", obs.LOG_WARNING)
        return
    if login_busy.locked():
        say("Selesaikan login dulu.", obs.LOG_WARNING)
        return
    set_phase("creating")
    ui.new_session()
    say("Membuat room TikTok...")
    settings["title"] = settings["title"].strip() or state["title"] or "Live"
    threading.Thread(target=worker, args=(settings,), daemon=True).start()


def request_stop():
    if state["phase"] in ("connecting", "live"):
        if obs.obs_frontend_streaming_active():
            obs.obs_frontend_streaming_stop()  # the stopped event closes the room
        else:
            finish()
    else:
        say("Tidak ada LIVE yang berjalan.")


def finish():
    """End the room in the background and put the old stream service back."""
    set_phase("ending")

    def run():
        with bridge_lock:
            live.end()
        todo.put(("ended",))

    threading.Thread(target=run, daemon=True).start()


def restore_service():
    previous, state["previous"] = state["previous"], None
    if previous is not None:
        obs.obs_frontend_set_streaming_service(previous)
        obs.obs_service_release(previous)


def measure():
    """Bitrate and dropped frames, so the dock shows that video really leaves."""
    now = time.monotonic()
    if now - state["at"] < 2:
        return
    output = obs.obs_frontend_get_streaming_output()
    if not output:
        return
    total = obs.obs_output_get_total_bytes(output)
    dropped = obs.obs_output_get_frames_dropped(output)
    obs.obs_output_release(output)
    kbps = max(0, round((total - state["bytes"]) * 8 / 1000 / (now - state["at"]))) if state["at"] else 0
    state["bytes"], state["at"] = total, now
    ui.set(kbps=kbps, dropped=dropped, roomOk=live.room_ok)


def tick():
    if state["phase"] == "live":
        measure()
    if state["phase"] == "connecting":
        state["ticks"] += 1
        if state["ticks"] > 60:  # 30 s without OBS reporting "started"
            say("OBS tidak berhasil mulai streaming; room ditutup.", obs.LOG_WARNING)
            obs.obs_frontend_streaming_stop()
            finish()
    while not todo.empty():
        item = todo.get()
        if item[0] == "ui_start":
            request_start(item[1])
        elif item[0] == "ui_stop":
            request_stop()
        elif item[0] == "start":
            _, server, key = item
            previous = obs.obs_frontend_get_streaming_service()
            state["previous"] = obs.obs_service_get_ref(previous) if previous else None
            settings = obs.obs_data_create()
            obs.obs_data_set_string(settings, "server", server)
            obs.obs_data_set_string(settings, "key", key)
            service = obs.obs_service_create("rtmp_custom", "tiktok_live", settings, None)
            obs.obs_frontend_set_streaming_service(service)  # not saved to disk
            obs.obs_service_release(service)
            obs.obs_data_release(settings)
            set_phase("connecting")
            state["ticks"] = 0
            say("Room dibuat, menghubungkan...")
            obs.obs_frontend_streaming_start()
        elif item[0] == "failed":
            set_phase("idle")
            say(f"Gagal: {item[1]}", obs.LOG_WARNING)
        elif item[0] == "ended":
            restore_service()
            set_phase("idle")
            ui.set(liveSince=None, kbps=0, roomOk=None)
            say("LIVE selesai.")
            notify("LIVE sudah berakhir.")


def on_event(event):
    if event == obs.OBS_FRONTEND_EVENT_STREAMING_STARTED and state["phase"] == "connecting":
        set_phase("live")
        state["bytes"], state["at"] = 0, 0.0
        ui.set(liveSince=time.time())
        live.keep_alive()
        say(f"Kamu sedang LIVE di TikTok. {live.note}".strip())
        notify("Kamu sekarang LIVE.")
    elif event == obs.OBS_FRONTEND_EVENT_STREAMING_STOPPED and state["phase"] in ("connecting", "live"):
        say("Streaming berhenti, menutup room...")
        finish()


def on_action(name, settings):
    """Called by the dock, from the web server's thread."""
    if name == "check":
        threading.Thread(target=check_account, daemon=True).start()
    elif name == "cancel":
        login_cancel.set()
    elif name in ("login", "window", "switch"):
        # never during a LIVE, and only one at a time (a second "switch" would log out again)
        if state["phase"] == "idle" and login_busy.acquire(blocking=False):
            login_cancel.clear()
            threading.Thread(target=login, args=(name,), daemon=True).start()
    else:
        todo.put(("ui_start", settings) if name == "start" else ("ui_stop",))


def script_description():
    return ("Live ke TikTok dari OBS. Tambahkan dock lewat Docks > Custom Browser Docks, "
            "beri nama \"TikTok LIVE\" dan tempel URL di bawah. TikTok Studio Rust harus tertutup.")


def script_defaults(settings):
    # a default is shown in the box but never saved into the scene collection
    obs.obs_data_set_default_string(settings, "dock_url",
                                    f"http://127.0.0.1:{panel.PORT}/#{panel.load_token()}")


def script_properties():
    props = obs.obs_properties_create()
    obs.obs_properties_add_path(props, "app_dir", "Folder TikTok Studio Rust (kosong = otomatis)",
                                obs.OBS_PATH_DIRECTORY, None, None)
    obs.obs_properties_add_text(props, "dock_url", "URL dock (salin)", obs.OBS_TEXT_DEFAULT)
    obs.obs_properties_add_text(props, "title", "Judul bawaan", obs.OBS_TEXT_DEFAULT)
    return props


def script_update(settings):
    state["title"] = obs.obs_data_get_string(settings, "title")
    folder = obs.obs_data_get_string(settings, "app_dir")
    if folder != state["app_dir"]:
        state["app_dir"] = folder
        tiktok_core.set_app_dir(folder)
        if state["loaded"]:
            threading.Thread(target=check_account, daemon=True).start()


def script_load(settings):
    script_update(settings)
    state["loaded"] = True
    obs.obs_frontend_add_event_callback(on_event)
    obs.timer_add(tick, 500)
    try:
        state["server"], _url = panel.serve(ui, on_action)
    except OSError as e:
        obs.script_log(obs.LOG_WARNING, f"Panel TikTok tidak bisa dibuka: {e}")
    threading.Thread(target=check_account, daemon=True).start()


def script_unload():
    login_cancel.set()
    live.end()  # closing OBS must not leave a LIVE room open
    if state["server"] is not None:
        state["server"].shutdown()
        state["server"].server_close()
