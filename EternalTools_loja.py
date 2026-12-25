# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalTools_loja.py - acha, baixa, confere e instala as ferramentas (a parte que não depende da janela).

O catálogo é a própria organização no GitHub: toda ferramenta da família que tiver uma Release com o programa pronto
("<Nome>-Windows-pasta.zip") pode ser instalada. Uma ferramenta nova aparece sozinha, sem atualizar o EternalTools.

  * atualizar_catalogo() / ler_catalogo()   o que existe e em que versão (guardado em disco por algumas horas);
  * instalar()      baixa o zip, confere o SHA-256 que o GitHub informa, extrai e só então põe a pasta no lugar:
                    uma instalação interrompida nunca deixa uma ferramenta pela metade;
  * desinstalar()   só mexe em pastas que ele mesmo instalou (as que têm o arquivo MARCA);
  * FFmpeg          baixado uma vez, para todas as ferramentas, se o computador ainda não tiver.

Só usa a biblioteca padrão do Python.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

from EternalTools_core import (CATALOGO, NOME_APP, NOMES_ANTIGOS, OUTROS_NOMES, PADRAO_VERSAO, VERSAO, Versao, nome_atual,
                               pasta_de_dados, versao_tupla)
from EternalTools_github import DONO_PADRAO, Cancelado, ErroGitHub, GitHub, contexto_seguro
from EternalTools_idioma import _t

MARCA = ".eternaltools.json"              # dentro de cada pasta instalada por aqui
VALIDADE_CATALOGO_S = 4 * 3600            # com o programa aberto
VALIDADE_AO_ABRIR_S = 10 * 60             # ao abrir: quem acabou de saber de uma versão nova quer vê-la já
ENDERECO_DOWNLOAD = "https://github.com/"
# sem os nomes antigos: quem mudou de nome aparece so com o novo
NOME_FERRAMENTA = re.compile("(?!(?:" + "|".join(NOMES_ANTIGOS) + r")\Z)(?:Eternal[A-Za-z0-9]+|" + "|".join(OUTROS_NOMES) + r")\Z")

# O FFmpeg do gyan.dev (o mesmo do "winget install Gyan.FFmpeg"), numa versão em que as ferramentas foram usadas
FFMPEG_VERSAO = "9.0.2"
FFMPEG_URL = ("https://github.com/GyanD/codexffmpeg/releases/download/"
              f"{FFMPEG_VERSAO}/ffmpeg-{FFMPEG_VERSAO}-essentials_build.zip")
FFMPEG_SHA256 = "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba"
FFMPEG_TAMANHO = 114_000_000


@dataclass
class Oferta:
    """Uma ferramenta que dá para instalar, na versão mais nova publicada."""
    id: str
    versao: str
    url: str
    tamanho: int
    sha256: str
    descricao: str = ""
    pagina: str = ""

    @property
    def numero(self) -> tuple:
        return versao_tupla(self.versao)


def precisa_de_ffmpeg(fid: str) -> bool:
    """Na dúvida (ferramenta nova, fora do CATALOGO), sim."""
    return bool(CATALOGO.get(fid, {}).get("ffmpeg", True))


# ----------------------------------------------------------------------------------------------
# Catálogo
# ----------------------------------------------------------------------------------------------

def _arquivo_catalogo() -> Path:
    return pasta_de_dados() / "catalogo.json"


def nome_do_pacote(fid: str) -> str:
    """O arquivo da Release que serve para instalar (o do próprio EternalTools é o instalador)."""
    return "EternalTools-Instalador.exe" if fid == NOME_APP else f"{fid}-Windows-pasta.zip"


def _oferta_da_release(repo: dict, releases: list) -> Oferta | None:
    """A Release publicada mais nova que já tem o programa pronto."""
    fid, melhor = repo["name"], None
    for r in releases:
        m = re.fullmatch(r"[vV]?(\d+(?:\.\d+)*)", r.get("tag_name") or "")
        if not m or r.get("draft") or r.get("prerelease"):
            continue
        for a in r.get("assets") or []:
            digest = a.get("digest") or ""
            if a.get("name") == nome_do_pacote(fid) and a.get("state") == "uploaded" and digest.startswith("sha256:"):
                o = Oferta(fid, m.group(1), a["browser_download_url"], int(a["size"]), digest[7:].lower(),
                           repo.get("description") or "", r.get("html_url") or "")
                if melhor is None or o.numero > melhor.numero:
                    melhor = o
    return melhor


class _SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def _oferta_sem_api(fid: str, dono: str, seguro) -> Oferta | None:
    """A versão mais nova pelos endereços de download, que não contam na cota da API: ".../releases/latest/download/X"
    desvia para ".../releases/download/v1.8.2/X". O SHA-256 não vem por aqui (o tamanho e o CRC do zip valem)."""
    base, arquivo = f"{ENDERECO_DOWNLOAD}{dono}/{fid}/releases", nome_do_pacote(fid)
    pedido = {"method": "HEAD", "headers": {"User-Agent": NOME_APP}}
    try:
        urllib.request.build_opener(_SemDesvio(), urllib.request.HTTPSHandler(context=seguro)).open(
            urllib.request.Request(f"{base}/latest/download/{arquivo}", **pedido), timeout=30).close()
        return None
    except urllib.error.HTTPError as e:
        url = e.headers.get("Location") or ""
    m = re.fullmatch(re.escape(base) + r"/download/v?(\d+(?:\.\d+)*)/" + re.escape(arquivo), url)
    if not m:
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, **pedido), timeout=30, context=seguro) as r:
            return Oferta(fid, m.group(1), url, int(r.headers["Content-Length"]), "", "", f"{base}/latest")
    except urllib.error.HTTPError:
        return None                                      # a versão saiu, mas o programa ainda não está lá


def _catalogo_sem_api(gh: GitHub, dono: str) -> list:
    """O catálogo quando a cota do GitHub acabou (60 pedidos por hora, somando todos que dividem o mesmo endereço de
    internet). Só vê as ferramentas conhecidas; de cada uma, fica a mais nova entre esta resposta e a guardada."""
    guardadas = {o.id: o for o in ler_catalogo()[1]}
    seguro, ofertas = contexto_seguro(), []
    for fid in dict.fromkeys([NOME_APP, *CATALOGO, *guardadas]):
        if gh.cancelado():
            raise Cancelado()
        if not NOME_FERRAMENTA.match(fid):
            continue
        velha = guardadas.get(fid)
        try:
            nova = _oferta_sem_api(fid, dono, seguro)
        except (OSError, http.client.HTTPException) as e:
            raise ErroGitHub(_t("Sem resposta do GitHub. Confira a internet.\n\n{erro}",
                                erro=getattr(e, "reason", e))) from None
        if nova and velha and velha.numero >= nova.numero:
            nova = velha
        elif nova and velha:
            nova.descricao = velha.descricao
        if nova or velha:
            ofertas.append(nova or velha)
    return ofertas


def atualizar_catalogo(gh: GitHub, dono: str = DONO_PADRAO) -> list:
    """Pergunta ao GitHub o que há para instalar e guarda a resposta."""
    try:
        ofertas = _catalogo_da_api(gh, dono)
    except ErroGitHub as erro:
        if erro.status not in (403, 429) and erro.status < 500:
            raise
        ofertas = _catalogo_sem_api(gh, dono)
    destino = _arquivo_catalogo()
    destino.parent.mkdir(parents=True, exist_ok=True)
    provisorio = destino.with_suffix(".tmp")
    provisorio.write_text(json.dumps({"quando": time.time(), "launcher": VERSAO, "ofertas": [asdict(o) for o in ofertas]}, indent=1),
                          encoding="utf-8")
    os.replace(provisorio, destino)
    return ofertas


def _catalogo_da_api(gh: GitHub, dono: str) -> list:
    repos = gh.pedir("GET", f"/orgs/{dono}/repos?per_page=100&type=public")[0]
    ofertas = []
    for repo in repos:
        if not NOME_FERRAMENTA.match(repo["name"]) or repo.get("archived"):
            continue
        releases = gh.talvez(f"/repos/{repo['full_name']}/releases?per_page=8") or []
        o = _oferta_da_release(repo, releases)
        if o:
            ofertas.append(o)
    return ofertas


def ler_catalogo() -> tuple:
    """
    (idade em segundos, ofertas) do que está guardado; (None, []) se não houver. O que outra versão do EternalTools
    guardou serve para mostrar, mas conta como vencido: ela podia não conhecer uma ferramenta que esta conhece.
    """
    try:
        d = json.loads(_arquivo_catalogo().read_text(encoding="utf-8"))
        idade = max(0.0, time.time() - float(d["quando"])) if d.get("launcher") == VERSAO else float("inf")
        return idade, [Oferta(**o) for o in d["ofertas"] if NOME_FERRAMENTA.match(o["id"])]
    except (OSError, ValueError, KeyError, TypeError):
        return None, []


# ----------------------------------------------------------------------------------------------
# Baixar
# ----------------------------------------------------------------------------------------------

def baixar(url: str, destino: Path, tamanho: int, sha256: str, avisar=None, cancelado=None, esperar=time.sleep):
    """
    Baixa para destino e confere o tamanho e o SHA-256 (quando se sabe qual é). Se a internet cair no meio, continua de onde parou (até 6 vezes sem
    avançar). Nenhuma chave de acesso vai nestes pedidos.
    """
    avisar, cancelado = avisar or (lambda *_: None), cancelado or (lambda: False)
    destino.unlink(missing_ok=True)
    feito, falhas, total = 0, 0, tamanho
    seguro = contexto_seguro()
    while True:
        if cancelado():
            raise Cancelado()
        cab = {"User-Agent": NOME_APP, "Accept": "application/octet-stream"}
        if feito:
            cab["Range"] = f"bytes={feito}-"
        antes = feito
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=30, context=seguro) as r:
                if feito and r.status != 206:
                    feito = 0                                # o servidor recomeçou do zero
                if r.headers.get("Content-Length"):
                    total = feito + int(r.headers["Content-Length"])
                with open(destino, "ab" if feito else "wb") as f:
                    while True:
                        if cancelado():
                            raise Cancelado()
                        pedaco = r.read(256 * 1024)
                        if not pedaco:
                            break
                        f.write(pedaco)
                        feito += len(pedaco)
                        avisar(feito, total)
            if feito >= total:
                break
            erro = _t("a conexão caiu")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ErroGitHub(_t("O arquivo não está mais no GitHub. Procure atualizações e tente de novo."), 404) from None
            erro = f"HTTP {e.code}"
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError, ssl.SSLError) as e:
            erro = str(getattr(e, "reason", e))
        except OSError as e:
            raise ErroGitHub(_t("Não consegui gravar o arquivo baixado.\n\n{erro}", erro=e)) from None
        falhas = 0 if feito > antes else falhas + 1
        if falhas >= 6:
            raise ErroGitHub(_t("O download parou. Confira a internet e tente de novo.\n\n{erro}", erro=erro))
        esperar(min(8, 1 + falhas * 1.5))
    if not sha256:
        if feito != tamanho:
            destino.unlink(missing_ok=True)
            raise ErroGitHub(_t("O arquivo baixado veio diferente do que está no GitHub e foi descartado. Tente de novo."))
        return
    soma = hashlib.sha256()
    with open(destino, "rb") as f:
        for pedaco in iter(lambda: f.read(1024 * 1024), b""):
            soma.update(pedaco)
    if soma.hexdigest() != sha256.lower():
        destino.unlink(missing_ok=True)
        raise ErroGitHub(_t("O arquivo baixado veio diferente do que está no GitHub e foi descartado. Tente de novo."))


def extrair(arquivo: Path, destino: Path, avisar=None, cancelado=None, escolher=None):
    """
    Extrai um zip, recusando caminhos que saiam da pasta de destino. escolher(nome) -> novo nome relativo, ou None
    para pular (para tirar só alguns arquivos).
    """
    destino = Path(destino).resolve()
    with zipfile.ZipFile(arquivo) as z:
        itens = z.infolist()
        total, feito = sum(i.file_size for i in itens) or 1, 0
        for i in itens:
            nome = i.filename.replace("\\", "/")
            if escolher:
                nome = escolher(nome)
                if not nome:
                    continue
            alvo = (destino / nome).resolve()
            if alvo != destino and destino not in alvo.parents:
                raise ErroGitHub(_t("O zip tem um caminho inválido: {nome}", nome=i.filename))
            if nome.endswith("/"):
                alvo.mkdir(parents=True, exist_ok=True)
                continue
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as origem, open(alvo, "wb") as f:
                while True:
                    if cancelado and cancelado():
                        raise Cancelado()
                    pedaco = origem.read(1024 * 1024)
                    if not pedaco:
                        break
                    f.write(pedaco)
                    feito += len(pedaco)
                    if avisar:
                        avisar(feito, total)


def _espaco(pasta: Path, precisa: int):
    livre = shutil.disk_usage(pasta).free
    if livre < precisa:
        raise ErroGitHub(_t("Falta espaço no disco: são precisos uns {precisa} MB e há {livre} MB livres.",
                            precisa=precisa // 10 ** 6, livre=livre // 10 ** 6))


def _renomear(de: Path, para: Path, tentativas: int = 12):
    """O antivírus costuma segurar por um instante arquivos que acabaram de ser gravados."""
    for n in range(tentativas):
        try:
            os.rename(de, para)
            return
        except PermissionError:
            if n == tentativas - 1:
                raise
            time.sleep(0.25 * (n + 1))


# ----------------------------------------------------------------------------------------------
# Instalar e desinstalar
# ----------------------------------------------------------------------------------------------

def instalada_por_aqui(pasta: Path) -> bool:
    return (Path(pasta) / MARCA).is_file()


def instalar(o: Oferta, pasta: Path, avisar=None, cancelado=None) -> Path:
    """
    Instala a oferta em pasta\\<Nome>-<versão> e tira as versões antigas que foram instaladas por aqui. avisar(fase,
    feito, total), com fase "baixar" ou "extrair". Devolve a pasta.
    """
    avisar = avisar or (lambda *_: None)
    pasta = Path(pasta)
    final = pasta / f"{o.id}-{o.versao}"
    if not PADRAO_VERSAO.match(final.name) or not o.url.startswith(f"{ENDERECO_DOWNLOAD}{DONO_PADRAO}/{o.id}/releases/download/"):
        raise ErroGitHub(_t("Endereço de download inesperado: {url}", url=o.url))
    if final.exists():
        raise ErroGitHub(_t("A pasta {nome} já existe.", nome=final.name))
    pasta.mkdir(parents=True, exist_ok=True)
    _espaco(pasta, o.tamanho * 4)
    trabalho = pasta / f".instalando-{o.id}"
    shutil.rmtree(trabalho, ignore_errors=True)
    trabalho.mkdir(parents=True, exist_ok=True)
    try:
        pacote, novo = trabalho / "pacote.zip", trabalho / "novo"
        baixar(o.url, pacote, o.tamanho, o.sha256, lambda f, t: avisar("baixar", f, t), cancelado)
        extrair(pacote, novo, lambda f, t: avisar("extrair", f, t), cancelado)
        if not any(p.is_file() for p in (novo / o.id / f"{o.id}.exe", novo / f"{o.id}.exe")):
            raise ErroGitHub(_t("O zip não tem o {nome}.exe.", nome=o.id))
        (novo / MARCA).write_text(json.dumps({"id": o.id, "versao": o.versao, "sha256": o.sha256,
                                              "instalado_em": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
        _renomear(novo, final)
    except OSError as erro:
        raise ErroGitHub(_t("Não consegui instalar em {pasta}.\n\n{erro}", pasta=pasta, erro=erro)) from None
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)
    tirar_antigas(pasta, o.id, o.numero)
    return final


def _tirar_do_lugar(pasta: Path) -> bool:
    """Renomeia e depois apaga: se o programa estiver aberto, o Windows recusa já no nome e nada fica pela metade."""
    alvo = pasta.with_name(f".apagar-{pasta.name}-{time.time_ns()}")
    try:
        os.rename(pasta, alvo)
    except OSError:
        return False
    shutil.rmtree(alvo, ignore_errors=True)
    return True


def tirar_antigas(pasta: Path, fid: str, atual: tuple):
    """Apaga as versões mais velhas instaladas por aqui (as que estão abertas ficam para a próxima vez)."""
    for sub in _pastas(pasta):
        m = PADRAO_VERSAO.match(sub.name)
        if m and nome_atual(m.group(1)) == fid and versao_tupla(m.group(2)) < atual and instalada_por_aqui(sub):
            _tirar_do_lugar(sub)


def _pastas(pasta: Path) -> list:
    try:
        return [d for d in Path(pasta).iterdir() if d.is_dir()]
    except OSError:
        return []


def arrumar(pasta: Path, ferramentas: list):
    """Ao abrir: apaga sobras de instalações interrompidas e versões antigas que estavam abertas da última vez."""
    for sub in _pastas(pasta):
        if sub.name.startswith((".instalando-", ".apagar-")):
            shutil.rmtree(sub, ignore_errors=True)
    for f in ferramentas:
        if f.versoes and instalada_por_aqui(f.atual.pasta):
            tirar_antigas(pasta, f.id, f.atual.numero)


def desinstalar(versoes: list):
    """Apaga as versões instaladas por aqui. Os dados da pessoa ficam em outro lugar e não são tocados."""
    for v in reversed(versoes):              # da mais velha para a mais nova: se uma estiver aberta, a atual continua
        if isinstance(v, Versao) and instalada_por_aqui(v.pasta) and not _tirar_do_lugar(v.pasta):
            raise ErroGitHub(_t("Não consegui desinstalar: feche o {nome} e tente de novo.", nome=v.nome))


# ----------------------------------------------------------------------------------------------
# FFmpeg
# ----------------------------------------------------------------------------------------------

def pasta_ffmpeg() -> Path:
    return pasta_de_dados() / "ffmpeg"


def usar_ffmpeg_instalado():
    """
    Põe o FFmpeg baixado por aqui no PATH deste processo; as ferramentas abertas pelo EternalTools herdam. Vai no fim:
    se a pessoa já tem um FFmpeg, é o dela que vale.
    """
    bin_ = pasta_ffmpeg()
    if (bin_ / "ffmpeg.exe").is_file() and str(bin_) not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = os.environ.get("PATH", "").rstrip(os.pathsep) + os.pathsep + str(bin_)


def tem_ffmpeg() -> bool:
    usar_ffmpeg_instalado()
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def instalar_ffmpeg(avisar=None, cancelado=None, url: str = FFMPEG_URL, sha256: str = FFMPEG_SHA256):
    """Baixa o FFmpeg e guarda só o ffmpeg.exe, o ffprobe.exe e a licença."""
    avisar = avisar or (lambda *_: None)
    base = pasta_de_dados()
    base.mkdir(parents=True, exist_ok=True)
    _espaco(base, 450 * 10 ** 6)
    trabalho = base / ".instalando-ffmpeg"
    shutil.rmtree(trabalho, ignore_errors=True)
    trabalho.mkdir()

    def escolher(nome):
        curto = nome.rsplit("/", 1)[-1]
        return curto if curto in ("ffmpeg.exe", "ffprobe.exe", "LICENSE", "README.txt") else None
    try:
        baixar(url, trabalho / "ffmpeg.zip", FFMPEG_TAMANHO, sha256, lambda f, t: avisar("baixar", f, t), cancelado)
        extrair(trabalho / "ffmpeg.zip", trabalho / "novo", lambda f, t: avisar("extrair", f, t), cancelado, escolher)
        if not all((trabalho / "novo" / n).is_file() for n in ("ffmpeg.exe", "ffprobe.exe")):
            raise ErroGitHub(_t("O zip não tem o {nome}.exe.", nome="ffmpeg"))
        shutil.rmtree(pasta_ffmpeg(), ignore_errors=True)
        _renomear(trabalho / "novo", pasta_ffmpeg())
    except OSError as erro:
        raise ErroGitHub(_t("Não consegui instalar em {pasta}.\n\n{erro}", pasta=base, erro=erro)) from None
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)
    usar_ffmpeg_instalado()


# ----------------------------------------------------------------------------------------------
# O próprio EternalTools
# ----------------------------------------------------------------------------------------------

def baixar_instalador(o: Oferta, avisar=None, cancelado=None) -> Path:
    """O instalador da versão nova do EternalTools, conferido e pronto para rodar."""
    if o.id != NOME_APP or not o.url.startswith(f"{ENDERECO_DOWNLOAD}{DONO_PADRAO}/{NOME_APP}/releases/download/"):
        raise ErroGitHub(_t("Endereço de download inesperado: {url}", url=o.url))
    avisar = avisar or (lambda *_: None)
    pasta = pasta_de_dados() / "atualizacao"
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / nome_do_pacote(NOME_APP)
    baixar(o.url, arquivo, o.tamanho, o.sha256, lambda f, t: avisar("baixar", f, t), cancelado)
    return arquivo
