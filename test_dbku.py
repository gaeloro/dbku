"""Verifikasi L145 — dbku: tulis 1.000 kunci, kill -9, nyalakan lagi,
semua data yang diakui harus kembali; EXPIRE/TTL bekerja sesuai waktu.
"""
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DIR = Path(__file__).parent
PORT = 16390


class Klien:
    def __init__(self):
        self.s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
        self.f = self.s.makefile("r", encoding="utf-8")

    def perintah(self, teks: str) -> str:
        self.s.sendall((teks + "\n").encode())
        return self.f.readline().strip()

    def tutup(self):
        self.s.close()


def tunggu_server(detik=20):
    for _ in range(detik * 4):
        try:
            k = Klien()
            if k.perintah("PING") == "PONG":
                return k
            k.tutup()
        except OSError:
            time.sleep(0.25)
    raise RuntimeError("server tidak kunjung siap")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="dbku-uji-"))
    data = tmp / "data"
    proc = subprocess.Popen(
        [sys.executable, str(DIR / "dbku" / "dbku.py"), str(data), str(PORT)])
    try:
        k = tunggu_server()
        # Tulis 1.000 kunci
        for i in range(1000):
            assert k.perintah(f"SET kunci-{i} nilai-{i}") == "OK", i
        # Kedaluwarsa: kunci berumur 1 detik + kunci abadi
        assert k.perintah("SET sementara cepat") == "OK"
        assert k.perintah("EXPIRE sementara 1") == "1"
        assert k.perintah("TTL sementara") in ("0", "1")
        assert k.perintah("TTL kunci-7") == "-1"
        assert k.perintah("EXPIRE tidakada 5") == "0"
        k.tutup()
        print("1. 1.000 SET diakui; EXPIRE/TTL merespons benar")

        # Bunuh paksa — tidak ada shutdown anggun sama sekali
        proc.kill()
        proc.wait()
        print("2. Server dibunuh paksa (SIGKILL)")

        proc = subprocess.Popen(
            [sys.executable, str(DIR / "dbku" / "dbku.py"), str(data), str(PORT)])
        k = tunggu_server()
        for i in range(1000):
            v = k.perintah(f"GET kunci-{i}")
            assert v == f"nilai-{i}", (i, v)
        print("3. Setelah nyala lagi: seluruh 1.000 kunci kembali persis")

        # Snapshot lalu tulis lagi, bunuh lagi — gabungan snapshot+log pulih
        assert k.perintah("SNAPSHOT").startswith("OK")
        assert k.perintah("SET pasca-snapshot tetap-ada") == "OK"
        assert k.perintah("DEL kunci-0") == "1"
        k.tutup()
        proc.kill(); proc.wait()
        proc = subprocess.Popen(
            [sys.executable, str(DIR / "dbku" / "dbku.py"), str(data), str(PORT)])
        k = tunggu_server()
        assert k.perintah("GET pasca-snapshot") == "tetap-ada"
        assert k.perintah("GET kunci-0") == "(nihil)"
        assert k.perintah("GET kunci-999") == "nilai-999"
        print("4. Snapshot + ekor log: pemulihan gabungan benar (DEL dihormati)")

        # TTL yang sudah lewat harus hilang setelah restart & setelah waktu
        sisa = k.perintah("GET sementara")
        assert sisa in ("cepat", "(nihil)")
        time.sleep(1.2)
        assert k.perintah("GET sementara") == "(nihil)"
        assert k.perintah("TTL sementara") == "-2"
        k.tutup()
        print("5. Kunci kedaluwarsa hilang sesuai TTL-nya")
        print("L145 SEMUA LULUS")
    finally:
        proc.kill()
        proc.wait()


if __name__ == "__main__":
    main()
