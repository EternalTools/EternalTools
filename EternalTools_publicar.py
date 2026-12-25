# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
EternalTools_publicar.py - a janela "Publicar": manda ferramentas novas e atualizações da pasta para o GitHub.

À esquerda, as ferramentas com a versão da pasta e a que está no GitHub. À direita, o que mudaria no repositório da
ferramenta escolhida (arquivos novos, mudados e os que só existem lá), as novidades da Release e o botão Publicar.
Escolher uma ferramenta só compara; nada é gravado no GitHub antes de confirmar em Publicar.

Tudo que fala com a internet roda fora da janela (Tarefa); a lógica está em EternalTools_github.py.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter,
                               QStackedWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

import EternalTools_github as github
from EternalTools_core import versao_tupla
from EternalTools_idioma import _t
from EternalTools_ui import ESTILO_DIALOGO, Tarefa, tamanho, ui_curto, ui_dica

TITULO = "EternalTools"
PAPEL = Qt.ItemDataRole.UserRole
MARCADO, DESMARCADO = Qt.CheckState.Checked, Qt.CheckState.Unchecked

ESTILO = ESTILO_DIALOGO + """
QTreeWidget, QPlainTextEdit { background: #202024; border: 1px solid #3a3a40; border-radius: 10px; color: #e2e2e6; }
QTreeWidget::item { padding: 2px 0; }
QHeaderView::section { background: #26262a; color: #a0a0a8; border: none; padding: 4px 8px; }
QTreeWidget::indicator { width: 14px; height: 14px; border: 1px solid #5a5a64; border-radius: 4px; background: #26262a; }
QTreeWidget::indicator:checked { background: #40c4f0; border-color: #40c4f0; }
QTreeWidget::indicator:indeterminate { background: #28647a; border-color: #40c4f0; }
QTreeWidget::indicator:disabled { background: #202024; border-color: #3a3a40; }
QPushButton:disabled { color: #77777f; border-color: #35353b; }
QProgressBar { background: #26262a; border: none; border-radius: 4px; height: 8px; }
QProgressBar::chunk { background: #40c4f0; border-radius: 4px; }
QSplitter::handle { background: transparent; }
"""


class AssistenteSocial(QDialog):
    """
    A imagem do social preview só pode ser enviada pelo site do GitHub. Esta janelinha fica por cima do navegador com o
    passo a passo, percebe sozinha quando a imagem entrou e passa para a próxima ferramenta que ainda não tem.
    """
    A_CADA_MS = 4000

    def __init__(self, dona: QWidget, itens: list, atual: str, consultar):
        """itens: [(repo, nome, imagem)]. consultar(repos, pronto): chama pronto({repo: bool}) quando souber."""
        super().__init__(dona, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowCloseButtonHint)
        self.itens, self.consultar = itens, consultar
        self.no_ar: dict = {}
        self.i = next((k for k, it in enumerate(itens) if it[0] == atual), 0)
        self.setWindowTitle("Social preview")
        self.setStyleSheet(ESTILO)
        self.setFixedWidth(400)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        self.lb_nome = QLabel()
        self.lb_img = QLabel()
        self.lb_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lb_passos = QLabel(_t(
            "<b>1.</b> Na página, em <b>Social preview</b>, clique em <b>Edit</b> ▸ <b>Upload an image…</b><br>"
            "<b>2.</b> No campo <b>Nome</b>, cole o caminho (<b>Ctrl+V</b>) e aperte <b>Enter</b>.<br>"
            "O caminho da imagem já está copiado."))
        self.lb_passos.setWordWrap(True)
        self.lb_estado = QLabel()
        self.lb_estado.setWordWrap(True)
        botoes = QHBoxLayout()
        self.bt_pagina = QPushButton(_t("Abrir a página ↗"))
        self.bt_copiar = QPushButton(_t("Copiar caminho"))
        self.bt_proxima = QPushButton(_t("Próxima ▸"))
        for b, fazer in ((self.bt_pagina, self.abrir_pagina), (self.bt_copiar, self.copiar), (self.bt_proxima, self.proxima)):
            b.setAutoDefault(False)
            b.clicked.connect(fazer)
            botoes.addWidget(b)
        for w in (self.lb_nome, self.lb_img, self.lb_passos, self.lb_estado):
            lay.addWidget(w)
        lay.addLayout(botoes)
        self.relogio = QTimer(self)
        self.relogio.setInterval(self.A_CADA_MS)
        self.relogio.timeout.connect(self.conferir)
        self.mostrar()

    @property
    def repo(self) -> str:
        return self.itens[self.i][0]

    def faltam(self) -> list:
        """As que se sabe que ainda não têm imagem, a partir da atual."""
        ordem = list(range(self.i + 1, len(self.itens))) + list(range(self.i))
        return [k for k in ordem if self.no_ar.get(self.itens[k][0]) is False]

    def mostrar(self):
        _repo, nome, imagem = self.itens[self.i]
        self.lb_nome.setText(f"<span style='font-size:13pt;font-weight:600'>{nome}</span>")
        self.lb_img.setPixmap(QPixmap(str(imagem)).scaledToWidth(360, Qt.TransformationMode.SmoothTransformation))
        self._estado()
        self.adjustSize()

    def _estado(self):
        pronta, faltam = self.no_ar.get(self.repo), self.faltam()
        self.lb_passos.setVisible(not pronta)
        texto = (_t("✓ A imagem está no ar.") if pronta else _t("⟳ Esperando a imagem entrar…"))
        if faltam:
            texto += "  " + _t("Faltam {n}.", n=len(faltam) + (not pronta))
        elif pronta:
            texto += "  " + _t("Todas prontas!")
        self.lb_estado.setText(texto)
        self.lb_estado.setStyleSheet("color:#7ddc8c" if pronta else "color:#a0a0a8")
        self.bt_proxima.setEnabled(bool(faltam))
        if pronta and not faltam:
            self.relogio.stop()

    def comecar(self):
        """Abre a página da atual e passa a conferir. A janela fica no canto, sem cobrir o botão Edit."""
        self.show()
        area = self.screen().availableGeometry()
        self.move(area.right() - self.width() - 24, area.bottom() - self.height() - 60)
        self.relogio.start()
        self.conferir()
        self.abrir_pagina()

    def abrir_pagina(self):
        self.copiar()
        # o "text fragment" faz o navegador rolar até o trecho; os que não conhecem só abrem a página
        QDesktopServices.openUrl(QUrl(f"https://github.com/{self.repo}/settings#:~:text=Social%20preview"))

    def copiar(self):
        QGuiApplication.clipboard().setText(str(self.itens[self.i][2]))

    def proxima(self):
        faltam = self.faltam()
        if faltam:
            self.i = faltam[0]
            self.mostrar()
            self.relogio.start()
            self.abrir_pagina()

    def conferir(self):
        self.consultar([it[0] for it in self.itens], self.chegou)

    def chegou(self, no_ar: dict):
        self.no_ar.update(no_ar)
        self._estado()

    def done(self, codigo):
        self.relogio.stop()
        super().done(codigo)


class DialogoConectar(QDialog):
    """Cria a chave no site do GitHub (página já preenchida) e cola aqui."""

    def __init__(self, dona: QWidget, dono: str, fabrica):
        super().__init__(dona)
        self.fabrica = fabrica                   # chave, cancelado -> GitHub
        self.usuario, self.chave, self.tarefa = None, "", None
        self.setWindowTitle(_t("Conectar ao GitHub"))
        self.setStyleSheet(ESTILO)
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        passos = QLabel(_t(
            "<b>1.</b> Abra a página do GitHub (já vem preenchida para <b>{dono}</b>).<br>"
            "<b>2.</b> Em <b>Repository access</b>, marque <b>All repositories</b>.<br>"
            "<b>3.</b> Clique em <b>Generate token</b> e copie a chave.<br>"
            "<b>4.</b> Cole aqui embaixo.", dono=dono))
        passos.setTextFormat(Qt.TextFormat.RichText)
        passos.setWordWrap(True)
        lay.addWidget(passos)
        abrir = QPushButton(_t("Criar chave ↗"))
        abrir.setAutoDefault(False)
        abrir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(github.endereco_criar_chave(dono))))
        linha = QHBoxLayout()
        linha.addWidget(abrir)
        linha.addStretch(1)
        lay.addLayout(linha)
        self.campo = QLineEdit()
        self.campo.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo.setPlaceholderText("github_pat_…")
        self.campo.setAccessibleName(_t("Chave de acesso do GitHub"))
        lay.addWidget(self.campo)
        nota = QLabel(_t("A chave fica no Gerenciador de Credenciais do Windows, só neste computador. "
                         "Não mostre nem mande para ninguém."))
        nota.setWordWrap(True)
        nota.setStyleSheet("color:#a0a0a8")
        lay.addWidget(nota)
        self.erro = QLabel()
        self.erro.setWordWrap(True)
        self.erro.setStyleSheet("color:#ff8a80")
        self.erro.hide()
        lay.addWidget(self.erro)
        rodape = QHBoxLayout()
        rodape.addStretch(1)
        fechar = QPushButton(_t("Cancelar"))
        fechar.setAutoDefault(False)
        fechar.clicked.connect(self.reject)
        self.bt_ok = QPushButton(_t("Conectar"))
        self.bt_ok.setDefault(True)
        self.bt_ok.clicked.connect(self.conectar)
        rodape.addWidget(fechar)
        rodape.addWidget(self.bt_ok)
        lay.addLayout(rodape)

    def conectar(self):
        chave = "".join(self.campo.text().split())
        if not chave or self.tarefa:
            return
        self.bt_ok.setEnabled(False)
        self.erro.hide()
        self.chave = chave
        self.tarefa = Tarefa(lambda t: self.fabrica(chave, t.cancelado).usuario(), self._certo, self._errado).iniciar()

    def _certo(self, usuario):
        try:
            github.guardar_chave(self.chave, usuario["login"])
        except github.ErroGitHub as erro:
            self._errado(str(erro))
            return
        self.usuario = usuario
        self.accept()

    def _errado(self, texto):
        self.tarefa = None
        self.erro.setText(texto)
        self.erro.show()
        self.bt_ok.setEnabled(True)

    def done(self, codigo):
        if self.tarefa:
            self.tarefa.calar()
        super().done(codigo)


class DialogoPublicar(QDialog):
    def __init__(self, dona, ferramentas: list, config, fid=None, som=None, fabrica=None):
        """ferramentas: as que têm versão (core.Ferramenta). fabrica: troca o GitHub por um falso nos testes."""
        super().__init__(dona)
        self.config = config
        self.som = som or (lambda nome: None)
        self.fabrica = fabrica or (lambda chave, cancelado: github.GitHub(chave, cancelado))
        self.ferramentas = ferramentas
        self.chave = github.ler_chave()
        self.plano = None
        self.publicando = False
        self.tarefas = []                        # todas as que ainda rodam (sem uma referência, a resposta se perderia)
        self.comparacao = None                   # a comparação que vale (as outras são ignoradas)
        self.url_final = ""
        self.situacoes = {}
        self.assistente = self._consulta_social = None
        self.setWindowTitle(_t("Publicar - ") + TITULO)
        self.setStyleSheet(ESTILO)
        self.resize(1120, 720)
        self._montar()
        self._encher_lista(fid)
        self._mostrar_conexao(None)
        if self.chave:
            self._conferir_chave()

    # ------------------------------------------------------------------ montagem
    def _montar(self):
        lay = QVBoxLayout(self)
        topo = QHBoxLayout()
        self.lb_conta = QLabel()
        self.bt_conta = QPushButton()
        self.bt_conta.setAutoDefault(False)
        self.bt_conta.clicked.connect(self._conta)
        topo.addWidget(self.lb_conta, 1)
        topo.addWidget(self.bt_conta)
        lay.addLayout(topo)

        corpo = QHBoxLayout()
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(32, 32))
        self.lista.setFixedWidth(280)
        self.lista.currentRowChanged.connect(self._escolheu)
        corpo.addWidget(self.lista)
        self.painel = QWidget()
        d = QVBoxLayout(self.painel)
        d.setContentsMargins(8, 0, 0, 0)

        linha = QHBoxLayout()
        linha.addWidget(QLabel("github.com/"))
        self.ed_repo = QLineEdit()
        self.ed_repo.setAccessibleName(_t("Repositório"))
        self.ed_repo.setToolTip(ui_dica(_t("Dono/Nome. Se não existir, é criado ao publicar.")))
        self.ed_repo.editingFinished.connect(self._repo_mudou)
        self.cb_privado = QComboBox()
        self.cb_privado.addItem(_t("Público"), False)
        self.cb_privado.addItem(_t("Privado"), True)
        self.cb_privado.setToolTip(ui_dica(_t("Só para um repositório novo: quem pode ver.")))
        self.bt_comparar = ui_curto(QPushButton(), "⟳", _t("Comparar de novo"))
        self.bt_comparar.setAutoDefault(False)
        self.bt_comparar.clicked.connect(self.comparar)
        linha.addWidget(self.ed_repo, 1)
        linha.addWidget(self.cb_privado)
        linha.addWidget(self.bt_comparar)
        d.addLayout(linha)
        self.lb_resumo = QLabel()
        self.lb_resumo.setWordWrap(True)
        d.addWidget(self.lb_resumo)

        divisor = QSplitter(Qt.Orientation.Vertical)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderLabels([_t("Arquivo"), _t("Tamanho"), ""])
        self.arvore.setColumnWidth(0, 430)
        self.arvore.setColumnWidth(1, 90)
        self.arvore.itemChanged.connect(self._atualizar_botao)
        divisor.addWidget(self.arvore)
        rel = QWidget()
        r = QVBoxLayout(rel)
        r.setContentsMargins(0, 6, 0, 0)
        opcoes = QHBoxLayout()
        self.ck_release = QCheckBox("Release")
        self.ck_release.toggled.connect(self._release_mudou)
        self.ck_exe = QCheckBox(".exe")
        self.ck_exe.toggled.connect(self._atualizar_botao)
        self.lb_exe = QLabel()
        self.lb_exe.setStyleSheet("color:#a0a0a8")
        opcoes.addWidget(self.ck_release)
        opcoes.addWidget(self.ck_exe)
        opcoes.addWidget(self.lb_exe, 1)
        self.bt_editar = QPushButton()
        self.bt_editar.setAutoDefault(False)
        self.bt_editar.clicked.connect(lambda: self._ver_previa(self.notas.currentWidget() is self.tx_notas))
        opcoes.addWidget(self.bt_editar)
        r.addLayout(opcoes)
        self.tx_notas = QPlainTextEdit()
        self.tx_notas.setPlaceholderText(_t("Novidades (Markdown)"))
        self.tx_notas.setAccessibleName(_t("Novidades (Markdown)"))
        self.previa = QTextBrowser()             # como vai aparecer na página de Releases
        self.previa.setOpenExternalLinks(True)
        self.previa.setAccessibleName(_t("Prévia das novidades"))
        self.notas = QStackedWidget()
        self.notas.addWidget(self.previa)
        self.notas.addWidget(self.tx_notas)
        r.addWidget(self.notas)
        divisor.addWidget(rel)
        divisor.setSizes([270, 320])
        d.addWidget(divisor, 1)
        corpo.addWidget(self.painel, 1)
        lay.addLayout(corpo, 1)

        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(8)
        self.barra.hide()
        lay.addWidget(self.barra)
        rodape = QHBoxLayout()
        self.lb_estado = QLabel()
        self.lb_estado.setWordWrap(True)
        self.bt_abrir = QPushButton(_t("Abrir no GitHub ↗"))
        self.bt_abrir.setAutoDefault(False)
        self.bt_abrir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.url_final)))
        self.bt_abrir.hide()
        self.bt_social = ui_curto(QPushButton(), "Social preview ↗", _t(
            "A imagem que aparece quando alguém compartilha o link do repositório. O GitHub só a aceita pelo site: abre a "
            "página certa, com um passo a passo que fica por cima do navegador e avisa quando a imagem entrou."))
        self.bt_social.setAutoDefault(False)
        self.bt_social.clicked.connect(self.abrir_social_preview)
        self.bt_social.hide()
        self.bt_fechar = QPushButton(_t("Fechar"))
        self.bt_fechar.setAutoDefault(False)
        self.bt_fechar.clicked.connect(self.reject)
        self.bt_publicar = QPushButton(_t("Publicar"))
        self.bt_publicar.setAutoDefault(False)
        self.bt_publicar.clicked.connect(self.publicar)
        rodape.addWidget(self.lb_estado, 1)
        rodape.addWidget(self.bt_social)
        rodape.addWidget(self.bt_abrir)
        rodape.addWidget(self.bt_fechar)
        rodape.addWidget(self.bt_publicar)
        lay.addLayout(rodape)

    def _encher_lista(self, fid):
        self.lista.blockSignals(True)
        for f in self.ferramentas:
            icone = f.atual.icone
            item = QListWidgetItem(QIcon(str(icone)) if icone else QIcon(), "")
            item.setData(PAPEL, f.id)
            self.lista.addItem(item)
            self._rotular(item, f)
        ids = [f.id for f in self.ferramentas]
        self.lista.setCurrentRow(ids.index(fid) if fid in ids else (0 if ids else -1))
        self.lista.blockSignals(False)
        self._limpar_painel()

    def _rotular(self, item, f):
        """Nome e versões: "1.7.0 → 1.8.2" (há o que publicar), "✓ 1.8.2" (em dia), "★ 1.0" (nova)."""
        s, aqui = self.situacoes.get(f.id), f.atual.texto
        if s is None:
            estado = aqui
        elif not s["existe"]:
            estado = "★ " + aqui + _t("  ·  nova")
        elif not s["ultima"]:
            estado = "– → " + aqui
        elif versao_tupla(s["ultima"]) == f.atual.numero:
            estado = "✓ " + aqui
        elif versao_tupla(s["ultima"]) > f.atual.numero:
            estado = f"⚠ {aqui}  ·  GitHub {s['ultima']}"
        else:
            estado = f"{s['ultima']} → {aqui}"
        item.setText(f"{f.titulo}\n{estado}")

    def ferramenta(self):
        i = self.lista.currentRow()
        return self.ferramentas[i] if 0 <= i < len(self.ferramentas) else None

    def repo_de(self, f) -> str:
        return self.config.value(f"github_repo/{f.id}", "", type=str) or f"{self.dono()}/{f.id}"

    def dono(self) -> str:
        return self.config.value("github_dono", "", type=str) or github.DONO_PADRAO

    # ------------------------------------------------------------------ tarefas
    def _rodar(self, funcao, pronto, falhou, cancelada=None, andamento=None) -> Tarefa:
        t = Tarefa(funcao, pronto, falhou, cancelada, andamento, fim=self.tarefas.remove)
        self.tarefas.append(t)
        return t.iniciar()

    def _estado(self, texto="", cor="#a0a0a8"):
        self.lb_estado.setStyleSheet(f"color:{cor}")
        self.lb_estado.setText(texto)

    def _erro(self, texto):
        self.som("erro")
        self._estado("✗ " + texto, "#ff8a80")

    def _ocupar(self, sim: bool):
        self.barra.setVisible(sim)
        if sim:
            self.barra.setRange(0, 0)

    def _andamento(self, texto, feito, total):
        self._estado(texto)
        self.barra.setRange(0, 1000 if total else 0)
        if total:
            self.barra.setValue(int(1000 * feito / total))

    # ------------------------------------------------------------------ conta
    def _mostrar_conexao(self, usuario):
        if usuario:
            vence = usuario.get("vence") or ""
            texto = "GitHub: ✓ " + usuario["login"]
            if vence:
                a, m, d = (vence.split("-") + ["", ""])[:3]
                texto += _t("  ·  chave até {d}/{m}/{a}", d=d, m=m, a=a)
            self.lb_conta.setText(texto)
            self.bt_conta.setText(_t("Desconectar"))
        else:
            self.lb_conta.setText("GitHub: ⟳" if self.chave else _t("GitHub: não conectado"))
            self.bt_conta.setText(_t("Desconectar") if self.chave else _t("Conectar…"))
        if not self.chave:
            self.lb_resumo.setText(_t("Conecte ao GitHub para comparar e publicar."))
        self._atualizar_botao()

    def _conferir_chave(self):
        chave = self.chave
        self._rodar(lambda t: self.fabrica(chave, t.cancelado).usuario(), self._conectado, self._sem_conexao)

    def _conectado(self, usuario):
        self._mostrar_conexao(usuario)
        self._buscar_situacoes()
        self.comparar()

    def _sem_conexao(self, texto):
        self.lb_conta.setText("GitHub: ⚠")
        self._erro(texto)

    def _conta(self):
        if self.publicando:
            return
        if self.chave:
            r = QMessageBox.question(self, TITULO, _t("Desconectar e apagar a chave deste computador?\n\nPara ela deixar "
                                                      "de valer de vez, apague também no site do GitHub (Settings ▸ "
                                                      "Developer settings)."))
            if r != QMessageBox.StandardButton.Yes:
                return
            github.apagar_chave()
            self.chave = ""
            self.situacoes.clear()
            self._cancelar_comparacao()
            self._limpar_painel()
            for i, f in enumerate(self.ferramentas):
                self._rotular(self.lista.item(i), f)
            self._mostrar_conexao(None)
            return
        dlg = DialogoConectar(self, self.dono(), self.fabrica)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.chave = dlg.chave
            self.som("soltar")
            self._estado()
            self._conectado(dlg.usuario)
        dlg.deleteLater()

    def _buscar_situacoes(self):
        """A versão publicada de cada ferramenta, para a lista da esquerda."""
        chave, pedidos = self.chave, [(f.id, self.repo_de(f)) for f in self.ferramentas]

        def buscar(t):
            gh = self.fabrica(chave, t.cancelado)
            with ThreadPoolExecutor(4) as varios:
                return dict(zip([fid for fid, _ in pedidos], varios.map(lambda p: github.situacao(gh, p[1]), pedidos)))

        def chegou(situacoes):
            self.situacoes.update(situacoes)
            for i, f in enumerate(self.ferramentas):
                self._rotular(self.lista.item(i), f)
        self._rodar(buscar, chegou, lambda texto: None)      # se falhar, a comparação mostra o motivo

    # ------------------------------------------------------------------ comparar
    def _escolheu(self, _linha):
        self.som("passar")
        self._estado()
        self.bt_abrir.hide()
        self._limpar_painel()
        self.comparar()

    def _repo_mudou(self):
        f = self.ferramenta()
        texto = self.ed_repo.text().strip().removeprefix("https://github.com/").removeprefix("github.com/").strip("/")
        self.ed_repo.setText(texto)
        if not f or texto == self.repo_de(f):
            return
        padrao = f"{self.dono()}/{f.id}"
        self.config.setValue(f"github_repo/{f.id}", "" if texto in ("", padrao) else texto)
        if not texto:
            self.ed_repo.setText(padrao)
        self.comparar()

    def _limpar_painel(self):
        self.plano = None
        f = self.ferramenta()
        self.ed_repo.setText(self.repo_de(f) if f else "")
        self.arvore.blockSignals(True)
        self.arvore.clear()
        self.arvore.blockSignals(False)
        self.lb_resumo.setText("")
        self.cb_privado.hide()
        self.bt_social.hide()
        self.tx_notas.setPlainText("")
        self._ver_previa(True)
        self.lb_exe.setText("")
        for ck in (self.ck_release, self.ck_exe):
            ck.setChecked(False)
            ck.setEnabled(False)
        self.tx_notas.setEnabled(False)
        self.bt_editar.setEnabled(False)
        self._atualizar_botao()

    def _cancelar_comparacao(self):
        if self.comparacao:
            self.comparacao.calar()              # a pessoa já clicou em outra ferramenta
            self.comparacao = None
            self._ocupar(False)

    def comparar(self):
        f = self.ferramenta()
        if not f or not self.chave or self.publicando:
            return
        self._cancelar_comparacao()
        self._limpar_painel()
        chave, repo, versao = self.chave, self.repo_de(f), f.atual
        acabou_de_publicar = not self.bt_abrir.isHidden()        # o "✓ Publicado" continua na tela
        self._ocupar(True)

        def pronto(plano):
            self.comparacao = None
            self._ocupar(False)
            if not acabou_de_publicar:
                self._estado()
            self._mostrar_plano(plano)

        def falhou(texto):
            self.comparacao = None
            self._ocupar(False)
            self._erro(texto)
        self.comparacao = self._rodar(
            lambda t: github.montar_plano(self.fabrica(chave, t.cancelado), versao, repo, t.avisar),
            pronto, falhou, andamento=None if acabou_de_publicar else self._andamento)

    def _grupo(self, titulo, detalhe, itens, marcados, chave):
        """Um grupo da árvore. itens: [(caminho, tamanho, aviso, bloqueado)]."""
        if not itens:
            return
        g = QTreeWidgetItem(self.arvore, [f"{titulo} ({len(itens)})"])
        g.setToolTip(0, ui_dica(detalhe))
        g.setData(0, PAPEL, chave)
        fonte = g.font(0)
        fonte.setBold(True)
        g.setFont(0, fonte)
        if chave:
            g.setFlags(g.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
        for caminho, bytes_, aviso, bloqueado in itens:
            i = QTreeWidgetItem(g, [caminho, tamanho(bytes_) if bytes_ is not None else "", aviso])
            i.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            i.setToolTip(0, ui_dica(caminho))
            if aviso:
                i.setToolTip(2, ui_dica(aviso))
                i.setForeground(2, QColor("#ff8a80" if bloqueado else "#d9b44a"))
            if chave:
                i.setFlags(i.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                i.setCheckState(0, MARCADO if (marcados(caminho) if callable(marcados) else marcados) and not bloqueado else DESMARCADO)
                if bloqueado:
                    i.setFlags(i.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        g.setExpanded(len(itens) <= 60 or any(i[2] for i in itens))

    def _mostrar_plano(self, plano: github.Plano):
        self.plano = plano
        self.ed_repo.setText(plano.destino)
        self.arvore.blockSignals(True)
        self.arvore.clear()

        def linha(a):
            if a.segredo:
                return a.caminho, a.tamanho, _t("✗ tem uma chave ou senha: {tipo}", tipo=a.segredo), True
            return a.caminho, a.tamanho, "⚠ " + "; ".join(a.avisos) if a.avisos else "", False
        com_aviso_antes = lambda a: (not a.segredo, not a.avisos, a.caminho)  # noqa: E731
        self._grupo(_t("Novos"), _t("Só na pasta: entram no repositório."),
                    [linha(a) for a in sorted(plano.novos, key=com_aviso_antes)], True, "enviar")
        self._grupo(_t("Mudados"), _t("Diferentes do GitHub: a versão da pasta entra no lugar."),
                    [linha(a) for a in sorted(plano.mudados, key=com_aviso_antes)], True, "enviar")
        self._grupo(_t("Só no GitHub"), _t("Não existem na pasta. Ficam como estão; marque os que quiser apagar de lá."),
                    [(c, n, _t("do nome antigo") if plano.e_do_nome_antigo(c) else "", False) for c, n in plano.so_la],
                    plano.e_do_nome_antigo, "apagar")
        self._grupo(_t("Ficam de fora"), _t("Não são enviados."), [(c, None, m, False) for c, m in plano.fora], False, "")
        self.arvore.blockSignals(False)

        partes = []
        if not plano.existe:
            partes.append(_t("★ Repositório novo"))
        elif plano.privado:
            partes.append(_t("Privado"))
        if plano.nome_novo:
            partes.append(_t("Muda de nome: {antigo} → {novo}", antigo=plano.repo.split("/")[1], novo=plano.nome_novo.split("/")[1]))
        if plano.existe and plano.iguais:
            partes.append(_t("{n} iguais", n=plano.iguais))
        if plano.ultima:
            partes.append(_t("última Release: {v}", v=plano.ultima))
        if plano.versao_antiga:
            partes.append(_t("⚠ a versão do GitHub é mais nova que a da pasta"))
        self.lb_resumo.setText("  ·  ".join(partes))
        self.cb_privado.setVisible(not plano.existe)
        self.bt_social.setVisible(plano.existe and github.social_preview(plano.versao) is not None)

        publicada = plano.release_publicada
        novo = github.texto_novo(plano)
        self.ck_release.setText(_t("Texto da Release {tag}", tag=plano.tag) if publicada else f"Release {plano.tag}")
        self.ck_release.setToolTip(ui_dica(
            _t("A Release já está publicada. Marque para trocar o texto dela pelo que está abaixo.") if publicada else
            _t("A tag {tag} já existe no GitHub sem Release: a Release vai apontar para o commit dela, não para o novo.",
               tag=plano.tag) if plano.tag_solta else
            _t("Publica a versão, com as novidades abaixo, na página de Releases.")))
        self.ck_release.setEnabled(True)
        self.ck_release.setChecked(bool(novo) if publicada else not plano.versao_antiga and not plano.tag_solta)
        self.tx_notas.setPlainText((novo or plano.release.get("body") or "") if publicada else plano.notas)
        self._release_mudou(self.ck_release.isChecked())
        self._ver_previa(True)
        self._mostrar_exe()
        self._atualizar_botao()

    def _mostrar_exe(self):
        """O zip com o programa pronto: disponível se a dist existir e não for mais velha que o código."""
        p = self.plano
        self.ck_exe.setText(github.nome_do_zip(p.versao))
        pode = p.situacao_exe == "ok" and not p.zip_ja_la
        if p.zip_ja_la:
            aviso = _t("✓ já está na Release")
        elif p.pode_pedir_exe:
            pode, aviso = True, _t("o GitHub gera em alguns minutos")
        elif p.github_gera_exe:
            aviso = _t("o GitHub gera o .exe sozinho")
        elif p.situacao_exe == "sem":
            aviso = _t("sem .exe: rode o Gerar_EXE.bat")
        elif p.situacao_exe == "velho":
            aviso = _t("⚠ .exe mais velho que o código: rode o Gerar_EXE.bat")
        else:
            aviso = ""
        self.lb_exe.setText(aviso)
        self.ck_exe.setEnabled(pode)
        self.ck_exe.setChecked(pode and (p.pode_pedir_exe or not p.github_gera_exe))

    def abrir_social_preview(self):
        """O passo a passo, começando pela ferramenta escolhida e passando pelas outras já publicadas."""
        itens = [(self.situacoes[f.id].get("repo") or self.repo_de(f), f.titulo, github.social_preview(f.atual)) for f in self.ferramentas
                 if (self.situacoes.get(f.id) or {}).get("existe") and github.social_preview(f.atual)]
        if self.plano.repo not in [it[0] for it in itens]:
            itens.insert(0, (self.plano.repo, self.plano.versao.nome, github.social_preview(self.plano.versao)))

        def consultar(repos, pronto):
            if self._consulta_social is None:
                def fim(resposta=None):
                    self._consulta_social = None
                    if resposta and self.assistente is not None:
                        pronto(resposta)
                self._consulta_social = self._rodar(
                    lambda t: github.social_preview_no_ar(self.fabrica(self.chave, t.cancelado), repos), fim, lambda _e: fim())
        if self.assistente is not None:
            self.assistente.close()
        self.assistente = AssistenteSocial(self, itens, self.plano.repo, consultar)
        self.assistente.comecar()

    def _ver_previa(self, sim: bool):
        """Alterna entre as novidades formatadas (como no GitHub) e o texto para editar."""
        if sim:
            texto = re.sub(r"</?details>", "", self.tx_notas.toPlainText())     # o Qt não tem a seção que abre e fecha
            self.previa.setMarkdown(re.sub(r"<summary>(.*?)</summary>", r"**▾ \1**", texto))
        self.notas.setCurrentWidget(self.previa if sim else self.tx_notas)
        self.bt_editar.setText(_t("Editar") if sim else _t("Prévia"))

    def _release_mudou(self, ligada):
        self.tx_notas.setEnabled(bool(ligada) and self.ck_release.isEnabled())
        self.bt_editar.setEnabled(self.tx_notas.isEnabled())
        self._atualizar_botao()

    # ------------------------------------------------------------------ publicar
    def _marcados(self, chave) -> set:
        achados = set()
        for i in range(self.arvore.topLevelItemCount()):
            g = self.arvore.topLevelItem(i)
            if g.data(0, PAPEL) == chave:
                achados |= {g.child(k).text(0) for k in range(g.childCount()) if g.child(k).checkState(0) == MARCADO}
        return achados

    def escolha(self) -> github.Escolha:
        p = self.plano
        marcada = self.ck_release.isEnabled() and self.ck_release.isChecked()
        release = marcada and not p.release_publicada
        exe = self.ck_exe.isEnabled() and self.ck_exe.isChecked() and (release or p.release_publicada)
        return github.Escolha(self._marcados("enviar"), self._marcados("apagar"), release, self.tx_notas.toPlainText(),
                              exe and not p.pode_pedir_exe, exe and p.pode_pedir_exe,
                              not p.existe and bool(self.cb_privado.currentData()),
                              trocar_texto=marcada and p.release_publicada)

    def _atualizar_botao(self, *_):
        p, pode = self.plano, False
        if p and not self.publicando:
            e = self.escolha()
            pode = bool(e.enviar) if not p.existe else bool(e.enviar or e.apagar or e.release or e.anexar_exe or e.pedir_exe
                                                                or e.trocar_texto)
        self.bt_publicar.setEnabled(pode)
        self.bt_publicar.setText(_t("Criar e publicar") if p and not p.existe else _t("Publicar"))
        livre = not self.publicando
        for w in (self.lista, self.painel, self.bt_conta):
            w.setEnabled(livre)
        self.bt_fechar.setText(_t("Fechar") if livre else _t("Cancelar"))

    def _pergunta(self, e: github.Escolha) -> str:
        p = self.plano
        privado = e.privado if not p.existe else p.privado
        linhas = [f"{p.versao.nome} {p.versao.texto}  →  github.com/{p.destino}", ""]
        if not p.existe:
            linhas.append(_t("• Cria o repositório"))
        if p.nome_novo:
            linhas.append(_t("• Muda o nome do repositório: {antigo} → {novo} (os endereços antigos continuam abrindo)",
                             antigo=p.repo.split("/")[1], novo=p.nome_novo.split("/")[1]))
        if e.enviar:
            novos = len(e.enviar & {a.caminho for a in p.novos})
            linhas.append(_t("• Envia {n} arquivo(s): {novos} novo(s), {mudados} mudado(s)", n=len(e.enviar), novos=novos,
                             mudados=len(e.enviar) - novos))
        if e.apagar:
            linhas.append(_t("• Apaga {n} arquivo(s) do GitHub", n=len(e.apagar)))
        if e.release:
            linhas.append(_t("• Publica a Release {tag}", tag=p.tag))
        if e.trocar_texto:
            linhas.append(_t("• Troca o texto da Release {tag}", tag=p.tag))
        if e.anexar_exe:
            linhas.append(_t("• Envia o programa pronto ({zip})", zip=github.nome_do_zip(p.versao)))
        if e.pedir_exe:
            linhas.append(_t("• Pede ao GitHub o programa pronto ({zip})", zip=github.nome_do_zip(p.versao)))
        linhas += ["", _t("Só você e quem você convidar vão ver.") if privado else _t("Qualquer pessoa vai poder ver e baixar.")]
        return "\n".join(linhas)

    def publicar(self):
        if not self.plano or self.publicando:
            return
        e = self.escolha()
        if QMessageBox.question(self, _t("Publicar"), self._pergunta(e)) != QMessageBox.StandardButton.Yes:
            return
        plano, chave = self.plano, self.chave
        self.publicando = True
        self.bt_abrir.hide()
        self._ocupar(True)
        self._atualizar_botao()
        self._envio = self._rodar(lambda t: github.publicar(self.fabrica(chave, t.cancelado), plano, e, t.avisar),
                                  self._publicado, self._nao_publicou, self._parou, self._andamento)

    def _fim_do_envio(self):
        self.publicando = False
        self._ocupar(False)
        self._atualizar_botao()

    def _publicado(self, r: github.Resultado):
        self._fim_do_envio()
        self.som("iniciar")
        partes = [_t("✓ Publicado em {repo}", repo=r.repo)]
        if r.conferidos:
            partes.append(_t("{n} arquivo(s) conferidos no GitHub", n=r.conferidos))
        if r.texto:
            partes.append(_t("texto da Release trocado"))
        if r.anexo:
            partes.append(r.anexo)
        if r.pedido:
            partes.append(_t("o .exe aparece na Release em alguns minutos"))
        self._estado("  ·  ".join(partes), "#7ddc8c")
        self.url_final = r.url
        self.bt_abrir.show()
        self._buscar_situacoes()
        self.comparar()

    def _nao_publicou(self, texto):
        self._fim_do_envio()
        self._erro(texto)

    def _parou(self):
        self._fim_do_envio()
        self._estado(_t("Cancelado."))

    # ------------------------------------------------------------------ fechar
    def reject(self):
        """Durante o envio, o botão (e o Esc) cancela o envio em vez de fechar a janela."""
        if self.publicando:
            self._envio.parar = True
            self._estado(_t("Cancelando…"))
            return
        super().reject()

    def closeEvent(self, ev):
        if self.publicando:
            self.reject()
            ev.ignore()
            return
        super().closeEvent(ev)

    def done(self, codigo):
        for t in self.tarefas:
            t.calar()
        super().done(codigo)
