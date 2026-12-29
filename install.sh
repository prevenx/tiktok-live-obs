#!/bin/sh
# Installer Linux. Terima kasih besar untuk jiwandev, pembuat TikTok Studio Rust.
set -e
cd "$(dirname "$0")"
kurang=""
for c in python3 obs wine; do command -v "$c" >/dev/null 2>&1 || kurang="$kurang $c"; done
if [ -n "$kurang" ]; then
    echo "Belum terpasang:$kurang"
    echo "Arch/CachyOS: sudo pacman -S obs-studio obs-studio-browser wine python"
    exit 1
fi
[ -n "$(find /usr/lib /usr/lib64 -maxdepth 4 -name obs-browser.so 2>/dev/null)" ] ||
    echo "! Plugin browser OBS tidak terdeteksi. Arch/CachyOS: sudo pacman -S obs-studio-browser"
exec python3 pasang.py
