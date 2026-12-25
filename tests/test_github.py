# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""Testes do EternalTools_github contra um GitHub de mentira (tests/github_falso.py). Sem internet e sem PySide6."""
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

import EternalTools_core as core
import EternalTools_github as g
from tests.github_falso import GitHubFalso

REPO = "EternalTools/EternalTeste"
CHANGELOG = ("# Novidades\n\n## 1.2\n\n**Português**\n\n- três\n\n**English**\n\n- three\n\n"
             "## 1.1\n\n**Português**\n\n- dois\n\n**English**\n\n- two\n\n## 1.0\n\n- um\n")
SEGREDO = "github" + "_pat_" + "A1b2C3d4E5" * 6        # montado aqui para este arquivo não parecer ter uma chave


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        self.raiz = self.pasta / "EternalTeste-1.2"
        self.falso = GitHubFalso()
        self.addCleanup(self.falso.fechar)
        self.parar = False
        self.gh = g.GitHub(self.falso.CHAVE, lambda: self.parar, self.falso.url, self.falso.url)
        self.gh._esperar = lambda s: None
        self.por("EternalTeste_gui.py", "print('olá')\n")
        self.por("Iniciar_EternalTeste.bat", b"@echo off\r\necho oi\r\n")
        self.por("README.md", "# T\n\n> A **test** [tool](http://x).\n")
        self.por("CHANGELOG.md", CHANGELOG)
        self.por("icone.png", bytes(range(256)) * 8)
        self.por("tests/__init__.py", "")

    def por(self, nome, conteudo, raiz=None):
        p = (raiz or self.raiz) / nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
        return p

    def exe(self, segundos=0):
        p = self.por("dist/EternalTeste/EternalTeste.exe", b"MZ" + os.urandom(50_000))
        self.por("dist/EternalTeste/_internal/x.dll", b"x" * 9999)
        self.por("dist/EternalTeste/ffmpeg.exe", b"nao vai")
        os.utime(p, (time.time() + segundos,) * 2)

    def versao(self):
        return core.procurar_ferramentas(self.pasta)[0].atual

    def plano(self, repo=REPO):
        return g.montar_plano(self.gh, self.versao(), repo)

    def tudo(self, plano, **k):
        return g.Escolha({a.caminho for a in plano.novos + plano.mudados if not a.segredo}, **k)

    def repo(self):
        return self.falso.repos[REPO.lower()]

    def daqui(self):
        return {a.caminho: a.origem.read_bytes() for a in g.listar_arquivos(self.raiz)[0]}

    def pede(self, metodo, trecho=""):
        return [p for p in self.falso.pedidos if p[0] == metodo and trecho in p[1]]


class TestArquivos(Base):
    def test_o_que_fica_de_fora(self):
        self.por(".gitignore", "*.warc.gz\n/local/\n!local/fica.txt\ncapturas_*/\n")
        for n in ("__pycache__/a.pyc", "build/x.toc", "dist/a/b.txt", ".git/config", "autoteste.txt", "x.warc.gz",
                  "local/a.txt", "sub/capturas_1/a.txt", ".env"):
            self.por(n, "x")
        self.por("filme.mkv", b"x")
        for n in ("sub/build/ok.py", "sub/local/ok.txt", ".gitignore"):
            self.por(n, "x" if n != ".gitignore" else (self.raiz / n).read_bytes())
        arquivos, fora = g.listar_arquivos(self.raiz)
        nomes = {a.caminho for a in arquivos}
        self.assertEqual(nomes, {"EternalTeste_gui.py", "Iniciar_EternalTeste.bat", "README.md", "CHANGELOG.md",
                                 "icone.png", "tests/__init__.py", "sub/build/ok.py", "sub/local/ok.txt", ".gitignore"})
        self.assertEqual({c for c, _ in fora}, {"filme.mkv", ".env"})

    def test_sha_igual_ao_do_git(self):
        self.assertEqual(g.sha_do_blob(b""), "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
        self.assertEqual(g.sha_do_blob(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")

    def test_segredos_e_avisos(self):
        self.assertEqual(g.procurar_segredo(("x='%s'" % SEGREDO).encode()), "GitHub")
        self.assertEqual(g.procurar_segredo(b"chave sb_publishable_abcdefghijklmnop"), "")
        self.assertEqual(g.procurar_segredo(b"sb_secret_" + b"a1" * 12), "Supabase")
        self.assertEqual(len(g.procurar_avisos(rb"C:\Users" + rb"\Fernanda\Videos")), 1)
        self.assertEqual(len(g.procurar_avisos(rb'"C:\\Users' + rb'\\Fernanda\\Videos"')), 1)
        self.assertEqual(g.procurar_avisos(rb"C:\Users\Usuario\Videos e %USERPROFILE%"), [])
        self.assertEqual(g.procurar_avisos(b"chave = 'uma_frase_comprida_sem_numero_nenhum'"), [])


class TestNotas(Base):
    def test_so_o_que_ainda_nao_saiu(self):
        n = g.notas_da_release(self.raiz, "EternalTeste", "1.2", "1.0", com_exe=True)
        for t in ("#### 1.2", "#### 1.1", "- três", "- two", "🇧🇷 EternalTeste 1.2", "🇺🇸 EternalTeste 1.2",
                  "`EternalTeste-Windows-pasta.zip`", "/EternalTools/EternalTeste/blob/v1.2/README.md"):
            self.assertIn(t, n)
        self.assertNotIn("- um", n)
        self.assertNotIn("**test**", n)                        # a descrição é só na primeira publicação
        self.assertLess(n.index("- dois"), n.index("- three"))
        primeira = g.notas_da_release(self.raiz, "EternalTeste", "1.2")
        self.assertNotIn("- dois", primeira)
        self.assertIn("A **test** [tool](http://x).", primeira)
        self.assertIn("Iniciar_EternalTeste.bat", primeira)
        self.assertLess(primeira.rindex("Assets"), primeira.index("What changed in 1.2"))    # antes, o que é e como usar
        curta = g.notas_da_release(self.raiz, "EternalTeste", "1.2", "1.1")
        self.assertNotIn("<details>", curta)                   # uma novidade curta: não há o que esconder

    def test_resumo_e_detalhes(self):
        longo = ("- **O erro.** " + "Primeira frase. " + "Outra frase comprida com `codigo`. " * 20)
        self.por("CHANGELOG.md", f"## 1.2\n\n{longo}\n- item que continua\n  na outra linha\n- Testes: 373.\n")
        n = g.notas_da_release(self.raiz, "EternalTeste", "1.2", "1.0")
        resumo, detalhes = n.split("<details>")
        self.assertIn("- **O erro.** Primeira frase.\n", resumo)
        self.assertIn("- item que continua na outra linha", resumo)
        self.assertNotIn("373", resumo)
        self.assertIn("373", detalhes)
        self.assertEqual(detalhes.count("Outra frase"), 20)    # nada se perde

    def test_corte_nao_deixa_marca_aberta(self):
        for texto in ("- " + "palavra " * 40 + "**negrito " + "x " * 80 + "** fim", "- " + "p " * 115 + "`c " * 3 + "z " * 80):
            item = g._resumir(texto)[0]
            self.assertEqual((item.count("**") % 2, item.count("`") % 2), (0, 0))
            self.assertLess(len(item), 310)

    def test_codigo_nao_e_juntado(self):
        t = "texto\nsegue\n\n```\na\nb\n```\n| x | y |\n| 1 | 2 |"
        self.assertEqual(g._desquebrar(t), "texto segue\n\n```\na\nb\n```\n| x | y |\n| 1 | 2 |")

    def test_release_pronto_vence(self):
        self.por("RELEASE-1.2.md", "texto meu\n")
        self.assertEqual(g.notas_da_release(self.raiz, "EternalTeste", "1.2", "1.0"), "texto meu")


class TestPublicar(Base):
    def test_ferramenta_nova(self):
        p = self.plano()
        self.assertFalse(p.existe)
        self.assertEqual(self.pede("POST"), [])                 # comparar não grava nada
        r = g.publicar(self.gh, p, self.tudo(p, release=True, notas=p.notas))
        self.assertEqual(self.repo().arquivos(), self.daqui())  # byte a byte, .bat com CRLF e binário inclusive
        self.assertEqual(self.repo().descricao, "A test tool.")
        self.assertEqual(self.repo().refs["tags/v1.2"], r.commit)
        self.assertEqual(self.repo().releases[0]["body"], p.notas)
        depois = self.plano()
        self.assertEqual((depois.novos, depois.mudados, depois.so_la), ([], [], []))
        self.assertTrue(depois.release_publicada)

    def test_atualizar_preserva_o_que_so_existe_la(self):
        r = self.falso.novo(REPO)
        r.semear({".github/workflows/w.yml": b"on:\n  push:\n    tags: ['v*']\n# pyinstaller\n", "velho.py": b"v",
                  "outro.py": b"o", "README.md": b"antigo", "Iniciar_EternalTeste.bat": b"@echo off\necho oi\n",
                  "EternalTeste_gui.py": "print('olá')\n".encode()})
        r.releases.append({"id": 1, "tag_name": "v1.0", "draft": False, "assets": [], "html_url": ""})
        antes = r.refs["heads/main"]
        p = self.plano()
        self.assertEqual({a.caminho for a in p.mudados}, {"README.md", "Iniciar_EternalTeste.bat"})   # .bat sem CRLF
        self.assertEqual([c for c, _ in p.so_la], ["outro.py", "velho.py"])
        self.assertTrue(p.github_gera_exe)
        self.assertEqual((p.ultima, p.iguais), ("1.0", 1))
        res = g.publicar(self.gh, p, self.tudo(p, apagar={"velho.py"}))
        self.assertEqual(set(r.arquivos()), set(self.daqui()) | {"outro.py", ".github/workflows/w.yml"})
        self.assertEqual(r.commits[res.commit]["parents"], [antes])       # o histórico continua
        self.assertEqual(len(r.releases), 1)

    def test_ferramenta_que_mudou_de_nome(self):
        """O OldWebSounding (antes EternalFlash) vai para o mesmo repositório, que troca de nome sem perder nada."""
        raiz = self.pasta / "OldWebSounding-1.1"
        for nome, texto in (("OldWebSounding_gui.py", "novo"), ("README.md", "# O\n\n> New name.\n"), ("LICENSE", "MIT"),
                            ("CHANGELOG.md", "## 1.1\n\n- nome novo\n\n## 1.0\n\n- primeira\n")):
            self.por(nome, texto, raiz)
        r = self.falso.novo("EternalTools/EternalFlash")
        r.semear({"EternalFlash_gui.py": b"velho", "LICENSE": b"MIT", "outro.txt": b"x"})
        antigo = r.refs["heads/main"]
        r.releases.append({"id": 1, "tag_name": "v1.0", "draft": False, "assets": [], "body": ""})
        v = next(f for f in core.procurar_ferramentas(self.pasta) if f.id == "OldWebSounding").atual
        novo = "EternalTools/OldWebSounding"
        self.assertEqual(g.situacao(self.gh, novo), {"existe": True, "ultima": "1.0", "repo": "EternalTools/EternalFlash"})
        p = g.montar_plano(self.gh, v, novo)
        self.assertEqual((p.repo, p.destino, p.ultima, p.iguais), ("EternalTools/EternalFlash", novo, "1.0", 1))
        self.assertEqual([c for c, _ in p.so_la if p.e_do_nome_antigo(c)], ["EternalFlash_gui.py"])
        self.assertIn(novo, p.notas)
        self.assertNotIn(("PATCH", "/repos/EternalTools/EternalFlash"), self.falso.pedidos)      # comparar não grava nada
        res = g.publicar(self.gh, p, self.tudo(p, apagar={"EternalFlash_gui.py"}, release=True, notas=p.notas))
        self.assertEqual(res.repo, novo)
        self.assertNotIn("eternaltools/eternalflash", self.falso.repos)
        self.assertEqual((r.nome, r.descricao), (novo, "New name."))
        self.assertEqual(set(r.arquivos()), {"OldWebSounding_gui.py", "README.md", "LICENSE", "CHANGELOG.md", "outro.txt"})
        self.assertEqual(r.commits[r.refs["heads/main"]]["parents"], [antigo])
        self.assertEqual([x["tag_name"] for x in r.releases], ["v1.0", "v1.1"])
        depois = g.montar_plano(self.gh, v, novo)
        self.assertEqual((depois.nome_novo, depois.novos, depois.mudados), ("", [], []))

    def test_receita_do_github_actions_vai_junto(self):
        self.por(".github/workflows/w.yml", "on:\n  push:\n    tags: ['v*']\n# PyInstaller\n")
        p = self.plano()
        self.assertTrue(p.github_gera_exe)
        g.publicar(self.gh, p, self.tudo(p))
        self.assertIn(".github/workflows/w.yml", self.repo().arquivos())

    def test_fim_de_linha_trocado_pelo_git_nao_conta(self):
        self.por("a.py", b"x = 1\r\ny = 2\r\n")
        self.falso.novo(REPO).semear({"a.py": b"x = 1\ny = 2\n"})
        self.assertNotIn("a.py", {a.caminho for a in self.plano().mudados})

    def test_repositorio_vazio(self):
        self.falso.novo(REPO)
        p = self.plano()
        self.assertTrue(p.vazio)
        g.publicar(self.gh, p, self.tudo(p))
        self.assertEqual(self.repo().arquivos(), self.daqui())

    def test_muitos_arquivos_em_lotes(self):
        for i in range(12):
            self.por(f"dados/{i}.txt", f"{i}" * 500_000)
        p = self.plano()
        g.publicar(self.gh, p, self.tudo(p))
        self.assertGreater(len(self.pede("POST", "/git/trees")), 1)
        self.assertEqual(len(self.pede("POST", "/git/commits")), 1)
        self.assertEqual(self.repo().arquivos(), self.daqui())

    def test_segredo_bloqueia(self):
        self.por("config.py", f"T = '{SEGREDO}'\n")
        p = self.plano()
        self.assertEqual([a.caminho for a in p.novos if a.segredo], ["config.py"])
        with self.assertRaises(g.ErroGitHub):
            g.publicar(self.gh, p, g.Escolha({a.caminho for a in p.novos}))
        self.assertEqual(self.falso.repos, {})

    def test_gravado_diferente_nao_aparece(self):
        r = self.falso.novo(REPO)
        r.semear({"README.md": b"antigo"})
        antes, p = r.refs["heads/main"], self.plano()
        self.falso.estragar_arvore = True
        with self.assertRaises(g.ErroGitHub):
            g.publicar(self.gh, p, self.tudo(p))
        self.assertEqual(r.refs["heads/main"], antes)

    def test_mudou_no_meio(self):
        r = self.falso.novo(REPO)
        r.semear({"README.md": b"antigo"})
        p = self.plano()
        r.semear({"README.md": b"mexeram pelo site"}, "outro")
        with self.assertRaises(g.ErroGitHub):
            g.publicar(self.gh, p, self.tudo(p))
        self.assertEqual(r.arquivos(), {"README.md": b"mexeram pelo site"})
        p = self.plano()
        self.por("README.md", "mudou no computador")
        with self.assertRaises(g.ErroGitHub):
            g.publicar(self.gh, p, self.tudo(p))
        self.assertEqual(r.arquivos(), {"README.md": b"mexeram pelo site"})

    def test_cancelar_no_envio(self):
        r = self.falso.novo(REPO)
        r.semear({"README.md": b"antigo"})
        antes, p = r.refs["heads/main"], self.plano()

        def avisar(texto, feito, total):
            self.parar = feito >= 2
        with self.assertRaises(g.Cancelado):
            g.publicar(self.gh, p, self.tudo(p), avisar)
        self.assertEqual(r.refs["heads/main"], antes)


class TestExe(Base):
    def test_situacao_do_exe(self):
        self.assertEqual(self.plano().situacao_exe, "sem")
        self.exe()
        self.assertEqual(self.plano().situacao_exe, "ok")
        self.por("web/index.html", "novo")
        os.utime(self.raiz / "web/index.html", (time.time() + 999,) * 2)
        self.assertEqual(self.plano().situacao_exe, "velho")

    def test_zip_na_release(self):
        self.exe()
        p = self.plano()
        r = g.publicar(self.gh, p, self.tudo(p, release=True, anexar_exe=True))
        rel = self.repo().releases[0]
        self.assertEqual([a["name"] for a in rel["assets"]], ["EternalTeste-Windows-pasta.zip"])
        self.assertFalse(rel["draft"])
        self.assertEqual(r.anexo, "EternalTeste-Windows-pasta.zip")
        self.assertTrue(self.plano().zip_ja_la)
        z = g.empacotar(p.versao, p.pasta_exe, self.pasta / "t.zip")
        with zipfile.ZipFile(z) as f:
            self.assertEqual(sorted(f.namelist()), ["EternalTeste/EternalTeste.exe", "EternalTeste/_internal/x.dll"])

    def test_envio_interrompido_continua_no_mesmo_rascunho(self):
        self.exe()
        p = self.plano()
        self.falso.falhas = [("POST", r"/assets$", 502, {})]
        with self.assertRaises(g.ErroGitHub):
            g.publicar(self.gh, p, self.tudo(p, release=True, anexar_exe=True))
        self.assertTrue(self.repo().releases[0]["draft"])            # ninguém viu a Release sem o zip
        self.assertNotIn("tags/v1.2", self.repo().refs)
        g.publicar(self.gh, p, self.tudo(p, release=True, anexar_exe=True))      # mesma janela, de novo
        self.assertEqual(len(self.repo().releases), 1)
        self.assertFalse(self.repo().releases[0]["draft"])

    def test_pedir_o_exe_de_uma_versao_que_ja_saiu(self):
        p = self.plano()
        g.publicar(self.gh, p, self.tudo(p, release=True, notas=p.notas))
        self.assertIn("Source code (zip)", self.repo().releases[0]["body"])
        self.por(".github/workflows/build-windows.yml", "on:\n  push:\n    tags: ['v*']\n  repository_dispatch:\n"
                                                        "    types: [gerar-exe]\n# PyInstaller\n")
        p = self.plano()
        self.assertTrue(p.pode_pedir_exe)
        r = g.publicar(self.gh, p, self.tudo(p, pedir_exe=True))
        self.assertTrue(r.pedido)
        self.assertEqual(self.falso.despachos, [{"event_type": "gerar-exe", "client_payload": {"tag": "v1.2"}}])
        self.assertIn(".github/workflows/build-windows.yml", self.repo().arquivos())     # a receita chegou antes do pedido
        corpo = self.repo().releases[0]["body"]
        self.assertNotIn("Source code (zip)", corpo)
        self.assertEqual(corpo.count("EternalTeste-Windows-pasta.zip"), 2)

    def test_trocar_o_texto_de_uma_release_publicada(self):
        self.exe()
        p = self.plano()
        g.publicar(self.gh, p, self.tudo(p, release=True, notas=p.notas, anexar_exe=True))
        self.assertEqual(g.texto_novo(self.plano()), "")                   # já está como deveria
        r = self.repo().releases[0]
        t = g.TEXTOS_DA_RELEASE["pt"]
        campos = {"nome": "EternalTeste", "zip": "EternalTeste-Windows-pasta.zip"}
        r["body"] = r["body"].replace(t["exe"].format(**campos), t["exe_1_5"].format(**campos)).replace("\n", "\r\n")
        self.assertNotIn("Jeito mais fácil", r["body"])
        p = self.plano()
        novo = g.texto_novo(p)
        self.assertIn("Jeito mais fácil", novo)
        res = g.publicar(self.gh, p, g.Escolha(set(), notas=novo, trocar_texto=True))
        self.assertTrue(res.texto)
        self.assertEqual(self.repo().releases[0]["body"], novo)
        self.assertEqual((len(self.repo().releases), self.repo().releases[0]["draft"]), (1, False))
        self.assertEqual(g.texto_novo(self.plano()), "")
        self.por("RELEASE-1.2.md", "Escrito à mão\n")                       # o arquivo da pasta manda
        self.assertEqual(g.texto_novo(self.plano()), "Escrito à mão")

    def test_exe_depois_da_release(self):
        p = self.plano()
        g.publicar(self.gh, p, self.tudo(p, release=True))
        self.exe()
        p = self.plano()
        self.assertFalse(p.zip_ja_la)
        g.publicar(self.gh, p, g.Escolha(set(), anexar_exe=True))
        self.assertTrue(self.plano().zip_ja_la)


class TestConexao(Base):
    def test_usuario_e_chave_errada(self):
        self.assertEqual(self.gh.usuario(), {"login": "Moguel0818", "vence": "2027-12-23"})
        with self.assertRaises(g.ErroGitHub) as e:
            g.GitHub("errada", api=self.falso.url).usuario()
        self.assertEqual(e.exception.status, 401)

    def test_espera_quando_o_github_pede(self):
        self.falso.falhas = [("GET", "/user", 429, {"Retry-After": "1"}), ("GET", "/user", 502, {})]
        self.assertEqual(self.gh.usuario()["login"], "Moguel0818")

    def test_criar_release_nao_se_repete(self):
        p = self.plano()
        self.falso.falhas = [("POST", r"/releases$", 502, {})]
        with self.assertRaises(g.ErroGitHub):
            g.publicar(self.gh, p, self.tudo(p, release=True))
        self.assertEqual(len(self.pede("POST", "/releases")), 1)

    def test_permissao_que_falta(self):
        self.falso.falhas = [("POST", "/orgs/", 403, {"X-Accepted-GitHub-Permissions": "administration=write"})]
        p = self.plano()
        with self.assertRaises(g.ErroGitHub) as e:
            g.publicar(self.gh, p, self.tudo(p))
        self.assertIn("administration=write", str(e.exception))

    def test_desvio_para_outro_servidor_nao_e_seguido(self):
        outro = GitHubFalso()
        self.addCleanup(outro.fechar)
        self.falso.falhas = [("GET", "/user", 302, {"Location": outro.url + "/user"})]
        with self.assertRaises(g.ErroGitHub):
            self.gh.usuario()
        self.assertEqual(outro.pedidos, [])

    def test_nome_do_repositorio(self):
        for ruim in ("EternalDub", "a/b/c", "a/b c", "/x", "https://github.com/a/b"):
            with self.assertRaises(g.ErroGitHub):
                self.plano(ruim)

    def test_launcher_entra_so_para_publicar(self):
        self.por("EternalTools_gui.py", "", self.pasta / "EternalTools-1.5")
        self.assertEqual([f.id for f in core.procurar_ferramentas(self.pasta)], ["EternalTeste"])
        self.assertEqual({f.id for f in core.procurar_ferramentas(self.pasta, com_launcher=True)},
                         {"EternalTeste", "EternalTools"})


if __name__ == "__main__":
    unittest.main()
