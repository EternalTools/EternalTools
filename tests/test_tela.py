# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""A tela inicial de quem acabou de instalar: canais apagados, instalar com um clique, atualizar. Pula sem PySide6."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QCoreApplication, QEvent, QPointF, QSettings, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    import EternalTools_gui as gui
except ImportError:
    raise unittest.SkipTest("sem PySide6")

import EternalTools_instalar as instalar
import EternalTools_loja as loja
from EternalTools_github import GitHub
from tests.loja_falsa import LojaFalsa


class TestPrimeiraVez(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.falsa = LojaFalsa()
        self.addCleanup(self.falsa.fechar)
        self.tem_ffmpeg = True
        self.ffmpeg_pedidos = 0

        def instalar_ffmpeg(avisar, cancelado):
            self.ffmpeg_pedidos += 1
            self.tem_ffmpeg = True
        for alvo in (mock.patch.dict(os.environ, {"ETERNALTOOLS_DADOS": str(self.raiz / "dados"), "ETERNALTOOLS_SEM_SOM": "1"}),
                     mock.patch.object(loja, "ENDERECO_DOWNLOAD", self.falsa.url + "/"),
                     mock.patch.object(loja, "tem_ffmpeg", lambda: self.tem_ffmpeg),
                     mock.patch.object(loja, "instalar_ffmpeg", instalar_ffmpeg),
                     mock.patch.object(gui, "ler_chave", lambda: ""),
                     mock.patch.object(gui, "pasta_do_programa", lambda: self.raiz / "programa")):
            alvo.start()
            self.addCleanup(alvo.stop)
        self.falsa.publicar("EternalDub", "1.8.2")
        self.falsa.publicar("EternalSite", "1.7")

    def abrir(self):
        cfg = QSettings(str(self.raiz / "c.ini"), QSettings.Format.IniFormat)
        t = gui.Tela(cfg, prints=True)
        t.loja.fabrica = lambda c: GitHub("", c, self.falsa.url)
        t.resize(1280, 720)
        t.show()
        self.addCleanup(self.fechar, t)
        return t

    def fechar(self, t):
        t.close()
        t.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def esperar(self, condicao):
        fim = time.time() + 15
        while not condicao():
            self.app.processEvents()
            time.sleep(0.005)
            self.assertLess(time.time(), fim, "demorou")

    def test_ferramenta_nova_aparece_ao_trocar_de_launcher(self):
        with mock.patch.object(loja, "VERSAO", "1.6.3"):
            loja.atualizar_catalogo(GitHub("", api=self.falsa.url))
        self.falsa.publicar("OldWebSounding", "1.1")
        t = self.abrir()
        self.assertEqual({f.id for f in t.ferramentas}, {"EternalDub", "EternalSite"})       # a lista velha já aparece
        t.loja.verificar(validade=loja.VALIDADE_AO_ABRIR_S)                                  # o que ele faz ao abrir
        self.esperar(lambda: t.ferramenta("OldWebSounding"))
        self.falsa.pedidos.clear()
        t.loja.verificar(validade=loja.VALIDADE_AO_ABRIR_S)                                  # acabou de ver: não repete
        self.assertFalse(t.loja.verificando)

    def test_do_zero_ate_instalada_e_atualizada(self):
        t = self.abrir()
        self.assertEqual(t.ferramentas, [])
        t.grab()
        t.loja.verificar()
        self.esperar(lambda: t.ferramentas)
        self.assertEqual([f.id for f in t.ferramentas], ["EternalDub", "EternalSite"])
        self.assertEqual(t.aviso["texto"], gui._t("Escolha um canal para instalar"))
        self.assertFalse(t.publica)
        dub = t.ferramenta("EternalDub")
        self.assertFalse(dub.instalada)
        self.tem_ffmpeg = False
        self.falsa.atraso.clear()
        t.modo, t.canal = "canal", 0
        t.grab()
        t.iniciar()                                                  # o botão Instalar da tela do canal
        self.esperar(lambda: self.ffmpeg_pedidos and t.loja.agora == "EternalDub")
        t.grab()
        self.assertIn("%", instalar.explicar_estado(t.loja.estado("EternalDub")))
        t.loja.instalar(["EternalSite"])
        self.assertEqual(t.loja.estado("EternalSite"), "fila")
        self.falsa.atraso.set()
        self.esperar(lambda: all(f.instalada for f in t.ferramentas))
        self.assertEqual(self.ffmpeg_pedidos, 1)
        self.assertEqual([n for n, _, _ in t.pilulas()], ["menu", "iniciar"])
        with mock.patch.object(gui.core, "abrir") as abrir:
            t.iniciar()
            self.esperar(lambda: abrir.called)
        # sai a 1.9: aparece o botão Atualizar
        self.falsa.publicar("EternalDub", "1.9")
        t.loja.verificar(forcar=True)
        self.esperar(lambda: t.ferramenta("EternalDub").atualizacao)
        self.assertEqual([n for n, _, _ in t.pilulas()], ["menu", "atualizar", "iniciar"])
        t.grab()
        t.lancamento = None
        t.acionar("atualizar")
        self.esperar(lambda: t.ferramenta("EternalDub").atual.texto == "1.9")
        self.assertIsNone(t.ferramenta("EternalDub").atualizacao)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            t.desinstalar(t.ferramenta("EternalDub"))
        self.assertFalse(t.ferramenta("EternalDub").instalada)

    def test_botoes_das_perguntas_no_idioma(self):
        if gui.atual() != "pt":
            self.skipTest("só em português")
        self.assertTrue(gui.traduzir_botoes(self.app))
        caixa = QMessageBox(QMessageBox.Icon.Question, "", "", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        self.assertEqual({b.text().replace("&", "") for b in caixa.buttons()}, {"Sim", "Não"})
        caixa.deleteLater()

    def test_o_baixado_nao_herda_a_pasta_de_trabalho(self):
        trabalho = self.raiz / "trabalho"
        (trabalho / "EternalSecreta-0.1").mkdir(parents=True)
        (trabalho / "EternalSecreta-0.1" / "Iniciar_EternalSecreta.bat").write_text("x")
        solto, dentro = self.raiz / "Programs" / "EternalTools", trabalho / "EternalTools-1.0" / "dist" / "EternalTools"
        for pasta, instalado, esperado in ((solto, True, True), (solto, False, True), (dentro, False, False)):
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / "unins000.exe").unlink(missing_ok=True)
            if instalado:
                (pasta / "unins000.exe").write_bytes(b"")
            with mock.patch.object(instalar.sys, "frozen", True, create=True), \
                    mock.patch.object(instalar.sys, "executable", str(pasta / "EternalTools.exe")), \
                    mock.patch.object(gui, "ler_chave", lambda: "chave"):
                self.assertEqual(instalar.programa_baixado(), esperado)
                self.assertEqual(gui.opcoes_do_programa().applicationName(),
                                 "EternalTools baixado" if esperado else "EternalTools")
                t = self.abrir()
                self.assertEqual(t.publica, not esperado)
        self.assertFalse(instalar.programa_baixado())                # pelo código

    def test_sem_internet(self):
        self.falsa.fora_do_ar = True
        t = self.abrir()
        t.loja.fabrica = lambda c: mock.Mock(pedir=mock.Mock(side_effect=gui.ErroGitHub("sem rede")))
        t.loja.verificar()
        self.esperar(lambda: not t.loja.verificando)
        self.assertEqual(t.loja.erro, "sem rede")
        t.grab()

    def test_cancelar(self):
        t = self.abrir()
        t.loja.verificar()
        self.esperar(lambda: t.ferramentas)
        self.falsa.atraso.clear()
        t.loja.instalar(["EternalDub", "EternalSite"])
        self.esperar(lambda: t.loja.estado("EternalDub") and t.loja.parte >= 0 and "/armazem" in "".join(self.falsa.pedidos))
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            t.instalar(t.ferramenta("EternalDub"))
        self.falsa.atraso.set()
        self.esperar(lambda: t.ferramenta("EternalSite").instalada)
        self.assertFalse(t.ferramenta("EternalDub").instalada)

    def test_clicar_no_selo_instala_sem_abrir_o_canal(self):
        t = self.abrir()
        t.loja.verificar()
        self.esperar(lambda: t.ferramentas)
        t._calcular_escala()
        slot = t.slots.index("EternalSite")
        r = t.rect_slot(slot)
        for x, y in ((r.left() + 40, r.top() + 40), (r.right() - 50, r.bottom() - 20)):
            QTest.mouseClick(t, Qt.MouseButton.LeftButton, pos=t._para_tela(QPointF(x, y)).toPoint())
            if t.transicao:                                              # fora do selo: abriu o canal
                self.assertIsNone(t.loja.estado("EternalSite"))
                t.transicao, t.modo = None, "menu"
        self.assertEqual(t.modo, "menu")
        self.esperar(lambda: t.ferramenta("EternalSite").instalada)

    def test_falha_vira_mensagem(self):
        t = self.abrir()
        t.loja.verificar()
        self.esperar(lambda: t.ferramentas)
        t.loja.ofertas["EternalDub"].sha256 = "0" * 64
        with mock.patch.object(QMessageBox, "warning") as aviso:
            t.loja.instalar(["EternalDub", "EternalSite"])
            self.esperar(lambda: t.ferramenta("EternalSite").instalada)
        self.assertIn("EternalDub", aviso.call_args.args[2])

    def test_launcher_se_atualiza(self):
        self.falsa.publicar("EternalTools", "99.0", {"EternalTools-Instalador.exe": b"MZ novo"})
        t = self.abrir()
        t.loja.verificar()
        self.esperar(lambda: t.loja.launcher_novo)
        with mock.patch.object(instalar, "rodar_instalador") as rodar, mock.patch.object(gui, "instalado_pelo_instalador", lambda: True):
            t.atualizar_launcher()
            self.esperar(lambda: rodar.called and not t.isVisible())       # ele fecha para o instalador trocar os arquivos
        self.assertEqual(rodar.call_args.args[0].read_bytes(), b"MZ novo")


if __name__ == "__main__":
    unittest.main()
