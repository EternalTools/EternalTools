# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalTools_github.py - publica as ferramentas no GitHub (a parte que não depende da janela).

O que faz, para uma ferramenta da pasta (ex.: EternalDub-1.8.2):

  1. listar_arquivos()  lê a pasta da versão, sem o que nunca deve ir (build, dist, cache, vídeos, chaves...)
                        e sem o que o .gitignore dela manda deixar de fora; procura senhas e chaves nos textos;
  2. montar_plano()     compara com o repositório arquivo por arquivo, pela mesma impressão digital que o Git usa
                        (SHA-1 do blob): o que é novo, o que mudou, o que só existe no GitHub. Só lê, não grava nada;
  3. publicar()         cria o repositório se ele não existir, envia tudo num commit só e, se pedido, cria a Release
                        "v<versão>" com as novidades do CHANGELOG e o programa pronto (.exe) num zip.

Segurança:
  * nada some do GitHub sem ser marcado; o histórico nunca é reescrito (o ramo só anda para a frente);
  * antes de o commit aparecer, a árvore gravada no GitHub é lida de volta e conferida arquivo por arquivo;
  * a Release nasce como rascunho e só fica visível depois que o zip terminou de subir;
  * a chave de acesso fica no Gerenciador de Credenciais do Windows, nunca num arquivo.

Só usa a biblioteca padrão do Python: não precisa do Git instalado.
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from EternalTools_core import CATALOGO, NOMES_ANTIGOS, OUTROS_NOMES, Versao, versao_tupla
from EternalTools_idioma import _t

DONO_PADRAO = "EternalTools"
API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
VERSAO_API = "2022-11-28"

LIMITE_ARQUIVO = 100 * 1000 * 1000        # o GitHub recusa arquivos maiores que 100 MB num repositório
LIMITE_ZIP = 2 * 1000 ** 3 - 1            # e anexos de Release a partir de 2 GB
LIMITE_TEXTO_INLINE = 1_000_000           # textos até aqui vão direto na árvore; o resto vai como blob
LOTE_ARVORE = 3_000_000                   # tamanho de cada pedido que monta a árvore
FOLGA_DATA_S = 120                        # cópias e zips arredondam a hora dos arquivos


class ErroGitHub(Exception):
    """Uma falha com explicação para mostrar na tela. status: o código HTTP (0 = sem resposta)."""

    def __init__(self, mensagem: str, status: int = 0):
        super().__init__(mensagem)
        self.status = status


class Cancelado(Exception):
    """A pessoa pediu para parar."""


# ----------------------------------------------------------------------------------------------
# A chave de acesso (Gerenciador de Credenciais do Windows)
# ----------------------------------------------------------------------------------------------

NOME_CREDENCIAL = "EternalTools/GitHub"
VARIAVEL_CHAVE = "ETERNALTOOLS_GITHUB_TOKEN"      # testes: usa esta chave e não mexe no Windows


def endereco_criar_chave(dono: str = DONO_PADRAO) -> str:
    """A página do GitHub que cria a chave, já preenchida: só esta conta/organização e só o necessário."""
    dados = {"name": "EternalTools", "description": "EternalTools: publicar ferramentas / publish tools",
             "target_name": dono, "expires_in": "365", "contents": "write", "administration": "write", "workflows": "write"}
    return "https://github.com/settings/personal-access-tokens/new?" + urllib.parse.urlencode(dados)


def _advapi():
    """As funções de credencial do Windows (e a estrutura delas), ou None fora do Windows."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class CREDENTIALW(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]

    dll = ctypes.WinDLL("advapi32", use_last_error=True)
    ponteiro = ctypes.POINTER(CREDENTIALW)
    dll.CredWriteW.argtypes = [ponteiro, wintypes.DWORD]
    dll.CredWriteW.restype = wintypes.BOOL
    dll.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ponteiro)]
    dll.CredReadW.restype = wintypes.BOOL
    dll.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    dll.CredDeleteW.restype = wintypes.BOOL
    dll.CredFree.argtypes = [ctypes.c_void_p]
    dll.CredFree.restype = None
    return ctypes, dll, CREDENTIALW


def ler_chave() -> str:
    """A chave guardada ('' se não houver)."""
    if os.environ.get(VARIAVEL_CHAVE):
        return os.environ[VARIAVEL_CHAVE]
    win = _advapi()
    if not win:
        return ""
    ctypes, dll, CREDENTIALW = win
    p = ctypes.POINTER(CREDENTIALW)()
    if not dll.CredReadW(NOME_CREDENCIAL, 1, 0, ctypes.byref(p)):      # 1 = CRED_TYPE_GENERIC
        return ""
    try:
        c = p.contents
        return ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize).decode("utf-8", "replace")
    finally:
        dll.CredFree(p)


def guardar_chave(chave: str, usuario: str = "") -> bool:
    """Guarda a chave na conta do Windows. False fora do Windows (aí ela vale só enquanto o programa está aberto)."""
    win = _advapi()
    if not win:
        return False
    ctypes, dll, CREDENTIALW = win
    dados = chave.encode("utf-8")
    c = CREDENTIALW()
    c.Type = 1                       # CRED_TYPE_GENERIC
    c.TargetName = NOME_CREDENCIAL
    c.UserName = usuario or "GitHub"
    c.Comment = "EternalTools"
    c.CredentialBlobSize = len(dados)
    c.CredentialBlob = (ctypes.c_ubyte * len(dados)).from_buffer_copy(dados)
    c.Persist = 2                    # CRED_PERSIST_LOCAL_MACHINE: só neste computador
    if not dll.CredWriteW(ctypes.byref(c), 0):
        raise ErroGitHub(_t("O Windows não guardou a chave (erro {n}).", n=ctypes.get_last_error()))
    return True


def apagar_chave():
    win = _advapi()
    if win:
        win[1].CredDeleteW(NOME_CREDENCIAL, 1, 0)


# ----------------------------------------------------------------------------------------------
# Conversa com a API do GitHub
# ----------------------------------------------------------------------------------------------

def contexto_seguro() -> ssl.SSLContext:
    """Os certificados do Windows e, no .exe, também os do certifi: um Windows recém-instalado só guarda parte das
    raízes (as outras ele busca quando o Edge precisa, e o Python não pede), e o GitHub pareceria inseguro."""
    c = ssl.create_default_context()
    try:
        import certifi
        c.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return c


class _SoMesmoServidor(urllib.request.HTTPRedirectHandler):
    """Repositório renomeado ou transferido responde com um desvio. Só segue leituras e só para o mesmo servidor
    (senão a chave de acesso iria junto para outro endereço)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        antes, depois = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if req.get_method() != "GET" or (antes.scheme, antes.netloc) != (depois.scheme, depois.netloc):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _LeituraComProgresso:
    """Um arquivo que avisa quanto já foi lido (para a barra de envio) e para no meio se a pessoa cancelar."""

    def __init__(self, arquivo, total, avisar, cancelado):
        self.arquivo, self.total, self.avisar, self.cancelado = arquivo, total, avisar, cancelado
        self.lido = 0

    def read(self, n=-1):
        if self.cancelado():
            raise Cancelado()
        dados = self.arquivo.read(n)
        self.lido += len(dados)
        self.avisar(self.lido, self.total)
        return dados


class GitHub:
    """Pedidos à API. cancelado: função que diz se é para parar."""

    def __init__(self, chave: str = "", cancelado=None, api: str = API, uploads: str = UPLOADS):
        self.chave = chave.strip()
        self.cancelado = cancelado or (lambda: False)
        self.api, self.uploads = api.rstrip("/"), uploads.rstrip("/")
        self._abrir = urllib.request.build_opener(
            _SoMesmoServidor(), urllib.request.HTTPSHandler(context=contexto_seguro())).open

    def _cabecalhos(self) -> dict:
        c = {"Accept": "application/vnd.github+json", "User-Agent": "EternalTools",
             "X-GitHub-Api-Version": VERSAO_API}
        if self.chave:
            c["Authorization"] = "Bearer " + self.chave
        return c

    def _esperar(self, segundos: float):
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if self.cancelado():
                raise Cancelado()
            time.sleep(0.2)

    def pedir(self, metodo: str, caminho: str, corpo=None, repetir: bool | None = None, tempo: int = 60):
        """
        Faz um pedido e devolve (dados, cabeçalhos). repetir: pode mandar de novo se a rede falhar no meio
        (leituras e objetos do Git, que são sempre os mesmos; criar uma Release não pode).
        """
        repetir = metodo == "GET" if repetir is None else repetir
        dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
        tentativa = 0
        while True:
            tentativa += 1
            if self.cancelado():
                raise Cancelado()
            cab = self._cabecalhos()
            if dados is not None:
                cab["Content-Type"] = "application/json; charset=utf-8"
            req = urllib.request.Request(self.api + caminho, data=dados, method=metodo, headers=cab)
            try:
                with self._abrir(req, timeout=tempo) as r:
                    texto = r.read()
                    return (json.loads(texto) if texto else None), r.headers
            except urllib.error.HTTPError as erro:
                espera = self._espera_pedida(erro)
                if espera is not None and espera <= 90 and tentativa <= 3:
                    self._esperar(espera)            # "devagar": o pedido nem foi atendido, pode repetir
                    continue
                if erro.code >= 500 and repetir and tentativa <= 3:
                    self._esperar(2 * tentativa)
                    continue
                raise self._explicar(erro) from None
            except (urllib.error.URLError, OSError, http.client.HTTPException) as erro:
                if repetir and tentativa <= 3:
                    self._esperar(2 * tentativa)
                    continue
                raise ErroGitHub(_t("Sem resposta do GitHub. Confira a internet.\n\n{erro}",
                                    erro=getattr(erro, "reason", erro))) from None

    @staticmethod
    def _espera_pedida(erro) -> float | None:
        if erro.code not in (403, 429):
            return None
        try:
            if erro.headers.get("Retry-After"):
                return float(erro.headers["Retry-After"]) + 1
            if erro.headers.get("X-RateLimit-Remaining") == "0":
                return max(1.0, float(erro.headers.get("X-RateLimit-Reset", "0")) - time.time() + 1)
        except ValueError:
            pass
        return None

    @staticmethod
    def _explicar(erro) -> ErroGitHub:
        try:
            dados = json.loads(erro.read() or b"{}")
        except (ValueError, OSError):
            dados = {}
        partes = [str(dados.get("message") or erro.reason or "")]
        for e in dados.get("errors") or []:
            partes.append(str(e.get("message") or e.get("code") or "") if isinstance(e, dict) else str(e))
        detalhe = " · ".join(p for p in partes if p)
        if erro.code == 401:
            texto = _t("O GitHub não aceitou a chave: ela venceu ou foi apagada. Conecte de novo.")
        elif erro.code in (403, 404) and erro.headers.get("X-Accepted-GitHub-Permissions"):
            texto = _t("A chave não tem permissão para isso (o GitHub pede: {permissoes}). Crie outra em Conectar, com "
                       "“All repositories” marcado.", permissoes=erro.headers["X-Accepted-GitHub-Permissions"])
        elif erro.code == 403:
            texto = _t("O GitHub recusou o pedido.")
        elif erro.code == 404:
            texto = _t("Não existe no GitHub (ou a chave não alcança).")
        else:
            texto = _t("O GitHub respondeu com o erro {codigo}.", codigo=erro.code)
        return ErroGitHub(texto + (f"\n\n{detalhe}" if detalhe else ""), erro.code)

    def talvez(self, caminho: str):
        """GET que devolve None se não existir (404) ou se o repositório estiver vazio (409)."""
        try:
            return self.pedir("GET", caminho)[0]
        except ErroGitHub as erro:
            if erro.status in (404, 409):
                return None
            raise

    def usuario(self) -> dict:
        """Quem é o dono da chave: {"login", "vence"} (vence: "AAAA-MM-DD" ou "")."""
        dados, cab = self.pedir("GET", "/user")
        vence = (cab.get("github-authentication-token-expiration") or "")[:10]
        return {"login": dados["login"], "vence": vence}

    def enviar_anexo(self, repo: str, release_id: int, nome: str, arquivo: Path, avisar=None) -> dict:
        """Sobe um zip para a Release, lendo do disco aos poucos."""
        total = arquivo.stat().st_size
        cab = self._cabecalhos()
        cab.update({"Content-Type": "application/zip", "Content-Length": str(total)})
        url = f"{self.uploads}/repos/{repo}/releases/{release_id}/assets?name=" + urllib.parse.quote(nome)
        with open(arquivo, "rb") as f:
            leitor = _LeituraComProgresso(f, total, avisar or (lambda *_: None), self.cancelado)
            req = urllib.request.Request(url, data=leitor, method="POST", headers=cab)
            try:
                with self._abrir(req, timeout=300) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as erro:
                raise self._explicar(erro) from None
            except (urllib.error.URLError, OSError, http.client.HTTPException) as erro:
                raise ErroGitHub(_t("O envio do zip parou no meio.\n\n{erro}",
                                    erro=getattr(erro, "reason", erro))) from None


# ----------------------------------------------------------------------------------------------
# Os arquivos da ferramenta
# ----------------------------------------------------------------------------------------------

# Nunca vão para o GitHub, com ou sem .gitignore (mesma escrita do .gitignore)
SEMPRE_FORA = """
.git/
__pycache__/
*.py[cod]
/build/
/dist/
.venv/
venv/
node_modules/
.pytest_cache/
.idea/
.vscode/
.janela-ok
autoteste.txt
erro.log
*.log
*.tmp
*.bak
*.bak.json
Thumbs.db
desktop.ini
.DS_Store
.env
.env.*
*.pem
*.key
*.pfx
ffmpeg.exe
ffprobe.exe
*.mkv
*.mp4
*.m2ts
*.vob
*.iso
*.exe
""".split()


# Os que são deixados de fora em silêncio (cache, build...) não interessam; estes aparecem na janela
AVISAR_FORA = re.compile(r"(?i)\.(?:mkv|mp4|m2ts|vob|iso|exe|pem|key|pfx)\Z|(?:^|/)\.env(?:\.[^/]*)?\Z")


def _regra(linha: str):
    """Uma linha de .gitignore -> (nega, só_pastas, regex), ou None se for vazia ou comentário."""
    linha = linha.rstrip("\r\n").rstrip()
    if not linha or linha.startswith("#"):
        return None
    nega = linha.startswith("!")
    if nega:
        linha = linha[1:]
    if linha.startswith("\\"):
        linha = linha[1:]
    so_pastas = linha.endswith("/")
    linha = linha.rstrip("/")
    ancorada = "/" in linha
    linha = linha.lstrip("/")
    if not linha:
        return None
    exp, i = "", 0
    while i < len(linha):
        c = linha[i]
        if linha.startswith("**/", i):
            exp += "(?:.*/)?"
            i += 3
        elif linha.startswith("**", i):
            exp += ".*"
            i += 2
        elif c == "*":
            exp += "[^/]*"
            i += 1
        elif c == "?":
            exp += "[^/]"
            i += 1
        elif c == "[" and "]" in linha[i + 2:]:
            fim = linha.index("]", i + 2)
            miolo = linha[i + 1:fim].replace("\\", "\\\\")
            exp += "[" + ("^" + miolo[1:] if miolo.startswith("!") else miolo) + "]"
            i = fim + 1
        else:
            exp += re.escape(c)
            i += 1
    return nega, so_pastas, re.compile(("" if ancorada else "(?:.*/)?") + exp + r"\Z", re.I)


def ler_regras(linhas) -> list:
    return [r for r in map(_regra, linhas) if r]


def de_fora(caminho: str, pasta: bool, regras: list) -> bool:
    """O caminho (com "/") está de fora? Vale a última regra que combinar, como no Git."""
    fora = False
    for nega, so_pastas, exp in regras:
        if (pasta or not so_pastas) and exp.match(caminho):
            fora = not nega
    return fora


# Senhas e chaves que não podem ir para um repositório: o arquivo fica bloqueado
SEGREDOS = (
    ("GitHub", re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})")),
    (_t("chave privada"), re.compile(rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{20,}")),
    ("Supabase", re.compile(rb"\bsb_secret_[A-Za-z0-9_-]{16,}")),
    ("AWS", re.compile(rb"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenAI/Anthropic", re.compile(rb"\bsk-(?:ant-|proj-)[A-Za-z0-9_-]{24,}")),
    ("Slack", re.compile(rb"\bxox[abprs]-[0-9]{6,}-[A-Za-z0-9-]{10,}")),
)
JWT = re.compile(rb"\beyJ[A-Za-z0-9_-]{10,}\.(eyJ[A-Za-z0-9_-]{10,})\.[A-Za-z0-9_-]{10,}")
CHAVE_NO_CODIGO = re.compile(rb"(?i)(?:token|secret|senha|password|api[_-]?key|chave)[\"']?\s*[:=]\s*"
                             rb"[\"'](?=[A-Za-z_\-]*[0-9])[A-Za-z0-9_\-]{24,}[\"']")
PASTA_PESSOAL = re.compile(rb"(?i)\b[a-z]:[\\/]+users[\\/]+([^\\/\"'<>|%*?:\s{}\[\]]+)")
NOMES_DE_EXEMPLO = {"usuario", "user", "username", "voce", "you", "seu", "seunome", "nome", "name", "public",
                    "default", "fulano", "teste", "test", "x", "eu", "me", "…", ""}


def procurar_segredo(dados: bytes) -> str:
    """O tipo da senha ou chave encontrada no texto ('' se nenhuma)."""
    for nome, exp in SEGREDOS:
        if exp.search(dados):
            return nome
    for m in JWT.finditer(dados):
        try:
            miolo = json.loads(base64.urlsafe_b64decode(m.group(1) + b"=" * (-len(m.group(1)) % 4)))
        except ValueError:
            continue
        if isinstance(miolo, dict) and miolo.get("role") == "service_role":
            return "Supabase"
    return ""


def procurar_avisos(dados: bytes) -> list:
    """O que vale uma olhada antes de publicar, mas não impede."""
    avisos = []
    for m in PASTA_PESSOAL.finditer(dados):
        nome = m.group(1).decode("utf-8", "replace").strip(".,;)`")
        if nome.lower() not in NOMES_DE_EXEMPLO:
            avisos.append(_t("tem um caminho do seu computador (…\\Users\\{nome})", nome=nome))
            break
    if CHAVE_NO_CODIGO.search(dados):
        avisos.append(_t("parece ter uma chave ou senha escrita no código"))
    return avisos


def sha_do_blob(dados: bytes) -> str:
    """A impressão digital que o Git dá ao conteúdo de um arquivo."""
    return hashlib.sha1(b"blob %d\0" % len(dados) + dados).hexdigest()


def eh_texto(dados: bytes) -> bool:
    """Texto UTF-8 (que pode ir direto na árvore sem mudar nenhum byte)."""
    if b"\0" in dados:
        return False
    try:
        dados.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


@dataclass
class ArquivoLocal:
    caminho: str                     # com "/", a partir da raiz do repositório
    origem: Path
    tamanho: int
    sha: str
    sha_lf: str = ""                 # a impressão digital com fim de linha LF (se o arquivo usa CRLF)
    data: float = 0.0
    segredo: str = ""                # tipo da chave encontrada: bloqueia o arquivo
    avisos: list = field(default_factory=list)


def listar_arquivos(raiz: Path, avisar=None, cancelado=None) -> tuple:
    """(arquivos, de_fora): os que podem ir para o GitHub e os [(caminho, motivo)] deixados de fora."""
    raiz = Path(raiz)
    regras = ler_regras(SEMPRE_FORA)
    try:
        regras_dele = ler_regras((raiz / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        regras_dele = []
    arquivos, excluidos = [], []
    for pasta, subpastas, nomes in os.walk(raiz):
        rel = Path(pasta).relative_to(raiz).as_posix()
        rel = "" if rel == "." else rel + "/"

        def fora(nome, eh_pasta):
            return de_fora(rel + nome, eh_pasta, regras) or de_fora(rel + nome, eh_pasta, regras_dele)

        subpastas[:] = sorted(d for d in subpastas if not fora(d, True) and not (Path(pasta) / d).is_symlink())
        for nome in sorted(nomes):
            origem = Path(pasta) / nome
            if fora(nome, False) or origem.is_symlink():
                if AVISAR_FORA.search(rel + nome):
                    excluidos.append((rel + nome, _t("vídeo, programa ou chave: nunca vai")))
                continue
            if cancelado and cancelado():
                raise Cancelado()
            estado = origem.stat()
            if estado.st_size > LIMITE_ARQUIVO:
                excluidos.append((rel + nome, _t("maior que 100 MB: o GitHub não aceita")))
                continue
            dados = origem.read_bytes()
            a = ArquivoLocal(rel + nome, origem, len(dados), sha_do_blob(dados), data=estado.st_mtime)
            if b"\0" not in dados[:8000]:
                a.segredo = procurar_segredo(dados)
                a.avisos = procurar_avisos(dados)
                if b"\r\n" in dados:
                    a.sha_lf = sha_do_blob(dados.replace(b"\r\n", b"\n"))
            arquivos.append(a)
            if avisar:
                avisar(a.caminho)
    return arquivos, excluidos


# ----------------------------------------------------------------------------------------------
# Novidades e o programa pronto
# ----------------------------------------------------------------------------------------------

def _partes_do_idioma(corpo: str) -> tuple:
    """(português, inglês) de uma seção do CHANGELOG com "**Português**" e "**English**"."""
    pt = re.search(r"^\*\*Portugu[eê]s\*\*\s*$", corpo, flags=re.M)
    en = re.search(r"^\*\*English\*\*\s*$", corpo, flags=re.M)
    if not en:
        return (corpo[pt.end():] if pt else corpo).strip(), ""
    antes = corpo[pt.end() if pt and pt.end() <= en.start() else 0:en.start()]
    return antes.strip(), corpo[en.end():].strip()


def _desquebrar(texto: str) -> str:
    """Junta as linhas de um mesmo parágrafo ou item: na página de Releases, cada quebra de linha aparece."""
    saida, no_codigo = [], False
    for linha in texto.splitlines():
        cerca = linha.lstrip().startswith("```")
        continua = (saida and saida[-1].strip() and linha.strip() and not no_codigo and not cerca
                    and not re.match(r"\s*(?:[-*+]\s|\d+[.)]\s|#|>|\||<)", linha)
                    and not re.match(r"\s*(?:#|\||<|```)", saida[-1]))
        if continua:
            saida[-1] = saida[-1].rstrip() + " " + linha.strip()
        else:
            saida.append(linha.rstrip())
        no_codigo ^= cerca
    return "\n".join(saida).strip()


ITEM_INTERNO = re.compile(r"(?i)\W*(?:\d+\s+)?(?:testes?|autoteste|tests?|(?:`\.exe`\s+)?self-test)\b")


def _resumir(corpo: str, limite: int = 240) -> list:
    """Os itens principais, cada um só com o destaque e a primeira frase. Os que falam de testes ficam para os detalhes."""
    itens = []
    for linha in corpo.splitlines():
        if not linha.startswith("- ") or ITEM_INTERNO.match(linha[2:]):
            continue
        texto = linha[2:].strip()
        if len(texto) > limite:
            destaque = re.match(r"\*\*.+?\*\*[:.]?\s*", texto)
            inicio = destaque.end() if destaque else 0
            fim = re.search(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú*`\"“(])", texto[inicio:])
            if fim:
                texto = texto[:inicio + fim.start()]
        if len(texto) > limite + 60:
            texto = texto[:limite].rsplit(" ", 1)[0].rstrip(",;:( ")
            for marca in ("**", "`"):                    # não deixar negrito ou código aberto no corte
                if texto.count(marca) % 2:
                    texto = texto[:texto.rindex(marca)].rstrip(",;:( ")
            texto += "…"
        itens.append("- " + texto)
    return itens


TEXTOS_DA_RELEASE = {        # a página de Releases sai sempre nos dois idiomas, seja qual for o da tela
    "pt": {"titulo": "## 🇧🇷 {titulo} {versao}", "novo": "### ✨ Novidades",
           "detalhes": "Todos os detalhes", "nesta": "O que mudou na {versao}", "usar": "### ⬇️ Como usar",
           "exe": "**Jeito mais fácil:** instale pelo [EternalTools](https://github.com/EternalTools/EternalTools/releases/"
                  "latest), que também cuida do FFmpeg e das atualizações.\n\n**Ou só esta ferramenta:** baixe `{zip}` aqui "
                  "embaixo, em **Assets**, extraia a pasta e abra o `{nome}.exe`.",
           "exe_1_5": "1. Baixe `{zip}` aqui embaixo, em **Assets**, e extraia a pasta.\n2. Abra o `{nome}.exe`.",
           "codigo": "1. Baixe **Source code (zip)** aqui embaixo, em **Assets**, e extraia a pasta.\n"
                     "2. Dê dois cliques em `Iniciar_{nome}.bat`. Precisa do [Python 3](https://www.python.org/downloads/) "
                     "(na instalação, marque **Add python.exe to PATH**); o resto ele instala na primeira vez.",
           "fim": "Requisitos e instruções completas no [README]({url}/blob/{tag}/README.pt-BR.md)."},
    "en": {"titulo": "## 🇺🇸 {titulo} {versao}", "novo": "### ✨ What's new",
           "detalhes": "Full details", "nesta": "What changed in {versao}", "usar": "### ⬇️ How to use",
           "exe": "**The easiest way:** install it from [EternalTools](https://github.com/EternalTools/EternalTools/releases/"
                  "latest), which also takes care of FFmpeg and updates.\n\n**Or just this tool:** download `{zip}` below, "
                  "under **Assets**, extract the folder and open `{nome}.exe`.",
           "exe_1_5": "1. Download `{zip}` below, under **Assets**, and extract the folder.\n2. Open `{nome}.exe`.",
           "codigo": "1. Download **Source code (zip)** below, under **Assets**, and extract the folder.\n"
                     "2. Double-click `Iniciar_{nome}.bat`. It needs [Python 3](https://www.python.org/downloads/) "
                     "(check **Add python.exe to PATH** when installing); it installs the rest the first time.",
           "fim": "Requirements and full instructions in the [README]({url}/blob/{tag}/README.md)."},
}


def notas_da_release(raiz: Path, nome: str, versao: str, ultima: str = "", com_exe: bool = False, repo: str = "") -> str:
    """
    O texto da Release: o RELEASE-<versão>.md da pasta, se houver (o melhor caso: escrito para quem vai baixar).
    Senão é montado do CHANGELOG, em português e em inglês: um resumo de cada novidade desde a última versão
    publicada, o texto completo numa seção que abre e fecha, e como usar. Na primeira publicação, quem lê ainda não
    conhece a ferramenta: vem a descrição do README, e as mudanças da versão ficam só na seção que abre.
    """
    raiz = Path(raiz)
    pronto = raiz / f"RELEASE-{versao}.md"
    if pronto.is_file():
        return pronto.read_text(encoding="utf-8", errors="replace").strip()
    try:
        texto = (raiz / "CHANGELOG.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        texto = ""
    alvo, piso = versao_tupla(versao), versao_tupla(ultima)
    secoes = []
    for parte in re.split(r"^##\s+", texto, flags=re.M)[1:]:
        titulo, _, corpo = parte.partition("\n")
        m = re.match(r"\D{0,3}(\d+(?:\.\d+)*)", titulo.strip())
        numero = versao_tupla(m.group(1)) if m else ()
        if numero and (piso < numero <= alvo if piso else numero == alvo):
            pt, en = _partes_do_idioma(corpo)
            secoes.append({"versao": m.group(1), "pt": _desquebrar(pt), "en": _desquebrar(en)})
    campos = {"nome": nome, "titulo": nome_para_mostrar(nome), "versao": versao, "zip": f"{nome}-Windows-pasta.zip", "tag": "v" + versao,
              "url": f"https://github.com/{repo or DONO_PADRAO + '/' + nome}"}

    def bloco(idioma, readmes):
        t = {k: v.format(**campos) for k, v in TEXTOS_DA_RELEASE[idioma].items()}
        descricao = "" if piso else _citacao_do_readme(raiz, readmes)
        com_texto = [s for s in secoes if s[idioma]]
        if not com_texto and not descricao:
            return ""
        partes = [t["titulo"], descricao]
        resumo = [i for s in com_texto for i in _resumir(s[idioma])]
        completo = "\n\n".join((f"#### {s['versao']}\n\n" if len(com_texto) > 1 else "") + s[idioma] for s in com_texto)

        def escondido(rotulo):
            return f"<details>\n<summary>{rotulo}</summary>\n\n{completo}\n\n</details>"
        if completo and not descricao:
            partes.append(t["novo"])
            curto = resumo and "\n".join(resumo) != completo
            partes += ["\n".join(resumo[:10]), escondido(t["detalhes"])] if curto else [completo]
        partes += [t["usar"], t["exe" if com_exe else "codigo"], t["fim"]]
        if completo and descricao:
            partes.append(escondido(t["nesta"]))
        return "\n\n".join(p for p in partes if p)

    blocos = [bloco("pt", ("README.pt-BR.md",)), bloco("en", ("README.md",))]
    return "\n\n---\n\n".join(b for b in blocos if b)[:120_000]


def nome_para_mostrar(nome: str) -> str:
    """O nome da ferramenta com acento ("Ambario" -> "Ambário"); os "Eternal..." ficam como são."""
    return CATALOGO.get(nome, {}).get("titulo", nome) if nome in OUTROS_NOMES else nome


def _citacao_do_readme(raiz: Path, nomes) -> str:
    """
    O que abre o README: a citação ("> ...") ou, sem ela, o primeiro parágrafo. Num parágrafo só, sem os links para
    arquivos da própria pasta.
    """
    for nome in nomes:
        try:
            readme = (Path(raiz) / nome).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = (re.search(r"^>.*(?:\n>.*)*", readme, flags=re.M)
             or re.search(r"(?<=\n\n)(?:\*\*)?[A-Za-zÀ-ú].+(?:\n.+)*", readme))
        if m:
            texto = " ".join(re.sub(r"^>\s?", "", m.group(0), flags=re.M).split())
            return re.sub(r"\[([^\]]+)\]\((?!https?:)[^)]*\)", r"\1", texto)
    return ""


def descricao_do_repositorio(raiz: Path) -> str:
    """A descrição do README em inglês (ou em português), sem marcação e no tamanho que o GitHub aceita."""
    texto = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", _citacao_do_readme(raiz, ("README.md", "README.pt-BR.md")))
    texto = re.sub(r"[*_`]", "", texto)
    if len(texto) > 340:
        texto = texto[:340].rsplit(" ", 1)[0] + "…"
    return texto


def pasta_do_exe(v: Versao, arquivos: list) -> tuple:
    """
    (pasta, situação): a dist\\<Nome> que pode ir na Release. situação: "ok", "sem" (não foi gerado) ou "velho"
    (algum arquivo do programa é mais novo que o .exe: textos .md e testes não contam).
    """
    pasta = v.raiz / "dist" / v.nome
    exe = pasta / f"{v.nome}.exe"
    if not exe.is_file():
        return None, "sem"
    datas = [a.data for a in arquivos if not a.caminho.lower().endswith((".md", ".bat")) and
             not a.caminho.startswith(("tests/", "docs/", ".git"))]
    if datas and exe.stat().st_mtime + FOLGA_DATA_S < max(datas):
        return pasta, "velho"
    return pasta, "ok"


def social_preview(v: Versao) -> Path | None:
    """
    A imagem que aparece quando alguém compartilha o link do repositório (docs/social-preview.png, 1280x640). O GitHub
    não tem API para ela: a pessoa envia pela página de configurações.
    """
    p = v.raiz / "docs" / "social-preview.png"
    return p if p.is_file() else None


def social_preview_no_ar(gh: GitHub, repos: list) -> dict:
    """{repo: True/False}: quais repositórios já têm a imagem própria (e não a automática do GitHub). A API só lê."""
    validos = [r for r in repos if REPO_VALIDO.fullmatch(r)]
    if not validos:
        return {}
    campos = " ".join(f'r{i}: repository(owner: "{r.split("/")[0]}", name: "{r.split("/")[1]}") '
                      "{ usesCustomOpenGraphImage }" for i, r in enumerate(validos))
    dados = (gh.pedir("POST", "/graphql", {"query": "query { " + campos + " }"}, repetir=True)[0] or {}).get("data") or {}
    return {r: bool(dados[f"r{i}"]["usesCustomOpenGraphImage"]) for i, r in enumerate(validos) if dados.get(f"r{i}")}


def nome_do_zip(v: Versao) -> str:
    return f"{v.nome}-Windows-pasta.zip"


def empacotar(v: Versao, pasta: Path, destino: Path, avisar=None, cancelado=None) -> Path:
    """O zip da dist\\<Nome>, sem o FFmpeg (a licença dele é outra: cada pessoa instala o seu)."""
    arquivos = sorted(p for p in Path(pasta).rglob("*")
                      if p.is_file() and p.name.lower() not in ("ffmpeg.exe", "ffprobe.exe"))
    total, feito = sum(p.stat().st_size for p in arquivos) or 1, 0
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in arquivos:
            if cancelado and cancelado():
                raise Cancelado()
            z.write(p, f"{v.nome}/" + p.relative_to(pasta).as_posix())
            feito += p.stat().st_size
            if avisar:
                avisar(feito, total)
    if destino.stat().st_size > LIMITE_ZIP:
        raise ErroGitHub(_t("O zip do programa passou de 2 GB, o máximo de uma Release."))
    return destino


# ----------------------------------------------------------------------------------------------
# O plano: comparar a pasta com o repositório (só leitura)
# ----------------------------------------------------------------------------------------------

@dataclass
class Plano:
    versao: Versao
    repo: str                               # "EternalTools/EternalDub"
    existe: bool = False
    vazio: bool = False                     # existe, mas sem nenhum commit
    privado: bool = False
    nome_novo: str = ""                     # "EternalTools/OldWebSounding": o repositório (repo) ainda tem o nome antigo
    ramo: str = "main"
    commit: str = ""                        # o commit em que a comparação foi feita
    arvore: str = ""
    novos: list = field(default_factory=list)       # ArquivoLocal
    mudados: list = field(default_factory=list)     # ArquivoLocal
    iguais: int = 0
    so_la: list = field(default_factory=list)       # (caminho, tamanho): só no GitHub
    modos: dict = field(default_factory=dict)       # caminho -> modo do arquivo no Git
    fora: list = field(default_factory=list)        # (caminho, motivo)
    ultima: str = ""                        # a maior versão já publicada em Release
    release: dict | None = None             # a Release desta versão (publicada ou rascunho)
    tag_solta: bool = False                 # a tag existe sem Release
    github_gera_exe: bool = False           # há uma receita do GitHub Actions que gera o .exe quando sai uma tag
    receita_atende: bool = False            # e que também atende a um pedido, para uma versão já publicada
    pasta_exe: Path | None = None
    situacao_exe: str = "sem"
    notas: str = ""
    descricao: str = ""

    @property
    def tag(self) -> str:
        return "v" + self.versao.texto

    @property
    def destino(self) -> str:
        """O endereço em que o repositório fica depois de publicar."""
        return self.nome_novo or self.repo

    def e_do_nome_antigo(self, caminho: str) -> bool:
        """Um arquivo que ficou para trás na mudança de nome (EternalFlash_gui.py)."""
        return bool(self.nome_novo) and self.repo.split("/")[1].lower() in caminho.lower()

    @property
    def release_publicada(self) -> bool:
        return bool(self.release) and not self.release.get("draft")

    @property
    def zip_ja_la(self) -> bool:
        return any(a.get("name") == nome_do_zip(self.versao) and a.get("state", "uploaded") == "uploaded"
                   for a in (self.release or {}).get("assets") or [])

    @property
    def pode_pedir_exe(self) -> bool:
        """A versão saiu sem o programa pronto, e o GitHub sabe gerar."""
        return self.release_publicada and self.receita_atende and not self.zip_ja_la

    @property
    def versao_antiga(self) -> bool:
        """A pasta tem uma versão mais velha que a já publicada."""
        return bool(self.ultima) and versao_tupla(self.ultima) > self.versao.numero


REPO_VALIDO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")


def _versao_da_tag(tag: str) -> str:
    m = re.fullmatch(r"[vV]?(\d+(?:\.\d+)*)", tag or "")
    return m.group(1) if m else ""


def _releases(gh: GitHub, repo: str) -> list:
    return gh.talvez(f"/repos/{repo}/releases?per_page=50") or []


def _maior_versao(releases: list) -> str:
    versoes = [_versao_da_tag(r.get("tag_name")) for r in releases if not r.get("draft")]
    return max((v for v in versoes if v), key=versao_tupla, default="")


def _com_nome_antigo(gh: GitHub, repo: str) -> dict | None:
    """O repositório que ainda está com o nome antigo da ferramenta, se ela mudou de nome e o novo não existe."""
    dono, nome = repo.split("/", 1)
    for antigo, novo in NOMES_ANTIGOS.items():
        if novo == nome:
            info = gh.talvez(f"/repos/{dono}/{antigo}")
            if info:
                return info
    return None


def situacao(gh: GitHub, repo: str) -> dict:
    """Um resumo rápido para a lista: {"existe", "ultima", "repo"}."""
    info = gh.talvez(f"/repos/{repo}") or _com_nome_antigo(gh, repo)
    if not info:
        return {"existe": False, "ultima": "", "repo": repo}
    return {"existe": True, "repo": info["full_name"], "ultima": _maior_versao(_releases(gh, info["full_name"]))}


def _mesmo_conteudo(a: ArquivoLocal, sha: str) -> bool:
    """Igual byte a byte, ou só com o fim de linha trocado pelo Git (menos nos .bat, que precisam do CRLF)."""
    if a.sha == sha:
        return True
    return bool(a.sha_lf) and a.sha_lf == sha and not a.caminho.lower().endswith((".bat", ".cmd"))


def montar_plano(gh: GitHub, v: Versao, repo: str, avisar=None) -> Plano:
    """Compara a pasta com o repositório. Não grava nada."""
    if not REPO_VALIDO.match(repo):
        raise ErroGitHub(_t("Escreva o repositório como Dono/Nome (ex.: EternalTools/EternalDub)."))
    avisar = avisar or (lambda *_: None)
    avisar(_t("Lendo a pasta…"))
    arquivos, excluidos = listar_arquivos(v.raiz, cancelado=gh.cancelado)
    plano = Plano(v, repo, fora=excluidos, descricao=descricao_do_repositorio(v.raiz))
    plano.pasta_exe, plano.situacao_exe = pasta_do_exe(v, arquivos)

    avisar(_t("Comparando com o GitHub…"))
    info = gh.talvez(f"/repos/{repo}")
    if not info:
        info = _com_nome_antigo(gh, repo)
        if info and v.nome == repo.split("/")[1]:
            plano.nome_novo = repo
    la = {}
    if info:
        plano.existe, plano.repo = True, info["full_name"]
        plano.privado, plano.ramo = bool(info.get("private")), info.get("default_branch") or "main"
        if info.get("archived"):
            raise ErroGitHub(_t("O repositório está arquivado (só leitura) no GitHub."))
        if gh.chave and not (info.get("permissions") or {}).get("push", True):
            raise ErroGitHub(_t("A sua conta não pode gravar em {repo}.", repo=plano.repo))
        ref = gh.talvez(f"/repos/{plano.repo}/git/ref/heads/" + urllib.parse.quote(plano.ramo))
        plano.vazio = not ref
        if ref:
            plano.commit = ref["object"]["sha"]
            plano.arvore = gh.pedir("GET", f"/repos/{plano.repo}/git/commits/{plano.commit}")[0]["tree"]["sha"]
            la = _ler_arvore(gh, plano.repo, plano.arvore)
        releases = _releases(gh, plano.repo)
        plano.ultima = _maior_versao(releases)
        plano.release = next((r for r in releases if r.get("tag_name") == plano.tag), None)
        if v.texto and not plano.release_publicada:
            plano.tag_solta = bool(gh.talvez(f"/repos/{plano.repo}/git/ref/tags/{plano.tag}"))

    daqui = set()
    for a in arquivos:
        daqui.add(a.caminho)
        if a.caminho not in la:
            plano.novos.append(a)
        elif _mesmo_conteudo(a, la[a.caminho]["sha"]):
            plano.iguais += 1
        else:
            plano.mudados.append(a)
    receitas = _receitas(gh, plano.repo, arquivos, la)
    plano.github_gera_exe = any(re.search(rb"^\s+tags:", t, flags=re.M) for t in receitas)
    plano.receita_atende = any(EVENTO_EXE.encode() in t for t in receitas)
    plano.modos = {c: e["mode"] for c, e in la.items()}
    plano.so_la = [(c, e.get("size") or 0) for c, e in sorted(la.items())
                   if c not in daqui and not c.startswith(".github/")]
    if v.texto:
        com_exe = plano.github_gera_exe or plano.situacao_exe == "ok"
        plano.notas = notas_da_release(v.raiz, v.nome, v.texto, plano.ultima, com_exe, plano.destino)
    return plano


def _ler_arvore(gh: GitHub, repo: str, sha: str) -> dict:
    """{caminho: item} com todos os arquivos de uma árvore."""
    dados = gh.pedir("GET", f"/repos/{repo}/git/trees/{sha}?recursive=1")[0]
    if dados.get("truncated"):
        raise ErroGitHub(_t("O repositório tem arquivos demais para comparar."))
    return {e["path"]: e for e in dados["tree"] if e["type"] == "blob"}


RECEITA = re.compile(r"\.github/workflows/[^/]+\.ya?ml")


EVENTO_EXE = "gerar-exe"                   # o nome do pedido, na receita (repository_dispatch)


def _receitas(gh: GitHub, repo: str, arquivos: list, la: dict) -> list:
    """Os textos das receitas do GitHub Actions que geram o .exe (as da pasta ou, sem elas, as do repositório)."""
    textos = [a.origem.read_bytes() for a in arquivos if RECEITA.fullmatch(a.caminho)]
    if not textos:
        textos = [base64.b64decode(gh.pedir("GET", f"/repos/{repo}/git/blobs/{e['sha']}")[0]["content"])
                  for c, e in la.items() if RECEITA.fullmatch(c)]
    return [t for t in textos if re.search(rb"(?i)pyinstaller", t)]


# ----------------------------------------------------------------------------------------------
# Publicar
# ----------------------------------------------------------------------------------------------

@dataclass
class Escolha:
    """O que a pessoa marcou na janela."""
    enviar: set                      # caminhos (novos e mudados)
    apagar: set = field(default_factory=set)
    release: bool = False
    notas: str = ""
    anexar_exe: bool = False
    pedir_exe: bool = False          # o GitHub gera o .exe de uma versão que já saiu
    privado: bool = False            # só para repositório novo
    trocar_texto: bool = False       # notas vira o texto da Release que já está publicada


@dataclass
class Resultado:
    repo: str
    commit: str = ""                 # "" se não havia nada para enviar
    conferidos: int = 0
    release_url: str = ""
    anexo: str = ""
    pedido: bool = False             # o GitHub começou a gerar o .exe
    texto: bool = False              # o texto da Release publicada foi trocado

    @property
    def url(self) -> str:
        return self.release_url or f"https://github.com/{self.repo}"


def mensagem_do_commit(plano: Plano) -> str:
    nome = plano.versao.nome + (f" {plano.versao.texto}" if plano.versao.texto else "")
    return nome + (_t(" (ajustes)") if plano.release_publicada else "")


def publicar(gh: GitHub, plano: Plano, escolha: Escolha, avisar=None) -> Resultado:
    """
    Faz o que foi marcado. avisar(texto, feito, total) acompanha (total 0 = sem medida).
    Cancelar ou cair a internet antes do fim não deixa nada pela metade à vista: o ramo só passa para o commit novo
    depois de conferido, e a Release só deixa de ser rascunho depois do zip.
    """
    avisar = avisar or (lambda *_: None)
    v = plano.versao
    por_caminho = {a.caminho: a for a in plano.novos + plano.mudados}
    arquivos = [por_caminho[c] for c in sorted(escolha.enviar)]
    bloqueado = next((a for a in arquivos if a.segredo), None)
    if bloqueado:
        raise ErroGitHub(_t("{arquivo} tem uma chave ou senha ({tipo}) e não pode ser publicado.",
                            arquivo=bloqueado.caminho, tipo=bloqueado.segredo))
    if not plano.existe and not arquivos:
        raise ErroGitHub(_t("Marque pelo menos um arquivo."))

    # o zip é feito antes de mexer no GitHub: se faltar espaço ou o .exe sumir, nada foi publicado
    com_zip = escolha.anexar_exe and plano.pasta_exe is not None and (escolha.release or plano.release_publicada)
    with tempfile.TemporaryDirectory(prefix="eternaltools-", ignore_cleanup_errors=True) as tmp:
        pacote = None
        if com_zip:
            pacote = empacotar(v, plano.pasta_exe, Path(tmp) / nome_do_zip(v),
                               lambda f, t: avisar(_t("Compactando o .exe…"), f, t), gh.cancelado)

        resultado = Resultado(plano.repo)
        if not plano.existe:
            avisar(_t("Criando o repositório…"), 0, 0)
            _criar_repositorio(gh, plano, escolha.privado)
            resultado.repo = plano.repo
        elif plano.nome_novo:
            avisar(_t("Mudando o nome do repositório…"), 0, 0)
            _renomear(gh, plano)
            resultado.repo = plano.repo
        if plano.vazio and arquivos:
            _primeiro_commit(gh, plano)
        cabeca = _cabeca(gh, plano) if not plano.vazio else ""
        if arquivos or escolha.apagar:
            resultado.commit = _enviar(gh, plano, arquivos, escolha.apagar, cabeca, avisar)
            resultado.conferidos = len(arquivos)
            cabeca = resultado.commit or cabeca
        if escolha.release and not plano.release_publicada:
            _publicar_release(gh, plano, escolha.notas, cabeca, pacote, resultado, avisar)
        elif pacote and plano.release_publicada:
            _anexar(gh, plano.repo, plano.release, pacote, avisar)
            resultado.release_url, resultado.anexo = plano.release["html_url"], pacote.name
        elif escolha.pedir_exe and plano.pode_pedir_exe:
            _pedir_exe(gh, plano, avisar)
            resultado.release_url, resultado.pedido = plano.release["html_url"], True
        if escolha.trocar_texto and plano.release_publicada:
            avisar(_t("Trocando o texto da Release…"), 0, 0)
            _trocar_texto(gh, plano, escolha.notas)
            resultado.release_url, resultado.texto = plano.release["html_url"], True
    return resultado


def _pedir_exe(gh: GitHub, plano: Plano, avisar):
    """Pede ao GitHub Actions o .exe desta versão e, nas notas dela, troca "baixe o código" por "baixe o programa"."""
    avisar(_t("Pedindo o .exe ao GitHub…"), 0, 0)
    gh.pedir("POST", f"/repos/{plano.repo}/dispatches", {"event_type": EVENTO_EXE, "client_payload": {"tag": plano.tag}})
    antes = plano.release.get("body") or ""
    depois = trocar_como_usar(antes, plano.versao.nome)
    if depois != antes:
        _trocar_texto(gh, plano, depois)


def trocar_como_usar(notas: str, nome: str) -> str:
    """As notas montadas quando não havia .exe mandam baixar o código, e as da 1.5 não citam o EternalTools: as duas
    passam a indicar primeiro o EternalTools e depois o zip."""
    notas = notas.replace("\r\n", "\n")
    for t in TEXTOS_DA_RELEASE.values():
        campos = {"nome": nome, "zip": f"{nome}-Windows-pasta.zip"}
        for antigo in ("codigo", "exe_1_5"):
            notas = notas.replace(t[antigo].format(**campos), t["exe"].format(**campos))
    return notas


def texto_novo(plano: Plano) -> str:
    """O texto que a Release publicada deveria ter, se for diferente do que está lá: o RELEASE-<versão>.md da pasta ou o
    "como usar" de hoje. "" se não há o que trocar."""
    if not plano.release_publicada:
        return ""
    v, la = plano.versao, (plano.release.get("body") or "").replace("\r\n", "\n").strip()
    if (v.raiz / f"RELEASE-{v.texto}.md").is_file():
        novo = notas_da_release(v.raiz, v.nome, v.texto)
    else:
        novo = trocar_como_usar(la, v.nome) if plano.zip_ja_la else la
    return novo if novo.strip() != la else ""


def _trocar_texto(gh: GitHub, plano: Plano, texto: str):
    plano.release = gh.pedir("PATCH", f"/repos/{plano.repo}/releases/{plano.release['id']}", {"body": texto},
                             repetir=True)[0]


def _criar_repositorio(gh: GitHub, plano: Plano, privado: bool):
    dono, nome = plano.repo.split("/")
    corpo = {"name": nome, "description": plano.descricao, "private": privado, "auto_init": True, "has_wiki": False}
    proprio = gh.usuario()["login"].lower() == dono.lower()
    info = gh.pedir("POST", "/user/repos" if proprio else f"/orgs/{dono}/repos", corpo)[0]
    plano.existe, plano.repo, plano.privado = True, info["full_name"], bool(info.get("private"))
    plano.ramo = info.get("default_branch") or "main"
    for _ in range(10):                      # o primeiro commit (auto_init) às vezes demora um instante
        ref = gh.talvez(f"/repos/{plano.repo}/git/ref/heads/" + urllib.parse.quote(plano.ramo))
        if ref:
            plano.commit = ref["object"]["sha"]
            return
        gh._esperar(1)
    raise ErroGitHub(_t("O repositório foi criado, mas ainda não respondeu. Clique em Publicar de novo."))


def _renomear(gh: GitHub, plano: Plano):
    """Troca o nome do repositório. Estrelas, versões e histórico ficam, e o GitHub desvia os endereços antigos."""
    info = gh.pedir("PATCH", f"/repos/{plano.repo}", {"name": plano.nome_novo.split("/")[1], "description": plano.descricao})[0]
    plano.repo, plano.nome_novo = info["full_name"], ""


def _primeiro_commit(gh: GitHub, plano: Plano):
    """A API do Git não funciona em repositório sem nenhum commit: um README provisório resolve."""
    corpo = {"message": plano.versao.nome, "content": base64.b64encode(b"# " + plano.versao.nome.encode()).decode()}
    dados = gh.pedir("PUT", f"/repos/{plano.repo}/contents/README.md", corpo)[0]
    plano.vazio, plano.commit = False, dados["commit"]["sha"]


def _cabeca(gh: GitHub, plano: Plano) -> str:
    """O commit atual do ramo, que precisa ser o mesmo da comparação."""
    ref = gh.pedir("GET", f"/repos/{plano.repo}/git/ref/heads/" + urllib.parse.quote(plano.ramo))[0]
    if ref["object"]["sha"] != plano.commit:
        raise ErroGitHub(_t("O repositório mudou no GitHub depois da comparação. Compare de novo antes de publicar."))
    return ref["object"]["sha"]


def _ler_para_enviar(a: ArquivoLocal) -> bytes:
    try:
        dados = a.origem.read_bytes()
    except OSError as erro:
        raise ErroGitHub(_t("Não consegui ler {arquivo}.\n\n{erro}", arquivo=a.caminho, erro=erro)) from None
    if sha_do_blob(dados) != a.sha:
        raise ErroGitHub(_t("{arquivo} mudou no computador depois da comparação. Compare de novo antes de publicar.",
                            arquivo=a.caminho))
    return dados


def _enviar(gh: GitHub, plano: Plano, arquivos: list, apagar: set, cabeca: str, avisar) -> str:
    """Um commit com tudo. Devolve o sha dele ('' se a árvore já era igual)."""
    repo, total = f"/repos/{plano.repo}/git", len(arquivos)
    base = gh.pedir("GET", f"{repo}/commits/{cabeca}")[0]["tree"]["sha"]
    arvore, lote, tamanho = base, [{"path": c, "mode": "100644", "type": "blob", "sha": None} for c in sorted(apagar)], 0

    def fechar_lote():
        nonlocal arvore, lote, tamanho
        if lote:
            arvore = gh.pedir("POST", f"{repo}/trees", {"base_tree": arvore, "tree": lote}, repetir=True, tempo=180)[0]["sha"]
            lote, tamanho = [], 0

    for i, a in enumerate(arquivos):
        avisar(_t("Enviando {arquivo}", arquivo=a.caminho), i, total)
        dados = _ler_para_enviar(a)
        modo = plano.modos.get(a.caminho) or ("100755" if a.caminho.endswith(".sh") else "100644")
        item = {"path": a.caminho, "mode": modo, "type": "blob"}
        if len(dados) <= LIMITE_TEXTO_INLINE and eh_texto(dados):
            item["content"] = dados.decode("utf-8")
            tamanho += len(dados)
        else:
            blob = gh.pedir("POST", f"{repo}/blobs", {"content": base64.b64encode(dados).decode(), "encoding": "base64"},
                            repetir=True, tempo=300)[0]
            item["sha"] = blob["sha"]
        lote.append(item)
        if tamanho >= LOTE_ARVORE:
            fechar_lote()
    fechar_lote()

    avisar(_t("Conferindo no GitHub…"), total, total)
    gravada = _ler_arvore(gh, plano.repo, arvore)
    errados = [a.caminho for a in arquivos if gravada.get(a.caminho, {}).get("sha") != a.sha]
    errados += [c for c in apagar if c in gravada]
    if errados:
        raise ErroGitHub(_t("O GitHub gravou {n} arquivo(s) diferente(s) do computador (ex.: {ex}). Nada foi publicado.",
                            n=len(errados), ex=errados[0]))
    if arvore == base:
        return ""
    commit = gh.pedir("POST", f"{repo}/commits", {"message": mensagem_do_commit(plano), "tree": arvore,
                                                  "parents": [cabeca]}, repetir=True)[0]["sha"]
    try:
        gh.pedir("PATCH", f"{repo}/refs/heads/" + urllib.parse.quote(plano.ramo), {"sha": commit, "force": False},
                 repetir=True)
    except ErroGitHub as erro:
        if erro.status in (409, 422):
            raise ErroGitHub(_t("O GitHub não deixou atualizar o ramo {ramo}: ele mudou agora ou está protegido.\n\n"
                                "{erro}", ramo=plano.ramo, erro=erro), erro.status) from None
        raise
    plano.commit = commit                        # se a Release falhar, a próxima tentativa parte daqui
    return commit


def _anexar(gh: GitHub, repo: str, release: dict, pacote: Path, avisar):
    for a in release.get("assets") or []:
        if a.get("name") == pacote.name:         # sobra de um envio interrompido
            gh.pedir("DELETE", f"/repos/{repo}/releases/assets/{a['id']}")
    gh.enviar_anexo(repo, release["id"], pacote.name, pacote,
                    lambda f, t: avisar(_t("Enviando o .exe…"), f, t))


def _publicar_release(gh: GitHub, plano: Plano, notas: str, commit: str, pacote, resultado: Resultado, avisar):
    """Rascunho -> anexo -> publicada. Um rascunho que sobrou de uma tentativa anterior é reaproveitado."""
    avisar(_t("Criando a Release {tag}…", tag=plano.tag), 0, 0)
    corpo = {"tag_name": plano.tag, "target_commitish": commit, "name": f"{nome_para_mostrar(plano.versao.nome)} {plano.versao.texto}",
             "body": notas, "draft": True, "prerelease": False}
    base = f"/repos/{plano.repo}/releases"
    if plano.release:
        rel = gh.pedir("PATCH", f"{base}/{plano.release['id']}", corpo, repetir=True)[0]
    else:
        rel = gh.pedir("POST", base, corpo)[0]
    plano.release = rel                          # se algo falhar daqui em diante, a próxima tentativa continua deste
    if pacote:
        _anexar(gh, plano.repo, rel, pacote, avisar)
        resultado.anexo = pacote.name
    avisar(_t("Publicando a Release…"), 0, 0)
    final = {"draft": False, "make_latest": "false" if plano.versao_antiga else "true"}
    rel = gh.pedir("PATCH", f"{base}/{rel['id']}", final, repetir=True)[0]
    plano.release = rel
    resultado.release_url = rel["html_url"]
