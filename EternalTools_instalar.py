# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalTools_instalar.py - a fila de instalações da tela inicial.

Liga a tela ao EternalTools_loja: procura o que há de novo no GitHub, instala uma ferramenta por vez (com o FFmpeg
antes, se ela precisar e o computador não tiver) e avisa a tela a cada mudança. Tudo que demora roda numa Tarefa.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

import EternalTools_loja as loja
from EternalTools_core import NOME_APP, VERSAO, achar_pasta_ferramentas, versao_tupla
from EternalTools_github import GitHub
from EternalTools_idioma import _t
from EternalTools_ui import Tarefa

FFMPEG = "ffmpeg"                         # o "id" do FFmpeg na fila


class Instalador(QObject):
    mudou = Signal()                      # algo na fila ou no catálogo mudou: redesenhar
    pronta = Signal(str)                  # id da ferramenta que acabou de ser instalada
    falhou = Signal(str, str)             # id, explicação
    reiniciar = Signal()                  # o instalador da versão nova do EternalTools já está rodando

    def __init__(self, pasta, dona=None, fabrica=None):
        """pasta: função que diz onde instalar. fabrica: troca o GitHub por um falso nos testes."""
        super().__init__(dona)
        self.pasta = pasta
        self.fabrica = fabrica or (lambda cancelado: GitHub("", cancelado))     # sem chave: é tudo público
        idade, ofertas = loja.ler_catalogo()
        self._guardar(ofertas)
        self.idade = idade
        self.verificando = False
        self.erro = ""                    # por que a última procura falhou
        self.fila: list = []
        self.agora = ""                   # id em andamento
        self.fase, self.parte = "", 0.0   # "baixar"/"extrair", 0..1
        self.tarefa = self.consulta = None

    def _guardar(self, ofertas):
        self.launcher = next((o for o in ofertas if o.id == NOME_APP), None)
        self.ofertas = {o.id: o for o in ofertas if o.id != NOME_APP}

    # ------------------------------------------------------------------ catálogo
    def verificar(self, forcar: bool = False, validade: float = loja.VALIDADE_CATALOGO_S):
        """Pergunta ao GitHub o que há de novo, se a última resposta já tiver algumas horas."""
        if self.verificando or (not forcar and self.idade is not None and self.idade < validade):
            return
        self.verificando, self.erro = True, ""

        def chegou(ofertas):
            self.verificando, self.idade = False, 0.0
            self._guardar(ofertas)
            self.mudou.emit()

        def errou(texto):
            self.verificando, self.erro = False, texto
            self.mudou.emit()
        self.consulta = Tarefa(lambda t: loja.atualizar_catalogo(self.fabrica(t.cancelado)), chegou, errou).iniciar()
        self.mudou.emit()

    @property
    def launcher_novo(self):
        """A oferta de uma versão mais nova do próprio EternalTools."""
        o = self.launcher
        return o if o and o.numero > versao_tupla(VERSAO) else None

    # ------------------------------------------------------------------ fila
    def instalar(self, ids):
        for fid in ids:
            if fid != self.agora and fid not in self.fila and (fid in self.ofertas or fid == NOME_APP):
                self.fila.append(fid)
        self._proxima()
        self.mudou.emit()

    def estado(self, fid: str):
        """None (parada), "fila" ou (fase, parte). O FFmpeg conta como parte da ferramenta que está esperando por ele."""
        if fid == self.agora or (self.agora == FFMPEG and self.fila and self.fila[0] == fid):
            return ("ffmpeg" if self.agora == FFMPEG else self.fase), self.parte
        return "fila" if fid in self.fila else None

    def cancelar(self, fid: str):
        atual = self.estado(fid)
        if fid in self.fila:
            self.fila.remove(fid)
        if atual and atual != "fila" and self.tarefa:
            self.tarefa.parar = True
        self.mudou.emit()

    def _proxima(self):
        if self.agora or not self.fila:
            return
        fid = self.fila[0]
        if fid != NOME_APP and loja.precisa_de_ffmpeg(fid) and not loja.tem_ffmpeg():
            self.agora = FFMPEG
            funcao = lambda t: loja.instalar_ffmpeg(self._avisar(t), t.cancelado)  # noqa: E731
        else:
            self.agora = self.fila.pop(0)
            if fid == NOME_APP:
                oferta = self.launcher
                funcao = lambda t: loja.baixar_instalador(oferta, self._avisar(t), t.cancelado)  # noqa: E731
            else:
                oferta, pasta = self.ofertas[fid], Path(self.pasta())
                funcao = lambda t: loja.instalar(oferta, pasta, self._avisar(t), t.cancelado)  # noqa: E731
        self.fase, self.parte = "baixar", 0.0
        self.tarefa = Tarefa(funcao, self._pronta, self._falhou, self._cancelada, self._andamento).iniciar()

    @staticmethod
    def _avisar(tarefa):
        return lambda fase, feito, total: tarefa.avisar(fase, feito, total)

    def _andamento(self, fase, feito, total):
        self.fase, self.parte = fase, min(1.0, feito / total) if total else 0.0

    def _terminou(self) -> str:
        fid, self.agora, self.tarefa = self.agora, "", None
        QTimer.singleShot(0, self, self._seguir)
        return fid

    def _seguir(self):
        self._proxima()
        self.mudou.emit()

    def _pronta(self, resultado):
        fid = self._terminou()
        if fid == NOME_APP:
            rodar_instalador(resultado)
            self.reiniciar.emit()
        elif fid != FFMPEG:
            self.pronta.emit(fid)

    def _falhou(self, texto):
        fid = self._terminou()
        if fid == FFMPEG and self.fila:
            fid = self.fila.pop(0)                 # sem o FFmpeg, a ferramenta que esperava por ele não segue
            texto = "FFmpeg: " + texto
        self.falhou.emit(fid, texto)

    def _cancelada(self):
        self._terminou()

    def fechar(self):
        for t in (self.tarefa, self.consulta):
            if t:
                t.calar()


def instalado_pelo_instalador() -> bool:
    """O EternalTools veio do EternalTools-Instalador.exe (só assim ele se atualiza sozinho)?"""
    return bool(getattr(sys, "frozen", False)) and (Path(sys.executable).resolve().parent / "unins000.exe").is_file()


def programa_baixado() -> bool:
    """
    É a cópia que qualquer pessoa baixa (instalada, ou o .exe solto fora das pastas das ferramentas)? Ela tem as
    próprias opções e a própria janela: no computador de quem faz as ferramentas, não pode herdar a pasta de trabalho.
    """
    return instalado_pelo_instalador() or (
        bool(getattr(sys, "frozen", False)) and achar_pasta_ferramentas(Path(sys.executable).resolve().parent) is None)


def rodar_instalador(arquivo: Path):
    """Instala a versão nova por cima, sem perguntas; no fim, o instalador abre o EternalTools de novo."""
    subprocess.Popen([str(arquivo), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     cwd=str(Path(arquivo).parent), close_fds=True)


def explicar_estado(estado) -> str:
    """O texto curto do botão enquanto instala."""
    if estado == "fila":
        return _t("⏸ na fila")
    fase, parte = estado
    nome = {"baixar": "⬇", "extrair": "⚙", "ffmpeg": "⬇ FFmpeg"}[fase]
    return f"{nome} {int(parte * 100)}%"
