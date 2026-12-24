# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""EternalTools_ui.py - o que as janelas do EternalTools usam em comum: textos curtos com o detalhe no hover,
estilo e tarefas fora da janela."""
import html
import re
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QLabel

from EternalTools_github import Cancelado, ErroGitHub
from EternalTools_idioma import VIRGULA


# ---------- textos minimos (igual em todos os apps EternalTools): rotulo curto na tela, detalhe no hover
def ui_dica(texto):
    """Tooltip que quebra linha: o Qt so quebra texto rico."""
    t = texto or ""
    if not t or re.search(r"<(b|br|i|span|p|h\d|a|div|qt|table)\b", t):
        return t
    return "<qt>%s</qt>" % html.escape(t, quote=False).replace("\n", "<br>")


def ui_curto(w, texto, detalhe=""):
    """Texto curto no widget; o texto completo vai para o hover e para o leitor de tela."""
    (w.setTitle if hasattr(w, "setTitle") else w.setText)(texto)
    w.setToolTip(ui_dica(detalhe))
    w.setAccessibleName(re.sub(r"<[^>]+>", " ", detalhe).strip() if detalhe else "")
    return w


def ui_rotulo(texto, detalhe=""):
    """Rotulo de formulario (QLabel) curto, com o completo no hover."""
    return ui_curto(QLabel(), texto, detalhe)


def ui_opcao(cb, texto, dado=None, detalhe=""):
    """Item curto num QComboBox, com o completo no hover do item."""
    cb.addItem(texto, dado)
    if detalhe:
        cb.setItemData(cb.count() - 1, ui_dica(detalhe), Qt.ItemDataRole.ToolTipRole)


ESTILO_DIALOGO = """
QDialog { background: #1d1d20; }
QGroupBox { border: 1px solid #3a3a40; border-radius: 10px; margin-top: 14px; padding: 10px 10px 8px 10px;
            color: #9fdcf2; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; }
QPushButton { background: #303036; border: 1px solid #4a4a52; border-radius: 14px; padding: 6px 16px; color: #ececf0; }
QPushButton:hover { border-color: #40c4f0; }
QPushButton:default { border-color: #40c4f0; }
QLineEdit, QComboBox { background: #26262a; border: 1px solid #44444c; border-radius: 8px; padding: 4px 8px; color: #e8e8ec; }
QListWidget, QTextBrowser { background: #202024; border: 1px solid #3a3a40; border-radius: 10px; color: #e2e2e6; }
QTextBrowser { padding: 8px 14px; }
QListWidget::item { padding: 8px; border-radius: 8px; }
QListWidget::item:selected { background: #0d5f8c; color: white; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #5a5a64; border-radius: 4px; background: #26262a; }
QCheckBox::indicator:hover { border-color: #40c4f0; }
QCheckBox::indicator:checked { background: #40c4f0; border-color: #40c4f0; }
QCheckBox::indicator:disabled { background: #202024; border-color: #3a3a40; }
QSlider::groove:horizontal { height: 6px; background: #3a3a40; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #40c4f0; border-radius: 3px; }
QSlider::handle:horizontal { background: #e8e8ec; width: 16px; margin: -6px 0; border-radius: 8px; }
"""


def tamanho(n: int) -> str:
    for unidade, casas in (("B", 0), ("KB", 0), ("MB", 1), ("GB", 1)):
        if n < 1000 or unidade == "GB":
            return f"{n:.{casas}f} {unidade}".replace(".", VIRGULA)
        n /= 1000
    return ""


class Tarefa(QObject):
    """
    Roda uma função fora da janela, numa thread que não segura o fechamento do programa. A função recebe a própria
    tarefa (avisar, cancelado). As respostas chegam na thread da janela, nas funções passadas aqui; depois de
    calar(), nenhuma chega.
    """
    _sinal = Signal(str, object)
    _vivas = set()           # quem solta a última referência é sempre a thread da janela (o Qt exige)

    def __init__(self, funcao, pronto, falhou, cancelada=None, andamento=None, fim=None):
        super().__init__()
        self.funcao, self.parar = funcao, False
        self._respostas = {"pronto": pronto, "falhou": falhou, "cancelada": cancelada, "andamento": andamento}
        self._fim = fim
        self._sinal.connect(self._entregar)          # self mora na thread da janela: a entrega é sempre lá

    def iniciar(self):
        Tarefa._vivas.add(self)
        self._thread = threading.Thread(target=self._rodar, daemon=True)
        self._thread.start()
        return self

    def cancelado(self) -> bool:
        return self.parar

    def calar(self):
        """Para assim que der e não responde mais."""
        self.parar = True
        self._respostas = {}

    def avisar(self, texto, feito=0, total=0):
        self._emitir("andamento", (texto, feito, total))

    def _emitir(self, tipo, dados):
        try:
            self._sinal.emit(tipo, dados)
        except RuntimeError:                         # o programa está fechando
            pass

    def _rodar(self):
        try:
            self._emitir("pronto", (self.funcao(self),))
        except Cancelado:
            self._emitir("cancelada", ())
        except ErroGitHub as erro:
            self._emitir("falhou", (str(erro),))
        except Exception as erro:  # noqa: BLE001 - qualquer outra falha também vira uma mensagem
            self._emitir("falhou", (f"{type(erro).__name__}: {erro}",))

    def _entregar(self, tipo, dados):
        if tipo != "andamento":
            self._thread.join()                      # esta foi a última resposta: a thread já está saindo
            Tarefa._vivas.discard(self)
            if self._fim:
                self._fim(self)
        resposta = self._respostas.get(tipo)
        if resposta:
            resposta(*dados)
