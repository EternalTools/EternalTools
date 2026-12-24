# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""Uma organização de mentira no GitHub, com Releases para instalar: lista, downloads com desvio, Range e quedas."""
import hashlib
import io
import json
import re
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def zip_da_ferramenta(nome, versao="1.0", extra=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{nome}/{nome}.exe", b"MZ" + versao.encode() + bytes(200_000))
        z.writestr(f"{nome}/_internal/CHANGELOG.md", f"## {versao}\n\n- novidade\n")
        for n, d in (extra or {}).items():
            z.writestr(n, d)
    return b.getvalue()


class LojaFalsa:
    def __init__(self):
        self.repos = {}                      # nome -> [(versão, {arquivo: bytes})]
        self.pedidos, self.cabecalhos, self.cortar, self.fora_do_ar = [], [], 0, False
        self.sem_cota = False
        self.atraso = threading.Event()
        self.atraso.set()
        loja = self

        class Atende(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                caminho = self.path.split("?")[0]
                loja.pedidos.append(caminho)
                loja.cabecalhos.append(dict(self.headers))
                if loja.fora_do_ar:
                    self.send_error(503)
                    return
                if loja.sem_cota and (caminho.startswith("/orgs/") or caminho.startswith("/repos/")):
                    self.send_response(403)
                    self.send_header("X-RateLimit-Remaining", "0")
                    self.send_header("X-RateLimit-Reset", "99999999999")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                m = re.fullmatch(r"/EternalTools/([^/]+)/releases/latest/download/(.+)", caminho)
                if m and loja.repos.get(m.group(1)):
                    self.send_response(302)
                    self.send_header("Location", f"{loja.url}/EternalTools/{m.group(1)}/releases/download/"
                                                 f"v{loja.repos[m.group(1)][0][0]}/{m.group(2)}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if caminho == "/orgs/EternalTools/repos":
                    self.json([{"name": n, "full_name": "EternalTools/" + n, "description": "d " + n} for n in loja.repos])
                    return
                m = re.fullmatch(r"/repos/EternalTools/([^/]+)/releases", caminho)
                if m:
                    self.json([loja.release(m.group(1), v, arqs) for v, arqs in loja.repos.get(m.group(1), [])])
                    return
                m = re.fullmatch(r"/EternalTools/([^/]+)/releases/download/v([^/]+)/(.+)", caminho)
                if m:                        # como o GitHub: desvia para outro endereço
                    self.send_response(302)
                    self.send_header("Location", f"{loja.url}/armazem/{m.group(1)}/{m.group(2)}/{m.group(3)}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                m = re.fullmatch(r"/armazem/([^/]+)/([^/]+)/(.+)", caminho)
                dados = dict(loja.repos.get(m.group(1), [])).get(m.group(2), {}).get(m.group(3)) if m else None
                if dados is None:
                    self.send_error(404)
                    return
                if self.command == "HEAD":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(dados)))
                    self.end_headers()
                    return
                ini = int(re.match(r"bytes=(\d+)-", self.headers.get("Range") or "bytes=0-").group(1))
                self.send_response(206 if ini else 200)
                self.send_header("Content-Length", str(len(dados) - ini))
                self.end_headers()
                fim = len(dados)
                if loja.cortar:
                    loja.cortar -= 1
                    fim = ini + (len(dados) - ini) // 2
                self.wfile.write(dados[ini:ini + 50])
                self.wfile.flush()
                loja.atraso.wait(20)
                try:
                    self.wfile.write(dados[ini + 50:fim])
                except OSError:
                    pass

            do_HEAD = do_GET

            def json(self, obj):
                d = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(d)))
                self.end_headers()
                self.wfile.write(d)

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Atende)
        self.servidor.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.servidor.server_port
        threading.Thread(target=self.servidor.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def fechar(self):
        self.atraso.set()
        self.servidor.shutdown()
        self.servidor.server_close()

    def publicar(self, nome, versao, arquivos=None):
        arquivos = {f"{nome}-Windows-pasta.zip": zip_da_ferramenta(nome, versao)} if arquivos is None else arquivos
        self.repos.setdefault(nome, []).insert(0, (versao, arquivos))

    def release(self, nome, versao, arquivos):
        return {"tag_name": "v" + versao, "draft": False, "prerelease": False, "html_url": self.url + "/pagina",
                "assets": [{"name": a, "size": len(d), "state": "uploaded", "digest": "sha256:" + hashlib.sha256(d).hexdigest(),
                            "browser_download_url": f"{self.url}/EternalTools/{nome}/releases/download/v{versao}/{a}"}
                           for a, d in arquivos.items()]}
