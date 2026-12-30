# Panel Layanan

Panel web lokal untuk melihat dan mengendalikan service **systemd `--user`** buatan sendiri lewat satu klik. Dibuat dengan Python standard library, tanpa dependensi tambahan, dan hanya listen di `127.0.0.1`.

## Fitur

- Menampilkan seluruh unit `.service` dan `.timer` di `~/.config/systemd/user/`.
- Tombol **Aktifkan** menjalankan `systemctl --user enable --now` — start sekaligus memasang autostart. Untuk unit `static` yang tidak mendukung `enable`, tombol hanya menjalankan `start`.
- Tombol **Hentikan** menjalankan `systemctl --user stop` tanpa melepas autostart.
- Switch **Autostart** menjalankan `enable` / `disable`.
- Filter status: **Semua**, **Aktif**, **Berhenti**, **Autostart**, plus pencarian nama/deskripsi.
- Ringkasan jumlah unit, unit aktif, dan autostart.
- Auto-refresh setiap 15 detik dan setiap tab kembali aktif.
- Mode **gelap** dan **terang** dengan tombol di header; default gelap dan pilihan disimpan di `localStorage` (`panel-theme`).
- Unit `static` ditandai **Tanpa autostart**.
- Service panel tidak menampilkan dirinya sendiri di daftar agar tidak bisa mematikan dirinya lewat UI.
- Kategori service sistem (`/etc/systemd/system/`) sudah dihapus — panel fokus ke unit `--user` tanpa perlu sudo.

## Menjalankan manual

```bash
python3 server.py --host 127.0.0.1 --port 8790
```

Buka http://127.0.0.1:8790 (port default `8790`, host default `127.0.0.1`).

## Instal sebagai service user systemd

```bash
mkdir -p ~/.config/systemd/user
cp service-panel.service ~/.config/systemd/user/service-panel.service
systemctl --user daemon-reload
systemctl --user enable --now service-panel.service
```

Unit memakai `%h` sehingga mengikuti direktori home pengguna. Path default mengasumsikan project berada di `~/Documents/projects/web/service-panel`; sesuaikan `WorkingDirectory` dan `ExecStart` bila lokasi project berbeda.

Cek status:

```bash
systemctl --user status service-panel.service
```

## API

### `GET /api/services`

Mengembalikan daftar unit `--user` beserta statusnya.

```json
{
  "services": [
    {
      "name": "markas.service",
      "scope": "user",
      "type": "service",
      "description": "Markas — album situs pribadi lokal",
      "active": true,
      "active_state": "active",
      "sub_state": "running",
      "enabled": true,
      "unit_file_state": "enabled",
      "enableable": true,
      "load_state": "loaded"
    }
  ],
  "updated_at": "2026-12-31T00:00:00+07:00"
}
```

### `POST /api/action`

Body JSON:

```json
{"scope": "user", "name": "markas.service", "action": "up"}
```

Aksi yang didukung:

| Aksi | Efek |
|---|---|
| `up` | `enable --now` jika unit bisa di-enable dan belum enabled; selain itu `start` |
| `down` | `stop` |
| `start` | `start` |
| `stop` | `stop` |
| `enable` | `enable` |
| `disable` | `disable` |

Hanya nama unit yang terdeteksi di `~/.config/systemd/user/` yang diterima; nama dengan karakter aneh atau path traversal ditolak. `Content-Type` wajib `application/json`.

## Struktur

```
server.py              Backend HTTP + wrapper systemctl --user
static/index.html      Halaman panel
static/style.css       Gaya antarmuka
static/app.js          Logika UI
static/favicon.svg     Ikon website (Rack Mint)
service-panel.service  Unit systemd user
tests/test_server.py   Unit test
```

## Tes

```bash
python3 -m unittest discover -s tests -v
```

## Catatan

- Panel ini hanya mengelola service `--user`, jadi tidak membutuhkan `sudo`.
- Jika favicon belum berubah setelah update, lakukan hard refresh atau buka tab baru.
