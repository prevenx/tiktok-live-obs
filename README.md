# TikTok LIVE untuk OBS (Windows dan Linux)

> ## Shoutout besar untuk jiwandev
> Semua ini bisa ada karena **[TikTok Studio Rust by jiwandev](https://github.com/wans-studio/tiktok-studio-rust---by-jiwandev)**. Engine dan login yang dipakai skrip ini adalah hasil karyanya. Terima kasih banyak, jiwandev!

Panel di dalam OBS untuk live ke TikTok: akun dan login QR, judul, pilihan game, 18+, tombol mulai dan akhiri, status LIVE, chat, gift, penonton, like dan diamond.

Skrip ini **meminjam engine dan sesi login TikTok Studio Rust (by jiwandev)**. Aplikasi itu tidak disalin ke repo ini; installer mengunduhnya otomatis dari GitHub jiwandev kalau belum ada.

## Yang dibutuhkan

- **TikTok Studio Rust** sudah terpasang dan engine-nya sudah diunduh (buka minimal sekali, klik Download engine). Saat live dari OBS, aplikasinya harus **tertutup**.
- **OBS Studio** dengan dukungan Browser dock (dibuat dan dicoba di OBS 33).
- **Python**
  - Windows: **Python 3.12 (64-bit)**. Python 3.13 ke atas tidak bisa dimuat OBS.
  - Linux: Python bawaan sistem.

## Pasang otomatis

Unduh zip sesuai sistemmu dari [Releases](https://github.com/prevenx/tiktok-live-obs/releases/latest). OBS harus sudah pernah dibuka sekali, lalu **ditutup**.

### Linux

Satu perintah (unduh, ekstrak, pasang):

```bash
curl -fL https://github.com/prevenx/tiktok-live-obs/releases/latest/download/tiktok-live-obs-linux.zip -o /tmp/tiktok-live-obs.zip && python3 -m zipfile -e /tmp/tiktok-live-obs.zip ~/tiktok-live-obs-installer && sh ~/tiktok-live-obs-installer/install.sh
```

Kalau TikTok Studio Rust belum ada, installer menawarkan mengunduhnya lalu membukanya; klik **Download engine** (engine diambil dari server TikTok) lalu tutup.

Butuh `wine`, `obs-studio` dan `obs-studio-browser`. Installer memberi tahu kalau ada yang kurang.

### Windows (setup.exe, uji coba)

[Unduh tiktok-live-obs-setup.exe](https://github.com/prevenx/tiktok-live-obs/releases/tag/v1.2), dobel klik, lalu ikuti wizard. Engine disalin dari **TikTok LIVE Studio resmi** yang terpasang; kalau belum ada, halaman unduhnya dibuka otomatis dan jalankan lagi **Pasang TikTok LIVE OBS** dari Start Menu. Belum diuji di Windows asli, dan exe-nya tanpa tanda tangan digital (SmartScreen: **More info > Run anyway**).

### Windows (zip)

1. Unduh `tiktok-live-obs-windows.zip`, klik kanan > **Extract All**.
2. Dobel klik **install.bat**. Kalau Python 3.12 belum ada, ia memasangnya lewat winget. Kalau Windows menampilkan peringatan SmartScreen: **More info > Run anyway**.
3. Kalau TikTok Studio Rust belum ada, installer menawarkan mengunduhnya lalu membukanya: klik **Download engine**, tunggu, lalu tutup.
4. Buka OBS. Panel **TikTok LIVE** sudah ada.

Kalau TikTok Studio Rust tidak ketemu otomatis: **Tools > Scripts**, pilih foldernya.

## Pasang manual (kalau installer gagal)

### Windows

1. Klik **Code > Download ZIP**, lalu ekstrak ke folder yang tidak akan dipindah, misalnya `C:\tiktok-live-obs`.
2. Pasang Python 3.12 64-bit dari python.org.
3. Di OBS: **Tools > Scripts > Python Settings**, pilih folder Python 3.12 (biasanya `C:\Users\NAMA\AppData\Local\Programs\Python\Python312`).
4. Tab **Scripts**, klik **+**, pilih `tiktok_obs.py`.
5. **Folder TikTok Studio Rust**: pilih folder yang berisi `TikTok-Studio-Rust-by-jiwandev.exe`. Boleh dikosongkan, skrip akan mencarinya di tempat yang umum.
6. Salin **URL dock**, lalu buka **Docks > Custom Browser Docks**. Nama: `TikTok LIVE`, URL: tempel. Klik **Apply**.

### Linux

1. Butuh `wine` dan OBS dengan browser (Arch/CachyOS: paket `obs-studio-browser`).
2. TikTok Studio Rust berjalan lewat Wine. Lokasi otomatis: `~/.local/share/tiktok-studio-rust/app`, dengan prefix Wine di folder `prefix` di sebelahnya. Lokasi lain bisa dipilih di pengaturan skrip.
3. Di Wayland, jalankan OBS dengan `QT_QPA_PLATFORM=xcb obs` supaya dock browser muncul.
4. Tambahkan skrip dan dock seperti langkah 4 sampai 6 di Windows.

## Setelan video yang disarankan

- **Video**: 1080x1920 (vertikal), 30 atau 60 FPS
- **Output**: encoder H.264 kartu grafis (NVENC, AMF, QSV atau VAAPI), CBR 6000 kbps, keyframe 2 detik
- **Audio**: AAC 160 kbps, 48 kHz

## Cara pakai

1. Lihat nama akun di panel. Kalau belum login, klik **Login dengan QR** dan scan lewat aplikasi TikTok di HP. QR berganti sendiri kira-kira tiap menit.
2. Isi judul, pilih game, centang 18+ bila perlu.
3. Klik **Mulai LIVE** dua kali. Kotak merah **LIVE** beserta durasi berarti siaran berjalan.
4. **Akhiri LIVE** juga diklik dua kali. Menutup OBS ikut mengakhiri LIVE.

**Ganti akun** mengeluarkan akun lama, juga di TikTok Studio Rust.

## Kalau ada masalah

| Tulisan di panel | Artinya |
| --- | --- |
| Folder ... belum ketemu | Pilih folder aplikasi di Tools > Scripts, lalu klik **Cek** |
| Engine TikTok tidak ada | Buka TikTok Studio Rust, unduh engine, tutup |
| Tutup TikTok Studio dulu | Aplikasinya masih terbuka |
| Panel kosong atau tidak muncul | Cek log: Help > Log Files. Pastikan Python 3.12 (Windows) |

## Penting

- Ini **tidak resmi**. TikTok bisa membatasi akun; risikonya ditanggung pemakai.
- Jangan bagikan folder `.userdata` milik TikTok Studio Rust (berisi sesi login) atau URL dock.
- Memperbarui TikTok Studio Rust bisa membuat skrip ini berhenti bekerja.
- **Status uji**: Linux sudah dicoba dengan LIVE sungguhan. **Windows belum dicoba di komputer Windows sungguhan.**
- Kredit: [jiwandev](https://github.com/wans-studio/tiktok-studio-rust---by-jiwandev), pembuat TikTok Studio Rust.
