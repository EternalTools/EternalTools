# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""A janela Publicar de ponta a ponta, contra o GitHub de mentira. Pula se não houver PySide6."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QCoreApplication, QEvent, QSettings, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    import EternalTools_publicar as pub
except ImportError:
    raise unittest.SkipTest("sem PySide6")

import EternalTools_core as core
import EternalTools_github as g
from tests.github_falso import GitHubFalso


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        for nome, versao in (("EternalUm", "1.0"), ("EternalDois", "2.1")):
            raiz = self.pasta / f"{nome}-{versao}"
            raiz.mkdir()
            (raiz / f"{nome}_gui.py").write_text("x = 1\n", encoding="utf-8")
            (raiz / "CHANGELOG.md").write_text(f"## {versao}\n\n- novidade\n", encoding="utf-8")
        self.falso = GitHubFalso()
        self.addCleanup(self.falso.fechar)
        self.config = QSettings(str(self.pasta / "c.ini"), QSettings.Format.IniFormat)
        r = self.falso.novo("EternalTools/EternalDois")
        r.semear({"EternalDois_gui.py": b"x = 0\n", "velho.py": b""})
        r.releases.append({"id": 1, "tag_name": "v2.0", "draft": False, "assets": [], "html_url": ""})

    def abrir(self, fid=None, chave=None):
        with mock.patch.object(g, "ler_chave", lambda: GitHubFalso.CHAVE if chave is None else chave):
            j = pub.DialogoPublicar(None, core.procurar_ferramentas(self.pasta), self.config, fid,
                                    fabrica=lambda c, k: g.GitHub(c, k, self.falso.url, self.falso.url))
        self.addCleanup(self.fechar, j)
        return j

    def fechar(self, janela):
        """Como no programa: a janela é apagada pelo Qt, na thread dela (e não pelo coletor do Python, em qualquer uma)."""
        janela.done(0)
        janela.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def esperar(self, condicao, texto="demorou"):
        fim = time.time() + 15
        while not condicao():
            self.app.processEvents()
            time.sleep(0.01)
            self.assertLess(time.time(), fim, texto)

    def parada(self, j):
        self.esperar(lambda: not j.tarefas)

    def test_lista_compara_e_publica(self):
        j = self.abrir("EternalUm")
        threads = set()
        original = j._mostrar_plano
        j._mostrar_plano = lambda p: (threads.add(threading.current_thread()), original(p))
        self.parada(j)
        self.assertEqual(threads, {threading.main_thread()})        # a janela só é mexida na thread dela
        textos = [j.lista.item(i).text() for i in range(j.lista.count())]
        self.assertTrue(any(t.startswith("EternalDois\n2.0 → 2.1") for t in textos), textos)
        self.assertTrue(any(t.startswith("EternalUm\n★ 1.0") for t in textos), textos)
        self.assertTrue(j.bt_publicar.isEnabled())
        self.assertIs(j.notas.currentWidget(), j.previa)            # abre formatado, e não no Markdown cru
        self.assertIn("novidade", j.previa.toPlainText())
        j.bt_editar.click()
        j.tx_notas.setPlainText(j.tx_notas.toPlainText() + "\n\nmudei")
        j.bt_editar.click()
        self.assertIn("mudei", j.previa.toPlainText())
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            j.publicar()
        self.assertNotIn("eternaltools/eternalum", self.falso.repos)       # sem o "sim", nada vai
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as q:
            j.publicar()
            self.assertIn("EternalTools/EternalUm", q.call_args.args[2])
        self.parada(j)
        self.assertFalse(j.publicando)
        self.assertIn("✓", j.lb_estado.text())
        repo = self.falso.repos["eternaltools/eternalum"]
        self.assertEqual(set(repo.arquivos()), {"EternalUm_gui.py", "CHANGELOG.md", "README.md"})
        self.assertEqual(repo.releases[0]["tag_name"], "v1.0")
        self.assertIn("mudei", repo.releases[0]["body"])
        self.assertTrue(j.plano.release_publicada)
        self.assertFalse(j.bt_publicar.isEnabled())                 # em dia: não sobra nada para publicar

    def test_mudar_o_nome_do_repositorio(self):
        raiz = self.pasta / "OldWebSounding-1.1"
        raiz.mkdir()
        (raiz / "OldWebSounding_gui.py").write_text("x = 1\n", encoding="utf-8")
        (raiz / "CHANGELOG.md").write_text("## 1.1\n\n- nome novo\n", encoding="utf-8")
        r = self.falso.novo("EternalTools/EternalFlash")
        r.semear({"EternalFlash_gui.py": b"x", "outro.txt": b"y"})
        r.releases.append({"id": 1, "tag_name": "v1.0", "draft": False, "assets": [], "html_url": ""})
        j = self.abrir("OldWebSounding")
        self.parada(j)
        self.assertEqual(j.ed_repo.text(), "EternalTools/OldWebSounding")
        self.assertIn("EternalFlash → OldWebSounding", j.lb_resumo.text())
        self.assertEqual(j._marcados("apagar"), {"EternalFlash_gui.py"})     # só o que ficou do nome antigo
        self.assertIn("OldWebSounding\n1.0 → 1.1", j.lista.currentItem().text())
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as q:
            j.publicar()
            self.assertIn("EternalFlash → OldWebSounding", q.call_args.args[2])
        self.parada(j)
        self.assertEqual(set(self.falso.repos["eternaltools/oldwebsounding"].arquivos()),
                         {"OldWebSounding_gui.py", "CHANGELOG.md", "outro.txt"})
        self.assertFalse(j.bt_publicar.isEnabled())

    def test_texto_de_uma_release_que_ja_saiu(self):
        j = self.abrir("EternalUm")
        self.parada(j)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            j.publicar()
            self.parada(j)
        self.assertTrue(j.ck_release.isEnabled())
        self.assertFalse(j.ck_release.isChecked())                  # nada a trocar: só se a pessoa quiser
        (j.plano.versao.raiz / "RELEASE-1.0.md").write_text("Texto escrito à mão", encoding="utf-8")
        j.comparar()
        self.parada(j)
        self.assertTrue(j.ck_release.isChecked())
        self.assertEqual(j.tx_notas.toPlainText(), "Texto escrito à mão")
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as q:
            j.publicar()
            self.parada(j)
        self.assertIn("v1.0", q.call_args.args[2])
        r = self.falso.repos["eternaltools/eternalum"].releases
        self.assertEqual((len(r), r[0]["body"]), (1, "Texto escrito à mão"))
        self.assertFalse(j.ck_release.isChecked())

    def test_social_preview(self):
        j = self.abrir("EternalDois")
        self.parada(j)
        self.assertTrue(j.bt_social.isHidden())                     # a pasta não tem a imagem
        imagem = self.pasta / "EternalDois-2.1" / "docs" / "social-preview.png"
        imagem.parent.mkdir()
        imagem.write_bytes(b"png")
        j.comparar()
        self.parada(j)
        self.assertFalse(j.bt_social.isHidden())
        um = self.pasta / "EternalUm-1.0" / "docs" / "social-preview.png"
        um.parent.mkdir()
        um.write_bytes(b"png")
        self.falso.novo("EternalTools/EternalUm").semear({"README.md": b"x"})
        j._buscar_situacoes()
        self.parada(j)
        with mock.patch.object(pub.QDesktopServices, "openUrl") as abrir:
            j.bt_social.click()
            a = j.assistente
            self.assertTrue(abrir.call_args.args[0].toString().startswith("https://github.com/EternalTools/EternalDois/settings#"))
            self.assertEqual(self.app.clipboard().text(), str(imagem))
            self.parada(j)
            self.assertEqual(a.no_ar, {"EternalTools/EternalDois": False, "EternalTools/EternalUm": False})
            self.assertFalse(a.lb_passos.isHidden())
            self.falso.repos["eternaltools/eternaldois"].imagem = True            # a pessoa enviou pelo site
            a.conferir()
            self.parada(j)
            self.assertTrue(a.lb_passos.isHidden())
            self.assertIn("✓", a.lb_estado.text())
            a.bt_proxima.click()
            self.assertIn("/EternalUm/settings", abrir.call_args.args[0].toString())
            self.assertEqual(self.app.clipboard().text(), str(um))
            self.falso.repos["eternaltools/eternalum"].imagem = True
            a.conferir()
            self.parada(j)
            self.assertFalse(a.relogio.isActive())                  # tudo pronto: para de perguntar
            self.assertFalse(a.bt_proxima.isEnabled())
        a.close()

    def test_so_no_github_vem_desmarcado(self):
        j = self.abrir("EternalDois")
        self.parada(j)
        self.assertEqual(j._marcados("apagar"), set())
        self.assertEqual(j._marcados("enviar"), {"EternalDois_gui.py", "CHANGELOG.md"})
        grupo = next(j.arvore.topLevelItem(i) for i in range(j.arvore.topLevelItemCount())
                     if j.arvore.topLevelItem(i).data(0, pub.PAPEL) == "apagar")
        grupo.child(0).setCheckState(0, Qt.CheckState.Checked)
        self.assertEqual(j._marcados("apagar"), {"velho.py"})

    def test_trocar_de_ferramenta_no_meio_da_comparacao(self):
        self.falso.ao_pedir = lambda metodo, caminho: time.sleep(0.05)
        j = self.abrir("EternalUm")
        self.esperar(lambda: j.comparacao is not None)
        ids = [f.id for f in j.ferramentas]
        for nome in ("EternalDois", "EternalUm", "EternalDois"):
            j.lista.setCurrentRow(ids.index(nome))
        self.parada(j)
        self.assertEqual(j.plano.repo, "EternalTools/EternalDois")

    def test_cancelar_durante_o_envio(self):
        j = self.abrir("EternalDois")
        self.parada(j)
        antes = dict(self.falso.repos["eternaltools/eternaldois"].refs)
        self.falso.ao_pedir = lambda metodo, caminho: time.sleep(0.2)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            j.publicar()
        j.reject()
        self.parada(j)
        self.assertEqual(self.falso.repos["eternaltools/eternaldois"].refs, antes)
        self.assertFalse(j.publicando)

    def test_sem_chave_nao_fala_com_ninguem(self):
        j = self.abrir(chave="")
        self.app.processEvents()
        self.assertEqual(self.falso.pedidos, [])
        self.assertFalse(j.bt_publicar.isEnabled())

    def test_conectar(self):
        d = pub.DialogoConectar(None, "EternalTools", lambda c, k: g.GitHub(c, k, self.falso.url, self.falso.url))
        self.addCleanup(self.fechar, d)
        d.campo.setText("errada")
        d.conectar()
        self.esperar(lambda: not d.erro.isHidden())
        d.campo.setText(f" {GitHubFalso.CHAVE}\n")
        with mock.patch.object(g, "guardar_chave") as guardar:
            d.conectar()
            self.esperar(lambda: d.usuario is not None)
        guardar.assert_called_once_with(GitHubFalso.CHAVE, "Moguel0818")


if __name__ == "__main__":
    unittest.main()
