# NOVOKOS — Realtime SMS Receiver

Web UI + lokal API realtime buat nerima SMS/OTP dari nomor kosong publik (sumber: [receive-sms.io](https://receive-sms.io)). Tanpa registrasi, tanpa API key, **1 file Python stdlib, nol dependensi**.

![NOVOKOS](https://img.shields.io/badge/python-3.9%2B-blue) ![license](https://img.shields.io/badge/license-MIT-green)

## Fitur

- **Realtime** — update via Server-Sent Events (SSE), push tiap 2 detik, tanpa refresh manual.
- **Semua negara** — dropdown 60+ negara, ganti negara langsung ganti daftar nomor.
- **Auto-highlight** — pesan baru glow + toast notifikasi "SMS baru · kode NNNNNN".
- **Klik copy** — tombol hijau "Kode: NNNNNN" langsung copy ke clipboard.
- **Deteksi OTP** — regex ambil 4–8 digit otomatis.
- **Lokal saja** — bind ke `127.0.0.1`, nol data keluar selain fetch ke receive-sms.io.

## Quick start

```bash
git clone <repo-url>
cd novokos
python3 nokos.py --port 8787
```

Buka `http://127.0.0.1:8787` — pilih negara di dropdown, klik nomor di kiri, inbox tampil realtime.

## API

| Endpoint | Keterangan |
|---|---|
| `GET /` | Web UI |
| `GET /numbers?country=indonesia` | Daftar nomor aktif suatu negara |
| `GET /countries` | Daftar semua negara tersedia |
| `GET /inbox?number=628xxx&country=indonesia` | Inbox + pesan (JSON) |
| `GET /stream?number=628xxx&country=indonesia` | SSE stream realtime |

Contoh ambil kode terbaru dari script:

```python
import urllib.request, json

def latest_code(number, country="indonesia"):
    url = f"http://127.0.0.1:8787/inbox?number={number}&country={country}"
    data = json.load(urllib.request.urlopen(url))
    return data["messages"][0]["message"] if data["messages"] else None

print(latest_code("6281247337073"))
```

## Struktur

```
nokos.py   ← satu file: scraper + handler HTTP + UI (embed)
```

- `fetch()` — HTTP GET + cache TTL 3s + retry baca chunk.
- `list_numbers()` / `list_countries()` / `inbox()` — parser HTML receive-sms.io.
- `H` — handler: JSON endpoints + UI + SSE `/stream`.
- `UI` — HTML/CSS/JS inline (tanpa build step).

## Catatan

- Nomor bersifat **publik & shared** — dipakai bareng orang lain, bisa kena "number already used".
- Kalau kode tidak masuk 2–3 menit, ganti nomor lain dari daftar.
- Jangan pakai buat akun utama/sensitif (bank, WhatsApp/Google utama).
- Slug negara: `usa`, `uk`, `indonesia`, `vietnam`, `southkorea`, dst.
- Sumber data pihak ketiga; bisa berubah kapan saja.

## Lisensi

MIT
