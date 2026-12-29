#!/usr/bin/env python3
"""Pasang skrip TikTok LIVE ke OBS. Dipanggil install.sh / install.bat; OBS harus tertutup.

Terima kasih besar untuk jiwandev, pembuat TikTok Studio Rust:
https://github.com/wans-studio/tiktok-studio-rust---by-jiwandev

    python pasang.py         # pasang
    python pasang.py --tes   # uji di folder sementara, OBS asli tidak disentuh
"""
import glob
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import uuid
import zipfile
from pathlib import Path

import panel

FILES = ("tiktok_obs.py", "tiktok_core.py", "panel.py", "qrcode_png.py", "dock.html", "host.js", "README.md")
SOURCE = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
HOME = Path.home()
DEST = (Path(os.environ.get("LOCALAPPDATA", HOME)) / "tiktok-live-obs" if WINDOWS
        else HOME / ".local/share/tiktok-obs")
OBS_DIR = Path(os.environ["APPDATA"]) / "obs-studio" if WINDOWS else HOME / ".config/obs-studio"

APP_EXE = "TikTok-Studio-Rust-by-jiwandev.exe"
APP_DIR = (Path(os.environ.get("LOCALAPPDATA", HOME)) / "TikTok Studio Rust" if WINDOWS
           else HOME / ".local/share/tiktok-studio-rust/app")
STUDIO_PAGE = "https://www.tiktok.com/studio/download"
RELEASE = "https://api.github.com/repos/wans-studio/tiktok-studio-rust---by-jiwandev/releases/latest"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "tiktok-live-obs"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return response.read()


def install_app(dest, get=fetch):
    """Jiwandev's own portable release, refused unless it matches the published checksum."""
    assets = {a["name"]: a["browser_download_url"] for a in json.loads(get(RELEASE))["assets"]}
    name = next(n for n in assets if n.endswith("-Portable.zip"))
    sums = get(assets["SHA256SUMS.txt"]).decode("utf-8-sig").splitlines()
    want = next((line.split()[0].lower() for line in sums if line.strip().endswith(name)), "")
    data = get(assets[name])
    if hashlib.sha256(data).hexdigest() != want:
        raise RuntimeError(f"Checksum {name} tidak cocok, unduhan dibuang.")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():  # the release zip uses Windows separators
                info.filename = info.filename.replace("\\", "/")
                z.extract(info, tmp)
        exe = next(Path(tmp).rglob(APP_EXE))
        shutil.copytree(exe.parent, dest, dirs_exist_ok=True)


def copy_engine(app):
    """Windows: take the engine from the official TikTok LIVE Studio; no window of jiwandev's app."""
    script = app / "bridge" / "stage_runtime.ps1"
    result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                             str(script), "-ProjectRoot", str(app)])
    if result.returncode == 0 and (app / ".runtime" / "TikTok LIVE Studio.exe").is_file():
        return print("Engine TikTok siap.")
    print("\n! Engine belum bisa disalin. Pasang TikTok LIVE Studio resmi dari halaman yang terbuka,")
    print("  lalu jalankan 'Pasang TikTok LIVE OBS' lagi dari Start Menu.")
    os.startfile(STUDIO_PAGE)


def setup_app():
    """Get TikTok Studio Rust and let it download TikTok's engine from TikTok."""
    import tiktok_core
    try:
        return tiktok_core.app_dir()
    except RuntimeError:
        pass
    found = next((Path(d) for d in tiktok_core._usual_dirs() if Path(d, APP_EXE).is_file()), None)
    if found is None:
        if input("\nUnduh TikTok Studio Rust by jiwandev (sekitar 22 MB) dari GitHub-nya? [Y/n] ").lower() == "n":
            return print("Dilewati. Pilih foldernya nanti di OBS: Tools > Scripts.")
        install_app(APP_DIR)
        found = APP_DIR
    if WINDOWS:
        return copy_engine(found)
    print("\nDi jendela yang terbuka: klik Download engine, tunggu selesai, lalu TUTUP aplikasinya.")
    env, command = dict(os.environ), [str(found / APP_EXE)]
    if not WINDOWS:
        env["WINEPREFIX"] = str(found.parent / "prefix")
        command.insert(0, "wine")
    subprocess.run(command, cwd=found, env=env)
    try:
        tiktok_core.app_dir()
    except RuntimeError as error:
        print(f"! {error} Jalankan installer ini lagi untuk mengulang.")


def backup(path):
    keep = path.with_name(path.name + ".bak-tiktok")
    if not keep.exists():
        shutil.copy2(path, keep)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def ini_get(text, section, key):
    current = None
    for line in text.splitlines():
        if line.startswith("["):
            current = line.strip()[1:-1]
        elif current == section and line.startswith(key + "="):
            return line[len(key) + 1:]
    return ""


def ini_set(text, section, key, value):
    """Change one key of an OBS ini and leave every other line as it was."""
    lines = text.splitlines()
    head = f"[{section}]"
    if head not in lines:
        lines += ["", head, f"{key}={value}"]
    else:
        start = lines.index(head) + 1
        end = next((i for i in range(start, len(lines)) if lines[i].startswith("[")), len(lines))
        at = next((i for i in range(start, end) if lines[i].startswith(key + "=")), None)
        if at is None:
            lines.insert(start, f"{key}={value}")
        else:
            lines[at] = f"{key}={value}"
    return "\n".join(lines) + "\n"


def copy_files(dest):
    dest.mkdir(parents=True, exist_ok=True)
    if dest.resolve() != SOURCE:
        for name in FILES:
            shutil.copy2(SOURCE / name, dest / name)


def add_script(obs_dir, script):
    """Register the script in every scene collection."""
    scenes = [Path(p) for p in glob.glob(str(obs_dir / "basic/scenes/*.json"))]
    for path in scenes:
        data = json.loads(read(path))
        tools = data.setdefault("modules", {}).setdefault("scripts-tool", [])
        old = next((t for t in tools if Path(t.get("path", "")).name == "tiktok_obs.py"), None)
        if old is None:
            tools.append({"path": script.as_posix(), "settings": {}})
        else:
            old["path"] = script.as_posix()
        backup(path)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return len(scenes)


def add_dock(obs_dir, url, python_dir=""):
    path = obs_dir / "user.ini"
    text = read(path)
    docks = json.loads(ini_get(text, "BasicWindow", "ExtraBrowserDocks") or "[]")
    mine = next((d for d in docks if d.get("title") == "TikTok LIVE"), None)
    if mine is None:
        docks.append({"title": "TikTok LIVE", "url": url, "uuid": uuid.uuid4().hex})
    else:
        mine["url"] = url
    text = ini_set(text, "BasicWindow", "ExtraBrowserDocks", json.dumps(docks))
    if python_dir:  # Windows: OBS needs to be told where Python is
        text = ini_set(text, "Python", "Path64bit", Path(python_dir).as_posix())
    backup(path)
    path.write_text(text, encoding="utf-8")


def wayland_launcher():
    """OBS browser docks need XWayland."""
    name = "com.obsproject.Studio.desktop"
    mine = HOME / ".local/share/applications" / name
    source = mine if mine.exists() else Path("/usr/share/applications") / name
    if not source.exists():
        print("! Menu OBS tidak ditemukan. Jalankan OBS dengan: env QT_QPA_PLATFORM=xcb obs")
        return
    text = source.read_text(encoding="utf-8")
    if "QT_QPA_PLATFORM=xcb" in text:
        return
    mine.parent.mkdir(parents=True, exist_ok=True)
    if mine.exists():
        backup(mine)
    mine.write_text(text.replace("\nExec=", "\nExec=env QT_QPA_PLATFORM=xcb "), encoding="utf-8")


def obs_running():
    if WINDOWS:
        return b"obs64.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq obs64.exe", "/NH"],
                                              capture_output=True).stdout
    return subprocess.run(["pgrep", "-x", "obs"], capture_output=True).returncode == 0


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        obs_dir, dest = Path(tmp, "obs"), Path(tmp, "dest")
        (obs_dir / "basic/scenes").mkdir(parents=True)
        (obs_dir / "user.ini").write_text(
            '[General]\nName=x\n\n[BasicWindow]\ngeometry=AbC=\n'
            'ExtraBrowserDocks=[{"title": "Lain", "url": "u", "uuid": "1"}]\n', encoding="utf-8-sig")
        scene = obs_dir / "basic/scenes/A.json"
        scene.write_text(json.dumps({"sources": [1], "modules": {"scripts-tool": [
            {"path": "/lama/tiktok_obs.py", "settings": {"title": "T"}}]}}), encoding="utf-8")
        copy_files(dest)
        for _ in range(2):  # a second run must not add duplicates
            assert add_script(obs_dir, dest / "tiktok_obs.py") == 1
            add_dock(obs_dir, "http://127.0.0.1:1/#t", r"C:\Py\Python312")
        data = json.loads(scene.read_text(encoding="utf-8"))
        assert data["sources"] == [1]
        assert data["modules"]["scripts-tool"] == [
            {"path": (dest / "tiktok_obs.py").as_posix(), "settings": {"title": "T"}}]
        text = read(obs_dir / "user.ini")
        assert "geometry=AbC=" in text and "Name=x" in text
        assert [d["title"] for d in json.loads(ini_get(text, "BasicWindow", "ExtraBrowserDocks"))] \
            == ["Lain", "TikTok LIVE"]
        assert ini_get(text, "Python", "Path64bit")
        assert all((dest / name).is_file() for name in FILES)
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as z:
            z.writestr("App-v1/" + APP_EXE, "exe")
            z.writestr("App-v1\\bridge\\app\\bridge.js", "js")
        data, zip_name = packed.getvalue(), "x-v1-Portable.zip"
        release = {"assets": [{"name": n, "browser_download_url": n} for n in (zip_name, "SHA256SUMS.txt")]}
        files = {RELEASE: json.dumps(release).encode(), zip_name: data,
                 "SHA256SUMS.txt": f"{hashlib.sha256(data).hexdigest()} *{zip_name}\n".encode()}
        install_app(Path(tmp, "app"), files.__getitem__)
        assert Path(tmp, "app", APP_EXE).read_text() == "exe"
        assert Path(tmp, "app/bridge/app/bridge.js").read_text() == "js"
        files["SHA256SUMS.txt"] = f"{'0' * 64} *{zip_name}\n".encode()
        try:
            install_app(Path(tmp, "app2"), files.__getitem__)
            raise AssertionError("checksum salah diterima")
        except RuntimeError:
            assert not Path(tmp, "app2").exists()
    print("tes pasang: LULUS")


def main():
    if "--tes" in sys.argv:
        return self_test()
    if WINDOWS and (sys.version_info[:2] > (3, 12) or sys.maxsize < 2 ** 32):
        sys.exit("OBS butuh Python 3.12 64-bit. Jalankan lewat install.bat.")
    if not (OBS_DIR / "user.ini").is_file() or not glob.glob(str(OBS_DIR / "basic/scenes/*.json")):
        sys.exit("Setelan OBS belum ada. Buka OBS sekali, tutup, lalu jalankan installer lagi.")
    if obs_running():
        sys.exit("Tutup OBS dulu, lalu jalankan installer lagi.")
    copy_files(DEST)
    count = add_script(OBS_DIR, DEST / "tiktok_obs.py")
    add_dock(OBS_DIR, f"http://127.0.0.1:{panel.PORT}/#{panel.load_token()}",
             sys.base_prefix if WINDOWS else "")
    if not WINDOWS and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        wayland_launcher()
    print(f"\nTerpasang di {DEST} ({count} scene collection). Buka OBS, panel 'TikTok LIVE' sudah ada.")
    try:
        setup_app()
    except (OSError, RuntimeError, StopIteration) as error:
        print(f"! TikTok Studio Rust belum terpasang: {error}")
    print("\nTerima kasih besar untuk jiwandev, pembuat TikTok Studio Rust:")
    print("https://github.com/wans-studio/tiktok-studio-rust---by-jiwandev")


if __name__ == "__main__":
    main()
