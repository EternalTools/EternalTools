"""
EternalTools_core.py - a parte do EternalTools que nao depende da janela.

O EternalTools e a "tela inicial" da familia Eternal (EternalDub, EternalCut, EternalFanEdit,
EternalRemux, ... e o Ambario, o acervo de videoclipes). Este modulo:

  * acha a pasta onde ficam as ferramentas (a pasta "EternalTools" da Area de Trabalho);
  * reconhece as pastas de cada versao ("EternalDub-1.6.7", "EternalCut-1.1\\EternalCut", ...)
    e escolhe a MAIS NOVA de cada ferramenta (comparando os numeros, nao o texto: 1.10 > 1.9);
  * decide como abrir cada uma: pelo .exe da pasta dist (se ele estiver em dia com o codigo)
    ou pelo Iniciar_<Nome>.bat;
  * le as novidades (CHANGELOG.md) e a descricao (README) de cada ferramenta.

So usa a biblioteca padrao do Python: da para testar sem PySide6.
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from EternalTools_idioma import _t, atual

VERSAO = "1.6.5"
NOME_APP = "EternalTools"

# "EternalDub-1.6.7", "EternalCut-1.1", "EternalRemux-1.1.3" e os programas da familia que nao comecam com
# "Eternal" ("Ambario-1.0", o acervo de videoclipes)
OUTROS_NOMES = ("Ambario", "OldWebSounding")
# ferramentas que mudaram de nome: a pasta (e o repositorio) com o nome antigo e uma versao mais velha da mesma ferramenta
NOMES_ANTIGOS = {"EternalFlash": "OldWebSounding"}
PADRAO_VERSAO = re.compile(r"^(Eternal[A-Za-z0-9]+|" + "|".join(OUTROS_NOMES) + r")-(\d+(?:\.\d+)*)$")
# "EternalFanEdit-Clipes": um complemento sem numero de versao
PADRAO_EXTRA = re.compile(r"^(Eternal[A-Za-z0-9]+)-([A-Za-z][A-Za-z0-9 _]*)$")

# Folga na comparacao de datas do .exe com a do codigo (copias e zips arredondam a hora).
FOLGA_DATA_S = 120

# O que se sabe de cada ferramenta da familia. Uma ferramenta nova que aparecer na pasta
# ("EternalAlgo-1.0") entra sozinha, com um canal generico (icone + descricao do README).
CATALOGO = {
    "EternalDub": {
        "subtitulo": _t("Dublagens"),
        "descricao": (_t("Junta uma dublagem (ou a música de um disco digitalizado) a um vídeo de alta "
                      "qualidade, como BDRemux, WEB-DL ou BDRip, sem recodificar nada. O vídeo fica "
                      "idêntico bit a bit e a sincronia é feita sozinha.")),
        "cor": (76, 199, 106),
        "arte": "dub",
        "ordem": 0,
    },
    "EternalCut": {
        "subtitulo": _t("Trechos"),
        "descricao": (_t("Salva cenas de filmes MKV sem perder nenhuma qualidade: os pacotes são "
                      "copiados byte a byte e conferidos depois de gravar. Também salva em MP4, sem "
                      "perda ou pronto para editar no celular.")),
        "cor": (245, 196, 49),
        "arte": "cut",
        "ordem": 1,
    },
    "EternalFanEdit": {
        "subtitulo": _t("Versão definitiva"),
        "descricao": (_t("Monta a versão definitiva de um filme: o seu BDRemux recebe as cenas que só "
                      "existem em outras versões (DVD, TV, VHS...), no quadro exato, com o "
                      "enquadramento certo e o som sincronizado. A imagem da base fica intacta.")),
        "cor": (242, 160, 51),
        "arte": "fanedit",
        "ordem": 2,
    },
    "EternalRemux": {
        "subtitulo": "Blu-ray ▸ MKV",
        "descricao": (_t("Abre a ISO, a pasta ou o próprio disco Blu-ray, mostra as playlists e monta um "
                      "MKV com vídeo, áudios, legendas e capítulos exatamente como estão no disco. "
                      "No fim, compara o MKV com o disco faixa por faixa.")),
        "cor": (61, 139, 217),
        "arte": "remux",
        "ordem": 3,
    },
    "Ambario": {
        "titulo": "Ambário",
        "subtitulo": _t("Videoclipes"),
        "descricao": (_t("O acervo de videoclipes do Ambário, com a mesma cara do site: player de TV antiga com os dois "
                      "áudios (o do disco e o som da fita), artistas, discografia e área do curador. Toca direto o MKV "
                      "que sai do EternalDub, sem internet: é só importar (ou arrastar) o arquivo.")),
        "cor": (47, 119, 208),
        "arte": "ambario",
        "ordem": 5,
    },
    "EternalAcervo": {
        "titulo": "Acervo",
        "subtitulo": _t("Digitalizações"),
        "descricao": (_t("O Acervo como programa: LPs, CDs e fitas VHS digitalizados (com o Discogs), os BDRemuxes e os "
                      "vídeos apagados que você recuperou. Os dados ficam numa pasta do PC, com backup automático "
                      "todo dia, e a ficha do remux se preenche lendo o MKV.")),
        "cor": (150, 110, 220),
        "arte": "acervo",
        "ordem": 6,
    },
    "EternalFanEdit-Clipes": {
        "titulo": _t("Clipes"),
        "subtitulo": _t("Trechos marcados"),
        "descricao": (_t("A página de clipes do EternalFanEdit: lembra as pastas das fontes, mostra os "
                      "vídeos com miniaturas e quadros exatos e guarda os trechos marcados. Liga um "
                      "servidor só neste computador e abre no navegador.")),
        "cor": (229, 65, 63),
        "arte": "clipes",
        "ordem": 4,
    },
    # sem arte propria (o canal mostra o icone)
    "EternalQuality": {
        "subtitulo": _t("Melhor fonte"),
        "descricao": (_t("Compara várias cópias do mesmo videoclipe nos mesmos quadros, aponta a de melhor imagem e "
                      "explica por que ela venceu.")),
    },
    "EternalTube": {
        "subtitulo": _t("YouTube sem perda"),
        "descricao": (_t("Baixa vídeos do YouTube na maior qualidade, sem recodificar, e guarda junto a página, os "
                      "metadados e a lista de conferência.")),
    },
    "EternalSite": {
        "subtitulo": _t("Sites inteiros"),
        "descricao": (_t("Arquiva sites inteiros antes que eles sumam, para abrir depois sem internet.")),
        "ffmpeg": False,
    },
    "EternalAtalhos": {
        "subtitulo": _t("Atalhos de teclado"),
        "descricao": (_t("Aperte uma combinação de teclas, e o programa que você escolheu abre, de qualquer lugar.")),
        "ffmpeg": False,
    },
    "EternalRadio": {
        "subtitulo": _t("Rádios do GTA V"),
        "descricao": (_t("Troca as músicas das rádios do GTA V de Xbox 360 (RGH/JTAG) pelas suas.")),
    },
    "OldWebSounding": {
        "subtitulo": _t("MP3 da era Flash"),
        "descricao": (_t("Transforma qualquer FLAC no MP3 dos jogos em Flash: 16 kbps, 11 kHz, mono.")),
    },
}

COR_GENERICA = (140, 150, 170)


# ----------------------------------------------------------------------------------------------
# Versoes
# ----------------------------------------------------------------------------------------------

def nome_atual(nome: str) -> str:
    """O nome de hoje: "EternalFlash" -> "OldWebSounding"; os outros ficam como sao."""
    return NOMES_ANTIGOS.get(nome, nome)


def versao_tupla(texto: str) -> tuple:
    """'1.6.7' -> (1, 6, 7). Partes que nao sao numero sao ignoradas."""
    partes = []
    for pedaco in re.split(r"[.\-_ ]", texto or ""):
        if pedaco.isdigit():
            partes.append(int(pedaco))
    return tuple(partes)


SEM_PASTA = Path("nao-instalada")


@dataclass
class Versao:
    """Uma pasta de versao de uma ferramenta (ex.: EternalDub-1.6.7)."""
    nome: str                 # "EternalDub"
    texto: str                # "1.6.7" ("" para complementos sem versao)
    numero: tuple             # (1, 6, 7)
    pasta: Path               # ...\EternalTools\EternalDub-1.6.7
    raiz: Path                # onde ficam o _gui.py / os .bat (pode ser pasta\EternalDub)
    exe: Path | None = None
    bat: Path | None = None
    script: Path | None = None
    html: Path | None = None
    icone: Path | None = None
    changelog: Path | None = None
    readme: Path | None = None

    @property
    def existe(self) -> bool:
        """False para a versao que ainda so esta no GitHub (veja Ferramenta.atual)."""
        return self.raiz != SEM_PASTA

    def codigo_mais_novo(self) -> float:
        """Data (mtime) do .py mais novo da raiz: serve para saber se o .exe esta em dia."""
        datas = []
        try:
            for arq in self.raiz.glob("*.py"):
                try:
                    datas.append(arq.stat().st_mtime)
                except OSError:
                    pass
        except OSError:
            pass
        return max(datas) if datas else 0.0

    def exe_em_dia(self) -> bool:
        if not self.exe:
            return False
        try:
            data_exe = self.exe.stat().st_mtime
        except OSError:
            return False
        codigo = self.codigo_mais_novo()
        return codigo == 0.0 or data_exe + FOLGA_DATA_S >= codigo


@dataclass
class Ferramenta:
    """Uma ferramenta (um canal), com todas as versoes achadas, da mais nova para a mais velha."""
    id: str                   # "EternalDub" ou "EternalFanEdit-Clipes"
    versoes: list = field(default_factory=list)
    oferta: object = None     # EternalTools_loja.Oferta: a versao mais nova que esta no GitHub

    @property
    def instalada(self) -> bool:
        return bool(self.versoes)

    @property
    def atualizacao(self):
        """A oferta, se for mais nova que a versao da pasta."""
        o = self.oferta
        return o if o and self.versoes and self.atual.texto and o.numero > self.atual.numero else None

    @property
    def atual(self) -> Versao:
        """A versao mais nova da pasta; se nao houver nenhuma, a que esta no GitHub (sem arquivos)."""
        if self.versoes:
            return self.versoes[0]
        return Versao(self.id, self.oferta.versao, self.oferta.numero, SEM_PASTA, SEM_PASTA)

    @property
    def info(self) -> dict:
        return CATALOGO.get(self.id, {})

    @property
    def titulo(self) -> str:
        return self.info.get("titulo", self.id)

    @property
    def subtitulo(self) -> str:
        if "subtitulo" in self.info:
            return self.info["subtitulo"]
        return _t("Família Eternal")

    @property
    def descricao(self) -> str:
        if "descricao" in self.info:
            return self.info["descricao"]
        return (descricao_do_readme(self.atual.readme) or (self.oferta.descricao if self.oferta else "")
                or _t("Ferramenta da família Eternal."))

    @property
    def cor(self) -> tuple:
        return tuple(self.info.get("cor", COR_GENERICA))

    @property
    def arte(self) -> str:
        return self.info.get("arte", "generica")

    @property
    def ordem(self) -> int:
        return int(self.info.get("ordem", 100))


# ----------------------------------------------------------------------------------------------
# Procurar as ferramentas
# ----------------------------------------------------------------------------------------------

def _subpastas(pasta: Path):
    try:
        return sorted((d for d in pasta.iterdir() if d.is_dir()), key=lambda d: d.name.lower())
    except OSError:
        return []


def _primeiro(*caminhos):
    for c in caminhos:
        if c is not None and c.is_file():
            return c
    return None


def _readme(raiz: Path) -> Path | None:
    """O README no idioma da interface (ou o que houver)."""
    nomes = ["README.md", "README.pt-BR.md"] if atual() == "en" else ["README.pt-BR.md", "README.md"]
    return _primeiro(*(raiz / n for n in nomes))


def _achar_raiz(pasta: Path, nome: str) -> Path | None:
    """
    A pasta da versao pode ter os arquivos direto (EternalDub-1.6.7\\EternalDub_gui.py) ou numa
    subpasta (EternalCut-1.1\\EternalCut\\EternalCut_gui.py, como sai do zip do GitHub).
    """
    def tem_programa(d: Path) -> bool:
        return ((d / f"{nome}_gui.py").is_file() or (d / f"Iniciar_{nome}.bat").is_file()
                or (d / "dist" / nome / f"{nome}.exe").is_file() or (d / f"{nome}.exe").is_file())

    if tem_programa(pasta):
        return pasta
    preferida = pasta / nome
    if preferida.is_dir() and tem_programa(preferida):
        return preferida
    for sub in _subpastas(pasta):
        if sub.name.lower() in ("build", "dist", "tests", ".github", "__pycache__"):
            continue
        if tem_programa(sub):
            return sub
    return None


def _versao_da_pasta(pasta: Path, nome: str, texto: str) -> Versao | None:
    raiz = _achar_raiz(pasta, nome)
    if raiz is None:
        return None
    return Versao(
        nome=nome, texto=texto, numero=versao_tupla(texto), pasta=pasta, raiz=raiz,
        exe=_primeiro(raiz / "dist" / nome / f"{nome}.exe", raiz / f"{nome}.exe"),
        bat=_primeiro(raiz / f"Iniciar_{nome}.bat"),
        script=_primeiro(raiz / f"{nome}_gui.py"),
        # no programa pronto (.exe), esses arquivos podem estar em _internal
        icone=_primeiro(raiz / "icone.png", raiz / "logo.png", raiz / "_internal" / "icone.png"),
        changelog=_primeiro(raiz / "CHANGELOG.md", raiz / "_internal" / "CHANGELOG.md"),
        readme=_readme(raiz) or _readme(raiz / "_internal"),
    )


def _complemento(pasta: Path, base: str, sufixo: str) -> Versao | None:
    """Pastas como EternalFanEdit-Clipes: abrem por um Abrir_*.bat (ou por uma pagina .html)."""
    bats = sorted(pasta.glob("Abrir_*.bat")) or sorted(pasta.glob("Iniciar_*.bat"))
    htmls = sorted(pasta.glob("*.html"))
    if not bats and not htmls:
        return None
    icone = _primeiro(pasta / "icone.png")
    return Versao(nome=f"{base}-{sufixo}", texto="", numero=(), pasta=pasta, raiz=pasta,
                  bat=bats[0] if bats else None, html=htmls[0] if htmls else None, icone=icone,
                  changelog=_primeiro(pasta / "CHANGELOG.md"),
                  readme=_readme(pasta))


def procurar_ferramentas(pasta: Path, com_launcher: bool = False) -> list:
    """
    Lista as ferramentas da pasta, cada uma com as versoes da mais nova para a mais velha.
    A propria EternalTools (este programa) fica de fora, a nao ser com com_launcher=True (para publicar).
    """
    achadas: dict[str, Ferramenta] = {}
    for sub in _subpastas(Path(pasta)):
        m = PADRAO_VERSAO.match(sub.name)
        if m:
            nome, texto = m.group(1), m.group(2)
            if nome == NOME_APP and not com_launcher:
                continue
            v = _versao_da_pasta(sub, nome, texto)
            if v:
                fid = nome_atual(nome)
                achadas.setdefault(fid, Ferramenta(fid)).versoes.append(v)
            continue
        m = PADRAO_EXTRA.match(sub.name)
        if m and m.group(1) != NOME_APP:
            v = _complemento(sub, m.group(1), m.group(2))
            if v:
                achadas.setdefault(v.nome, Ferramenta(v.nome)).versoes.append(v)
    lista = []
    for f in achadas.values():
        f.versoes.sort(key=lambda v: v.numero, reverse=True)
        lista.append(f)
    lista.sort(key=lambda f: (f.ordem, f.id.lower()))
    return lista


def parece_pasta_de_ferramentas(pasta: Path) -> bool:
    for sub in _subpastas(pasta):
        m = PADRAO_VERSAO.match(sub.name)
        if m and m.group(1) != NOME_APP:
            return True
    return False


def achar_pasta_ferramentas(inicio: Path) -> Path | None:
    """
    Sobe a partir da pasta do programa ate achar uma pasta com as ferramentas dentro. Funciona
    rodando pelo codigo (EternalTools\\EternalTools-1.1) e pelo .exe
    (EternalTools\\EternalTools-1.1\\dist\\EternalTools).
    """
    inicio = Path(inicio).resolve()
    for p in [inicio, *inicio.parents][:7]:
        if parece_pasta_de_ferramentas(p):
            return p
    return None


def pasta_de_dados() -> Path:
    """Onde o EternalTools guarda o que baixa: %LOCALAPPDATA%\\EternalTools (ETERNALTOOLS_DADOS troca, nos testes)."""
    if os.environ.get("ETERNALTOOLS_DADOS"):
        return Path(os.environ["ETERNALTOOLS_DADOS"])
    if os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / NOME_APP
    return Path.home() / ".local" / "share" / NOME_APP


def pasta_padrao() -> Path:
    """A pasta das ferramentas de quem instalou so o EternalTools."""
    return pasta_de_dados() / "Ferramentas"


# ----------------------------------------------------------------------------------------------
# Abrir
# ----------------------------------------------------------------------------------------------

PREFERENCIAS = ("auto", "exe", "codigo")


def como_abrir(v: Versao, preferencia: str = "auto"):
    """
    Decide como abrir uma versao. Devolve (tipo, caminho, explicacao), com tipo em
    "exe", "bat", "py", "html"; ou (None, None, motivo) se nao houver como.
    """
    nome_exe = v.exe.name if v.exe else ""
    if v.exe and preferencia == "exe":
        return "exe", v.exe, _t("abre pelo {nome_exe}", nome_exe=nome_exe)
    if v.exe and preferencia == "auto" and v.exe_em_dia():
        return "exe", v.exe, _t("abre pelo {nome_exe}", nome_exe=nome_exe)
    if v.bat:
        if v.exe and preferencia == "auto":
            motivo = _t("abre pelo {name} (o .exe é mais velho que o código desta versão)", name=v.bat.name)
        elif not v.exe and v.texto:
            motivo = _t("abre pelo {name} (esta versão não tem .exe gerado)", name=v.bat.name)
        elif v.bat.name.lower().startswith("abrir_"):
            motivo = _t("abre pelo {name}", name=v.bat.name)
        else:
            motivo = _t("abre pelo {name}", name=v.bat.name)
        return "bat", v.bat, motivo
    if v.script:
        return "py", v.script, _t("abre pelo {name} (com o Python)", name=v.script.name)
    if v.exe:
        return "exe", v.exe, _t("abre pelo {nome_exe}", nome_exe=nome_exe)
    if v.html:
        return "html", v.html, _t("abre o {name} no navegador", name=v.html.name)
    return None, None, _t("não achei como abrir esta pasta")


def _python_externo():
    """Um Python de verdade (no .exe do EternalTools, sys.executable e o proprio .exe)."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    import shutil
    for nome in ("pythonw", "python", "py"):
        achado = shutil.which(nome)
        if achado:
            return achado
    return None


def abrir(v: Versao, preferencia: str = "auto"):
    """
    Abre a ferramenta como se fosse um clique duplo no arquivo. Devolve a explicacao; levanta
    RuntimeError com uma mensagem em portugues se nao der.
    """
    tipo, caminho, explicacao = como_abrir(v, preferencia)
    if tipo is None:
        raise RuntimeError(explicacao)
    if not Path(caminho).exists():
        raise RuntimeError(_t("O arquivo sumiu: {caminho}", caminho=caminho))
    if tipo == "html":
        webbrowser.open(Path(caminho).resolve().as_uri())
        return explicacao
    if tipo == "py":
        py = _python_externo()
        if not py:
            raise RuntimeError(_t("Não achei o Python neste computador para abrir ") + Path(caminho).name)
        subprocess.Popen([py, str(caminho)], cwd=str(Path(caminho).parent))
        return explicacao
    if os.name == "nt":
        if getattr(sys, "frozen", False):
            # o .exe do EternalTools procura DLLs na pasta dele, e os programas abertos herdariam isso
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        # Igual a dois cliques no Explorer: o .bat ganha a janela preta dele (que instala o
        # PySide6 na primeira vez) e o .exe abre sozinho.
        try:
            os.startfile(str(caminho), cwd=str(Path(caminho).parent))  # type: ignore[attr-defined]
        except TypeError:  # Python < 3.10 nao tem o cwd
            os.startfile(str(caminho))  # type: ignore[attr-defined]
        return explicacao
    # Fora do Windows (so para testes): roda o codigo direto.
    if v.script and v.script.is_file():
        subprocess.Popen([sys.executable, str(v.script)], cwd=str(v.script.parent))
        return explicacao
    raise RuntimeError(_t("Abrir .exe e .bat só funciona no Windows."))


def abrir_pasta(pasta: Path):
    pasta = Path(pasta)
    if os.name == "nt":
        os.startfile(str(pasta))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(pasta)])
    else:
        subprocess.Popen(["xdg-open", str(pasta)])


# ----------------------------------------------------------------------------------------------
# Novidades e descricao
# ----------------------------------------------------------------------------------------------

def _ler(caminho: Path | None) -> str:
    if not caminho:
        return ""
    try:
        return Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _so_no_idioma(texto: str) -> str:
    """Nas notas bilingues ("**Português**" ... "**English**"), fica so com a parte no idioma da interface."""
    if atual() == "en":
        m = re.search(r"^\*\*English\*\*\s*$", texto, flags=re.M)
        if m:
            return texto[m.end():].strip()
    m = re.search(r"^\*\*Portugu[eê]s\*\*\s*$", texto, flags=re.M)
    if not m:
        return texto.strip()
    resto = texto[m.end():]
    fim = re.search(r"^\*\*English\*\*\s*$", resto, flags=re.M)
    return (resto[:fim.start()] if fim else resto).strip()


def secoes_do_changelog(caminho: Path | None) -> list:
    """[(titulo, texto), ...] da mais nova para a mais velha (a ordem do arquivo)."""
    texto = _ler(caminho)
    if not texto:
        return []
    partes = re.split(r"^##\s+", texto, flags=re.M)
    secoes = []
    for parte in partes[1:]:
        titulo, _, corpo = parte.partition("\n")
        secoes.append((titulo.strip(), _so_no_idioma(corpo)))
    return secoes


def descricao_do_readme(caminho: Path | None) -> str:
    """A primeira citacao ("> ...") do README, sem a marcacao do Markdown."""
    for linha in _ler(caminho).splitlines():
        linha = linha.strip()
        if linha.startswith(">"):
            t = linha.lstrip("> ").strip()
            t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)   # [texto](link) -> texto
            t = t.replace("**", "").replace("`", "")
            return t
    return ""


def pasta_capas_ambario(v: Versao) -> Path:
    """As capas do acervo do Ambario: a pasta que ele usa (~/.ambario/config.json) ou, antes do 1o uso, as que vem com ele."""
    try:
        import json
        cfg = json.loads((Path.home() / ".ambario" / "config.json").read_text(encoding="utf-8"))
        b = str(cfg.get("biblioteca") or "").strip()
        if b and (Path(b) / "media" / "capas").is_dir():
            return Path(b) / "media" / "capas"
    except (OSError, ValueError, AttributeError):
        pass
    return v.raiz / "dados_iniciais" / "media" / "capas"


def imagens_de_previa(v: Versao, maximo: int = 8) -> list:
    """Miniaturas que o proprio complemento ja gerou (EternalFanEdit-Clipes\\previas\\arquivos) ou as capas do Ambario."""
    if v.nome == "Ambario":
        try:
            capas = [p for p in pasta_capas_ambario(v).iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
        except OSError:
            return []
        # as mais novas primeiro (as ultimas que entraram no acervo)
        capas.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
        return capas[:maximo]
    pasta = v.raiz / "previas" / "arquivos"
    try:
        arquivos = sorted(p for p in pasta.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    except OSError:
        return []
    return arquivos[:maximo]


# ----------------------------------------------------------------------------------------------
# Atalho de teclado (Windows): um EternalTools.lnk no Menu Iniciar com "tecla de atalho"
# ----------------------------------------------------------------------------------------------
#
# O proprio Windows (o Explorer) cuida da combinacao: ela funciona com o EternalTools fechado e
# nao precisa de nenhum programa rodando escondido. So vale para atalhos da Area de Trabalho e do
# Menu Iniciar, por isso o .lnk fica em %APPDATA%\Microsoft\Windows\Start Menu\Programs (e o
# EternalTools tambem passa a aparecer na busca do Menu Iniciar).

TECLA_PADRAO = "Ctrl+Alt+E"
MODIFICADORES = ("Ctrl", "Alt", "Shift")
TECLAS_PERMITIDAS = ([chr(c) for c in range(ord("A"), ord("Z") + 1)] + [str(n) for n in range(10)]
                     + [f"F{n}" for n in range(1, 13)])


def separar_tecla(tecla: str):
    """'Ctrl+Alt+E' -> ({'Ctrl', 'Alt'}, 'E'). Levanta ValueError com a explicacao."""
    partes = [p.strip() for p in (tecla or "").split("+") if p.strip()]
    if not partes:
        raise ValueError(_t("Escolha uma combinação de teclas."))
    mods, tecla_final = set(), None
    nomes = {m.lower(): m for m in MODIFICADORES}
    nomes.update({"control": "Ctrl", "ctl": "Ctrl"})
    for p in partes:
        if p.lower() in nomes:
            mods.add(nomes[p.lower()])
        elif tecla_final is None and p.upper() in TECLAS_PERMITIDAS:
            tecla_final = p.upper()
        else:
            raise ValueError(_t("Tecla não aceita: {p}", p=p))
    if tecla_final is None:
        raise ValueError(_t("Falta a letra (ou número, ou F1-F12) da combinação."))
    if not ({"Ctrl", "Alt"} & mods):
        raise ValueError(_t("A combinação precisa ter Ctrl ou Alt (senão atrapalha a digitação)."))
    return mods, tecla_final


def tecla_normalizada(tecla: str) -> str:
    """Escreve sempre na mesma ordem: 'alt+ctrl+e' -> 'Ctrl+Alt+E'."""
    mods, final = separar_tecla(tecla)
    return "+".join([m for m in MODIFICADORES if m in mods] + [final])


def tecla_para_windows(tecla: str) -> str:
    """'Ctrl+Alt+E' -> 'CTRL+ALT+E' (o formato da propriedade Hotkey do WScript.Shell)."""
    return tecla_normalizada(tecla).upper()


def tecla_parece_altgr(tecla: str) -> bool:
    """Ctrl+Alt (sem Shift) e o AltGr: no ABNT2, Ctrl+Alt+E rouba o AltGr+E (o '°')."""
    try:
        mods, _ = separar_tecla(tecla)
    except ValueError:
        return False
    return {"Ctrl", "Alt"} <= mods and "Shift" not in mods


def pasta_menu_iniciar() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if os.name != "nt" or not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def caminho_do_atalho() -> Path | None:
    pasta = pasta_menu_iniciar()
    return pasta / f"{NOME_APP}.lnk" if pasta else None


def alvo_do_atalho(pasta_codigo: Path | None, exe_congelado: Path | None = None,
                   pythonw: str | None = None):
    """
    O que o atalho deve abrir: (alvo, argumentos, pasta_de_trabalho, icone, estilo_da_janela).

    - Se ha um EternalTools.exe em dist\\EternalTools em dia com o codigo, ele.
    - Senao, o pythonw (abre sem janela preta) com o EternalTools_gui.py.
    - Sem pythonw, o Iniciar_EternalTools.bat (com a janela preta minimizada).
    Rodando pelo .exe sem a pasta do codigo por perto, o proprio .exe.
    """
    exe = None
    if pasta_codigo:
        candidato = Path(pasta_codigo) / "dist" / NOME_APP / f"{NOME_APP}.exe"
        if candidato.is_file():
            v = Versao(nome=NOME_APP, texto="", numero=(), pasta=Path(pasta_codigo), raiz=Path(pasta_codigo),
                       exe=candidato)
            if v.exe_em_dia():
                exe = candidato
    if exe is None and exe_congelado and not pasta_codigo:
        exe = Path(exe_congelado)
    if exe is not None:
        return exe, "", exe.parent, f"{exe},0", 1
    if not pasta_codigo:
        return None
    pasta_codigo = Path(pasta_codigo)
    icone = pasta_codigo / "EternalTools.ico"
    icone_txt = f"{icone},0" if icone.is_file() else ""
    script = pasta_codigo / "EternalTools_gui.py"
    if pythonw and Path(pythonw).is_file():
        return Path(pythonw), f'"{script}"', pasta_codigo, icone_txt, 1
    bat = pasta_codigo / "Iniciar_EternalTools.bat"
    if bat.is_file():
        return bat, "", pasta_codigo, icone_txt, 7   # 7 = minimizada
    return None


def achar_pythonw(python_atual: str | None = None) -> str | None:
    """O pythonw.exe ao lado do Python em uso (ou o do PATH)."""
    if python_atual and not getattr(sys, "frozen", False):
        irmao = Path(python_atual).with_name("pythonw.exe")
        if irmao.is_file():
            return str(irmao)
    return shutil.which("pythonw")


SCRIPT_ATALHO = r"""
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($env:ET_LNK)
$s.TargetPath = [string]$env:ET_ALVO
$s.Arguments = [string]$env:ET_ARGS
$s.WorkingDirectory = [string]$env:ET_PASTA
if ($env:ET_ICONE) { $s.IconLocation = [string]$env:ET_ICONE }
$s.Description = [string]$env:ET_DESC
$s.WindowStyle = [int]$env:ET_JANELA
$s.Hotkey = [string]$env:ET_TECLA
$s.Save()
Write-Output ('OK ' + $s.Hotkey)
"""


def comando_criar_atalho(lnk: Path, alvo, tecla: str):
    """
    O comando do PowerShell que cria (ou refaz) o .lnk. Devolve (programa, argumentos, variaveis).
    Os caminhos vao por variaveis de ambiente: nada de aspas para escapar.
    """
    caminho, argumentos, pasta, icone, janela = alvo
    env = {
        "ET_LNK": str(lnk), "ET_ALVO": str(caminho), "ET_ARGS": argumentos, "ET_PASTA": str(pasta),
        "ET_ICONE": icone, "ET_DESC": _t("EternalTools - tela inicial da família Eternal"),
        "ET_JANELA": str(janela), "ET_TECLA": tecla_para_windows(tecla),
    }
    # -EncodedCommand (UTF-16 em base64): o script passa inteiro, sem problema de aspas ou quebras de linha
    codificado = base64.b64encode(SCRIPT_ATALHO.encode("utf-16-le")).decode("ascii")
    args = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", codificado]
    return "powershell", args, env


def avisar_explorer(lnk: Path):
    """Avisa o Explorer que o atalho mudou (para ele registrar a tecla sem precisar reiniciar)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        SHCNE_CREATE, SHCNE_UPDATEITEM, SHCNF_PATHW = 0x2, 0x2000, 0x5
        ctypes.windll.shell32.SHChangeNotify(SHCNE_CREATE, SHCNF_PATHW, str(lnk), None)
        ctypes.windll.shell32.SHChangeNotify(SHCNE_UPDATEITEM, SHCNF_PATHW, str(lnk), None)
    except Exception:
        pass


def tecla_em_uso(tecla: str) -> bool | None:
    """
    True se alguem (o Explorer, por um atalho, ou outro programa) ja registrou a combinacao.
    Testa registrando e soltando na hora. None fora do Windows ou se nao der para saber.
    """
    if os.name != "nt":
        return None
    try:
        import ctypes
        mods, final = separar_tecla(tecla)
        MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
        flags = MOD_NOREPEAT
        flags |= MOD_CONTROL if "Ctrl" in mods else 0
        flags |= MOD_ALT if "Alt" in mods else 0
        flags |= MOD_SHIFT if "Shift" in mods else 0
        vk = (0x70 + int(final[1:]) - 1) if final.startswith("F") and len(final) > 1 else ord(final)
        ident = 0x5E7A
        user32 = ctypes.windll.user32
        if user32.RegisterHotKey(None, ident, flags, vk):
            user32.UnregisterHotKey(None, ident)
            return False
        return True
    except Exception:
        return None


def remover_atalho(lnk: Path | None):
    if lnk and Path(lnk).is_file():
        Path(lnk).unlink()
        avisar_explorer(Path(lnk))
