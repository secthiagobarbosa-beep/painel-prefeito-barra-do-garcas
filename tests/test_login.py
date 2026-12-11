"""Proteção por senha: cripto, usuarios.py, página de login, banco cifrado e compatibilidade com o JS."""
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import cripto_banco
import usuarios as adm
from monitor_prefeito import cripto, painel, storage
from monitor_prefeito.cripto import ErroCripto

RAIZ = Path(__file__).resolve().parent.parent
ITER = 1000  # só nos testes (o padrão de produção é 600000)
SENHA = "girassol azul viaja 77"
USUARIO = "Maria.Teste"
MODELO = '<!DOCTYPE html><html><head><link rel="stylesheet" href="painel.css"></head><body data-perfil="__PERFIL__">\n' \
         '<script id="dados" type="application/json">/*__DADOS__*/</script>' \
         '<button data-sair="__SAIR__">Sair</button></body></html>'
LOGIN = '<!DOCTYPE html><html><head><!--__META_PUBLICO__--></head><body><img src="__LOGO_TOPO__">' \
        '<script id="usuarios" type="application/json">/*__USUARIOS__*/</script>' \
        '<script id="cifrado" type="application/json">__PAINEL_CIFRADO__</script></body></html>'


class TestCripto(unittest.TestCase):
    def setUp(self):
        self.chave = cripto.gerar_chave()

    def test_normalizacao_e_id_aleatorio(self):
        self.assertEqual(cripto.normalizar_usuario("  Maria.TESTE "), "maria.teste")
        self.assertEqual(cripto.normalizar_usuario("Joa\u0303o"), cripto.normalizar_usuario("João"))
        a = cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER)
        b = cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER)
        self.assertNotEqual(a["id"], b["id"])  # aleatório, não derivado do nome
        self.assertEqual(len(a["id"]), 32)

    def test_entrada_abre_com_senha_certa(self):
        entrada = cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER)
        self.assertEqual(set(entrada), {"id", "perfil", "sal", "iv", "chave"})
        self.assertEqual(cripto.abrir_entrada(entrada, " maria.TESTE", SENHA, ITER),
                         cripto.chave_do_perfil(self.chave, "completo"))
        self.assertNotEqual(cripto.abrir_entrada(entrada, USUARIO, SENHA, ITER), self.chave)

    def test_senha_errada_ou_usuario_errado_falha(self):
        entrada = cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER)
        with self.assertRaises(ErroCripto):
            cripto.abrir_entrada(entrada, USUARIO, SENHA + "x", ITER)
        with self.assertRaises(ErroCripto):  # senha certa, usuário errado
            cripto.abrir_entrada(entrada, "outro.nome", SENHA, ITER)

    def test_varios_usuarios_abrem_o_proprio(self):
        dados = cripto.usuarios_vazio()
        dados["iteracoes"] = ITER
        for nome in ("ana.lima", "bruno.souza"):
            dados["usuarios"].append(cripto.criar_entrada(nome, SENHA, self.chave, ITER))
        self.assertEqual(cripto.abrir_usuarios(dados, "Bruno.Souza", SENHA),
                         ("completo", cripto.chave_do_perfil(self.chave, "completo")))
        with self.assertRaises(ErroCripto):
            cripto.abrir_usuarios(dados, "carlos", SENHA)

    def test_chaves_de_perfil_separadas(self):
        completo = cripto.chave_do_perfil(self.chave, "completo")
        tv = cripto.chave_do_perfil(self.chave, "tv")
        banco = cripto.chave_do_banco(self.chave)
        self.assertEqual(len({completo, tv, banco, self.chave}), 4)
        with self.assertRaises(ErroCripto):
            cripto.chave_do_perfil(self.chave, "outro")

    def test_usuario_tv_nao_abre_painel_completo(self):
        usuarios = cripto.usuarios_vazio()
        usuarios["iteracoes"] = ITER
        usuarios["usuarios"].append(cripto.criar_entrada("tv.gabinete", SENHA, self.chave, ITER, perfil="tv"))
        perfil, chave_tv = cripto.abrir_usuarios(usuarios, "tv.gabinete", SENHA)
        self.assertEqual(perfil, "tv")
        p_tv = cripto.cifrar_painel("<tv>", cripto.chave_do_perfil(self.chave, "tv"), "tv")
        p_full = cripto.cifrar_painel("<full>", cripto.chave_do_perfil(self.chave, "completo"), "completo")
        self.assertEqual(cripto.decifrar_painel(p_tv, chave_tv, "tv"), "<tv>")
        with self.assertRaises(ErroCripto):
            cripto.decifrar_painel(p_full, chave_tv, "completo")
        with self.assertRaises(ErroCripto):  # nem trocando o rótulo do perfil
            cripto.decifrar_painel(p_tv, chave_tv, "completo")
        with self.assertRaises(ErroCripto):  # a chave do perfil não abre o banco
            cripto.decifrar_banco(cripto.cifrar_banco(b"x", self.chave), chave_tv)

    def test_usuarios_json_v1_rejeitado(self):
        antigo = {"versao": 1, "kdf": cripto.KDF, "iteracoes": ITER, "usuarios": []}
        with self.assertRaisesRegex(ErroCripto, "formato antigo"):
            cripto.validar_usuarios(antigo)
        ruim = cripto.usuarios_vazio()
        ruim["usuarios"].append(dict(cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER), perfil="root"))
        with self.assertRaises(ErroCripto):
            cripto.validar_usuarios(ruim)
        self.assertEqual(cripto.usuarios_vazio()["versao"], 2)

    def test_senhas_fracas_rejeitadas(self):
        fracas = ["curta1234", "aaaaaaaaaaaaaa", "abababababab", "123456789012345", "abcdefghijklmno",
                  "qwertyuiopasdf", "Senha@2025xyz", "MinhaPrefeitura9!", "BarraDoGarcas#1", "maria.teste-2025"]
        for senha in fracas:
            with self.assertRaises(ErroCripto, msg=senha):
                cripto.validar_senha(senha, "maria.teste")
        cripto.validar_senha(SENHA, "maria.teste")
        self.assertEqual(cripto.SENHA_MINIMA, 12)

    def test_nome_de_usuario_valido(self):
        for bom in ("ana", "maria.teste", "a-b_c9", "José"):
            cripto.validar_nome(bom)
        for ruim in ("", "ab", "a" * 33, "com espaço", 'a"b&c', "a%PATH%b", "x\ny", "a/b"):
            with self.assertRaises(ErroCripto, msg=ruim):
                cripto.validar_nome(ruim)

    def test_entrada_adulterada_ou_id_trocado_falha(self):
        entrada = cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER)
        outra = dict(entrada, id="0" * 32)  # AAD é o id
        with self.assertRaises(ErroCripto):
            cripto.abrir_entrada(outra, USUARIO, SENHA, ITER)

    def test_senha_curta_rejeitada(self):
        with self.assertRaises(ErroCripto):
            cripto.criar_entrada(USUARIO, "1234567", self.chave, ITER)

    def test_painel_ida_e_volta_e_adulteracao(self):
        carga = cripto.cifrar_painel("<html>olá</html>", self.chave)
        self.assertEqual(cripto.decifrar_painel(carga, self.chave), "<html>olá</html>")
        with self.assertRaises(ErroCripto):
            cripto.decifrar_painel(carga, cripto.gerar_chave())
        bruto = bytearray(cripto.de_b64(carga))
        bruto[20] ^= 1
        with self.assertRaises(ErroCripto):
            cripto.decifrar_painel(cripto.b64(bytes(bruto)), self.chave)

    def test_esquema_de_usuarios(self):
        dados = cripto.usuarios_vazio()
        dados["usuarios"].append(cripto.criar_entrada(USUARIO, SENHA, self.chave, ITER))
        self.assertIs(cripto.validar_usuarios(dados), dados)
        self.assertNotIn(USUARIO.lower(), json.dumps(dados).lower())
        for ruim in ({}, dict(dados, versao=3), dict(dados, kdf="x"), dict(dados, iteracoes=5),
                     dict(dados, usuarios=[{"id": "a"}]), dict(dados, usuarios=dados["usuarios"] * 2)):
            with self.assertRaises(ErroCripto):
                cripto.validar_usuarios(ruim)
        self.assertEqual(cripto.ITERACOES, 600000)


class TestVersaoDoPrograma(unittest.TestCase):
    MODELO = ('<html><head><meta name="versao-app" content="__VERSAO_APP__"></head><body>'
              '<script id="dados" type="application/json">/*__DADOS__*/</script>'
              '<script src="a.js"></script></body></html>')

    def _gera(self, js, dados):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.js").write_text(js, encoding="utf-8")
            html = painel.montar_html(self.MODELO, dados, Path(d))
        return html.split('name="versao-app" content="')[1].split('"')[0]

    def test_versao_muda_com_o_js_mas_nao_com_os_dados(self):
        v1 = self._gera("var a=1;", {"x": 1})
        self.assertRegex(v1, r"^sha256-[0-9a-f]{16}$")
        self.assertEqual(v1, self._gera("var a=1;", {"x": 2, "y": [1, 2, 3]}))
        self.assertNotEqual(v1, self._gera("var a=2;", {"x": 1}))

    def test_painel_real_tem_a_meta_e_o_modulo_de_atualizacao(self):
        modelo = (RAIZ / "painel" / "template.html").read_text(encoding="utf-8")
        html = painel.montar_html(modelo, {"totais": {}, "secretarias": []}, RAIZ / "painel")
        self.assertRegex(html, r'<meta name="versao-app" content="sha256-[0-9a-f]{16}">')
        self.assertNotIn("__VERSAO_APP__", html)
        self.assertIn("P.atualizarAgora", html)
        self.assertNotIn("location.reload();\n  };\n  P.agendarRecarga", html)

    @unittest.skipUnless(shutil.which("node"), "node não encontrado")
    def test_js_sem_erro_de_sintaxe(self):
        for js in sorted((RAIZ / "painel").glob("*.js")):
            r = subprocess.run(["node", "--check", str(js)], capture_output=True, timeout=30)
            self.assertEqual(r.returncode, 0, f"{js.name}: {r.stderr.decode('utf-8', 'replace')}")


class TestBancoCifrado(unittest.TestCase):
    def setUp(self):
        self.chave = cripto.gerar_chave()

    def test_ida_e_volta(self):
        original = b"SQLite format 3\x00" + os.urandom(500)
        enc = cripto.cifrar_banco(original, self.chave)
        self.assertTrue(enc.startswith(cripto.CABECALHO_BANCO))
        self.assertNotIn(original[:16], enc)
        self.assertEqual(cripto.decifrar_banco(enc, self.chave), original)

    def test_nonce_diferente_a_cada_cifragem(self):
        self.assertNotEqual(cripto.cifrar_banco(b"x", self.chave), cripto.cifrar_banco(b"x", self.chave))

    def test_adulteracao_chave_errada_e_cabecalho(self):
        enc = bytearray(cripto.cifrar_banco(b"dados importantes", self.chave))
        with self.assertRaises(ErroCripto):
            cripto.decifrar_banco(bytes(enc), cripto.gerar_chave())
        for pos in (2, 7, len(enc) - 1, len(cripto.CABECALHO_BANCO) + 3):
            ruim = bytearray(enc)
            ruim[pos] ^= 1
            with self.assertRaises(ErroCripto, msg=f"posição {pos}"):
                cripto.decifrar_banco(bytes(ruim), self.chave)
        with self.assertRaises(ErroCripto):
            cripto.decifrar_banco(b"curto", self.chave)

    def test_chave_do_banco_difere_da_chave_do_painel(self):
        self.assertNotEqual(cripto.chave_do_banco(self.chave), self.chave)
        carga = cripto.cifrar_painel("x", self.chave)
        with self.assertRaises(ErroCripto):  # chave do painel não abre o banco e vice-versa
            cripto.decifrar_banco(cripto.cifrar_banco(b"x", self.chave)[:5] + cripto.de_b64(carga), self.chave)

    def test_cli_cifrar_decifrar_e_nao_grava_lixo(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a.db").write_bytes(b"conteudo")
            env = {cripto.ENV_CHAVE: cripto.b64(self.chave)}
            with mock.patch.dict(os.environ, env), redirect_stdout(io.StringIO()):
                self.assertEqual(cripto_banco.main(["cifrar", str(d / "a.db"), str(d / "a.enc")]), 0)
                self.assertEqual(cripto_banco.main(["decifrar", str(d / "a.enc"), str(d / "b.db")]), 0)
            self.assertEqual((d / "b.db").read_bytes(), b"conteudo")
            ruim = bytearray((d / "a.enc").read_bytes())
            ruim[-1] ^= 1
            (d / "ruim.enc").write_bytes(bytes(ruim))
            (d / "c.db").write_bytes(b"banco bom")
            with mock.patch.dict(os.environ, env), redirect_stderr(io.StringIO()):
                self.assertEqual(cripto_banco.main(["decifrar", str(d / "ruim.enc"), str(d / "c.db")]), 2)
            self.assertEqual((d / "c.db").read_bytes(), b"banco bom")  # não sobrescreveu

    def test_cli_chave_anterior(self):
        antiga, nova = cripto.gerar_chave(), cripto.gerar_chave()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a.enc").write_bytes(cripto.cifrar_banco(b"velho", antiga))
            env = {cripto.ENV_CHAVE: cripto.b64(nova), cripto.ENV_CHAVE_ANTERIOR: cripto.b64(antiga)}
            with mock.patch.dict(os.environ, env), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(cripto_banco.main(["decifrar", str(d / "a.enc"), str(d / "b.db")]), 0)
            self.assertEqual((d / "b.db").read_bytes(), b"velho")


class TestUsuariosEPainel(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.seg = self.pasta / "seg"
        self.env = mock.patch.dict(os.environ, {
            cripto.ENV_PASTA_SEGREDO: str(self.seg),
            cripto.ENV_USUARIOS: str(self.pasta / "usuarios.json"),
            cripto.ENV_CHAVE: ""})
        self.env.start()
        self.rapido = mock.patch.multiple(cripto, ITERACOES=ITER, ITERACOES_MINIMAS=ITER)
        self.rapido.start()
        self.saida = []
        self.senhas = []
        self.ctx = adm.Contexto(self.pasta, ler_senha=lambda _p: self.senhas.pop(0),
                                ler_texto=lambda _p: "SIM", escrever=self.saida.append)
        (self.pasta / "painel").mkdir()
        (self.pasta / "painel" / "template.html").write_text(MODELO, encoding="utf-8")
        (self.pasta / "painel" / "login.html").write_text(LOGIN, encoding="utf-8")
        (self.pasta / "painel" / "painel.css").write_text("b{}", encoding="utf-8")
        self.conexao = storage.abrir(self.pasta / "dados" / "monitor.db")

    def tearDown(self):
        self.conexao.close()
        self.rapido.stop()
        self.env.stop()
        shutil.rmtree(self.pasta, ignore_errors=True)

    def _cria_usuario(self, nome=USUARIO, senha=SENHA, perfil="completo"):
        if not (self.seg / cripto.NOME_CHAVE).exists():
            adm.iniciar(self.ctx)
        self.senhas += [senha, senha]
        adm.adicionar(self.ctx, nome, perfil)

    def test_iniciar_nao_sobrescreve_sem_forcar(self):
        adm.iniciar(self.ctx)
        antes = (self.seg / cripto.NOME_CHAVE).read_text()
        with self.assertRaises(ErroCripto):
            adm.iniciar(self.ctx)
        adm.iniciar(self.ctx, forcar=True)
        self.assertNotEqual(antes, (self.seg / cripto.NOME_CHAVE).read_text())

    def test_adicionar_listar_senha_remover(self):
        self._cria_usuario()
        dados = json.loads((self.pasta / "usuarios.json").read_text(encoding="utf-8"))
        self.assertEqual(len(dados["usuarios"]), 1)
        self.assertIn("Agora peça para publicar", "\n".join(self.saida))
        self.senhas += [SENHA, SENHA]
        with self.assertRaises(ErroCripto):  # duplicado
            adm.adicionar(self.ctx, "maria teste")
        self.saida.clear()
        adm.listar(self.ctx)
        self.assertIn(USUARIO, "\n".join(self.saida))
        self.senhas[:] = ["outro girassol 91", "outro girassol 91"]
        ident = json.loads((self.pasta / "usuarios.json").read_text())["usuarios"][0]["id"]
        adm.trocar_senha(self.ctx, USUARIO)
        nova = json.loads((self.pasta / "usuarios.json").read_text())["usuarios"][0]
        self.assertNotEqual(nova, dados["usuarios"][0])
        self.assertEqual(nova["id"], ident)
        adm.remover(self.ctx, USUARIO)
        self.assertEqual(self.ctx.usuarios()["usuarios"], [])
        with self.assertRaises(ErroCripto):
            adm.remover(self.ctx, USUARIO)

    def test_senha_curta_ou_diferente_nao_altera_nada(self):
        adm.iniciar(self.ctx)
        self.senhas[:] = ["curta"]
        with self.assertRaises(ErroCripto):
            adm.adicionar(self.ctx, "ana")
        self.senhas[:] = ["senha-longa-1", "senha-longa-2"]
        with self.assertRaises(ErroCripto):
            adm.adicionar(self.ctx, "ana")
        self.assertFalse((self.pasta / "usuarios.json").exists())

    def test_nome_invalido_e_mais_de_dez_usuarios(self):
        adm.iniciar(self.ctx)
        with self.assertRaises(ErroCripto):
            adm.adicionar(self.ctx, 'a"b')
        for i in range(11):
            self.senhas[:] = [SENHA, SENHA]
            adm.adicionar(self.ctx, f"usuario{i:02d}", "tv")
        self.assertIn("Aviso", "\n".join(self.saida))

    def test_senha_so_em_terminal_interativo(self):
        with mock.patch("sys.stdin", io.StringIO("senha\n")):
            with self.assertRaises(ErroCripto):
                adm.ler_senha_teclado("Senha: ")

    def test_forcar_guarda_chave_antiga_sem_sobrescrever_copia(self):
        adm.iniciar(self.ctx)
        k1 = (self.seg / cripto.NOME_CHAVE).read_text()
        adm.iniciar(self.ctx, forcar=True)
        k2 = (self.seg / cripto.NOME_CHAVE).read_text()
        self.assertEqual(k1, (self.seg / cripto.NOME_CHAVE_ANTERIOR).read_text())
        adm.iniciar(self.ctx, forcar=True)
        copias = [p.read_text() for p in self.seg.glob("chave_painel_anterior*.txt")]
        self.assertEqual(sorted(copias), sorted([k1, k2]))

    def test_perfil_no_adicionar_listar_e_trocar(self):
        adm.iniciar(self.ctx)
        self.senhas[:] = [SENHA, SENHA]
        respostas = iter(["2"])
        self.ctx.ler_texto = lambda _p: next(respostas)
        adm.adicionar(self.ctx, "tv.gabinete")  # pergunta o perfil: 2 = TV
        self.assertEqual(self.ctx.usuarios()["usuarios"][0]["perfil"], "tv")
        self.saida.clear()
        adm.listar(self.ctx)
        self.assertIn("perfil TV", "\n".join(self.saida))
        antes = self.ctx.usuarios()["usuarios"][0]
        respostas = iter(["1"])
        self.ctx.ler_texto = lambda _p: next(respostas)
        self.senhas[:] = [SENHA, SENHA]
        adm.trocar_perfil(self.ctx, "TV.gabinete")
        depois = self.ctx.usuarios()["usuarios"][0]
        self.assertEqual((depois["id"], depois["perfil"]), (antes["id"], "completo"))
        self.assertNotEqual(depois["chave"], antes["chave"])
        perfil, _ = cripto.abrir_usuarios(self.ctx.usuarios(), "tv.gabinete", SENHA)
        self.assertEqual(perfil, "completo")

    def test_trocar_chave_apaga_usuarios_e_guarda_anterior(self):
        self._cria_usuario()
        antes = (self.seg / cripto.NOME_CHAVE).read_text()
        adm.trocar_chave(self.ctx)
        self.assertEqual(self.ctx.usuarios()["usuarios"], [])
        self.assertNotEqual(antes, (self.seg / cripto.NOME_CHAVE).read_text())
        self.assertEqual(antes, (self.seg / cripto.NOME_CHAVE_ANTERIOR).read_text())

    def test_arquivos_publicos_sem_texto_puro(self):
        self._cria_usuario()
        texto = (self.pasta / "usuarios.json").read_text(encoding="utf-8")
        for proibido in (USUARIO, USUARIO.lower(), SENHA):
            self.assertNotIn(proibido, texto)
        nomes = json.loads((self.seg / cripto.NOME_NOMES).read_text(encoding="utf-8"))
        self.assertEqual([v["nome"] for v in nomes.values()], [USUARIO])  # só localmente
        self.assertEqual(list(nomes), [json.loads(texto)["usuarios"][0]["id"]])

    def test_protegido_exige_chave_e_usuario(self):
        with self.assertRaises(painel.ErroPainel):  # sem chave
            painel.gerar_painel(self.conexao, 2026, self.pasta, protegido=True)
        adm.iniciar(self.ctx)
        with self.assertRaises(painel.ErroPainel):  # chave, mas sem usuários
            painel.gerar_painel(self.conexao, 2026, self.pasta, protegido=True)
        self.assertFalse((self.pasta / painel.NOME_SAIDA).exists())

    def _gera(self):
        self._cria_usuario()
        return painel.gerar_painel(self.conexao, 2026, self.pasta, protegido=True, noindex=True)

    def test_html_protegido_nao_vaza_nada(self):
        destino = self._gera()
        html = destino.read_text(encoding="utf-8")
        chave_txt = (self.seg / cripto.NOME_CHAVE).read_text().strip()
        for proibido in (USUARIO, USUARIO.lower(), SENHA, chave_txt, "Sair", "data-sair", "painel.css", "b{}"):
            self.assertNotIn(proibido, html)
        self.assertIn("noindex", html)
        self.assertNotIn("__PAINEL_CIFRADO__", html)
        cargas = json.loads(html.split('type="application/json">')[2].split("</script>")[0])
        self.assertEqual(sorted(cargas), ["completo", "tv"])
        chave = cripto.carregar_chave(self.pasta)
        completo = cripto.decifrar_painel(cargas["completo"], cripto.chave_do_perfil(chave, "completo"), "completo")
        tv = cripto.decifrar_painel(cargas["tv"], cripto.chave_do_perfil(chave, "tv"), "tv")
        self.assertIn('data-sair="sim"', completo)
        self.assertIn('data-perfil="completo"', completo)
        self.assertIn('data-perfil="tv"', tv)
        self.assertIn('"versao":1', tv)

    def test_painel_tv_sem_detalhe_das_secretarias(self):
        dados = {"versao": 1, "totais": {"pago": 1}, "meses": [{"mes": 1}], "movimentacoes": [{"credor": "X"}],
                 "secretarias": [{"codigo": "01", "nome": "A", "pago": 5, "hoje": {"pago": 1},
                                  "meses": [{"mes": 1}], "maiores_credores": [{"credor": "SO NO DETALHE"}],
                                  "acoes": [{"acao": "Y"}]}]}
        tv = painel.dados_do_perfil(dados, "tv")
        self.assertEqual(set(tv["secretarias"][0]), {"codigo", "nome", "pago", "hoje"})
        self.assertEqual(tv["movimentacoes"], dados["movimentacoes"])
        self.assertIn("maiores_credores", dados["secretarias"][0])  # original intacto
        self.assertIs(painel.dados_do_perfil(dados, "completo"), dados)
        html = painel.montar_html(MODELO, dados, self.pasta / "painel", perfil="tv")
        for proibido in ("maiores_credores", "SO NO DETALHE", '"acoes"'):
            self.assertNotIn(proibido, html)
        self.assertIn("maiores_credores", painel.montar_html(MODELO, dados, self.pasta / "painel"))

    def test_sem_protegido_continua_igual(self):
        html = painel.gerar_painel(self.conexao, 2026, self.pasta).read_text(encoding="utf-8")
        self.assertIn('data-sair="nao"', html)
        self.assertIn('"versao":1', html)

    @unittest.skipUnless(shutil.which("node"), "node não encontrado")
    def test_compatibilidade_com_webcrypto_do_node(self):
        # o usuário é criado com poucas iterações, só para o teste ficar rápido
        adm.iniciar(self.ctx)
        chave = cripto.carregar_chave(self.pasta)
        usuarios = cripto.usuarios_vazio()
        usuarios["iteracoes"] = ITER
        usuarios["usuarios"].append(cripto.criar_entrada(USUARIO, SENHA, chave, ITER, perfil="completo"))
        usuarios["usuarios"].append(cripto.criar_entrada("tv.sala", SENHA, chave, ITER, perfil="tv"))
        html_app = "<html><body>Olá, painel ção</body></html>"
        cifrado = {p: cripto.cifrar_painel(f"{p}:{html_app}", cripto.chave_do_perfil(chave, p), p)
                   for p in cripto.PERFIS}
        entrada = {"usuarios": usuarios, "usuario": "  MARIA.teste", "senha": SENHA, "cifrado": cifrado}
        arquivo = self.pasta / "compat.json"
        arquivo.write_text(json.dumps(entrada), encoding="utf-8")
        r = subprocess.run(["node", str(RAIZ / "tests" / "compat_node.js"), str(arquivo)],
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(r.stdout.decode("utf-8"), "completo|completo:" + html_app)
        entrada["usuario"] = "TV.sala"
        arquivo.write_text(json.dumps(entrada), encoding="utf-8")
        r = subprocess.run(["node", str(RAIZ / "tests" / "compat_node.js"), str(arquivo)],
                           capture_output=True, timeout=60)
        self.assertEqual(r.stdout.decode("utf-8"), "tv|tv:" + html_app)
        entrada["senha"] = "errada-errada"
        arquivo.write_text(json.dumps(entrada), encoding="utf-8")
        r = subprocess.run(["node", str(RAIZ / "tests" / "compat_node.js"), str(arquivo)],
                           capture_output=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
