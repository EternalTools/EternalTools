# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""Testes do EternalTools_loja: catálogo, download, instalação, atualização e FFmpeg. Sem internet e sem PySide6."""
import json
import hashlib
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import EternalTools_core as core
import EternalTools_loja as loja
from EternalTools_github import Cancelado, ErroGitHub, GitHub
from tests.loja_falsa import LojaFalsa, zip_da_ferramenta


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.pasta = self.raiz / "Ferramentas"
        self.falsa = LojaFalsa()
        self.addCleanup(self.falsa.fechar)
        for alvo in (mock.patch.dict(os.environ, {"ETERNALTOOLS_DADOS": str(self.raiz / "dados")}),
                     mock.patch.object(loja, "ENDERECO_DOWNLOAD", self.falsa.url + "/"),
                     mock.patch.object(loja.time, "sleep")):
            alvo.start()
            self.addCleanup(alvo.stop)
        self.baixar = loja.baixar
        self.gh = GitHub("", api=self.falsa.url)
        self.gh._esperar = lambda s: None

    def ofertas(self):
        return {o.id: o for o in loja.atualizar_catalogo(self.gh)}

    def ferramenta(self, fid):
        return next(f for f in core.procurar_ferramentas(self.pasta) if f.id == fid)


class TestCatalogo(Base):
    def test_so_o_que_da_para_instalar(self):
        self.falsa.publicar("EternalDub", "1.7")
        self.falsa.publicar("EternalDub", "1.10")
        self.falsa.publicar("EternalDub", "1.11", {})                    # saiu, mas o .exe ainda está sendo gerado
        self.falsa.publicar("EternalNova", "0.1")
        self.falsa.publicar("EternalSemExe", "1.0", {"codigo.zip": b"x"})
        self.falsa.publicar("EternalTools", "9.0", {"EternalTools-Instalador.exe": b"MZ"})
        self.falsa.publicar("site-qualquer", "1.0")
        o = self.ofertas()
        self.assertEqual({k: v.versao for k, v in o.items()}, {"EternalDub": "1.10", "EternalNova": "0.1", "EternalTools": "9.0"})
        idade, guardadas = loja.ler_catalogo()
        self.assertLess(idade, 5)
        self.assertEqual({x.id: x for x in guardadas}, o)

    def test_lista_de_outra_versao_do_launcher_esta_vencida(self):
        """O 1.6.3 guardou a lista sem o OldWebSounding; o launcher novo não pode esperar 4 horas para perguntar."""
        self.falsa.publicar("EternalDub", "1.8.2")
        with mock.patch.object(loja, "VERSAO", "1.6.3"):
            self.ofertas()
        idade, guardadas = loja.ler_catalogo()
        self.assertEqual((idade, [o.id for o in guardadas]), (float("inf"), ["EternalDub"]))
        arquivo = loja._arquivo_catalogo()
        d = json.loads(arquivo.read_text(encoding="utf-8"))
        del d["launcher"]                                                # como a 1.6.4 e as mais velhas gravam
        arquivo.write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(loja.ler_catalogo()[0], float("inf"))
        self.ofertas()
        self.assertLess(loja.ler_catalogo()[0], 5)

    def test_sem_cota_na_api(self):
        self.falsa.publicar("EternalNova", "0.1")
        self.falsa.publicar("EternalCut", "1.0")
        self.falsa.publicar("EternalDub", "1.0")
        com_api = self.ofertas()
        self.falsa.sem_cota = True
        self.falsa.publicar("EternalDub", "1.1")
        self.falsa.publicar("EternalCut", "1.1", {})                     # sem o programa: fica a que já se conhecia
        self.falsa.publicar("EternalTools", "2.0", {"EternalTools-Instalador.exe": b"MZ"})
        o = self.ofertas()
        self.assertEqual({k: v.versao for k, v in o.items()},
                         {"EternalDub": "1.1", "EternalCut": "1.0", "EternalNova": "0.1", "EternalTools": "2.0"})
        self.assertEqual((o["EternalCut"], o["EternalNova"]), (com_api["EternalCut"], com_api["EternalNova"]))
        self.assertEqual((o["EternalDub"].sha256, o["EternalDub"].descricao), ("", "d EternalDub"))
        loja.instalar(o["EternalDub"], self.pasta)
        self.assertEqual(self.ferramenta("EternalDub").atual.texto, "1.1")
        o["EternalDub"].tamanho += 1
        with self.assertRaises(ErroGitHub):
            loja.baixar(o["EternalDub"].url, self.raiz / "x", o["EternalDub"].tamanho, "")

    def test_catalogo_estragado(self):
        self.assertEqual(loja.ler_catalogo(), (None, []))
        (self.raiz / "dados").mkdir()
        (self.raiz / "dados" / "catalogo.json").write_text("{", encoding="utf-8")
        self.assertEqual(loja.ler_catalogo(), (None, []))


class TestInstalar(Base):
    def test_instala_e_o_launcher_reconhece(self):
        self.falsa.publicar("EternalDub", "1.8.2")
        fases = []
        loja.instalar(self.ofertas()["EternalDub"], self.pasta, lambda f, a, b: fases.append(f))
        f = self.ferramenta("EternalDub")
        self.assertEqual((f.atual.texto, f.atual.exe.name), ("1.8.2", "EternalDub.exe"))
        self.assertEqual(f.atual.changelog.parent.name, "_internal")
        self.assertEqual(core.como_abrir(f.atual)[0], "exe")
        self.assertEqual(sorted(set(fases)), ["baixar", "extrair"])
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["EternalDub-1.8.2"])
        self.assertFalse(any("Authorization" in c for c in self.falsa.cabecalhos))

    def test_continua_quando_a_internet_cai(self):
        self.falsa.publicar("EternalDub", "1.0", {"EternalDub-Windows-pasta.zip": zip_da_ferramenta(
            "EternalDub", extra={"EternalDub/grande.bin": os.urandom(900_000)})})
        self.falsa.cortar = 3
        loja.instalar(self.ofertas()["EternalDub"], self.pasta)
        self.assertEqual(sum(p.startswith("/armazem") for p in self.falsa.pedidos), 4)
        self.assertEqual(len([c for c in self.falsa.cabecalhos if c.get("Range")]), 6)     # endereço + desvio, 3 vezes

    def test_arquivo_diferente_e_descartado(self):
        self.falsa.publicar("EternalDub", "1.0")
        o = self.ofertas()["EternalDub"]
        self.falsa.repos["EternalDub"] = [("1.0", {"EternalDub-Windows-pasta.zip": zip_da_ferramenta("EternalDub", "outra")})]
        with self.assertRaises(ErroGitHub):
            loja.instalar(o, self.pasta)
        self.assertEqual(list(self.pasta.iterdir()), [])

    def test_zip_que_sai_da_pasta(self):
        self.falsa.publicar("EternalDub", "1.0", {"EternalDub-Windows-pasta.zip": zip_da_ferramenta(
            "EternalDub", extra={"../../fora.txt": b"x"})})
        with self.assertRaises(ErroGitHub):
            loja.instalar(self.ofertas()["EternalDub"], self.pasta)
        self.assertFalse((self.raiz / "fora.txt").exists())
        self.assertEqual(list(self.pasta.iterdir()), [])

    def test_endereco_de_outro_lugar(self):
        self.falsa.publicar("EternalDub", "1.0")
        o = self.ofertas()["EternalDub"]
        o.url = "https://exemplo.com/EternalDub-Windows-pasta.zip"
        with self.assertRaises(ErroGitHub):
            loja.instalar(o, self.pasta)

    def test_cancelar_nao_deixa_nada(self):
        self.falsa.publicar("EternalDub", "1.0")
        with self.assertRaises(Cancelado):
            loja.instalar(self.ofertas()["EternalDub"], self.pasta, cancelado=lambda: True)
        self.assertEqual(list(self.pasta.iterdir()), [])

    def test_sem_espaco(self):
        self.falsa.publicar("EternalDub", "1.0")
        o = self.ofertas()["EternalDub"]
        with mock.patch.object(loja.shutil, "disk_usage", return_value=mock.Mock(free=1000)), self.assertRaises(ErroGitHub):
            loja.instalar(o, self.pasta)

    def test_atualizar_so_apaga_o_que_instalou(self):
        self.falsa.publicar("EternalDub", "1.0")
        loja.instalar(self.ofertas()["EternalDub"], self.pasta)
        minha = self.pasta / "EternalDub-0.9"                           # posta à mão pela pessoa
        minha.mkdir()
        (minha / "Iniciar_EternalDub.bat").write_text("x")
        self.falsa.publicar("EternalDub", "1.1")
        f = self.ferramenta("EternalDub")
        f.oferta = self.ofertas()["EternalDub"]
        self.assertEqual(f.atualizacao.versao, "1.1")
        loja.instalar(f.oferta, self.pasta)
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["EternalDub-0.9", "EternalDub-1.1"])
        f = self.ferramenta("EternalDub")
        f.oferta = self.ofertas()["EternalDub"]
        self.assertIsNone(f.atualizacao)
        loja.desinstalar(f.versoes)
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["EternalDub-0.9"])

    def test_ferramenta_que_mudou_de_nome(self):
        """Quem tem o EternalFlash instalado recebe o OldWebSounding como atualização, no mesmo canal."""
        self.falsa.publicar("EternalFlash", "1.0")
        o = loja._oferta_da_release({"name": "EternalFlash"}, [self.falsa.release("EternalFlash", *self.falsa.repos["EternalFlash"][0])])
        loja.instalar(o, self.pasta)
        self.assertEqual(self.ofertas(), {})                            # o nome antigo não vira um canal à parte
        self.falsa.repos.clear()
        self.falsa.publicar("OldWebSounding", "1.1")
        f = self.ferramenta("OldWebSounding")
        self.assertEqual((f.atual.nome, f.atual.exe.name), ("EternalFlash", "EternalFlash.exe"))       # continua abrindo
        f.oferta = self.ofertas()["OldWebSounding"]
        self.assertEqual(f.atualizacao.versao, "1.1")
        loja.instalar(f.oferta, self.pasta)
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["OldWebSounding-1.1"])

    def test_versao_aberta_fica_para_depois(self):
        self.falsa.publicar("EternalDub", "1.0")
        loja.instalar(self.ofertas()["EternalDub"], self.pasta)
        self.falsa.publicar("EternalDub", "1.1")
        original = os.rename

        def rename(a, b):
            if Path(a).name == "EternalDub-1.0":
                raise PermissionError("em uso")
            original(a, b)
        with mock.patch.object(loja.os, "rename", rename):
            loja.instalar(self.ofertas()["EternalDub"], self.pasta)
            self.assertTrue((self.pasta / "EternalDub-1.0" / "EternalDub" / "EternalDub.exe").is_file())      # inteira
            with self.assertRaises(ErroGitHub):
                loja.desinstalar(self.ferramenta("EternalDub").versoes)
        (self.pasta / ".instalando-EternalCut").mkdir()
        loja.arrumar(self.pasta, core.procurar_ferramentas(self.pasta))
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["EternalDub-1.1"])


class TestFFmpeg(Base):
    def test_so_os_dois_programas(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for n in ("bin/ffmpeg.exe", "bin/ffprobe.exe", "bin/ffplay.exe", "LICENSE", "doc/x.html"):
                z.writestr("ffmpeg-9.0.2-essentials_build/" + n, n)
        self.falsa.publicar("EternalX", "1", {"f.zip": b.getvalue()})
        with mock.patch.dict(os.environ, {"PATH": "/a"}):
            loja.instalar_ffmpeg(url=self.falsa.url + "/armazem/EternalX/1/f.zip",
                                 sha256=hashlib.sha256(b.getvalue()).hexdigest())
            self.assertEqual(sorted(p.name for p in loja.pasta_ffmpeg().iterdir()), ["LICENSE", "ffmpeg.exe", "ffprobe.exe"])
            self.assertEqual(os.environ["PATH"], "/a" + os.pathsep + str(loja.pasta_ffmpeg()))
            loja.usar_ffmpeg_instalado()                                # duas vezes não repete
            self.assertEqual(os.environ["PATH"].count("ffmpeg"), 1)

    def test_quem_precisa(self):
        self.assertTrue(loja.precisa_de_ffmpeg("EternalDub"))
        self.assertTrue(loja.precisa_de_ffmpeg("EternalFerramentaNova"))
        self.assertFalse(loja.precisa_de_ffmpeg("EternalSite"))


if __name__ == "__main__":
    unittest.main()
