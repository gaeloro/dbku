<!-- Draf README repo untuk proyek L145 (dbku) — PERSIAPAN L151.
     Sumber: exercises/L145 (dbku/dbku.py, test_dbku.py). -->

# dbku — Database Key-Value Persisten Mungil

Satu kalimat: dbku adalah server key-value bergaya Redis awal —
protokol teks via socket, Python stdlib murni — yang menyimpan data
dengan append-only log dan snapshot, dan terbukti datanya kembali
utuh setelah proses dibunuh paksa.

## Cara menjalankan

```sh
# jalankan server (direktori data, port bawaan 16390)
python3 dbku/dbku.py data-dbku 16390

# verifikasi: 1.000 kunci -> kill -9 -> nyalakan lagi -> semua kembali
python3 test_dbku.py
```

Lalu dari klien TCP mana pun (mis. `nc 127.0.0.1 16390`), satu
perintah per baris:

```
SET halo dunia     -> OK
GET halo           -> dunia
EXPIRE halo 60     -> 1
TTL halo           -> 59
SNAPSHOT           -> OK 1 kunci
DEL halo           -> 1
```

## Fitur

- **Append-only log (AOF)**: setiap mutasi ditulis sebagai satu
  baris JSON dan di-`fsync` *sebelum* diakui ke klien — yang sudah
  dijawab OK pasti selamat dari crash.
- **Pemulihan gabungan**: saat start, indeks di memori dibangun
  ulang dengan memutar snapshot + log (DEL tetap dihormati).
- **Snapshot atomik**: `SNAPSHOT` menulis ke berkas sementara,
  `fsync`, lalu `os.replace` — tidak ada snapshot setengah jadi —
  dan memotong log.
- **Kedaluwarsa**: `EXPIRE` menyimpan stempel absolut; ditegakkan
  saat baca, saat snapshot, dan saat pemulihan.
- **Perintah**: `SET`, `GET`, `DEL`, `EXPIRE`, `TTL`, `PING`,
  `SNAPSHOT`.

## Demo / kode

- Demo: jalankan `test_dbku.py` dan saksikan uji bunuh-paksa
  (`kill -9`) serta pemulihannya.
- Kode: <tautan repo GitHub — placeholder, isi setelah repo dibuat>

## Catatan pengerjaan

Dua bug nyata ditemukan test dan diperbaiki: restart menabrak
TIME_WAIT (perlu `allow_reuse_address`) dan deadlock snapshot
(`Lock` → `RLock`, karena snapshot dipanggil dari dalam pemegang
kunci).
