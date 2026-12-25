# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Um GitHub de mentira para os testes: servidor HTTP local com repositórios, objetos do Git (blobs, árvores, commits,
ramos, tags) e Releases, calculando os SHA-1 como o Git de verdade. Cobre só o que o EternalTools_github usa.
"""
import base64
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit


def git_sha(tipo, dados):
    return hashlib.sha1(b"%s %d\0" % (tipo.encode(), len(dados)) + dados).hexdigest()


class Repo:
    def __init__(self, nome, privado=False):
        self.nome, self.privado = nome, privado
        self.blobs, self.arvores, self.commits = {}, {}, {}      # árvores: {sha: {caminho: (modo, sha)}} (achatadas)
        self.refs, self.releases, self.imagem = {}, [], False

    def blob(self, dados):
        sha = git_sha("blob", dados)
        self.blobs[sha] = dados
        return sha

    def arvore(self, itens):
        def montar(prefixo):
            filhos = {}
            for c, (modo, sha) in itens.items():
                if c.startswith(prefixo):
                    nome, barra, _ = c[len(prefixo):].partition("/")
                    if barra:
                        filhos.setdefault(nome, None)
                    else:
                        filhos[nome] = (modo, sha)
            corpo = b""
            for nome in sorted(filhos, key=lambda n: n + ("/" if filhos[n] is None else "")):
                modo, sha = filhos[nome] or ("40000", montar(prefixo + nome + "/"))
                corpo += modo.encode() + b" " + nome.encode() + b"\0" + bytes.fromhex(sha)
            return git_sha("tree", corpo)
        sha = montar("")
        self.arvores[sha] = dict(itens)
        return sha

    def commit(self, arvore, pais, mensagem):
        sha = git_sha("commit", repr((arvore, pais, mensagem)).encode())
        self.commits[sha] = {"tree": arvore, "parents": pais, "message": mensagem}
        return sha

    def semear(self, arquivos, mensagem="inicio", ramo="main"):
        itens = {c: ("100644", self.blob(d)) for c, d in arquivos.items()}
        pais = [self.refs["heads/" + ramo]] if "heads/" + ramo in self.refs else []
        self.refs["heads/" + ramo] = self.commit(self.arvore(itens), pais, mensagem)

    def arquivos(self, ramo="main"):
        itens = self.arvores[self.commits[self.refs["heads/" + ramo]]["tree"]]
        return {c: self.blobs[s] for c, (_, s) in itens.items()}

    def info(self):
        return {"full_name": self.nome, "private": self.privado, "default_branch": "main",
                "permissions": {"push": True}}


class GitHubFalso:
    CHAVE = "chave-de-teste"

    def __init__(self):
        self.repos, self.pedidos, self.estragar_arvore, self.falhas = {}, [], False, []
        self.despachos = []
        self.ao_pedir = None                 # função(metodo, caminho) chamada antes de cada pedido
        falso = self

        class Atende(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def tudo(self):
                corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                caminho = unquote(urlsplit(self.path).path)
                falso.pedidos.append((self.command, caminho))
                if falso.ao_pedir:
                    falso.ao_pedir(self.command, caminho)
                cab = {}
                if falso.falhas and falso.falhas[0][0] == self.command and re.search(falso.falhas[0][1], caminho):
                    _, _, codigo, cab = falso.falhas.pop(0)
                    resposta = {"message": "falha de teste"}
                elif self.headers.get("Authorization") != "Bearer " + falso.CHAVE:
                    codigo, resposta = 401, {"message": "Bad credentials"}
                else:
                    codigo, resposta = falso.responder(self.command, caminho, parse_qs(urlsplit(self.path).query), corpo)
                dados = b"" if resposta is None else json.dumps(resposta).encode()
                self.send_response(codigo)
                for k, v in {**cab, "Content-Length": str(len(dados)),
                             "github-authentication-token-expiration": "2027-12-23 12:00:00 -0300"}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(dados)
            do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = tudo

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Atende)
        self.url = "http://127.0.0.1:%d" % self.servidor.server_port
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def fechar(self):
        self.servidor.shutdown()
        self.servidor.server_close()

    def novo(self, nome, **k):
        self.repos[nome.lower()] = Repo(nome, **k)
        return self.repos[nome.lower()]

    def responder(self, metodo, caminho, consulta, corpo):
        nao = 404, {"message": "Not Found"}
        if caminho == "/user":
            return 200, {"login": "Moguel0818"}
        d = json.loads(corpo) if corpo and "/assets" not in caminho else {}
        if caminho == "/graphql":
            pedidos = re.findall(r'(r\d+): repository\(owner: "([^"]+)", name: "([^"]+)"\)', d["query"])
            achados = {k: self.repos.get(f"{dono}/{nome}".lower()) for k, dono, nome in pedidos}
            return 200, {"data": {k: r and {"usesCustomOpenGraphImage": r.imagem} for k, r in achados.items()}}
        m = re.fullmatch(r"/orgs/([^/]+)/repos|/user/repos", caminho)
        if m and metodo == "POST":
            nome = f"{m.group(1) or 'Moguel0818'}/{d['name']}"
            if nome.lower() in self.repos:
                return 422, {"message": "Repository creation failed.", "errors": [{"message": "name already exists"}]}
            r = self.novo(nome, privado=d["private"])
            r.descricao = d["description"]
            r.semear({"README.md": b"# " + d["name"].encode()}, "Initial commit")
            return 201, r.info()
        m = re.match(r"/repos/([^/]+/[^/]+)(.*)", caminho)
        r = self.repos.get(m.group(1).lower()) if m else None
        if not r:
            return nao
        resto = m.group(2)
        if resto == "" and metodo == "PATCH":                # troca de nome
            del self.repos[r.nome.lower()]
            r.nome, r.descricao = r.nome.split("/")[0] + "/" + d["name"], d.get("description")
            self.repos[r.nome.lower()] = r
            return 200, r.info()
        if resto == "":
            return 200, r.info()
        if resto.startswith("/git/") and not r.refs:
            return 409, {"message": "Git Repository is empty."}
        m = re.fullmatch(r"/git/refs?/(heads/.+|tags/.+)", resto)
        if m:
            if m.group(1) not in r.refs:
                return nao
            if metodo == "PATCH":
                if r.refs[m.group(1)] not in r.commits[d["sha"]]["parents"] and r.refs[m.group(1)] != d["sha"]:
                    return 422, {"message": "Update is not a fast forward"}
                r.refs[m.group(1)] = d["sha"]
            return 200, {"object": {"sha": r.refs[m.group(1)]}}
        if resto.startswith("/git/commits"):
            if metodo == "POST":
                return 201, {"sha": r.commit(d["tree"], d["parents"], d["message"])}
            return 200, {"tree": {"sha": r.commits[resto.split("/")[-1]]["tree"]}}
        if resto.startswith("/git/blobs"):
            if metodo == "POST":
                return 201, {"sha": r.blob(base64.b64decode(d["content"]))}
            return 200, {"content": base64.b64encode(r.blobs[resto.split("/")[-1]]).decode()}
        if resto == "/git/trees":
            itens = dict(r.arvores[d["base_tree"]])
            for e in d["tree"]:
                if "content" in e:
                    texto = e["content"].encode()
                    itens[e["path"]] = (e["mode"], r.blob(texto + (b"!" if self.estragar_arvore else b"")))
                elif e["sha"] is None:
                    if e["path"] not in itens:
                        return 422, {"message": "GitRPC::BadObjectState"}
                    itens.pop(e["path"])
                else:
                    itens[e["path"]] = (e["mode"], e["sha"])
            return 201, {"sha": r.arvore(itens)}
        if resto.startswith("/git/trees/"):
            return 200, {"truncated": False, "tree": [
                {"path": c, "mode": modo, "type": "blob", "sha": s, "size": len(r.blobs[s])}
                for c, (modo, s) in sorted(r.arvores[resto.split("/")[-1]].items())]}
        if resto == "/dispatches":
            self.despachos.append(d)
            return 204, None
        if resto.startswith("/contents/") and metodo == "PUT":
            r.semear({resto[len("/contents/"):]: base64.b64decode(d["content"])}, d["message"])
            return 201, {"commit": {"sha": r.refs["heads/main"]}}
        return self.das_releases(r, metodo, resto, consulta, d, corpo) or nao

    def das_releases(self, r, metodo, resto, consulta, d, corpo):
        if resto == "/releases" and metodo == "GET":
            return 200, r.releases[::-1]
        if resto == "/releases":
            rel = {"id": len(r.releases) + 1, "assets": [], "draft": False, **d}
            rel["html_url"] = f"https://github.com/{r.nome}/releases/tag/{d['tag_name']}"
            r.releases.append(rel)
            return 201, self.efetivar(r, rel)
        m = re.fullmatch(r"/releases/assets/(\d+)", resto)
        if m and metodo == "DELETE":
            for rel in r.releases:
                rel["assets"] = [a for a in rel["assets"] if a["id"] != int(m.group(1))]
            return 204, None
        m = re.fullmatch(r"/releases/(\d+)(/assets)?", resto)
        if not m:
            return None
        rel = r.releases[int(m.group(1)) - 1]
        if m.group(2):
            nome = consulta["name"][0]
            if any(a["name"] == nome for a in rel["assets"]):
                return 422, {"message": "Validation Failed", "errors": [{"code": "already_exists"}]}
            a = {"id": 1000 + len(self.pedidos), "name": nome, "state": "uploaded", "dados": len(corpo),
                 "sha256": hashlib.sha256(corpo).hexdigest()}
            rel["assets"].append(a)
            return 201, a
        rel.update(d)
        return 200, self.efetivar(r, rel)

    @staticmethod
    def efetivar(r, rel):
        if not rel["draft"]:
            r.refs.setdefault("tags/" + rel["tag_name"], rel["target_commitish"])
        return rel
