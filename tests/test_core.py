"""
Testes do EternalTools_core (descoberta das ferramentas, versao mais nova, .exe x .bat, novidades).
Rodar na pasta do EternalTools:  python -m unittest discover -s tests -t .
Nao precisam de PySide6.
"""
import os
import tempfile
import time
import unittest
from pathlib import Path

import EternalTools_core as core


def criar(caminho: Path, texto: str = "", data: float | None = None):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    if data is not None:
        os.utime(caminho, (data, data))


class TestVersoes(unittest.TestCase):
    def test_numeros_e_nao_texto(self):
        self.assertEqual(core.versao_tupla("1.6.7"), (1, 6, 7))
        self.assertGreater(core.versao_tupla("1.10"), core.versao_tupla("1.9"))
        self.assertGreater(core.versao_tupla("1.6.1"), core.versao_tupla("1.6"))
        self.assertGreater(core.versao_tupla("1.6"), core.versao_tupla("1.5.9"))


class TestProcurar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name) / "EternalTools"
        antes, depois = time.time() - 3600, time.time()
        # EternalDub: arquivos direto na pasta da versao, com .exe em dia
        for v in ("1.5", "1.6", "1.6.5", "1.6.7", "1.6.10"):
            d = self.raiz / f"EternalDub-{v}"
            criar(d / "EternalDub_gui.py", data=antes)
            criar(d / "Iniciar_EternalDub.bat")
            criar(d / "dist" / "EternalDub" / "EternalDub.exe", data=depois)
        criar(self.raiz / "EternalDub-1.6.10" / "CHANGELOG.md",
              "# Novidades\n\n## 1.6.10\n\n**Português**\n\n- coisa nova\n\n**English**\n\n- new thing\n\n## 1.6.7\n\n- velha\n")
        # EternalCut: dentro de uma subpasta (como sai do zip), .exe mais velho que o codigo
        d = self.raiz / "EternalCut-1.1" / "EternalCut"
        criar(d / "EternalCut_gui.py", data=depois)
        criar(d / "Iniciar_EternalCut.bat")
        criar(d / "dist" / "EternalCut" / "EternalCut.exe", data=antes)
        criar(d / "README.pt-BR.md", "# EternalCut\n\n> Salve **trechos** do [filme](http://x) sem perda.\n")
        # EternalRemux sem .exe
        d = self.raiz / "EternalRemux-1.1.3" / "EternalRemux"
        criar(d / "EternalRemux_gui.py")
        criar(d / "Iniciar_EternalRemux.bat")
        # complemento sem versao
        criar(self.raiz / "EternalFanEdit-Clipes" / "Abrir_Clipes.bat")
        criar(self.raiz / "EternalFanEdit-Clipes" / "previas" / "arquivos" / "a.jpg")
        # o proprio EternalTools e pastas que nao sao ferramentas
        criar(self.raiz / "EternalTools-1.0" / "EternalTools_gui.py")
        criar(self.raiz / "Claude outputs" / "x.zip")
        criar(self.raiz / "EternalVazio-2.0" / "leia.txt")
        # o Ambario (acervo de videoclipes): da familia, mas o nome nao comeca com "Eternal"
        criar(self.raiz / "Ambario-1.0" / "Ambario_gui.py")
        criar(self.raiz / "Ambario-1.0" / "Iniciar_Ambario.bat")
        criar(self.raiz / "Ambario-1.0" / "dados_iniciais" / "media" / "capas" / "x.jpg")
        # ferramenta nova, desconhecida
        criar(self.raiz / "EternalNova-0.1" / "EternalNova_gui.py")
        criar(self.raiz / "EternalNova-0.1" / "Iniciar_EternalNova.bat")
        self.lista = core.procurar_ferramentas(self.raiz)
        self.por_id = {f.id: f for f in self.lista}

    def tearDown(self):
        self.tmp.cleanup()

    def test_acha_as_ferramentas_e_ignora_o_resto(self):
        self.assertEqual([f.id for f in self.lista],
                         ["EternalDub", "EternalCut", "EternalRemux", "EternalFanEdit-Clipes", "Ambario", "EternalNova"])

    def test_versao_mais_nova(self):
        dub = self.por_id["EternalDub"]
        self.assertEqual(dub.atual.texto, "1.6.10")
        self.assertEqual([v.texto for v in dub.versoes], ["1.6.10", "1.6.7", "1.6.5", "1.6", "1.5"])

    def test_subpasta_do_zip(self):
        cut = self.por_id["EternalCut"].atual
        self.assertEqual(cut.raiz.name, "EternalCut")
        self.assertEqual(cut.pasta.name, "EternalCut-1.1")

    def test_exe_em_dia_e_exe_velho(self):
        tipo, caminho, _ = core.como_abrir(self.por_id["EternalDub"].atual)
        self.assertEqual((tipo, caminho.name), ("exe", "EternalDub.exe"))
        tipo, caminho, motivo = core.como_abrir(self.por_id["EternalCut"].atual)
        self.assertEqual((tipo, caminho.name), ("bat", "Iniciar_EternalCut.bat"))
        self.assertIn("mais velho", motivo)
        # forcando
        self.assertEqual(core.como_abrir(self.por_id["EternalCut"].atual, "exe")[0], "exe")
        self.assertEqual(core.como_abrir(self.por_id["EternalDub"].atual, "codigo")[0], "bat")

    def test_sem_exe_abre_pelo_bat(self):
        tipo, caminho, motivo = core.como_abrir(self.por_id["EternalRemux"].atual)
        self.assertEqual((tipo, caminho.name), ("bat", "Iniciar_EternalRemux.bat"))
        self.assertIn("não tem .exe", motivo)

    def test_complemento(self):
        clipes = self.por_id["EternalFanEdit-Clipes"]
        self.assertEqual(clipes.titulo, "Clipes")
        self.assertEqual(core.como_abrir(clipes.atual)[1].name, "Abrir_Clipes.bat")
        self.assertEqual(len(core.imagens_de_previa(clipes.atual)), 1)

    def test_ambario(self):
        amb = self.por_id["Ambario"]
        self.assertEqual((amb.titulo, amb.arte, amb.atual.texto), ("Ambário", "ambario", "1.0"))
        self.assertEqual(core.como_abrir(amb.atual)[1].name, "Iniciar_Ambario.bat")
        self.assertTrue(core.pasta_capas_ambario(amb.atual).name == "capas")

    def test_eternalacervo(self):
        criar(self.raiz / "EternalAcervo-1.0" / "EternalAcervo_gui.py")
        criar(self.raiz / "EternalAcervo-1.0" / "Iniciar_EternalAcervo.bat")
        f = next(x for x in core.procurar_ferramentas(self.raiz) if x.id == "EternalAcervo")
        self.assertEqual((f.titulo, f.arte, f.atual.texto), ("Acervo", "acervo", "1.0"))

    def test_ferramenta_desconhecida_ganha_canal_generico(self):
        nova = self.por_id["EternalNova"]
        self.assertEqual(nova.arte, "generica")
        self.assertEqual(nova.cor, core.COR_GENERICA)

    def test_novidades_so_em_portugues(self):
        secoes = core.secoes_do_changelog(self.por_id["EternalDub"].atual.changelog)
        self.assertEqual([s[0] for s in secoes], ["1.6.10", "1.6.7"])
        self.assertEqual(secoes[0][1], "- coisa nova")
        self.assertEqual(secoes[1][1], "- velha")

    def test_descricao_do_readme(self):
        texto = core.descricao_do_readme(self.por_id["EternalCut"].atual.readme)
        self.assertEqual(texto, "Salve trechos do filme sem perda.")

    def test_acha_a_pasta_subindo(self):
        exe = self.raiz / "EternalTools-1.0" / "dist" / "EternalTools"
        exe.mkdir(parents=True)
        self.assertEqual(core.achar_pasta_ferramentas(exe), self.raiz.resolve())
        self.assertEqual(core.achar_pasta_ferramentas(self.raiz / "EternalTools-1.0"), self.raiz.resolve())

    def test_abrir_sem_arquivo_da_erro_claro(self):
        v = self.por_id["EternalRemux"].atual
        (v.raiz / "Iniciar_EternalRemux.bat").unlink()
        (v.raiz / "EternalRemux_gui.py").unlink()
        v.bat = None
        v.script = None
        with self.assertRaises(RuntimeError):
            core.abrir(v)


class TestAtalho(unittest.TestCase):
    def test_teclas(self):
        self.assertEqual(core.tecla_normalizada("alt+ctrl+e"), "Ctrl+Alt+E")
        self.assertEqual(core.tecla_normalizada("Shift+Alt+e"), "Alt+Shift+E")
        self.assertEqual(core.tecla_para_windows("Ctrl+Alt+E"), "CTRL+ALT+E")
        self.assertEqual(core.tecla_para_windows("ctrl+shift+f5"), "CTRL+SHIFT+F5")
        for ruim in ("E", "Shift+E", "Ctrl+Alt", "Ctrl+Alt+Ç", "", "Ctrl+E+R"):
            with self.assertRaises(ValueError, msg=ruim):
                core.separar_tecla(ruim)

    def test_aviso_do_altgr(self):
        self.assertTrue(core.tecla_parece_altgr("Ctrl+Alt+E"))
        self.assertFalse(core.tecla_parece_altgr("Ctrl+Alt+Shift+E"))
        self.assertFalse(core.tecla_parece_altgr("Alt+Shift+E"))
        self.assertFalse(core.tecla_parece_altgr("Ctrl+Shift+E"))

    def test_alvo(self):
        with tempfile.TemporaryDirectory() as tmp:
            codigo = Path(tmp) / "EternalTools-1.1"
            antes, depois = time.time() - 3600, time.time()
            criar(codigo / "EternalTools_gui.py", data=antes)
            criar(codigo / "EternalTools.ico")
            criar(codigo / "Iniciar_EternalTools.bat")
            pythonw = Path(tmp) / "Python" / "pythonw.exe"
            criar(pythonw)
            # sem .exe: pythonw com o script, sem janela preta
            alvo, args, pasta, icone, janela = core.alvo_do_atalho(codigo, None, str(pythonw))
            self.assertEqual(alvo, pythonw)
            self.assertEqual(args, f'"{codigo / "EternalTools_gui.py"}"')
            self.assertEqual((pasta, janela), (codigo, 1))
            self.assertTrue(icone.endswith("EternalTools.ico,0"))
            # sem pythonw: o .bat, minimizado
            alvo, _, _, _, janela = core.alvo_do_atalho(codigo, None, None)
            self.assertEqual((alvo.name, janela), ("Iniciar_EternalTools.bat", 7))
            # .exe em dia: ele
            exe = codigo / "dist" / "EternalTools" / "EternalTools.exe"
            criar(exe, data=depois)
            alvo, args, pasta, icone, _ = core.alvo_do_atalho(codigo, exe, str(pythonw))
            self.assertEqual((alvo, args, pasta), (exe, "", exe.parent))
            self.assertEqual(icone, f"{exe},0")
            # .exe mais velho que o codigo: volta para o pythonw
            os.utime(codigo / "EternalTools_gui.py", (depois + 600, depois + 600))
            self.assertEqual(core.alvo_do_atalho(codigo, exe, str(pythonw))[0], pythonw)
            # .exe solto, sem a pasta do codigo
            self.assertEqual(core.alvo_do_atalho(None, exe, None)[0], exe)

    def test_comando_powershell(self):
        import base64
        alvo = (Path("C:/x/pythonw.exe"), '"C:/x/EternalTools_gui.py"', Path("C:/x"), "C:/x/EternalTools.ico,0", 1)
        programa, args, env = core.comando_criar_atalho(Path("C:/m/EternalTools.lnk"), alvo, "alt+ctrl+e")
        self.assertEqual(programa, "powershell")
        self.assertEqual(env["ET_TECLA"], "CTRL+ALT+E")
        self.assertEqual(env["ET_ARGS"], '"C:/x/EternalTools_gui.py"')
        script = base64.b64decode(args[args.index("-EncodedCommand") + 1]).decode("utf-16-le")
        self.assertIn("$s.Hotkey = [string]$env:ET_TECLA", script)
        self.assertIn("$s.Save()", script)


if __name__ == "__main__":
    unittest.main()
