"""Sayfayı ve durum verisini tarayıcıya verir. Yalnız okunur; dışarıdan ayar değiştirilemez."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAYFA = Path(__file__).parent / "web" / "index.html"


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    # Windows'ta açık kalırsa iki kopya aynı portu paylaşabilir.
    allow_reuse_address = os.name != "nt"


def sunucu_kur(izleyici, adres, port):
    class Istek(BaseHTTPRequestHandler):
        timeout = 15

        def do_GET(self):
            yol = self.path.partition("?")[0]
            if yol == "/":
                self.cevapla(200, "text/html", SAYFA.read_bytes())
            elif yol == "/api/durum":
                veri = json.dumps(izleyici.ozet(), ensure_ascii=False)
                self.cevapla(200, "application/json", veri.encode("utf-8"))
            else:
                self.cevapla(404, "text/plain", "Sayfa bulunamadı.".encode("utf-8"))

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

    return Sunucu((adres, port), Istek)
