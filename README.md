# Panel Layanan

Panel web lokal untuk melihat dan mengendalikan service systemd buatan sendiri lewat satu klik. Dibuat dengan Python standard library tanpa dependensi tambahan.

## Fitur

- Menampilkan unit `--user` di `~/.config/systemd/user/` dan unit sistem custom di `/etc/systemd/system/`.
- Tombol **Aktifkan** menjalankan `systemctl --user enable --now` untuk start + autostart sekaligus.
- Tombol **Hentikan** menjalankan `systemctl --user stop`.
- Switch **Autostart** menjalankan `enable` / `disable`.
- Filter status (Semua, Aktif, Berhenti, Autostart) dan pencarian nama/deskripsi.
- Ringkasan total unit, unit aktif, dan autostart.
- Auto-refresh 15 detik.
- Unit sistem hanya bisa diubah jika `sudo` tanpa password tersedia; selain itu tampil read-only.
- Service panel tidak menampilkan dirinya sendiri di daftar.

## Menjalankan

```bash
python3 server.py --host 127.0.0.1 --port 8790
```

Buka http://127.0.0.1:8790.

## Instal sebagai service user systemd

```bash
mkdir -p ~/.config/systemd/user
cp service-panel.service ~/.config/systemd/user/service-panel.service
systemctl --user daemon-reload
systemctl --user enable --now service-panel.service
```

Pastikan path di unit sesuai dengan lokasi project (default: `~/Documents/projects/web/service-panel`). Unit memakai `%h` sehingga mengikuti direktori home pengguna.

## API

- `GET /api/services` — daftar unit, status, dan apakah aksi sistem tersedia.
- `POST /api/action` — body JSON `{"scope":"user","name":"foo.service","action":"up"}`.
  - `action`: `up` (start + enable jika bisa), `down` (stop), `start`, `stop`, `enable`, `disable`.
  - Hanya unit yang terdeteksi sebagai unit buatan pengguna yang diterima.

## Struktur

```
server.py              Backend HTTP + systemctl wrapper
static/index.html      Halaman panel
static/style.css       Gaya antarmuka
static/app.js          Logika UI
static/favicon.svg     Ikon website (Rack Mint)
icon-mockups/          Eksplorasi ikon awal
service-panel.service  Unit systemd user
tests/test_server.py   Unit test
```

## Tes

```bash
python3 -m unittest discover -s tests -v
```
