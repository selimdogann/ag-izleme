"""Sayfayı ve durum verisini bu bilgisayardaki ekran penceresine verir. Ağdan erişilmez, ayar değiştirilemez."""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .gunluk import log

SAYFA = (Path(__file__).parent / "web" / "index.html").read_bytes()  # Ağ kesilince okunamayabilir, baştan alınır


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    # Windows'ta açık kalırsa iki kopya aynı portu paylaşabilir.
    allow_reuse_address = os.name != "nt"
    son_istek = None  # Pencere en son ne zaman veri istedi


def sunucu_kur(izleyici, kisayol=None):
    class Istek(BaseHTTPRequestHandler):
        timeout = 15

        def bizden_mi(self):
            """Tarayıcıda açık başka bir site bu adrese istek gönderemesin."""
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            yol = self.path.partition("?")[0]
            if not self.bizden_mi():
                self.cevapla(403, "text/plain", b"")
            elif yol == "/":
                self.cevapla(200, "text/html", SAYFA)
            elif yol == "/api/durum":
                self.server.son_istek = time.monotonic()
                veri = {**izleyici.ozet(), "kisayol_eklenebilir": bool(kisayol) and kisayol.eklenebilir()}
                self.cevapla(200, "application/json", json.dumps(veri, ensure_ascii=False).encode("utf-8"))
            else:
                self.cevapla(404, "text/plain", "Sayfa bulunamadı.".encode("utf-8"))

        def do_POST(self):
            # Özel başlık başka sitelerden gönderilemez.
            if not self.bizden_mi() or self.headers.get("X-Ag-Izleme") != "1":
                self.cevapla(403, "text/plain", b"")
            elif self.path == "/api/kisayol" and kisayol:
                try:
                    kisayol.ekle()
                except OSError:
                    log.exception("Kısayol eklenemedi.")
                    self.cevapla(500, "text/plain", b"")
                else:
                    log.info("Masaüstüne kısayol eklendi.")
                    self.cevapla(200, "text/plain", b"")
            else:
                self.cevapla(404, "text/plain", b"")

        def cevapla(self, kod, tur, govde):
            self.send_response(kod)
            self.send_header("Content-Type", f"{tur}; charset=utf-8")
            self.send_header("Content-Length", str(len(govde)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(govde)

        def log_message(self, *_):
            pass  # Her sayfa yenilemesi konsolu doldurmasın

    return Sunucu(("127.0.0.1", 0), Istek)  # 0: boş bir port seçilir
