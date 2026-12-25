"""
EternalTools - a tela inicial da familia Eternal.

Como os "Canais" do Nintendo Wii: cada ferramenta (EternalDub, EternalCut, EternalFanEdit,
EternalRemux, os Clipes...) e um canal animado numa grade. Um clique abre a tela do canal (com
"Menu" e "Iniciar"); "Iniciar" abre a ferramenta, sempre na versao mais nova que estiver na pasta.

Tema escuro (o mesmo das ferramentas), efeitos sonoros e musica de fundo (sintetizados pelo
gerar_sons.py; a musica pode ser trocada por uma sua nas Opcoes).

Teclas: setas para andar, Enter para abrir/iniciar, Esc para voltar, F11 para tela cheia.
Ctrl+Alt+E (de qualquer lugar do Windows) abre o EternalTools, ou traz a janela para a frente se ele
ja estiver aberto: o atalho fica no Menu Iniciar e pode ser trocado nas Opcoes.
Arraste um canal para outro lugar para mudar a ordem (como segurar A+B no Wii).

As ferramentas que ainda nao estao no computador aparecem apagadas, com "Instalar": o EternalTools baixa do GitHub,
confere e instala (veja EternalTools_loja.py), e avisa quando sai versao nova.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import traceback
from pathlib import Path
from EternalTools_idioma import _t, atual, seletor_de_idioma

try:
    from PySide6.QtCore import (QEvent, QLibraryInfo, QObject, QPointF, QProcess, QProcessEnvironment, QRectF,
                                QSettings, QSize, Qt, QTimer, QTranslator, QUrl)
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontMetricsF, QGuiApplication, QIcon,
                               QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap,
                               QRadialGradient)
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
                                   QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                                   QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton,
                                   QSlider, QTextBrowser, QToolTip, QVBoxLayout, QWidget)
except ImportError:  # pragma: no cover
    print(_t("O EternalTools precisa do PySide6: python -m pip install PySide6"))
    raise

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect
    TEM_MULTIMIDIA = True
except Exception:  # pragma: no cover - PySide6 sem o QtMultimedia
    TEM_MULTIMIDIA = False

import EternalTools_arte as arte
import EternalTools_core as core
import EternalTools_loja as loja
from EternalTools_github import ErroGitHub, contexto_seguro, ler_chave
from EternalTools_instalar import Instalador, explicar_estado, instalado_pelo_instalador, programa_baixado
from EternalTools_ui import ESTILO_DIALOGO, tamanho, ui_curto, ui_dica, ui_opcao, ui_rotulo

VERSAO = core.VERSAO
NOME_APP = core.NOME_APP

# Tela "virtual": tudo e desenhado em 1280x720 e escalado para o tamanho da janela.
VW, VH = 1280, 720

CIANO = QColor(64, 196, 240)
TEXTO = QColor(232, 232, 236)
TEXTO_2 = QColor(160, 160, 168)
DIAS = [_t("Seg"), _t("Ter"), _t("Qua"), _t("Qui"), _t("Sex"), _t("Sáb"), _t("Dom")]

# Grade de canais
COLUNAS = 4
GRADE_X0, GRADE_Y0 = 70, 34
TILE_W, TILE_H = 270, 156
GAP_X, GAP_Y = 20, 18
ALTURA_GRADE = 3 * TILE_H + 2 * GAP_Y
BARRA_Y = 604

# Tela do canal
PAINEL = QRectF(100, 26, 1080, 656)
ARTE_CANAL = QRectF(124, 50, 1032, 340)
BOTAO_MENU = QRectF(262, 592, 330, 66)
BOTAO_INICIAR = QRectF(688, 592, 330, 66)
# com uma versao nova para instalar, cabem tres
TRES_BOTOES = (QRectF(212, 592, 250, 66), QRectF(488, 592, 300, 66), QRectF(814, 592, 250, 66))
BOTAO_MAIS_C, BOTAO_MAIS_R = QPointF(1122, 625), 24
SETA_ESQ = QRectF(26, 316, 52, 64)
SETA_DIR = QRectF(1202, 316, 52, 64)

# Barra de baixo
BOTAO_OPCOES_C = QPointF(98, 654)
BOTAO_MURAL_C = QPointF(1182, 654)
RAIO_BOTAO = 46
BOTAO_PASTA = QRectF(166, 636, 46, 36)
BOTAO_PUBLICAR = QRectF(1068, 634, 46, 38)
BOTAO_BAIXAR = QRectF(240, 634, 42, 38)


def pasta_de_recursos() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def pasta_do_programa() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def pasta_do_codigo() -> Path | None:
    """A pasta com o EternalTools_gui.py (rodando pelo .exe: a pasta acima de dist\\EternalTools)."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent
    exe = Path(sys.executable).resolve()
    for p in list(exe.parents)[:3]:
        if (p / "EternalTools_gui.py").is_file():
            return p
    return None


def agora() -> float:
    return time.monotonic()


def fase_de(fid: str) -> float:
    """Um atraso fixo por ferramenta, para os canais nao animarem todos juntos."""
    return (sum(ord(c) for c in fid) % 7) * 0.61


# ----------------------------------------------------------------------------------------------
# Sons
# ----------------------------------------------------------------------------------------------

class Sons:
    """Efeitos (QSoundEffect, WAV) e musica de fundo em loop (QMediaPlayer), com fade."""

    EFEITOS = ("passar", "escolher", "voltar", "iniciar", "deslizar_direita", "deslizar_esquerda",
               "pegar", "soltar", "abrir_painel", "fechar_painel", "erro", "abertura")

    def __init__(self, pasta: Path, config: QSettings, ativo: bool = True):
        self.pasta = pasta
        self.config = config
        self.efeitos = {}
        self.player = None
        self.saida = None
        self._fator = 0.0          # 0..1 (fade)
        self._alvo = 0.0
        self._passo = 0.05
        self._pausar_no_fim = False
        self._fonte_atual = ""
        self._timer = QTimer()
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._fade)
        if not TEM_MULTIMIDIA or not ativo:
            return
        for nome in self.EFEITOS:
            arq = pasta / f"{nome}.wav"
            if arq.is_file():
                ef = QSoundEffect()
                ef.setSource(QUrl.fromLocalFile(str(arq)))
                self.efeitos[nome] = ef
        self.player = QMediaPlayer()
        self.saida = QAudioOutput()
        self.player.setAudioOutput(self.saida)
        try:
            self.player.setLoops(QMediaPlayer.Loops.Infinite)
        except AttributeError:  # PySide6 antigo
            self.player.setLoops(-1)
        self.saida.setVolume(0.0)
        self.recarregar_musica()

    # --- configuracoes
    def _bool(self, chave, padrao):
        return self.config.value(chave, padrao, type=bool)

    def _int(self, chave, padrao):
        return self.config.value(chave, padrao, type=int)

    def arquivo_da_musica(self) -> Path | None:
        propria = self.config.value("musica_propria", "", type=str)
        if propria and Path(propria).is_file():
            return Path(propria)
        for nome in ("musica_fundo.flac", "musica_fundo.wav", "musica_fundo.ogg", "musica_fundo.mp3"):
            if (self.pasta / nome).is_file():
                return self.pasta / nome
        return None

    def recarregar_musica(self):
        if not self.player:
            return
        arq = self.arquivo_da_musica()
        caminho = str(arq) if arq else ""
        if caminho == self._fonte_atual:
            return
        tocando = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self._fonte_atual = caminho
        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(caminho) if caminho else QUrl())
        if tocando and caminho:
            self.player.play()

    # --- efeitos
    def tocar(self, nome: str):
        ef = self.efeitos.get(nome)
        if not ef or not self._bool("efeitos_ligados", True):
            return
        vol = self._int("vol_efeitos", 70) / 100.0
        ef.setVolume(vol * vol)
        ef.play()

    # --- musica
    def _aplicar(self):
        if self.saida:
            vol = self._int("vol_musica", 45) / 100.0
            self.saida.setVolume(self._fator * vol * vol)

    def musica_entrar(self, ms: int = 1400):
        if not self.player or not self._bool("musica_ligada", True) or not self._fonte_atual:
            return
        if self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self.player.play()
        self._ir_para(1.0, ms, pausar=False)

    def musica_sair(self, ms: int = 700):
        if not self.player:
            return
        self._ir_para(0.0, ms, pausar=True)

    def _ir_para(self, alvo, ms, pausar):
        self._alvo = alvo
        self._pausar_no_fim = pausar
        self._passo = abs(alvo - self._fator) / max(1, ms / 30.0) or 1.0
        self._timer.start()

    def _fade(self):
        if abs(self._alvo - self._fator) <= self._passo:
            self._fator = self._alvo
            self._timer.stop()
            if self._pausar_no_fim and self._fator == 0.0 and self.player:
                self.player.pause()
        else:
            self._fator += self._passo if self._alvo > self._fator else -self._passo
        self._aplicar()

    def volume_mudou(self):
        self._aplicar()
        if not self._bool("musica_ligada", True):
            self.musica_sair(300)


# ----------------------------------------------------------------------------------------------
# Atalho de teclado (EternalTools.lnk no Menu Iniciar)
# ----------------------------------------------------------------------------------------------

class Atalho(QObject):
    """
    Cria/atualiza/remove o atalho do Menu Iniciar com a tecla de atalho (padrao Ctrl+Alt+E).
    O PowerShell roda num QProcess, para a janela nao travar enquanto isso.

    Configuracao "atalho_tecla": ausente = ainda nao criado (cria sozinho na primeira abertura);
    "" = a pessoa removeu (nao cria de novo); "Ctrl+Alt+E" etc. = ativo.
    """

    def __init__(self, config: QSettings, parent=None):
        super().__init__(parent)
        self.config = config
        self._processos = []

    @staticmethod
    def disponivel() -> bool:
        return core.caminho_do_atalho() is not None

    def tecla_salva(self):
        v = self.config.value("atalho_tecla", None)
        return None if v is None else str(v)

    def alvo(self):
        congelado = Path(sys.executable) if getattr(sys, "frozen", False) else None
        return core.alvo_do_atalho(pasta_do_codigo(), congelado, core.achar_pythonw(sys.executable))

    @staticmethod
    def _assinatura(alvo) -> str:
        return " | ".join(str(x) for x in alvo) if alvo else ""

    def aplicar(self, tecla: str, ao_terminar=None):
        """Cria (ou refaz) o atalho. ao_terminar(ok: bool, mensagem: str)."""
        def fim(ok, msg):
            if ao_terminar:
                ao_terminar(ok, msg)
        lnk = core.caminho_do_atalho()
        alvo = self.alvo()
        if lnk is None:
            fim(False, _t("O atalho de teclado só funciona no Windows."))
            return
        if alvo is None:
            fim(False, _t("Não achei o que o atalho deve abrir (nem o .exe, nem o Python)."))
            return
        try:
            tecla = core.tecla_normalizada(tecla)
            programa, argumentos, env = core.comando_criar_atalho(lnk, alvo, tecla)
        except ValueError as erro:
            fim(False, str(erro))
            return
        lnk.parent.mkdir(parents=True, exist_ok=True)
        proc = QProcess(self)
        ambiente = QProcessEnvironment.systemEnvironment()
        for k, v in env.items():
            ambiente.insert(k, v)
        proc.setProcessEnvironment(ambiente)
        self._processos.append(proc)
        feito = {"ja": False}

        def encerrar():
            feito["ja"] = True
            if proc in self._processos:
                self._processos.remove(proc)
            proc.deleteLater()

        def terminou(*_):
            if feito["ja"]:
                return
            saida = (bytes(proc.readAllStandardOutput()) + bytes(proc.readAllStandardError())).decode("utf-8", "replace")
            ok = proc.exitStatus() == QProcess.ExitStatus.NormalExit and proc.exitCode() == 0 and lnk.is_file()
            if ok:
                self.config.setValue("atalho_tecla", tecla)
                self.config.setValue("atalho_alvo", self._assinatura(alvo))
                core.avisar_explorer(lnk)
                fim(True, tecla)
            else:
                fim(False, _t("O Windows não deixou criar o atalho.\n\n") + saida.strip()[-600:])
            encerrar()

        def falhou(erro):
            if erro == QProcess.ProcessError.FailedToStart and not feito["ja"]:
                encerrar()
                fim(False, _t("Não consegui rodar o PowerShell para criar o atalho."))

        proc.finished.connect(terminou)
        proc.errorOccurred.connect(falhou)
        proc.start(programa, argumentos)

    def remover(self):
        core.remover_atalho(core.caminho_do_atalho())
        self.config.setValue("atalho_tecla", "")

    def conferir_na_abertura(self, ao_criar=None):
        """Primeira vez: cria com Ctrl+Alt+E. Depois: refaz se o programa mudou de lugar (ou virou .exe)."""
        if not self.disponivel():
            return
        salva = self.tecla_salva()
        lnk = core.caminho_do_atalho()
        if salva is None:
            if programa_baixado() and lnk.is_file():
                outro = QSettings(NOME_APP, NOME_APP)      # o EternalTools que roda pela pasta de trabalho
                if outro.value("atalho_tecla", "", type=str) \
                        and outro.value("atalho_alvo", "", type=str) != self._assinatura(self.alvo()):
                    return                                 # o atalho e dele: nao toma
            self.aplicar(core.TECLA_PADRAO, ao_criar)
        elif salva and lnk.is_file():
            if self.config.value("atalho_alvo", "", type=str) != self._assinatura(self.alvo()):
                self.aplicar(salva)
        elif salva and not lnk.is_file():
            self.config.setValue("atalho_tecla", "")   # apagado na mao: respeita


# ----------------------------------------------------------------------------------------------
# Tela principal (tudo desenhado a mao, numa tela virtual de 1280x720)
# ----------------------------------------------------------------------------------------------

class Tela(QWidget):
    def __init__(self, config: QSettings, prints: bool = False):
        super().__init__()
        self.config = config
        self.setWindowTitle(NOME_APP)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(800, 450)
        sem_som = prints or bool(os.environ.get("ETERNALTOOLS_SEM_SOM"))
        self.sons = Sons(pasta_de_recursos() / "sons", config, ativo=not sem_som)
        self.t0 = agora()
        self._t_fixo = None          # para os prints de teste
        self._esc, self._ox, self._oy = 1.0, 0.0, 0.0
        self._fundo_cache = None

        self.pasta = None
        self.ferramentas: list[core.Ferramenta] = []
        self.slots: list = []
        self._icones = {}
        self._imagens = {}
        self._ultima_busca = 0.0
        self._como = {}
        self._nao_lidas = []

        self.modo = "abertura" if config.value("mostrar_abertura", True, type=bool) and not prints else "menu"
        self.t_modo = agora()
        self.transicao = None        # {"tipo": "entrar"/"sair", "inicio", "slot"}
        self.deslize = None          # {"de": idx, "dir": +-1, "inicio"}
        self.lancamento = None       # {"inicio", "ferramenta", "versao", "ok", "texto"}
        self.canal = 0
        self.hover_slot = None
        self.hover_botao = None
        self.foco_slot = None        # navegacao pelo teclado
        self.anim = {}               # chave -> 0..1 (hover suave)
        self.t_hover = 0.0
        self.apertado = None         # {"pos", "slot"}
        self.arrastando = None       # {"slot", "pos"}
        self._ultimo_tick = agora()

        self.aviso = None            # {"texto", "inicio"}: recado que aparece em cima por uns segundos
        self.atalho = Atalho(config, self)
        self.publica = False         # mostra o botao da nuvem (so para quem cuida dos repositorios)

        self.loja = Instalador(self.pasta_para_instalar, self)
        self.loja.mudou.connect(self._loja_mudou)
        self.loja.pronta.connect(self._instalada)
        self.loja.falhou.connect(self._instalacao_falhou)
        self.loja.reiniciar.connect(self.close)
        self.buscar_ferramentas()
        self.ver_se_publica()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)
        if self.modo == "abertura" and not prints:
            QTimer.singleShot(450, lambda: self.sons.tocar("abertura"))
        elif not prints:
            QTimer.singleShot(300, self.sons.musica_entrar)
        if not prints:
            QTimer.singleShot(1800, lambda: self.atalho.conferir_na_abertura(self._atalho_criado))
            loja.usar_ffmpeg_instalado()
            loja.arrumar(self.pasta_para_instalar(), self.ferramentas)
            QTimer.singleShot(200, lambda: self.loja.verificar(validade=loja.VALIDADE_AO_ABRIR_S))
            self.relogio_loja = QTimer(self)          # aberto o dia todo, ou sem internet na primeira vez
            self.relogio_loja.timeout.connect(self._hora_de_verificar)
            self.relogio_loja.start(60_000)

    def _atalho_criado(self, ok: bool, msg: str):
        if ok:
            self.mostrar_aviso(f"✓ {msg}")

    def mostrar_aviso(self, texto: str):
        self.aviso = {"texto": texto, "inicio": agora()}

    def trazer_para_frente(self):
        """Chamado quando o atalho (ou outro clique) tenta abrir o EternalTools de novo."""
        estado = self.windowState()
        if estado & Qt.WindowState.WindowMinimized:
            self.setWindowState(estado & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        if os.name == "nt":
            try:
                import ctypes
                hwnd = int(self.winId())
                user32 = ctypes.windll.user32
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)   # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass

    # ------------------------------------------------------------------ instalar e atualizar
    def pasta_para_instalar(self) -> Path:
        return self.pasta or core.pasta_padrao()

    def ver_se_publica(self):
        escolha = self.config.value("mostrar_publicar", None)
        self.publica = not programa_baixado() and bool(ler_chave()) if escolha is None else self.config.value("mostrar_publicar", False, type=bool)

    def _hora_de_verificar(self):
        if self.loja.idade is not None:
            self.loja.idade += 60
        self.loja.verificar(forcar=self.loja.idade is None)

    def _loja_mudou(self):
        primeira_vez = not self.ferramentas
        self.buscar_ferramentas()
        if primeira_vez and self.ferramentas and not any(f.instalada for f in self.ferramentas):
            self.mostrar_aviso(_t("Escolha um canal para instalar"))

    def _instalada(self, fid: str):
        self.buscar_ferramentas()
        f = self.ferramenta(fid)
        if f:
            self.sons.tocar("soltar")
            self.mostrar_aviso(_t("✓ {nome} {versao} instalado", nome=f.titulo, versao=f.atual.texto))

    def _instalacao_falhou(self, fid: str, texto: str):
        self.sons.tocar("erro")
        f = self.ferramenta(fid)
        QMessageBox.warning(self, NOME_APP, _t("Não consegui instalar {titulo}.\n\n{erro}",
                                               titulo=f.titulo if f else fid, erro=texto))

    def instalar(self, f: core.Ferramenta):
        """Instala ou atualiza; se ja estiver instalando, pergunta se e para cancelar."""
        if self.loja.estado(f.id):
            if QMessageBox.question(self, NOME_APP, _t("Cancelar a instalação de {nome}?", nome=f.titulo)) \
                    == QMessageBox.StandardButton.Yes:
                self.loja.cancelar(f.id)
            return
        self.sons.tocar("iniciar")
        self.loja.instalar([f.id])

    def desinstalar(self, f: core.Ferramenta):
        r = QMessageBox.question(self, NOME_APP, _t("Desinstalar {nome}?\n\nOs seus arquivos e projetos continuam no "
                                                    "computador.", nome=f.titulo))
        if r != QMessageBox.StandardButton.Yes:
            return
        try:
            loja.desinstalar(f.versoes)
        except ErroGitHub as erro:
            self.sons.tocar("erro")
            QMessageBox.warning(self, NOME_APP, str(erro))
        self.buscar_ferramentas()

    def _menu_baixar(self, pos_global):
        """O botao de baixar: atualizar tudo, instalar o que falta e procurar de novo."""
        self.sons.tocar("abrir_painel")
        menu = QMenu(self)
        novas = [f for f in self.ferramentas if f.atualizacao]
        faltam = [f for f in self.ferramentas if not f.instalada]
        launcher = self.loja.launcher_novo
        if launcher:
            menu.addAction(_t("Atualizar o EternalTools para {versao}", versao=launcher.versao), self.atualizar_launcher)
        if novas:
            menu.addAction(_t("Atualizar tudo ({n})", n=len(novas)), lambda: self.loja.instalar([f.id for f in novas]))
        if faltam:
            total = sum(f.oferta.tamanho for f in faltam)
            menu.addAction(_t("Instalar todas ({n} · {tamanho})", n=len(faltam), tamanho=tamanho(total)),
                           lambda: self.loja.instalar([f.id for f in faltam]))
        if not (launcher or novas or faltam):
            menu.addAction(_t("✓ Tudo em dia") if self.loja.idade is not None else _t("Sem resposta do GitHub")).setEnabled(False)
        menu.addSeparator()
        acao = menu.addAction(_t("Procurar atualizações"), lambda: self.loja.verificar(forcar=True))
        acao.setEnabled(not self.loja.verificando)
        menu.exec(pos_global)

    def atualizar_launcher(self):
        if instalado_pelo_instalador():
            self.mostrar_aviso(_t("⬇ Baixando o EternalTools {versao}…", versao=self.loja.launcher_novo.versao))
            self.loja.instalar([NOME_APP])
        else:                                     # pelo codigo ou pelo zip: a pessoa troca a pasta
            QDesktopServices.openUrl(QUrl(self.loja.launcher_novo.pagina))

    # ------------------------------------------------------------------ dados
    def buscar_ferramentas(self):
        self._ultima_busca = agora()
        salva = self.config.value("pasta_ferramentas", "", type=str)
        pasta = Path(salva) if salva and Path(salva).is_dir() else core.achar_pasta_ferramentas(pasta_do_programa())
        if not pasta and core.pasta_padrao().is_dir():
            pasta = core.pasta_padrao()
        self.pasta = pasta
        antigas = {f.id for f in self.ferramentas}
        aberta = self.canal_atual()               # a lista pode crescer com a tela de um canal aberta
        self.ferramentas = core.procurar_ferramentas(pasta) if pasta else []
        for f in self.ferramentas:
            f.oferta = self.loja.ofertas.get(f.id)
        daqui = {f.id for f in self.ferramentas}
        self.ferramentas += [core.Ferramenta(o.id, [], o) for o in self.loja.ofertas.values() if o.id not in daqui]
        self.ferramentas.sort(key=lambda f: (f.ordem, f.id.lower()))
        ids = [f.id for f in self.ferramentas]
        try:
            slots = json.loads(self.config.value("slots", "[]", type=str))
        except (ValueError, TypeError):
            slots = []
        total = max(12, int(math.ceil(len(ids) / COLUNAS)) * COLUNAS)
        slots = [core.nome_atual(s) if s else s for s in slots]      # quem mudou de nome fica no mesmo lugar
        slots = [s if s in ids and s not in slots[:i] else None for i, s in enumerate(slots)][:total]
        slots += [None] * (total - len(slots))
        for fid in ids:                       # ferramentas novas entram no primeiro lugar vago
            if fid not in slots:
                slots[slots.index(None)] = fid
        self.slots = slots
        if antigas and set(ids) != antigas:
            self._salvar_slots()
        self._icones.clear()
        self._imagens.clear()
        self._como.clear()
        self.atualizar_nao_lidas()
        self.canal = min(self.canal, max(0, len(self.ferramentas) - 1))
        if aberta:
            self.canal = next((i for i, f in enumerate(self.ferramentas_na_ordem()) if f.id == aberta.id), self.canal)

    def _salvar_slots(self):
        self.config.setValue("slots", json.dumps(self.slots))

    def ferramenta(self, fid):
        for f in self.ferramentas:
            if f.id == fid:
                return f
        return None

    def ferramentas_na_ordem(self) -> list:
        return [self.ferramenta(s) for s in self.slots if s and self.ferramenta(s)]

    def icone(self, f: core.Ferramenta):
        if f.id in self._icones:
            return self._icones[f.id]
        caminho = f.atual.icone
        if not caminho and "-" in f.id:       # complemento: usa o icone da ferramenta-mae
            mae = self.ferramenta(f.id.split("-")[0])
            caminho = mae.atual.icone if mae else None
        if not caminho:                       # ainda nao instalada (ou sem icone na pasta)
            caminho = pasta_de_recursos() / "icones" / f"{f.id}.png"
        pm = QPixmap(str(caminho)) if caminho else QPixmap()
        self._icones[f.id] = pm
        return pm

    def imagens(self, f: core.Ferramenta):
        if f.arte not in ("clipes", "ambario"):
            return None
        if f.id not in self._imagens:
            lista = []
            for arq in core.imagens_de_previa(f.atual):
                pm = QPixmap(str(arq))
                if not pm.isNull():
                    lista.append(pm.scaledToWidth(240, Qt.TransformationMode.SmoothTransformation))
            self._imagens[f.id] = lista
        return self._imagens[f.id]

    def nao_lidas(self) -> list:
        return self._nao_lidas

    def atualizar_nao_lidas(self):
        try:
            vistos = json.loads(self.config.value("vistos", "{}", type=str))
        except (ValueError, TypeError):
            vistos = {}
        self._nao_lidas = [f for f in self.ferramentas if f.atual.changelog and vistos.get(f.id) != f.atual.texto]

    def como_abrir(self, f: core.Ferramenta) -> str:
        """A frase 'abre pelo ...' (guardada: olhar as datas dos arquivos a cada quadro pesaria)."""
        chave = (f.id, self.preferencia())
        if chave not in self._como:
            self._como[chave] = core.como_abrir(f.atual, chave[1])[2]
        return self._como[chave]

    # ------------------------------------------------------------------ tempo e animacao
    def t(self) -> float:
        return self._t_fixo if self._t_fixo is not None else agora() - self.t0

    def _tick(self):
        a = agora()
        dt = min(0.1, a - self._ultimo_tick)
        self._ultimo_tick = a
        k = 1 - math.exp(-dt * 14)
        ativos = set()
        if self.hover_slot is not None:
            ativos.add(f"slot{self.hover_slot}")
        if self.hover_botao:
            ativos.add(f"bt_{self.hover_botao}")
        for ch in set(self.anim) | ativos:
            alvo = 1.0 if ch in ativos else 0.0
            v = self.anim.get(ch, 0.0)
            v += (alvo - v) * k
            if v < 0.002 and alvo == 0.0:
                self.anim.pop(ch, None)
            else:
                self.anim[ch] = v
        if self.transicao and a - self.transicao["inicio"] >= self.transicao["dur"]:
            fim = self.transicao
            self.transicao = None
            self.modo = "canal" if fim["tipo"] == "entrar" else "menu"
            if fim["tipo"] == "abertura":
                self.modo = "menu"
            self.t_modo = a
        if self.deslize and a - self.deslize["inicio"] >= 0.32:
            self.deslize = None
        if self.lancamento and a - self.lancamento["inicio"] >= 1.6:
            self.lancamento = None
            if self.isActiveWindow() and not self.isMinimized():   # a ferramenta abriu atras
                self.sons.musica_entrar(900)
        self.update()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.Type.ActivationChange:
            ativo = self.isActiveWindow()
            # leve quando esta janela nao esta na frente (as ferramentas trabalham pesado)
            self.timer.setInterval(16 if ativo else 100)
            if ativo:
                if agora() - self._ultima_busca > 3:
                    self.buscar_ferramentas()      # pega versoes novas sem reabrir
                if self.modo != "abertura" and not self.lancamento:
                    self.sons.musica_entrar(900)
            elif self.config.value("musica_so_em_foco", True, type=bool):
                self.sons.musica_sair(900)
        elif ev.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self.timer.stop()
                self.sons.musica_sair(300)
            else:
                self.timer.start(16)

    # ------------------------------------------------------------------ coordenadas
    def _calcular_escala(self):
        w, h = self.width(), self.height()
        self._esc = min(w / VW, h / VH)
        self._ox = (w - VW * self._esc) / 2
        self._oy = (h - VH * self._esc) / 2

    def virtual(self, pos) -> QPointF:
        return QPointF((pos.x() - self._ox) / self._esc, (pos.y() - self._oy) / self._esc)

    def rect_slot(self, i: int) -> QRectF:
        linhas = len(self.slots) // COLUNAS
        alt = TILE_H if linhas <= 3 else (ALTURA_GRADE - (linhas - 1) * GAP_Y) / linhas
        col, lin = i % COLUNAS, i // COLUNAS
        return QRectF(GRADE_X0 + col * (TILE_W + GAP_X), GRADE_Y0 + lin * (alt + GAP_Y), TILE_W, alt)

    def slot_em(self, v: QPointF):
        for i in range(len(self.slots)):
            if self.rect_slot(i).contains(v):
                return i
        return None

    def botao_em(self, v: QPointF):
        def no_circulo(c, r):
            return (v.x() - c.x()) ** 2 + (v.y() - c.y()) ** 2 <= r * r
        if self.modo == "menu" and not self.transicao:
            if no_circulo(BOTAO_OPCOES_C, RAIO_BOTAO):
                return "opcoes"
            if no_circulo(BOTAO_MURAL_C, RAIO_BOTAO):
                return "mural"
            if BOTAO_PASTA.adjusted(-6, -6, 6, 6).contains(v):
                return "pasta"
            if BOTAO_BAIXAR.adjusted(-6, -6, 6, 6).contains(v):
                return "baixar"
            if self.publica and BOTAO_PUBLICAR.adjusted(-6, -6, 6, 6).contains(v):
                return "publicar"
        if self.modo == "canal" and not self.transicao:
            for nome, r, _texto in self.pilulas():
                if r.contains(v):
                    return nome
            if no_circulo(BOTAO_MAIS_C, BOTAO_MAIS_R + 4):
                return "mais"
            if len(self.ferramentas_na_ordem()) > 1:
                if SETA_ESQ.contains(v):
                    return "seta_esq"
                if SETA_DIR.contains(v):
                    return "seta_dir"
        return None

    # ------------------------------------------------------------------ mouse
    def mouseMoveEvent(self, ev):
        v = self.virtual(ev.position())
        if self.apertado and not self.arrastando and self.apertado.get("slot") is not None:
            d = v - self.apertado["pos"]
            if abs(d.x()) + abs(d.y()) > 14 and self.slots[self.apertado["slot"]]:
                self.arrastando = {"slot": self.apertado["slot"], "pos": v,
                                   "pega": v - self.rect_slot(self.apertado["slot"]).topLeft()}
                self.sons.tocar("pegar")
        if self.arrastando:
            self.arrastando["pos"] = v
            alvo = self.slot_em(v)
            if alvo != self.hover_slot:
                self.hover_slot = alvo
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        self._atualizar_hover(v)

    def _atualizar_hover(self, v: QPointF):
        slot = self.slot_em(v) if self.modo == "menu" and not self.transicao else None
        botao = self.botao_em(v)
        if slot != self.hover_slot:
            self.hover_slot = slot
            self.t_hover = agora()
            if slot is not None and self.slots[slot]:
                self.sons.tocar("passar")
                self.foco_slot = slot
        if botao != self.hover_botao:
            self.hover_botao = botao
            if botao:
                self.sons.tocar("passar")
        clicavel = botao is not None or (slot is not None and self.slots[slot]) or self.modo == "abertura"
        self.setCursor(Qt.CursorShape.PointingHandCursor if clicavel else Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, ev):
        if not self.arrastando:
            self.hover_slot = None
            self.hover_botao = None
        super().leaveEvent(ev)

    def mousePressEvent(self, ev):
        v = self.virtual(ev.position())
        if self.lancamento:
            return
        if self.modo == "abertura":
            self.sair_da_abertura()
            return
        if ev.button() == Qt.MouseButton.RightButton:
            self._menu_contexto(v, ev.globalPosition().toPoint())
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        if self.modo == "menu" and not self.transicao:
            self.apertado = {"pos": v, "slot": self.slot_em(v)}

    def mouseReleaseEvent(self, ev):
        v = self.virtual(ev.position())
        if ev.button() != Qt.MouseButton.LeftButton or self.lancamento:
            return
        if self.arrastando:
            origem = self.arrastando["slot"]
            destino = self.slot_em(v)
            self.arrastando = None
            self.apertado = None
            if destino is not None and destino != origem:
                self.slots[origem], self.slots[destino] = self.slots[destino], self.slots[origem]
                self._salvar_slots()
            self.sons.tocar("soltar")
            self._atualizar_hover(v)
            return
        apertado, self.apertado = self.apertado, None
        if self.transicao or self.deslize:
            return
        botao = self.botao_em(v)
        if botao:
            self.acionar(botao)
            return
        if self.modo == "menu" and apertado and apertado["slot"] is not None and apertado["slot"] == self.slot_em(v):
            f = self.ferramenta(self.slots[apertado["slot"]]) if self.slots[apertado["slot"]] else None
            if f and not f.instalada and self._rect_selo(self.rect_slot(apertado["slot"]), "⬇ " + _t("Instalar"),
                                                         1.055).adjusted(-4, -4, 6, 6).contains(v):
                self.instalar(f)
            elif f:
                self.abrir_canal(apertado["slot"])

    def mouseDoubleClickEvent(self, ev):
        self.mousePressEvent(ev)

    # ------------------------------------------------------------------ teclado
    def keyPressEvent(self, ev):
        k = ev.key()
        if k == Qt.Key.Key_F11 or (k == Qt.Key.Key_Return and ev.modifiers() & Qt.KeyboardModifier.AltModifier):
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
            return
        if self.lancamento or self.transicao:
            return
        if self.modo == "abertura":
            self.sair_da_abertura()
            return
        if self.modo == "menu":
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                if self.foco_slot is not None and self.slots[self.foco_slot]:
                    self.abrir_canal(self.foco_slot)
                return
            mov = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -COLUNAS, Qt.Key.Key_Down: COLUNAS}.get(k)
            if mov is not None:
                self._mover_foco(mov)
            elif k == Qt.Key.Key_Escape and self.isFullScreen():
                self.showNormal()
        elif self.modo == "canal":
            if k == Qt.Key.Key_Left:
                self.trocar_canal(-1)
            elif k == Qt.Key.Key_Right:
                self.trocar_canal(1)
            elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.iniciar()
            elif k in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
                self.voltar_ao_menu()

    def _mover_foco(self, mov: int):
        ocupados = [i for i, s in enumerate(self.slots) if s]
        if not ocupados:
            return
        atual = self.foco_slot if self.foco_slot in ocupados else None
        if atual is None:
            novo = ocupados[0]
        elif abs(mov) == 1:
            pos = ocupados.index(atual)
            novo = ocupados[max(0, min(len(ocupados) - 1, pos + mov))]
        else:
            linha = atual // COLUNAS + (1 if mov > 0 else -1)
            candidatos = [i for i in ocupados if i // COLUNAS == linha]
            novo = min(candidatos, key=lambda i: abs(i % COLUNAS - atual % COLUNAS)) if candidatos else atual
        if novo != self.foco_slot or self.hover_slot != novo:
            self.foco_slot = novo
            self.hover_slot = novo
            self.t_hover = agora()
            self.sons.tocar("passar")

    # ------------------------------------------------------------------ acoes
    def acionar(self, botao: str):
        if botao == "opcoes":
            self.abrir_opcoes()
        elif botao == "mural":
            self.abrir_mural()
        elif botao == "pasta":
            if self.pasta:
                self.sons.tocar("escolher")
                core.abrir_pasta(self.pasta)
        elif botao == "publicar":
            self.abrir_publicar()
        elif botao == "baixar":
            self._menu_baixar(self.mapToGlobal(self._para_tela(BOTAO_BAIXAR.topLeft()).toPoint()))
        elif botao == "atualizar":
            self.instalar(self.canal_atual())
        elif botao == "menu":
            self.voltar_ao_menu()
        elif botao == "iniciar":
            self.iniciar()
        elif botao == "mais":
            f = self.canal_atual()
            if f:
                self._menu_ferramenta(f, self.mapToGlobal(self._para_tela(BOTAO_MAIS_C).toPoint()))
        elif botao == "seta_esq":
            self.trocar_canal(-1)
        elif botao == "seta_dir":
            self.trocar_canal(1)

    def _para_tela(self, v: QPointF) -> QPointF:
        return QPointF(v.x() * self._esc + self._ox, v.y() * self._esc + self._oy)

    def sair_da_abertura(self):
        if self.modo != "abertura" or self.transicao:
            return
        self.sons.tocar("escolher")
        self.transicao = {"tipo": "abertura", "inicio": agora(), "dur": 0.6}
        QTimer.singleShot(250, lambda: self.sons.musica_entrar(1800))

    def canal_atual(self):
        lista = self.ferramentas_na_ordem()
        if not lista:
            return None
        return lista[self.canal % len(lista)]

    def abrir_canal(self, slot: int):
        fid = self.slots[slot]
        lista = self.ferramentas_na_ordem()
        ids = [f.id for f in lista]
        if fid not in ids:
            return
        self.canal = ids.index(fid)
        self.sons.tocar("escolher")
        self.transicao = {"tipo": "entrar", "inicio": agora(), "dur": 0.42, "slot": slot}
        self.hover_botao = None

    def voltar_ao_menu(self):
        f = self.canal_atual()
        slot = self.slots.index(f.id) if f and f.id in self.slots else 0
        self.sons.tocar("voltar")
        self.transicao = {"tipo": "sair", "inicio": agora(), "dur": 0.36, "slot": slot}
        self.hover_botao = None
        self.foco_slot = slot

    def trocar_canal(self, direcao: int):
        lista = self.ferramentas_na_ordem()
        if len(lista) < 2 or self.deslize:
            return
        self.deslize = {"de": self.canal, "dir": direcao, "inicio": agora()}
        self.canal = (self.canal + direcao) % len(lista)
        self.sons.tocar("deslizar_direita" if direcao > 0 else "deslizar_esquerda")

    def preferencia(self) -> str:
        p = self.config.value("preferencia", "auto", type=str)
        return p if p in core.PREFERENCIAS else "auto"

    def iniciar(self, versao: core.Versao | None = None, ferramenta=None):
        f = ferramenta or self.canal_atual()
        if not f or self.lancamento:
            return
        v = versao or f.atual
        if not v.existe:
            self.instalar(f)
            return
        self.sons.tocar("iniciar")
        self.sons.musica_sair(900)
        nome = f.titulo + (f" {v.texto}" if v.texto else "")
        self.lancamento = {"inicio": agora(), "texto": _t("Abrindo {nome}...", nome=nome)}
        QTimer.singleShot(520, lambda: self._abrir_de_verdade(f, v))

    def _abrir_de_verdade(self, f, v):
        try:
            core.abrir(v, self.preferencia())
        except Exception as erro:  # noqa: BLE001 - qualquer falha vira uma mensagem
            self.lancamento = None
            self.sons.tocar("erro")
            QMessageBox.warning(self, NOME_APP, _t("Não consegui abrir {titulo}.\n\n{erro}", titulo=f.titulo, erro=erro))
            self.sons.musica_entrar(900)
            return
        if self.config.value("minimizar_ao_abrir", True, type=bool):
            QTimer.singleShot(700, self.showMinimized)

    # ------------------------------------------------------------------ menus e janelas
    def _menu_contexto(self, v: QPointF, pos_global):
        f = None
        if self.modo == "menu":
            slot = self.slot_em(v)
            if slot is not None and self.slots[slot]:
                f = self.ferramenta(self.slots[slot])
        elif self.modo == "canal":
            f = self.canal_atual()
        if f:
            self._menu_ferramenta(f, pos_global)

    def _menu_ferramenta(self, f: core.Ferramenta, pos_global):
        self.sons.tocar("abrir_painel")
        menu = QMenu(self)
        v = f.atual
        if not f.instalada:
            menu.addAction(_t("Cancelar") if self.loja.estado(f.id) else _t("Instalar"), lambda: self.instalar(f))
            menu.exec(pos_global)
            return
        rotulo = _t("Iniciar") + (f" {v.texto}" if v.texto else "")
        menu.addAction(rotulo, lambda: self.iniciar(v, f))
        if f.atualizacao:
            menu.addAction(_t("Atualizar para {versao}", versao=f.atualizacao.versao), lambda: self.instalar(f))
        if len(f.versoes) > 1:
            sub = menu.addMenu(_t("Versões"))
            for outra in f.versoes[1:]:
                sub.addAction(outra.texto or f.titulo, lambda o=outra: self.iniciar(o, f))
        menu.addSeparator()
        menu.addAction(_t("Pasta"), lambda: core.abrir_pasta(v.raiz))
        if v.changelog:
            menu.addAction(_t("Novidades"), lambda: self.abrir_mural(f.id))
        if loja.instalada_por_aqui(v.pasta):
            menu.addAction(_t("Desinstalar…"), lambda: self.desinstalar(f))
        if v.texto and self.publica:          # os complementos sem versao (Clipes) nao vao para o GitHub
            menu.addAction(_t("Publicar…"), lambda: self.abrir_publicar(f.id))
        if self.modo == "menu":
            menu.addSeparator()
            menu.addAction(_t("Canal"), lambda: self.abrir_canal(self.slots.index(f.id)))
        menu.exec(pos_global)

    def abrir_opcoes(self):
        self.sons.tocar("abrir_painel")
        DialogoOpcoes(self).exec()
        self.sons.tocar("fechar_painel")
        self.sons.recarregar_musica()
        self.sons.volume_mudou()
        if self.config.value("musica_ligada", True, type=bool):
            self.sons.musica_entrar(600)
        self.ver_se_publica()
        self.buscar_ferramentas()

    def abrir_mural(self, fid=None):
        self.sons.tocar("abrir_painel")
        DialogoMural(self, fid).exec()
        self.sons.tocar("fechar_painel")

    def abrir_publicar(self, fid=None):
        """A janela que envia ferramentas novas e atualizacoes para o GitHub."""
        from EternalTools_publicar import DialogoPublicar
        self.sons.tocar("abrir_painel")
        lista = core.procurar_ferramentas(self.pasta, com_launcher=True) if self.pasta else []
        janela = DialogoPublicar(self, [f for f in lista if f.atual.texto], self.config, fid, self.sons.tocar)
        janela.exec()
        janela.deleteLater()
        self.sons.tocar("fechar_painel")

    def closeEvent(self, ev):
        self.loja.fechar()
        self._salvar_slots()
        self.config.setValue("geometria", self.saveGeometry())
        super().closeEvent(ev)

    # ------------------------------------------------------------------ desenho
    def resizeEvent(self, ev):
        self._fundo_cache = None
        super().resizeEvent(ev)

    def _fundo(self) -> QPixmap:
        """Fundo com as listrinhas horizontais (como o menu do Wii), no escuro. Fica guardado."""
        if self._fundo_cache is None or self._fundo_cache.size() != self.size():
            pm = QPixmap(self.size())
            pm.fill(QColor(19, 19, 21))
            p = QPainter(pm)
            g = QLinearGradient(0, 0, 0, self.height())
            g.setColorAt(0, QColor(26, 26, 29))
            g.setColorAt(1, QColor(15, 15, 17))
            p.fillRect(pm.rect(), g)
            passo = max(3, int(round(4 * self._esc)))
            p.setPen(QPen(QColor(255, 255, 255, 7), 1))
            for y in range(0, self.height(), passo):
                p.drawLine(0, y, self.width(), y)
            p.end()
            self._fundo_cache = pm
        return self._fundo_cache

    def paintEvent(self, ev):
        self._calcular_escala()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawPixmap(0, 0, self._fundo())
        p.translate(self._ox, self._oy)
        p.scale(self._esc, self._esc)
        t = self.t()
        tr = self.transicao
        if self.modo == "abertura" or (tr and tr["tipo"] == "abertura"):
            if tr and tr["tipo"] == "abertura":
                k = arte.suave((agora() - tr["inicio"]) / tr["dur"])
                self.desenhar_menu(p, t)
                p.setOpacity(1 - k)
                p.fillRect(QRectF(-2000, -2000, 6000, 6000), QColor(12, 12, 14))
                self.desenhar_abertura(p, t)
                p.setOpacity(1.0)
            else:
                p.fillRect(QRectF(-2000, -2000, 6000, 6000), QColor(12, 12, 14))
                self.desenhar_abertura(p, t)
        elif tr and tr["tipo"] in ("entrar", "sair"):
            k = arte.suave((agora() - tr["inicio"]) / tr["dur"])
            if tr["tipo"] == "sair":
                k = 1 - k
            self.desenhar_menu(p, t)
            p.setOpacity(k)
            self.desenhar_fundo_canal(p, t, cobrir=True)
            p.setOpacity(1.0)
            self.desenhar_canal(p, t, zoom=k, slot=tr["slot"])
        elif self.modo == "canal":
            self.desenhar_fundo_canal(p, t, cobrir=True)
            self.desenhar_canal(p, t)
        else:
            self.desenhar_menu(p, t)
        if self.aviso:
            self.desenhar_aviso(p)
        if self.lancamento:
            self.desenhar_lancamento(p)
        p.end()

    # --- abertura
    def desenhar_abertura(self, p: QPainter, t: float):
        dt = agora() - self.t_modo if self._t_fixo is None else 3.0
        a_logo = arte.suave((dt - 0.3) / 0.9)
        esc = 0.9 + 0.1 * arte.saida((dt - 0.3) / 1.0)
        lado = 170 * esc
        p.setOpacity(a_logo)
        arte.desenhar_logo(p, QRectF(640 - lado / 2, 150 - lado / 2 + 40, lado, lado), t)
        p.setPen(TEXTO)
        p.setFont(arte.fonte(54, QFont.Weight.DemiBold))
        p.setOpacity(arte.suave((dt - 0.8) / 0.7))
        p.drawText(QRectF(0, 296, VW, 70), Qt.AlignmentFlag.AlignCenter, "EternalTools")
        p.setOpacity(arte.suave((dt - 1.6) / 0.7))
        caixa = QRectF(250, 392, 780, 150)
        p.setPen(QPen(QColor(70, 70, 78), 1.5))
        p.setBrush(QColor(24, 24, 27, 230))
        p.drawRoundedRect(caixa, 18, 18)
        p.setPen(QColor(245, 196, 49))
        p.setFont(arte.fonte(22, QFont.Weight.Bold))
        p.drawText(QRectF(caixa.left(), caixa.top() + 18, caixa.width(), 34), Qt.AlignmentFlag.AlignCenter,
                   _t("⚠  INTEGRIDADE"))
        p.setPen(QColor(205, 205, 212))
        p.setFont(arte.fonte(18))
        p.drawText(QRectF(caixa.left() + 40, caixa.top() + 60, caixa.width() - 80, 110),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   _t("Originais intocados\nResultado conferido"))
        piscar = 0.55 + 0.45 * math.sin(t * 3.2)
        p.setOpacity(arte.suave((dt - 2.3) / 0.6) * piscar)
        p.setPen(CIANO)
        p.setFont(arte.fonte(20, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, 590, VW, 40), Qt.AlignmentFlag.AlignCenter, _t("Clique"))
        p.setOpacity(1.0)

    # --- menu
    def desenhar_menu(self, p: QPainter, t: float):
        arrastado = self.arrastando["slot"] if self.arrastando else None
        if self.transicao and self.transicao["tipo"] in ("entrar", "sair"):
            arrastado = self.transicao["slot"]   # a arte dele esta voando para a tela do canal
        ordem = list(range(len(self.slots)))
        if self.hover_slot is not None and self.hover_slot in ordem:
            ordem.remove(self.hover_slot)
            ordem.append(self.hover_slot)
        for i in ordem:
            fid = self.slots[i]
            r = self.rect_slot(i)
            if not fid or i == arrastado:
                self.desenhar_vazio(p, r, destaque=self.arrastando is not None and i == self.hover_slot)
                continue
            f = self.ferramenta(fid)
            if f is None:
                self.desenhar_vazio(p, r)
                continue
            h = self.anim.get(f"slot{i}", 0.0)
            if self.arrastando:
                h = 0.6 if i == self.hover_slot else 0.0
            self.desenhar_tile(p, r, f, t, h, foco=(i == self.foco_slot and self.hover_slot == i))
        self.desenhar_barra(p, t)
        if self.arrastando:
            f = self.ferramenta(self.slots[self.arrastando["slot"]])
            if f:
                pos = self.arrastando["pos"] - self.arrastando["pega"]
                r = QRectF(pos.x(), pos.y(), TILE_W, self.rect_slot(0).height())
                p.setOpacity(0.92)
                self.desenhar_tile(p, r, f, t, 1.0, sombra=True)
                p.setOpacity(1.0)
        elif self.hover_slot is not None and self.slots[self.hover_slot] and not self.transicao:
            atraso = agora() - self.t_hover if self._t_fixo is None else 1.0
            if atraso > 0.18:
                f = self.ferramenta(self.slots[self.hover_slot])
                if f:
                    self.desenhar_balao(p, self.rect_slot(self.hover_slot), f, arte.suave((atraso - 0.18) / 0.15))
        if not self.ferramentas:
            p.setPen(TEXTO)
            p.setFont(arte.fonte(22, QFont.Weight.DemiBold))
            if self.loja.verificando:
                texto = _t("Procurando as ferramentas…")
            else:
                texto = _t("Não consegui falar com o GitHub.\nConfira a internet: tento de novo a cada minuto.")
            p.drawText(QRectF(80, 200, 1120, 200), Qt.AlignmentFlag.AlignCenter, texto)

    def _caminho_tile(self, r: QRectF) -> QPainterPath:
        c = QPainterPath()
        c.addRoundedRect(r, 16, 16)
        return c

    def desenhar_vazio(self, p: QPainter, r: QRectF, destaque=False):
        caminho = self._caminho_tile(r)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(25, 25, 28))
        g.setColorAt(1, QColor(32, 32, 36))
        p.fillPath(caminho, g)
        p.setPen(QPen(CIANO if destaque else QColor(44, 44, 49), 2.5 if destaque else 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(caminho)
        p.setPen(QColor(44, 44, 49))
        p.setFont(arte.fonte(30, QFont.Weight.Bold, italico=True))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Eternal")

    def desenhar_tile(self, p: QPainter, r: QRectF, f: core.Ferramenta, t: float, h: float,
                      foco=False, sombra=False):
        esc = 1.0 + 0.055 * h
        c = r.center()
        r = QRectF(c.x() - r.width() * esc / 2, c.y() - r.height() * esc / 2, r.width() * esc, r.height() * esc)
        caminho = self._caminho_tile(r)
        if sombra:
            p.fillPath(self._caminho_tile(r.translated(6, 10)), QColor(0, 0, 0, 120))
        # brilho ciano em volta (como o contorno azul do Wii)
        if h > 0.01:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for k in range(5):
                cor = QColor(CIANO)
                cor.setAlphaF(max(0.0, (0.34 - 0.065 * k) * h))
                p.setPen(QPen(cor, 3))
                p.drawRoundedRect(r.adjusted(-2.5 * (k + 1), -2.5 * (k + 1), 2.5 * (k + 1), 2.5 * (k + 1)),
                                  16 + 2.5 * (k + 1), 16 + 2.5 * (k + 1))
        p.save()
        p.setClipPath(caminho)
        cor = QColor(*f.cor)
        arte.desenhar_arte(p, r, f.arte, t + fase_de(f.id), cor, self.imagens(f), self.icone(f))
        if not f.instalada:
            p.fillRect(r, QColor(16, 16, 19, int(135 - 60 * h)))      # apagado ate instalar
        # faixa do nome embaixo
        faixa = QRectF(r.left(), r.bottom() - r.height() * 0.30, r.width(), r.height() * 0.30)
        g = QLinearGradient(faixa.topLeft(), faixa.bottomLeft())
        g.setColorAt(0, QColor(0, 0, 0, 0))
        g.setColorAt(0.55, QColor(0, 0, 0, 150))
        g.setColorAt(1, QColor(0, 0, 0, 205))
        p.fillRect(faixa, g)
        p.restore()
        texto_r = QRectF(r.left() + 14 * esc, r.bottom() - 34 * esc, r.width() - 28 * esc, 28 * esc)
        tam, cabe = 18 * esc, texto_r.width() - 58 * esc
        estado = self.loja.estado(f.id)
        if estado or not f.instalada:                                 # o nome nao passa por baixo do botao
            cabe = self._rect_selo(r, explicar_estado(estado) if estado else "⬇ " + _t("Instalar"), esc).left() - texto_r.left() - 6 * esc
        largura = QFontMetricsF(arte.fonte(tam, QFont.Weight.Bold)).horizontalAdvance(f.titulo)
        if largura > cabe:
            tam = max(11 * esc, tam * cabe / largura)
        p.setFont(arte.fonte(tam, QFont.Weight.Bold))
        p.setPen(QColor(245, 245, 248))
        p.drawText(texto_r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f.titulo)
        if self.loja.estado(f.id) or not f.instalada:
            self._selo_instalar(p, r, f, esc)
        elif f.atual.texto:
            nova = f.atualizacao
            p.setFont(arte.fonte(13.5 * esc, QFont.Weight.DemiBold))
            p.setPen(CIANO if nova else QColor(190, 190, 198))
            p.drawText(texto_r, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"↑ {nova.versao}" if nova else f.atual.texto)
        # contorno (vidro)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(70, 70, 78) if h < 0.5 else CIANO, 1.6 + 1.4 * h))
        p.drawPath(caminho)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 14, 14)

    def _selo_instalar(self, p: QPainter, r: QRectF, f: core.Ferramenta, esc: float):
        """No lugar da versao: "Instalar" (um clique ali ja instala) ou o andamento da instalacao."""
        estado = self.loja.estado(f.id)
        texto = explicar_estado(estado) if estado else "⬇ " + _t("Instalar")
        fonte = arte.fonte(12.5 * esc, QFont.Weight.DemiBold)
        caixa = self._rect_selo(r, texto, esc)
        self._caixa_andamento(p, caixa, estado)
        p.setPen(TEXTO)
        p.setFont(fonte)
        p.drawText(caixa, Qt.AlignmentFlag.AlignCenter, texto)

    @staticmethod
    def _rect_selo(r: QRectF, texto: str, esc: float = 1.0) -> QRectF:
        w = QFontMetricsF(arte.fonte(12.5 * esc, QFont.Weight.DemiBold)).horizontalAdvance(texto) + 22 * esc
        return QRectF(r.right() - w - 10 * esc, r.bottom() - 34 * esc, w, 26 * esc)

    @staticmethod
    def _caixa_andamento(p: QPainter, caixa: QRectF, estado, fundo=QColor(28, 28, 33, 235)):
        """Uma pilula que enche de ciano conforme a instalacao anda."""
        raio = caixa.height() / 2
        contorno = QPainterPath()
        contorno.addRoundedRect(caixa, raio, raio)
        p.fillPath(contorno, fundo)
        if estado and estado != "fila":
            cheio = QPainterPath()
            cheio.addRect(QRectF(caixa.left(), caixa.top(), caixa.width() * estado[1], caixa.height()))
            p.fillPath(contorno.intersected(cheio), QColor(CIANO.red(), CIANO.green(), CIANO.blue(), 110))
        p.setPen(QPen(CIANO, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(contorno)

    def desenhar_balao(self, p: QPainter, r: QRectF, f: core.Ferramenta, alfa: float):
        p.save()
        p.setOpacity(alfa)
        fonte_t = arte.fonte(19, QFont.Weight.Bold)
        fonte_s = arte.fonte(15)
        largura = max(QFontMetricsF(fonte_t).horizontalAdvance(f.titulo),
                      QFontMetricsF(fonte_s).horizontalAdvance(f.subtitulo)) + 40
        alt = 64
        x = min(max(20, r.center().x() - largura / 2), VW - 20 - largura)
        em_cima = r.top() > 120
        y = r.top() - alt - 18 if em_cima else r.bottom() + 18
        caixa = QRectF(x, y, largura, alt)
        caminho = QPainterPath()
        caminho.addRoundedRect(caixa, 14, 14)
        ponta = QPainterPath()
        cx = r.center().x()
        if em_cima:
            ponta.moveTo(cx - 11, caixa.bottom() - 1)
            ponta.lineTo(cx, caixa.bottom() + 13)
            ponta.lineTo(cx + 11, caixa.bottom() - 1)
        else:
            ponta.moveTo(cx - 11, caixa.top() + 1)
            ponta.lineTo(cx, caixa.top() - 13)
            ponta.lineTo(cx + 11, caixa.top() + 1)
        ponta.closeSubpath()
        tudo = caminho.united(ponta)
        p.fillPath(tudo.translated(0, 4), QColor(0, 0, 0, 90))
        p.fillPath(tudo, QColor(34, 34, 39))
        p.setPen(QPen(CIANO, 2))
        p.drawPath(tudo)
        p.setPen(TEXTO)
        p.setFont(fonte_t)
        p.drawText(QRectF(caixa.left(), caixa.top() + 7, caixa.width(), 28), Qt.AlignmentFlag.AlignCenter, f.titulo)
        p.setPen(TEXTO_2)
        p.setFont(fonte_s)
        p.drawText(QRectF(caixa.left(), caixa.top() + 33, caixa.width(), 24), Qt.AlignmentFlag.AlignCenter, f.subtitulo)
        p.restore()

    def desenhar_barra(self, p: QPainter, t: float):
        barra = QPainterPath()
        barra.addRect(QRectF(-400, BARRA_Y, VW + 800, VH - BARRA_Y + 400))
        for c in (BOTAO_OPCOES_C, BOTAO_MURAL_C):
            bolha = QPainterPath()
            bolha.addEllipse(c, RAIO_BOTAO + 16, RAIO_BOTAO + 16)
            barra = barra.united(bolha)
        g = QLinearGradient(0, BARRA_Y - 60, 0, VH)
        g.setColorAt(0, QColor(40, 40, 45))
        g.setColorAt(1, QColor(20, 20, 23))
        p.fillPath(barra, g)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(CIANO.red(), CIANO.green(), CIANO.blue(), 150), 2.2))
        p.drawPath(barra)
        p.setPen(QPen(QColor(255, 255, 255, 14), 1))
        p.drawPath(barra.translated(0, 3))
        # relogio e data
        agora_dt = time.localtime()
        dois_pontos = ":" if (self._t_fixo is not None or int(time.time() * 2) % 4 != 0) else " "
        hora = f"{agora_dt.tm_hour:02d}{dois_pontos}{agora_dt.tm_min:02d}"
        p.setPen(QColor(178, 178, 186))
        p.setFont(arte.fonte(50, QFont.Weight.Light))
        p.drawText(QRectF(0, BARRA_Y - 56, VW, 60), Qt.AlignmentFlag.AlignCenter, hora)
        dia, mes = agora_dt.tm_mday, agora_dt.tm_mon
        data = f"{DIAS[agora_dt.tm_wday]} " + (f"{mes}/{dia}" if atual() == "en" else f"{dia}/{mes}")
        p.setPen(QColor(150, 150, 158))
        p.setFont(arte.fonte(27, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, BARRA_Y + 26, VW, 44), Qt.AlignmentFlag.AlignCenter, data)
        # botoes redondos
        self._botao_redondo(p, BOTAO_OPCOES_C, "opcoes", t)
        self._botao_redondo(p, BOTAO_MURAL_C, "mural", t)
        # pasta (como o icone do cartao SD do Wii)
        h = self.anim.get("bt_pasta", 0.0)
        r = BOTAO_PASTA
        cor = QColor(120, 120, 128)
        cor_h = QColor(CIANO)
        mix = self._misturar(cor, cor_h, h)
        pasta = QPainterPath()
        pasta.moveTo(r.left(), r.top() + 6)
        pasta.lineTo(r.left() + 16, r.top() + 6)
        pasta.lineTo(r.left() + 21, r.top() + 11)
        pasta.lineTo(r.right(), r.top() + 11)
        pasta.lineTo(r.right(), r.bottom())
        pasta.lineTo(r.left(), r.bottom())
        pasta.closeSubpath()
        p.setPen(QPen(mix, 2.2))
        p.setBrush(QColor(mix.red(), mix.green(), mix.blue(), 40))
        p.drawPath(pasta)
        if self.hover_botao == "pasta":
            p.setFont(arte.fonte(14))
            p.setPen(TEXTO_2)
            p.drawText(QRectF(r.left() - 30, r.bottom() + 4, 160, 22), Qt.AlignmentFlag.AlignLeft, _t("Pasta"))
        self._botao_baixar(p)
        if self.publica:
            self._botao_publicar(p)

    @staticmethod
    def _misturar(a: QColor, b: QColor, h: float) -> QColor:
        return QColor(*(int(x + (y - x) * h) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))

    def _botao_baixar(self, p: QPainter):
        """Seta para baixo numa bandeja; com atualizacoes esperando, fica ciano e mostra quantas."""
        novas = sum(1 for f in self.ferramentas if f.atualizacao) + (1 if self.loja.launcher_novo else 0)
        h = max(self.anim.get("bt_baixar", 0.0), 0.8 if novas or self.loja.agora else 0.0)
        mix = self._misturar(QColor(120, 120, 128), CIANO, h)
        r = BOTAO_BAIXAR
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(mix, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        x, y = r.center().x(), r.top()
        p.drawLine(QPointF(x, y + 3), QPointF(x, y + 23))
        p.drawPolyline([QPointF(x - 8, y + 15), QPointF(x, y + 23), QPointF(x + 8, y + 15)])
        p.drawPolyline([QPointF(r.left() + 3, y + 23), QPointF(r.left() + 3, y + 35), QPointF(r.right() - 3, y + 35),
                        QPointF(r.right() - 3, y + 23)])
        if novas:
            bola = QPointF(r.right() - 1, r.top() + 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(CIANO)
            p.drawEllipse(bola, 10, 10)
            p.setPen(QColor(12, 12, 14))
            p.setFont(arte.fonte(13, QFont.Weight.Bold))
            p.drawText(QRectF(bola.x() - 10, bola.y() - 10, 20, 20), Qt.AlignmentFlag.AlignCenter, str(novas))
        if self.hover_botao == "baixar":
            p.setFont(arte.fonte(14))
            p.setPen(TEXTO_2)
            p.drawText(QRectF(r.left(), r.bottom() + 2, 160, 22), Qt.AlignmentFlag.AlignLeft, _t("Baixar"))

    def _botao_publicar(self, p: QPainter):
        """Nuvem com uma seta para cima (publicar no GitHub), do mesmo tamanho e traco da pastinha."""
        mix = self._misturar(QColor(120, 120, 128), CIANO, self.anim.get("bt_publicar", 0.0))
        r = BOTAO_PUBLICAR
        nuvem = QPainterPath()
        nuvem.addEllipse(QRectF(r.left(), r.top() + 13, 20, 20))
        nuvem = nuvem.united(self._elipse(QRectF(r.left() + 9, r.top() + 1, 26, 26)))
        nuvem = nuvem.united(self._elipse(QRectF(r.left() + 25, r.top() + 12, 21, 21)))
        base = QPainterPath()
        base.addRect(QRectF(r.left() + 10, r.top() + 18, 26, 15))
        p.setPen(QPen(mix, 2.2))
        p.setBrush(QColor(mix.red(), mix.green(), mix.blue(), 40))
        p.drawPath(nuvem.united(base).simplified())
        x, topo = r.center().x(), r.top() + 11
        p.setPen(QPen(mix, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(x, topo), QPointF(x, topo + 16))
        p.drawLine(QPointF(x, topo), QPointF(x - 6, topo + 6))
        p.drawLine(QPointF(x, topo), QPointF(x + 6, topo + 6))
        if self.hover_botao == "publicar":
            p.setFont(arte.fonte(14))
            p.setPen(TEXTO_2)
            p.drawText(QRectF(r.right() - 160, r.bottom() + 4, 160, 22), Qt.AlignmentFlag.AlignRight, _t("Publicar"))

    @staticmethod
    def _elipse(r: QRectF) -> QPainterPath:
        c = QPainterPath()
        c.addEllipse(r)
        return c

    def _botao_redondo(self, p: QPainter, c: QPointF, nome: str, t: float):
        h = self.anim.get(f"bt_{nome}", 0.0)
        raio = RAIO_BOTAO * (1 + 0.05 * h)
        alerta = nome == "mural" and bool(self.nao_lidas())
        if h > 0.01 or alerta:
            intensidade = max(h, (0.5 + 0.5 * math.sin(t * 3.0)) * 0.8 if alerta else 0.0)
            for k in range(5):
                cor = QColor(CIANO)
                cor.setAlphaF(max(0.0, (0.32 - 0.06 * k) * intensidade))
                p.setPen(QPen(cor, 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, raio + 3 * (k + 1), raio + 3 * (k + 1))
        g = QRadialGradient(QPointF(c.x(), c.y() - raio * 0.5), raio * 1.4)
        g.setColorAt(0, QColor(58, 58, 64))
        g.setColorAt(1, QColor(26, 26, 30))
        p.setBrush(g)
        p.setPen(QPen(CIANO if h > 0.5 else QColor(78, 78, 86), 2.5))
        p.drawEllipse(c, raio, raio)
        if nome == "opcoes":
            p.setPen(CIANO if h > 0.3 else QColor(120, 190, 220))
            p.setFont(arte.fonte(19, QFont.Weight.Bold, italico=True))
            p.drawText(QRectF(c.x() - raio, c.y() - raio, 2 * raio, 2 * raio), Qt.AlignmentFlag.AlignCenter, "Eternal")
        else:
            cor = CIANO if (h > 0.3 or alerta) else QColor(140, 140, 150)
            env = QRectF(c.x() - 24, c.y() - 16, 48, 32)
            p.setPen(QPen(cor, 2.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(env, 4, 4)
            p.drawLine(QPointF(env.left() + 2, env.top() + 3), QPointF(c.x(), c.y() + 3))
            p.drawLine(QPointF(env.right() - 2, env.top() + 3), QPointF(c.x(), c.y() + 3))

    # --- tela do canal
    def desenhar_fundo_canal(self, p: QPainter, t: float, cobrir=False):
        f = self.canal_atual()
        cor = QColor(*(f.cor if f else core.COR_GENERICA))
        if cobrir:
            p.fillRect(QRectF(-2000, -2000, 6000, 6000), QColor(16, 16, 18))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(7):
            cx = 640 + 520 * math.sin(t * 0.07 + i * 1.9)
            cy = 360 + 260 * math.cos(t * 0.05 + i * 2.7)
            raio = 260 + 140 * math.sin(t * 0.1 + i)
            cc = QColor(cor if i % 2 == 0 else CIANO)
            cc.setAlpha(22)
            p.setPen(QPen(cc, 26))
            p.drawEllipse(QPointF(cx, cy), raio, raio)

    def desenhar_canal(self, p: QPainter, t: float, zoom: float = 1.0, slot=None):
        lista = self.ferramentas_na_ordem()
        if not lista:
            return
        f = lista[self.canal % len(lista)]
        if zoom < 1.0:
            # a arte sai do quadradinho do menu e cresce ate o lugar dela
            origem = self.rect_slot(slot if slot is not None else 0)
            k = zoom
            r = QRectF(origem.left() + (ARTE_CANAL.left() - origem.left()) * k,
                       origem.top() + (ARTE_CANAL.top() - origem.top()) * k,
                       origem.width() + (ARTE_CANAL.width() - origem.width()) * k,
                       origem.height() + (ARTE_CANAL.height() - origem.height()) * k)
            p.setOpacity(k)
            self._painel(p)
            p.setOpacity(1.0)
            caminho = QPainterPath()
            caminho.addRoundedRect(r, 16 + 4 * k, 16 + 4 * k)
            p.save()
            p.setClipPath(caminho)
            arte.desenhar_arte(p, r, f.arte, t + fase_de(f.id), QColor(*f.cor), self.imagens(f), self.icone(f))
            p.restore()
            p.setOpacity(arte.suave((k - 0.5) / 0.5))
            self._textos_canal(p, f, 0.0, t)
            self._botoes_canal(p, t)
            p.setOpacity(1.0)
            return
        self._painel(p)
        if self.deslize:
            k = arte.saida((agora() - self.deslize["inicio"]) / 0.32)
            d = self.deslize["dir"]
            antiga = lista[self.deslize["de"] % len(lista)]
            p.save()
            caminho = QPainterPath()
            caminho.addRoundedRect(PAINEL.adjusted(4, 4, -4, -4), 28, 28)
            p.setClipPath(caminho)
            self._conteudo_canal(p, antiga, -d * PAINEL.width() * k, t)
            self._conteudo_canal(p, f, d * PAINEL.width() * (1 - k), t)
            p.restore()
        else:
            self._conteudo_canal(p, f, 0.0, t)
        self._botoes_canal(p, t)
        if len(lista) > 1:
            self._setas(p, t)

    def _painel(self, p: QPainter):
        g = QLinearGradient(PAINEL.topLeft(), PAINEL.bottomLeft())
        g.setColorAt(0, QColor(40, 40, 45))
        g.setColorAt(1, QColor(25, 25, 28))
        p.setBrush(g)
        p.setPen(QPen(QColor(66, 66, 74), 2))
        p.drawRoundedRect(PAINEL, 30, 30)
        p.setPen(QPen(QColor(255, 255, 255, 16), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(PAINEL.adjusted(3, 3, -3, -3), 27, 27)

    def _conteudo_canal(self, p: QPainter, f: core.Ferramenta, dx: float, t: float):
        r = ARTE_CANAL.translated(dx, 0)
        caminho = QPainterPath()
        caminho.addRoundedRect(r, 20, 20)
        p.save()
        p.setClipPath(caminho)
        arte.desenhar_arte(p, r, f.arte, t + fase_de(f.id), QColor(*f.cor), self.imagens(f), self.icone(f))
        p.restore()
        p.setPen(QPen(QColor(70, 70, 78), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(caminho)
        self._textos_canal(p, f, dx, t)

    def detalhe_canal(self, f: core.Ferramenta) -> str:
        """O que saiu da tela: descricao, versao, como abre e quantas versoes antigas ha (vai no hover)."""
        if not f.instalada:
            return f"{f.titulo}\n{f.descricao}\n" + _t("Versão {versao}  ·  {tamanho} para baixar", versao=f.oferta.versao,
                                                       tamanho=tamanho(f.oferta.tamanho))
        v, antigas = f.atual, len(f.versoes) - 1
        linha = (_t("Versão {texto}  ·  ", texto=v.texto) if v.texto else "") + self.como_abrir(f)
        if antigas:
            linha += f"  ·  +{antigas} " + (_t("versão antiga") if antigas == 1 else _t("versões antigas"))
        return f"{f.titulo}\n{f.descricao}\n{linha}"

    def event(self, ev):
        if ev.type() == QEvent.Type.ToolTip and not self.transicao and not self.lancamento:
            pos = self.virtual(ev.pos())
            f = None
            if self.modo == "canal" and PAINEL.contains(pos) and pos.y() < BOTAO_MENU.top():
                f = self.canal_atual()
            elif self.modo == "menu" and not self.arrastando:
                slot = self.slot_em(pos)
                f = self.ferramenta(self.slots[slot]) if slot is not None and self.slots[slot] else None
            if f:
                QToolTip.showText(ev.globalPos(), ui_dica(self.detalhe_canal(f)), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(ev)

    def _textos_canal(self, p: QPainter, f: core.Ferramenta, dx: float, t: float):
        v = f.atual
        fonte_t = arte.fonte(42, QFont.Weight.Bold)
        larg_t = QFontMetricsF(fonte_t).horizontalAdvance(f.titulo)
        icone = self.icone(f)
        lado = 54
        total = larg_t + (lado + 16 if not icone.isNull() else 0)
        x = 640 - total / 2 + dx
        if not icone.isNull():
            p.drawPixmap(QRectF(x, 402, lado, lado), icone, QRectF(icone.rect()))
            x += lado + 16
        p.setPen(QColor(245, 245, 248))
        p.setFont(fonte_t)
        p.drawText(QRectF(x, 400, larg_t + 4, 58), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f.titulo)
        como = self.como_abrir(f) if f.instalada else ""
        velho = "⚠ " if _t("mais velho") in como else ""      # a frase inteira fica no hover (detalhe_canal)
        ext = re.search(r"\.[a-z]+", como)
        linha = "  ·  ".join(x for x in (v.texto, velho + ext.group(0) if ext else "⚠") if x)
        antigas = len(f.versoes) - 1
        if not f.instalada:
            linha = f"{v.texto}  ·  {tamanho(f.oferta.tamanho)}"
        elif antigas:
            linha += f"  ·  +{antigas}"
        p.setPen(QColor(*f.cor).lighter(115))
        p.setFont(arte.fonte(16, QFont.Weight.DemiBold))
        p.drawText(QRectF(110 + dx, 462, 1060, 26), Qt.AlignmentFlag.AlignCenter, linha)
        p.setPen(QColor(200, 200, 207))
        p.setFont(arte.fonte(17.5))
        if not f.instalada:                   # quem ainda nao tem a ferramenta precisa saber o que ela faz
            p.setFont(arte.fonte(15.5))
        p.drawText(QRectF(190 + dx, 494, 900, 90),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   f.subtitulo if f.instalada else f.descricao)

    def pilulas(self) -> list:
        """Os botoes da tela do canal: [(nome, onde, texto)]."""
        f = self.canal_atual()
        if f and f.atualizacao:
            return [("menu", TRES_BOTOES[0], "Menu"),
                    ("atualizar", TRES_BOTOES[1], _t("Atualizar") if not self.loja.estado(f.id) else ""),
                    ("iniciar", TRES_BOTOES[2], _t("Iniciar"))]
        texto = _t("Iniciar") if not f or f.instalada else _t("Instalar")
        return [("menu", BOTAO_MENU, "Menu"), ("iniciar", BOTAO_INICIAR, texto)]

    def _pilula(self, p: QPainter, r: QRectF, texto: str, nome: str):
        h = self.anim.get(f"bt_{nome}", 0.0)
        esc = 1 + 0.035 * h
        c = r.center()
        r = QRectF(c.x() - r.width() * esc / 2, c.y() - r.height() * esc / 2, r.width() * esc, r.height() * esc)
        raio = r.height() / 2
        if h > 0.01:
            for k in range(5):
                cor = QColor(CIANO)
                cor.setAlphaF(max(0.0, (0.32 - 0.06 * k) * h))
                p.setPen(QPen(cor, 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                d = 2.6 * (k + 1)
                p.drawRoundedRect(r.adjusted(-d, -d, d, d), raio + d, raio + d)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(60, 60, 67))
        g.setColorAt(1, QColor(34, 34, 39))
        p.setBrush(g)
        p.setPen(QPen(CIANO if h > 0.5 else QColor(84, 84, 92), 2.5))
        p.drawRoundedRect(r, raio, raio)
        brilho = QRectF(r.left() + 4, r.top() + 3, r.width() - 8, r.height() * 0.48)
        gb = QLinearGradient(brilho.topLeft(), brilho.bottomLeft())
        gb.setColorAt(0, QColor(255, 255, 255, 30))
        gb.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(gb)
        p.drawRoundedRect(brilho, brilho.height() / 2, brilho.height() / 2)
        p.setPen(QColor(240, 240, 244))
        p.setFont(arte.fonte(25, QFont.Weight.DemiBold))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)

    def _botoes_canal(self, p: QPainter, t: float):
        f = self.canal_atual()
        estado = self.loja.estado(f.id) if f else None
        for nome, r, texto in self.pilulas():
            if estado and (nome == "atualizar" or (nome == "iniciar" and not f.instalada)):
                self._caixa_andamento(p, r, estado, QColor(40, 40, 46))
                p.setPen(QColor(240, 240, 244))
                p.setFont(arte.fonte(23, QFont.Weight.DemiBold))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, explicar_estado(estado))
            else:
                self._pilula(p, r, texto, nome)
        h = self.anim.get("bt_mais", 0.0)
        p.setPen(QPen(CIANO if h > 0.4 else QColor(84, 84, 92), 2))
        p.setBrush(QColor(44, 44, 50))
        p.drawEllipse(BOTAO_MAIS_C, BOTAO_MAIS_R, BOTAO_MAIS_R)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CIANO if h > 0.4 else QColor(170, 170, 178))
        for dx in (-9, 0, 9):
            p.drawEllipse(QPointF(BOTAO_MAIS_C.x() + dx, BOTAO_MAIS_C.y()), 2.8, 2.8)

    def _setas(self, p: QPainter, t: float):
        for nome, r, d in (("seta_esq", SETA_ESQ, -1), ("seta_dir", SETA_DIR, 1)):
            h = self.anim.get(f"bt_{nome}", 0.0)
            bob = 4 * math.sin(t * 3.4) * d
            c = r.center() + QPointF(bob, 0)
            s = 1 + 0.15 * h
            tri = QPainterPath()
            tri.moveTo(c.x() - 13 * s * d, c.y() - 24 * s)
            tri.lineTo(c.x() + 15 * s * d, c.y())
            tri.lineTo(c.x() - 13 * s * d, c.y() + 24 * s)
            tri.closeSubpath()
            cor = QColor(CIANO)
            cor.setAlphaF(0.65 + 0.35 * h)
            p.setPen(QPen(QColor(255, 255, 255, int(60 + 100 * h)), 2))
            p.setBrush(cor)
            p.drawPath(tri)

    def desenhar_aviso(self, p: QPainter):
        dt = agora() - self.aviso["inicio"]
        if dt > 6.5:
            self.aviso = None
            return
        a = min(arte.suave(dt / 0.4), 1 - arte.suave((dt - 5.8) / 0.7))
        fonte = arte.fonte(18, QFont.Weight.DemiBold)
        largura = QFontMetricsF(fonte).horizontalAdvance(self.aviso["texto"]) + 56
        caixa = QRectF(640 - largura / 2, 8 - 12 * (1 - a), largura, 40)
        p.save()
        p.setOpacity(a)
        p.setPen(QPen(CIANO, 2))
        p.setBrush(QColor(28, 28, 33, 240))
        p.drawRoundedRect(caixa, 20, 20)
        p.setPen(TEXTO)
        p.setFont(fonte)
        p.drawText(caixa, Qt.AlignmentFlag.AlignCenter, self.aviso["texto"])
        p.restore()

    def desenhar_lancamento(self, p: QPainter):
        dt = agora() - self.lancamento["inicio"]
        if dt < 0.5:
            a = arte.suave(dt / 0.5)
        elif dt < 1.1:
            a = 1.0
        else:
            a = 1 - arte.suave((dt - 1.1) / 0.5)
        p.setOpacity(a * 0.92)
        p.fillRect(QRectF(-2000, -2000, 6000, 6000), QColor(6, 6, 8))
        p.setOpacity(a)
        p.setPen(TEXTO)
        p.setFont(arte.fonte(28, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, 320, VW, 80), Qt.AlignmentFlag.AlignCenter, self.lancamento["texto"])
        p.setOpacity(1.0)


# ----------------------------------------------------------------------------------------------
# Janelas de Opcoes e do Mural
# ----------------------------------------------------------------------------------------------

class DialogoOpcoes(QDialog):
    def __init__(self, tela: Tela):
        super().__init__(tela)
        self.tela = tela
        self.config = tela.config
        self.setWindowTitle(_t("Opções - ") + NOME_APP)
        self.setStyleSheet(ESTILO_DIALOGO)
        self.setMinimumWidth(560)
        c = self.config
        lay = QVBoxLayout(self)

        som = QGroupBox(_t("Som"))
        f = QFormLayout(som)
        self.ck_musica = ui_curto(QCheckBox(""), _t("Música"), _t("Tocar a música de fundo"))
        self.ck_musica.setChecked(c.value("musica_ligada", True, type=bool))
        self.sl_musica = self._slider(c.value("vol_musica", 45, type=int))
        self.ck_foco = ui_curto(QCheckBox(""), _t("Só em foco"), _t("Só com a janela do EternalTools na frente"))
        self.ck_foco.setChecked(c.value("musica_so_em_foco", True, type=bool))
        f.addRow(self.ck_musica)
        f.addRow(ui_rotulo("Volume", _t("Volume da música")), self.sl_musica)
        f.addRow(self.ck_foco)
        linha_musica = QHBoxLayout()
        self.lb_musica = QLabel()
        self.lb_musica.setStyleSheet("color:#a0a0a8")
        bt_escolher = ui_curto(QPushButton(""), _t("Trocar…"), _t("Usar uma música minha..."))
        bt_escolher.clicked.connect(self.escolher_musica)
        bt_padrao = ui_curto(QPushButton(""), _t("Padrão ↺"), _t("Voltar à do EternalTools"))
        bt_padrao.clicked.connect(self.musica_padrao)
        linha_musica.addWidget(bt_escolher)
        linha_musica.addWidget(bt_padrao)
        f.addRow(self.lb_musica)
        f.addRow(linha_musica)
        self.ck_efeitos = ui_curto(QCheckBox(""), _t("Efeitos"), _t("Efeitos sonoros nos botões"))
        self.ck_efeitos.setChecked(c.value("efeitos_ligados", True, type=bool))
        self.sl_efeitos = self._slider(c.value("vol_efeitos", 70, type=int))
        self.sl_efeitos.sliderReleased.connect(lambda: self.tela.sons.tocar("escolher"))
        f.addRow(self.ck_efeitos)
        f.addRow(ui_rotulo("Volume", _t("Volume dos efeitos")), self.sl_efeitos)
        lay.addWidget(som)

        abrir = ui_curto(QGroupBox(""), _t("Abrir"), _t("Abrir as ferramentas"))
        f2 = QFormLayout(abrir)
        self.cb_pref = QComboBox()
        ui_opcao(self.cb_pref, _t("Automático ★"), "auto", _t("Automático: o .exe, se estiver em dia com o código"))
        ui_opcao(self.cb_pref, ".exe", "exe", _t("Sempre o .exe (pasta dist)"))
        ui_opcao(self.cb_pref, ".bat", "codigo", _t("Sempre o código (Iniciar_*.bat)"))
        self.cb_pref.setCurrentIndex(max(0, self.cb_pref.findData(tela.preferencia())))
        f2.addRow(ui_rotulo(_t("Pelo"), _t("Abrir pelo")), self.cb_pref)
        self.ck_minimizar = ui_curto(QCheckBox(""), _t("Minimizar"), _t("Minimizar o EternalTools ao abrir uma ferramenta"))
        self.ck_minimizar.setChecked(c.value("minimizar_ao_abrir", True, type=bool))
        self.ck_abertura = ui_curto(QCheckBox(""), _t("Abertura"), _t("Mostrar a abertura ao iniciar"))
        self.ck_abertura.setChecked(c.value("mostrar_abertura", True, type=bool))
        f2.addRow(self.ck_minimizar)
        f2.addRow(self.ck_abertura)
        lay.addWidget(abrir)

        self._montar_atalho(lay)

        idi = QGroupBox("Idioma / Language")
        l_idi = QHBoxLayout(idi)
        self.cb_idioma = seletor_de_idioma(tela, antes=self.accept)
        l_idi.addWidget(self.cb_idioma)
        info = QLabel("ⓘ")
        info.setToolTip(ui_dica(_t("Vale para todas as ferramentas EternalTools na próxima vez que elas abrirem. O "
                                   "EternalDub e o EternalSite têm a própria opção de idioma.")))
        l_idi.addWidget(info)
        l_idi.addStretch(1)
        lay.addWidget(idi)

        pasta = ui_curto(QGroupBox(""), _t("Pasta"), _t("Pasta das ferramentas"))
        v = QVBoxLayout(pasta)
        linha = QHBoxLayout()
        self.ed_pasta = QLineEdit(str(tela.pasta or ""))
        self.ed_pasta.setPlaceholderText(_t("automática"))
        bt_pasta = QPushButton(_t("Escolher…"))
        bt_pasta.clicked.connect(self.escolher_pasta)
        bt_auto = ui_curto(QPushButton(""), "Auto", _t("Achar sozinho"))
        bt_auto.clicked.connect(lambda: self.ed_pasta.setText(""))
        linha.addWidget(self.ed_pasta, 1)
        linha.addWidget(bt_pasta)
        linha.addWidget(bt_auto)
        v.addLayout(linha)
        bt_ordem = ui_curto(QPushButton(""), _t("Ordem padrão ↺"), _t("Arrumar os canais na ordem padrão"))
        bt_ordem.clicked.connect(self.ordem_padrao)
        v.addWidget(bt_ordem)
        self.ck_publicar = ui_curto(QCheckBox(""), _t("Publicar"), _t("Mostrar o botão que publica ferramentas no GitHub "
                                                                      "(só para quem cuida dos repositórios)"))
        self.ck_publicar.setChecked(tela.publica)
        v.addWidget(self.ck_publicar)
        lay.addWidget(pasta)

        rodape = QHBoxLayout()
        sobre = ui_curto(QLabel(), f"{VERSAO} · F11", _t("{NOME_APP} {VERSAO} · tela inicial da "
                                                         "família Eternal · F11: tela cheia", NOME_APP=NOME_APP, VERSAO=VERSAO))
        sobre.setStyleSheet("color:#808088")
        rodape.addWidget(sobre, 1)
        ok = QPushButton(_t("Fechar"))
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        rodape.addWidget(ok)
        lay.addLayout(rodape)

        for w in (self.ck_musica, self.ck_foco, self.ck_efeitos, self.ck_minimizar, self.ck_abertura):
            w.toggled.connect(self.salvar)
        for w in (self.sl_musica, self.sl_efeitos):
            w.valueChanged.connect(self.salvar)
        self.cb_pref.currentIndexChanged.connect(self.salvar)
        self.atualizar_rotulo_musica()

    # --- atalho de teclado
    def _montar_atalho(self, lay):
        grupo = ui_curto(QGroupBox(""), _t("Atalho"), _t("Atalho de teclado para abrir o EternalTools"))
        v = QVBoxLayout(grupo)
        linha = QHBoxLayout()
        self.ck_ctrl = QCheckBox("Ctrl")
        self.ck_alt = QCheckBox("Alt")
        self.ck_shift = QCheckBox("Shift")
        self.cb_tecla = QComboBox()
        self.cb_tecla.addItems(core.TECLAS_PERMITIDAS)
        self.cb_tecla.setMaxVisibleItems(14)
        self.bt_atalho = QPushButton(_t("Aplicar"))
        self.bt_atalho.clicked.connect(self.aplicar_atalho)
        self.bt_sem_atalho = QPushButton(_t("Remover"))
        self.bt_sem_atalho.clicked.connect(self.remover_atalho)
        for w in (self.ck_ctrl, self.ck_alt, self.ck_shift):
            linha.addWidget(w)
        mais = QLabel("+")
        linha.addWidget(mais)
        linha.addWidget(self.cb_tecla)
        linha.addStretch(1)
        linha.addWidget(self.bt_atalho)
        linha.addWidget(self.bt_sem_atalho)
        v.addLayout(linha)
        self.lb_atalho = QLabel()
        self.lb_atalho.setWordWrap(True)
        self.lb_atalho.setStyleSheet("color:#a0a0a8")
        self.lb_altgr = ui_curto(QLabel(""), "⚠ AltGr", _t("Ctrl+Alt é o mesmo que AltGr no Windows: com Ctrl+Alt+E, o AltGr+E (o “°” do "
                               "teclado ABNT2) passa a abrir o EternalTools em vez de digitar. Marque também o "
                               "Shift se isso atrapalhar."))
        self.lb_altgr.setWordWrap(True)
        self.lb_altgr.setStyleSheet("color:#d9b44a")
        v.addWidget(self.lb_atalho)
        v.addWidget(self.lb_altgr)
        lay.addWidget(grupo)
        salva = self.tela.atalho.tecla_salva()
        try:
            mods, final = core.separar_tecla(salva or core.TECLA_PADRAO)
        except ValueError:
            mods, final = core.separar_tecla(core.TECLA_PADRAO)
        self.ck_ctrl.setChecked("Ctrl" in mods)
        self.ck_alt.setChecked("Alt" in mods)
        self.ck_shift.setChecked("Shift" in mods)
        self.cb_tecla.setCurrentText(final)
        for w in (self.ck_ctrl, self.ck_alt, self.ck_shift):
            w.toggled.connect(self._tecla_mudou)
        self.cb_tecla.currentIndexChanged.connect(self._tecla_mudou)
        if not Atalho.disponivel():
            for w in (self.ck_ctrl, self.ck_alt, self.ck_shift, self.cb_tecla, self.bt_atalho, self.bt_sem_atalho):
                w.setEnabled(False)
            ui_curto(self.lb_atalho, _t("só no Windows"), _t("O atalho de teclado só funciona no Windows."))
        else:
            self._mostrar_estado_atalho()
        self._tecla_mudou()

    def tecla_escolhida(self) -> str:
        mods = [m for m, ck in (("Ctrl", self.ck_ctrl), ("Alt", self.ck_alt), ("Shift", self.ck_shift)) if ck.isChecked()]
        return "+".join(mods + [self.cb_tecla.currentText()])

    def _tecla_mudou(self, *_):
        self.lb_altgr.setVisible(core.tecla_parece_altgr(self.tecla_escolhida()))

    def _mostrar_estado_atalho(self, extra: str = "", sinal: str = ""):
        salva = self.tela.atalho.tecla_salva()
        lnk = core.caminho_do_atalho()
        if salva and lnk and lnk.is_file():
            curto, texto = "✓ " + salva, _t("Ativo: {salva} abre o EternalTools (atalho em Menu "
                                            "Iniciar ▸ {NOME_APP}).", salva=salva, NOME_APP=core.NOME_APP)
        elif salva is None:
            curto, texto = "–", _t("O atalho ainda não foi criado.")
        else:
            curto, texto = "–", _t("Sem atalho de teclado.")
        ui_curto(self.lb_atalho, curto + (f"  ·  {sinal}" if sinal else ""), texto + (("\n" + extra) if extra else ""))
        self.bt_sem_atalho.setEnabled(bool(salva))

    def aplicar_atalho(self):
        tecla = self.tecla_escolhida()
        try:
            tecla = core.tecla_normalizada(tecla)
        except ValueError as erro:
            self.tela.sons.tocar("erro")
            QMessageBox.warning(self, NOME_APP, str(erro))
            return
        if tecla != self.tela.atalho.tecla_salva() and core.tecla_em_uso(tecla):
            r = QMessageBox.question(self, NOME_APP, _t("{tecla} já está sendo usada por outro "
                                                        "programa (ou por outro atalho do "
                                                        "Windows), e o Windows pode ignorar a do "
                                                        "EternalTools.\n\nUsar assim mesmo?", tecla=tecla))
            if r != QMessageBox.StandardButton.Yes:
                return
        self.bt_atalho.setEnabled(False)
        ui_curto(self.lb_atalho, _t("⟳ Criando…"), _t("Criando o atalho..."))
        self.tela.atalho.aplicar(tecla, self._atalho_aplicado)

    def _atalho_aplicado(self, ok: bool, msg: str):
        self.bt_atalho.setEnabled(True)
        if not ok:
            self.tela.sons.tocar("erro")
            self._mostrar_estado_atalho()
            QMessageBox.warning(self, NOME_APP, msg)
            return
        self.tela.sons.tocar("soltar")
        self._mostrar_estado_atalho(_t("Conferindo se o Windows já reconhece a combinação..."), _t("⟳ conferindo"))
        tecla = msg

        def conferir():
            em_uso = core.tecla_em_uso(tecla)
            if em_uso is True:
                self._mostrar_estado_atalho(_t("✓ O Windows já reconhece a combinação."), _t("✓ reconhecido"))
            elif em_uso is False:
                self._mostrar_estado_atalho(_t("O Windows ainda não registrou a combinação. Se ela não funcionar, saia da "
                                            "sua conta e entre de novo (ou reinicie o computador) uma vez."),
                                            _t("⚠ entre de novo no Windows"))
            else:
                self._mostrar_estado_atalho()
        QTimer.singleShot(2500, self, conferir)

    def remover_atalho(self):
        self.tela.atalho.remover()
        self.tela.sons.tocar("fechar_painel")
        self._mostrar_estado_atalho()

    def _slider(self, valor):
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(0, 100)
        s.setValue(valor)
        return s

    def atualizar_rotulo_musica(self):
        propria = self.config.value("musica_propria", "", type=str)
        ui_curto(self.lb_musica, "♪ " + (Path(propria).name if propria else _t("padrão")),
                 _t("Música: ") + (propria or _t("a do EternalTools (loop original)")))

    def escolher_musica(self):
        arq, _ = QFileDialog.getOpenFileName(self, _t("Escolher a música de fundo"), str(Path.home() / "Music"),
                                             _t("Áudio (*.flac *.wav *.mp3 *.ogg *.opus *.m4a *.aac);;Todos (*)"))
        if arq:
            self.config.setValue("musica_propria", arq)
            self.tela.sons.recarregar_musica()
            self.tela.sons.musica_entrar(500)
            self.atualizar_rotulo_musica()

    def musica_padrao(self):
        self.config.setValue("musica_propria", "")
        self.tela.sons.recarregar_musica()
        self.tela.sons.musica_entrar(500)
        self.atualizar_rotulo_musica()

    def escolher_pasta(self):
        pasta = QFileDialog.getExistingDirectory(self, _t("Pasta onde estão as ferramentas Eternal"), self.ed_pasta.text())
        if pasta:
            self.ed_pasta.setText(pasta)

    def ordem_padrao(self):
        self.config.setValue("slots", "[]")
        self.tela.buscar_ferramentas()
        self.tela.sons.tocar("soltar")

    def salvar(self):
        c = self.config
        c.setValue("musica_ligada", self.ck_musica.isChecked())
        c.setValue("vol_musica", self.sl_musica.value())
        c.setValue("musica_so_em_foco", self.ck_foco.isChecked())
        c.setValue("efeitos_ligados", self.ck_efeitos.isChecked())
        c.setValue("vol_efeitos", self.sl_efeitos.value())
        c.setValue("preferencia", self.cb_pref.currentData())
        c.setValue("minimizar_ao_abrir", self.ck_minimizar.isChecked())
        c.setValue("mostrar_abertura", self.ck_abertura.isChecked())
        self.tela.sons.volume_mudou()
        if self.ck_musica.isChecked():
            self.tela.sons.musica_entrar(300)

    def accept(self):
        self.salvar()
        texto = self.ed_pasta.text().strip()
        if texto != str(self.tela.pasta or ""):   # sem mexer, continua automatica
            self.config.setValue("pasta_ferramentas", texto if texto and Path(texto).is_dir() else "")
        if self.ck_publicar.isChecked() != self.tela.publica:
            self.config.setValue("mostrar_publicar", self.ck_publicar.isChecked())
        super().accept()


class DialogoMural(QDialog):
    """O 'Quadro de Mensagens': as novidades (CHANGELOG) de cada ferramenta, em portugues."""

    def __init__(self, tela: Tela, fid=None):
        super().__init__(tela)
        self.tela = tela
        self.setWindowTitle(_t("Novidades - ") + NOME_APP)
        self.setStyleSheet(ESTILO_DIALOGO)
        self.resize(980, 640)
        lay = QHBoxLayout(self)
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(36, 36))
        self.lista.setFixedWidth(270)
        self.texto = QTextBrowser()
        self.texto.setOpenExternalLinks(True)
        lay.addWidget(self.lista)
        lay.addWidget(self.texto, 1)
        nao_lidas = {f.id for f in tela.nao_lidas()}
        ordem = tela.ferramentas_na_ordem()
        for f in ordem:
            rotulo = f.titulo + (f"  {f.atual.texto}" if f.atual.texto else "")
            if f.id in nao_lidas:
                rotulo += "   ●"
            item = QListWidgetItem(QIcon(tela.icone(f)), rotulo)
            item.setData(Qt.ItemDataRole.UserRole, f.id)
            self.lista.addItem(item)
        ids = [f.id for f in ordem]
        if fid in ids:
            escolher = ids.index(fid)
        else:
            escolher = next((i for i, x in enumerate(ids) if x in nao_lidas), 0)
        self.lista.currentRowChanged.connect(self.mostrar)
        if self.lista.count():
            self.lista.setCurrentRow(escolher)
            self.mostrar(escolher)

    def mostrar(self, linha):
        item = self.lista.item(linha)
        if not item:
            return
        f = self.tela.ferramenta(item.data(Qt.ItemDataRole.UserRole))
        if not f:
            return
        secoes = core.secoes_do_changelog(f.atual.changelog)
        partes = [f"# {f.titulo}", f"*{f.subtitulo}*", ""]
        if not secoes:
            partes.append(_t("*Sem novidades*"))
        for titulo, corpo in secoes[:6]:
            partes += [f"## {titulo}", "", corpo, ""]
        if len(secoes) > 6:
            partes.append(f"*+{len(secoes) - 6}*")
        self.texto.setMarkdown("\n".join(partes))
        self.texto.verticalScrollBar().setValue(0)
        self.tela.sons.tocar("passar")
        # marca como lido
        try:
            vistos = json.loads(self.tela.config.value("vistos", "{}", type=str))
        except (ValueError, TypeError):
            vistos = {}
        if vistos.get(f.id) != f.atual.texto:
            vistos[f.id] = f.atual.texto
            self.tela.config.setValue("vistos", json.dumps(vistos))
            self.tela.atualizar_nao_lidas()
            item.setText(item.text().replace("   ●", ""))


# ----------------------------------------------------------------------------------------------
# Inicio
# ----------------------------------------------------------------------------------------------

def tema_escuro(app):
    """O mesmo tema escuro das outras ferramentas da familia."""
    app.setStyle("Fusion")
    p = QPalette()
    R = QPalette.ColorRole
    p.setColor(R.Window, QColor(37, 37, 38))
    p.setColor(R.WindowText, QColor(225, 225, 225))
    p.setColor(R.Base, QColor(28, 28, 28))
    p.setColor(R.AlternateBase, QColor(36, 36, 38))
    p.setColor(R.ToolTipBase, QColor(50, 50, 50))
    p.setColor(R.ToolTipText, QColor(230, 230, 230))
    p.setColor(R.Text, QColor(225, 225, 225))
    p.setColor(R.Button, QColor(52, 52, 54))
    p.setColor(R.ButtonText, QColor(230, 230, 230))
    p.setColor(R.Highlight, QColor(0, 102, 180))
    p.setColor(R.HighlightedText, QColor(255, 255, 255))
    p.setColor(R.PlaceholderText, QColor(130, 130, 130))
    p.setColor(R.Link, QColor(110, 170, 255))
    G = QPalette.ColorGroup
    for papel in (R.WindowText, R.Text, R.ButtonText):
        p.setColor(G.Disabled, papel, QColor(110, 110, 110))
    app.setPalette(p)


def autoteste(destino: str | None = None) -> int:
    """
    Confere se o programa acha as ferramentas e os sons, sem abrir a tela. Para testar o .exe (que nao tem
    console), passe um arquivo: EternalTools.exe --autoteste resultado.txt
    """
    linhas = [f"{NOME_APP} {VERSAO}"]
    pasta = core.achar_pasta_ferramentas(pasta_do_programa())
    linhas.append(_t("Pasta das ferramentas: {pasta}", pasta=pasta))
    for f in core.procurar_ferramentas(pasta) if pasta else []:
        linhas.append(f"  {f.titulo:<16} {f.atual.texto:<7} {core.como_abrir(f.atual)[2]}")
    sons = pasta_de_recursos() / "sons"
    faltando = [n for n in Sons.EFEITOS if not (sons / f"{n}.wav").is_file()]
    musica = any((sons / n).is_file() for n in ("musica_fundo.flac", "musica_fundo.wav"))
    linhas.append(_t("Sons: ") + ("ok" if not faltando else _t("faltando ") + ", ".join(faltando))
                  + (_t(" | música: ok") if musica else _t(" | música: faltando")))
    linhas.append(_t("Multimídia: ") + ("ok" if TEM_MULTIMIDIA else _t("sem QtMultimedia")))
    icones = len(list((pasta_de_recursos() / "icones").glob("*.png")))
    linhas.append(_t("Ícones: {n}", n=icones))
    try:                                  # sem o SSL no .exe, nada seria instalado
        seguro = len(contexto_seguro().get_ca_certs()) > 20
        linhas.append(f"SSL: {seguro}")
    except Exception as erro:  # noqa: BLE001
        linhas.append(f"SSL: {erro}")
        seguro = False
    texto = "\n".join(linhas)
    if destino:
        Path(destino).write_text(texto + "\n", encoding="utf-8")
    try:
        if sys.stdout:
            print(texto)
    except Exception:
        pass
    return 0 if not faltando and musica and icones and seguro else 1


def tirar_prints(destino: Path):
    """Uso interno: salva imagens de cada tela (para conferir o desenho sem abrir a janela)."""
    destino.mkdir(parents=True, exist_ok=True)
    cfg = QSettings(str(destino / "config_teste.ini"), QSettings.Format.IniFormat)
    tela = Tela(cfg, prints=True)
    tela.resize(1280, 720)
    tela._calcular_escala()
    tela._t_fixo = 1.3
    tela.modo = "abertura"
    tela.grab().save(str(destino / "1_abertura.png"))
    tela.modo = "menu"
    tela.grab().save(str(destino / "2_menu.png"))
    ocupado = next((i for i, s in enumerate(tela.slots) if s), None)
    if ocupado is not None:
        tela.hover_slot = ocupado + 1 if tela.slots[ocupado + 1] else ocupado
        tela.foco_slot = tela.hover_slot
        tela.anim[f"slot{tela.hover_slot}"] = 1.0
        tela.grab().save(str(destino / "3_menu_hover.png"))
        tela.hover_slot = None
        tela.anim.clear()
        tela.modo = "canal"
        for i, f in enumerate(tela.ferramentas_na_ordem()):
            tela.canal = i
            tela._t_fixo = 1.0 + i * 0.7
            if i == 0:
                tela.anim["bt_iniciar"] = 1.0
            tela.grab().save(str(destino / f"4_canal_{i}_{f.id}.png"))
            tela.anim.clear()
    tela.resize(1000, 700)
    tela.modo = "menu"
    tela._fundo_cache = None
    tela.grab().save(str(destino / "5_menu_outro_tamanho.png"))


NOME_SERVIDOR = f"{NOME_APP}-" + ("baixado-" if programa_baixado() else "") + (os.environ.get("USERNAME") or os.environ.get("USER") or "usuario")


def opcoes_do_programa() -> QSettings:
    return QSettings(NOME_APP, NOME_APP + (" baixado" if programa_baixado() else ""))


def avisar_instancia_aberta() -> bool:
    """Se o EternalTools ja esta aberto, pede para ele vir para a frente e devolve True."""
    sock = QLocalSocket()
    sock.connectToServer(NOME_SERVIDOR)
    if not sock.waitForConnected(500):
        return False
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY: deixa a outra janela vir para a frente
        except Exception:
            pass
    sock.write(b"mostrar\n")
    sock.flush()
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


def escutar_outras_instancias(tela: "Tela") -> QLocalServer:
    servidor = QLocalServer(tela)
    if not servidor.listen(NOME_SERVIDOR):
        QLocalServer.removeServer(NOME_SERVIDOR)     # sobra de um fechamento abrupto (fora do Windows)
        servidor.listen(NOME_SERVIDOR)

    def nova_conexao():
        while servidor.hasPendingConnections():
            conexao = servidor.nextPendingConnection()
            conexao.readyRead.connect(lambda c=conexao: (c.readAll(), tela.trazer_para_frente()))
            conexao.disconnected.connect(conexao.deleteLater)

    servidor.newConnection.connect(nova_conexao)
    return servidor



def tela_cheia_eternaltools(janela, atalho=True):
    r"""Abre a janela em tela cheia, como todos os apps EternalTools: sem a barra de título e por cima da barra de
    tarefas do Windows. F11 alterna entre tela cheia e janela maximizada; Alt+F4 fecha.
    Para voltar a abrir em janela: %USERPROFILE%\.eternaltools\tela.json com {"tela_cheia": false}."""
    import json as _json
    from pathlib import Path as _Path
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtGui import QKeySequence as _Seq, QShortcut as _Atalho
    try:
        cfg = _json.loads((_Path.home() / ".eternaltools" / "tela.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if atalho:
        def alternar():
            if janela.isFullScreen():
                janela.showMaximized()
            else:
                janela.showFullScreen()
        a = _Atalho(_Seq("F11"), janela)
        a.setContext(_Qt.ShortcutContext.ApplicationShortcut)
        a.activated.connect(alternar)
        janela._atalho_tela_cheia = a
    if isinstance(cfg, dict) and cfg.get("tela_cheia") is False:
        janela.show()
    else:
        janela.showFullScreen()


def traduzir_botoes(app) -> bool:
    """Os botões que são do próprio Qt ("Sim", "Não", "Cancelar") no idioma do EternalTools. Em inglês, já vêm assim."""
    if atual() != "pt":
        return False
    tradutor = QTranslator(app)
    if not tradutor.load("qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        return False
    return app.installTranslator(tradutor)


def main():
    app = QApplication(sys.argv)
    traduzir_botoes(app)
    app.setApplicationName(NOME_APP)
    app.setApplicationVersion(VERSAO)
    app.setOrganizationName(NOME_APP)
    icone = pasta_de_recursos() / "icone.png"
    if icone.is_file():
        app.setWindowIcon(QIcon(str(icone)))
    tema_escuro(app)
    if "--autoteste" in sys.argv:
        resto = sys.argv[sys.argv.index("--autoteste") + 1:]
        sys.exit(autoteste(resto[0] if resto and not resto[0].startswith("-") else None))
    if "--prints" in sys.argv:
        i = sys.argv.index("--prints")
        tirar_prints(Path(sys.argv[i + 1]) if i + 1 < len(sys.argv) else Path("prints"))
        return

    def gancho(tipo, valor, tb):
        texto = "".join(traceback.format_exception(tipo, valor, tb))
        try:
            pasta = Path.home() / ".eternaltools"
            pasta.mkdir(exist_ok=True)
            (pasta / "erro.log").write_text(texto, encoding="utf-8")
        except OSError:
            pass
        try:
            if sys.stderr:
                print(texto, file=sys.stderr)
        except Exception:
            pass
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle(NOME_APP)
        box.setText(_t("Ocorreu um erro inesperado."))
        box.setInformativeText(_t("O texto completo também foi salvo em .eternaltools\\erro.log (na sua pasta de usuário)."))
        box.setDetailedText(texto)
        box.exec()

    sys.excepthook = gancho
    if avisar_instancia_aberta():
        return        # ja estava aberto: ele vem para a frente e esta copia fecha
    config = opcoes_do_programa()
    tela = Tela(config)
    servidor = escutar_outras_instancias(tela)
    geometria = config.value("geometria")
    if geometria is not None:
        tela.restoreGeometry(geometria)
    else:
        area = QGuiApplication.primaryScreen().availableGeometry()
        w = min(1280, int(area.width() * 0.9))
        h = int(w * 9 / 16)
        tela.resize(w, h)
        tela.move(area.center().x() - w // 2, area.center().y() - h // 2)
    tela_cheia_eternaltools(tela, atalho=False)
    codigo = app.exec()
    servidor.close()
    sys.exit(codigo)


if __name__ == "__main__":
    main()
