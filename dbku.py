"""dbku — database key-value persisten mungil (L145).

Penyimpanan append-only log (AOF): setiap mutasi ditulis sebagai satu
baris JSON dan di-fsync sebelum diakui ke klien. Indeks di memori
dibangun ulang dengan memutar ulang log saat start. Snapshot berkala
menulis ulang seluruh isi ke berkas snapshot (format sama) lalu
memotong log. Kedaluwarsa (EXPIRE) disimpan sebagai stempel waktu
absolut dan ditegakkan saat baca maupun saat pemulihan.

Protokol teks via socket, satu perintah per baris:
  SET kunci nilai        -> OK
  GET kunci              -> nilai | (nihil)
  DEL kunci              -> 1 | 0
  EXPIRE kunci detik     -> 1 | 0
  TTL kunci              -> detik tersisa | -1 (tanpa TTL) | -2 (nihil)
  PING                   -> PONG
"""
import json
import os
import socketserver
import sys
import threading
import time
from pathlib import Path


class MesinKV:
    def __init__(self, direktori: Path):
        self.dir = direktori
        self.dir.mkdir(parents=True, exist_ok=True)
        self.berkas_log = self.dir / "dbku.aof"
        self.berkas_snapshot = self.dir / "dbku.snapshot"
        self.data: dict[str, tuple[str, float | None]] = {}
        self.kunci = threading.RLock()  # RLock: snapshot() dipanggil dari jalankan()
        self._pulihkan()
        self._log = open(self.berkas_log, "a", encoding="utf-8")

    # ---------- persistensi ----------
    def _pulihkan(self):
        for berkas in (self.berkas_snapshot, self.berkas_log):
            if berkas.exists():
                for baris in berkas.read_text(encoding="utf-8").splitlines():
                    if baris.strip():
                        self._terapkan(json.loads(baris), tulis=False)
        self._buang_kedaluwarsa()

    def _terapkan(self, rek: dict, tulis: bool = True):
        op = rek["op"]
        if op == "SET":
            self.data[rek["k"]] = (rek["v"], rek.get("exp"))
        elif op == "DEL":
            self.data.pop(rek["k"], None)
        if tulis:
            self._log.write(json.dumps(rek) + "\n")
            self._log.flush()
            os.fsync(self._log.fileno())

    def _buang_kedaluwarsa(self):
        kini = time.time()
        mati = [k for k, (_, exp) in self.data.items()
                if exp is not None and exp <= kini]
        for k in mati:
            del self.data[k]

    def snapshot(self):
        """Tulis ulang isi hidup ke berkas snapshot, lalu potong log."""
        with self.kunci:
            self._buang_kedaluwarsa()
            tmp = self.berkas_snapshot.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                for k, (v, exp) in self.data.items():
                    f.write(json.dumps(
                        {"op": "SET", "k": k, "v": v, "exp": exp}) + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.berkas_snapshot)
            self._log.close()
            self.berkas_log.write_text("", encoding="utf-8")
            self._log = open(self.berkas_log, "a", encoding="utf-8")
        return len(self.data)

    # ---------- perintah ----------
    def jalankan(self, bagian: list[str]) -> str:
        if not bagian:
            return "GALAT perintah kosong"
        perintah = bagian[0].upper()
        with self.kunci:
            self._buang_kedaluwarsa()
            if perintah == "PING":
                return "PONG"
            if perintah == "SET" and len(bagian) == 3:
                _, k, v = bagian
                exp = self.data.get(k, (None, None))[1]
                self._terapkan({"op": "SET", "k": k, "v": v, "exp": exp})
                return "OK"
            if perintah == "GET" and len(bagian) == 2:
                entri = self.data.get(bagian[1])
                return entri[0] if entri else "(nihil)"
            if perintah == "DEL" and len(bagian) == 2:
                ada = bagian[1] in self.data
                if ada:
                    self._terapkan({"op": "DEL", "k": bagian[1]})
                return "1" if ada else "0"
            if perintah == "EXPIRE" and len(bagian) == 3:
                k = bagian[1]
                if k not in self.data:
                    return "0"
                exp = time.time() + float(bagian[2])
                self._terapkan({"op": "SET", "k": k,
                                "v": self.data[k][0], "exp": exp})
                return "1"
            if perintah == "TTL" and len(bagian) == 2:
                entri = self.data.get(bagian[1])
                if entri is None:
                    return "-2"
                if entri[1] is None:
                    return "-1"
                return str(max(0, int(entri[1] - time.time())))
            if perintah == "SNAPSHOT":
                return f"OK {self.snapshot()} kunci"
            return "GALAT perintah tidak dikenal / argumen salah"


def buat_server(direktori: Path, port: int):
    mesin = MesinKV(direktori)

    class Penangan(socketserver.StreamRequestHandler):
        def handle(self):
            for baris in self.rfile:
                teks = baris.decode("utf-8").strip()
                if not teks:
                    continue
                jawaban = mesin.jalankan(teks.split(" "))
                self.wfile.write((jawaban + "\n").encode())
                self.wfile.flush()

    class ServerDBku(socketserver.ThreadingTCPServer):
        allow_reuse_address = True  # restart cepat setelah kill -9
        daemon_threads = True

    return ServerDBku(("127.0.0.1", port), Penangan)


if __name__ == "__main__":
    direktori = Path(sys.argv[1] if len(sys.argv) > 1 else "data-dbku")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 16390
    buat_server(direktori, port).serve_forever()
