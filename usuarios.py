"""Administração dos usuários do painel protegido por senha.

Uso: python usuarios.py iniciar [--forcar]
     python usuarios.py adicionar NOME | senha NOME | perfil NOME | remover NOME | listar | trocar-chave
As senhas são sempre digitadas no teclado (não aparecem na tela e nunca vão na linha de comando).
Depois de qualquer mudança, peça para publicar: este programa não envia nada ao GitHub.
"""
import argparse
import getpass
import json
import sys
from datetime import date, datetime
from pathlib import Path

from monitor_prefeito import cripto
from monitor_prefeito.cripto import ErroCripto

RAIZ = Path(__file__).resolve().parent
MAX_USUARIOS_CONFORTAVEL = 10
NOMES_PERFIL = {"completo": "Completo", "tv": "TV"}
PUBLICAR = "Agora peça para publicar (as mudanças só valem depois de publicadas)."


def ler_senha_teclado(prompt: str) -> str:
    """Senha só pelo teclado, sem eco; sem terminal interativo não lê (nada de senha por pipe/eco)."""
    if not (sys.stdin and sys.stdin.isatty()):
        raise ErroCripto("A senha só pode ser digitada num terminal interativo (use o "
                         "'Gerenciar usuários.bat' ou rode o comando direto no terminal).")
    return getpass.getpass(prompt)


def guardar_chave_antiga(ctx) -> Path:
    """Copia a chave atual (se houver) para chave_painel_anterior.txt, ou, se esse nome já
    estiver ocupado, para um arquivo com data e hora. Nunca perde uma chave."""
    if not ctx.arquivo_chave.is_file():
        return None
    destino = ctx.arquivo_chave.with_name(cripto.NOME_CHAVE_ANTERIOR)
    if destino.exists():
        destino = destino.with_name(f"chave_painel_anterior_{datetime.now():%Y%m%d_%H%M%S}.txt")
    cripto.gravar_chave(destino, cripto.ler_chave_texto(ctx.arquivo_chave.read_text(encoding="utf-8")))
    return destino


class Contexto:
    def __init__(self, raiz=RAIZ, ler_senha=ler_senha_teclado, ler_texto=input, escrever=print):
        self.raiz = Path(raiz)
        self.ler_senha, self.ler_texto, self.escrever = ler_senha, ler_texto, escrever
        self.arquivo_chave = cripto.pasta_segredo(self.raiz) / cripto.NOME_CHAVE
        self.arquivo_nomes = cripto.pasta_segredo(self.raiz) / cripto.NOME_NOMES
        self.arquivo_usuarios = cripto.caminho_usuarios(self.raiz)

    def chave(self) -> bytes:
        if not self.arquivo_chave.is_file():
            raise ErroCripto("Ainda não existe a chave do painel. Rode primeiro: python usuarios.py iniciar")
        return cripto.ler_chave_texto(self.arquivo_chave.read_text(encoding="utf-8"))

    def usuarios(self) -> dict:
        return cripto.carregar_usuarios(self.raiz)

    def nomes(self) -> dict:
        if not self.arquivo_nomes.is_file():
            return {}
        return json.loads(self.arquivo_nomes.read_text(encoding="utf-8"))

    def achar_id(self, nome: str, usuarios: dict, nomes: dict):
        """id (aleatório) do usuário, achado pelo nome no arquivo local de nomes; ou None."""
        alvo = cripto.normalizar_usuario(nome)
        for ident, info in nomes.items():
            if cripto.normalizar_usuario(info["nome"]) == alvo and any(
                    u["id"] == ident for u in usuarios["usuarios"]):
                return ident
        return None

    def pedir_perfil(self, atual: str = None) -> str:
        """1 = completo, 2 = tv. Enter mantém o perfil atual (quando há)."""
        self.escrever("Perfil de acesso:")
        self.escrever("  1 - Completo (vê tudo, inclusive o detalhe de cada secretaria)")
        self.escrever("  2 - TV (só Visão geral e Hoje; os detalhes das secretarias nem chegam ao aparelho)")
        sufixo = f" [Enter = {NOMES_PERFIL[atual]}]" if atual else ""
        for _ in range(3):
            resposta = self.ler_texto(f"Digite 1 ou 2{sufixo}: ").strip()
            if resposta == "" and atual:
                return atual
            if resposta in ("1", "2"):
                return cripto.PERFIS[int(resposta) - 1]
        raise ErroCripto("Perfil não escolhido. Nada foi alterado.")

    def pedir_senha_nova(self, nome: str) -> str:
        senha = self.ler_senha("Senha (mínimo %d caracteres): " % cripto.SENHA_MINIMA)
        cripto.validar_senha(senha, nome)
        if self.ler_senha("Repita a senha: ") != senha:
            raise ErroCripto("As duas senhas não são iguais. Nada foi alterado.")
        return senha


def _nome_valido(nome: str) -> str:
    return cripto.validar_nome(nome)


def _salvar(ctx: Contexto, usuarios: dict, nomes: dict) -> None:
    cripto.gravar_json(ctx.arquivo_usuarios, usuarios)
    cripto.gravar_json(ctx.arquivo_nomes, nomes)


def iniciar(ctx: Contexto, forcar: bool = False) -> None:
    if ctx.arquivo_chave.is_file() and not forcar:
        raise ErroCripto("A chave do painel já existe e não foi alterada. Para trocar de verdade, "
                         "use 'trocar-chave' (ou --forcar, o que invalida todos os usuários).")
    copia = guardar_chave_antiga(ctx)
    cripto.gravar_chave(ctx.arquivo_chave, cripto.gerar_chave())
    ctx.escrever(f"Chave do painel criada em: {ctx.arquivo_chave}")
    if copia:
        ctx.escrever(f"A chave anterior foi guardada em: {copia} (os usuários antigos deixam de valer).")
    ctx.escrever("")
    ctx.escrever("IMPORTANTE:")
    ctx.escrever(" 1. Guarde uma cópia desta pasta 'segredo' em lugar seguro (sem a chave não se recupera o banco).")
    ctx.escrever(" 2. A MESMA chave precisa ser cadastrada no GitHub como segredo chamado CHAVE_PAINEL")
    ctx.escrever("    (Settings > Secrets and variables > Actions > New repository secret).")
    ctx.escrever("    O conteúdo a colar está no arquivo acima (uma linha de texto).")
    ctx.escrever(" 3. Nunca envie a pasta 'segredo' ao GitHub (ela já é ignorada pelo git).")


def adicionar(ctx: Contexto, nome: str, perfil: str = None) -> None:
    nome = _nome_valido(nome)
    chave = ctx.chave()
    usuarios, nomes = ctx.usuarios(), ctx.nomes()
    if ctx.achar_id(nome, usuarios, nomes):
        raise ErroCripto(f"O usuário '{nome}' já existe. Para mudar a senha dele, use: "
                         f"python usuarios.py senha \"{nome}\"")
    perfil = cripto.validar_perfil(perfil) if perfil else ctx.pedir_perfil()
    entrada = cripto.criar_entrada(nome, ctx.pedir_senha_nova(nome), chave, usuarios["iteracoes"],
                                   perfil=perfil)
    usuarios["usuarios"].append(entrada)
    nomes[entrada["id"]] = {"nome": nome, "criado": date.today().isoformat()}
    _salvar(ctx, usuarios, nomes)
    ctx.escrever(f"Usuário '{nome}' adicionado (perfil {NOMES_PERFIL[perfil]}). Entregue a senha pessoalmente (maiúsculas e "
                 "minúsculas no nome de usuário não fazem diferença).")
    if len(usuarios["usuarios"]) > MAX_USUARIOS_CONFORTAVEL:
        ctx.escrever(f"Aviso: com mais de {MAX_USUARIOS_CONFORTAVEL} usuários a entrada no painel "
                     "fica mais lenta (cada usuário custa cerca de meio segundo no navegador).")
    ctx.escrever(PUBLICAR)


def trocar_senha(ctx: Contexto, nome: str) -> None:
    nome = _nome_valido(nome)
    chave = ctx.chave()
    usuarios, nomes = ctx.usuarios(), ctx.nomes()
    ident = ctx.achar_id(nome, usuarios, nomes)
    if ident is None:
        raise ErroCripto(f"Não existe o usuário '{nome}' (neste computador). Veja: python usuarios.py listar")
    atual = next(u["perfil"] for u in usuarios["usuarios"] if u["id"] == ident)
    nova = cripto.criar_entrada(nome, ctx.pedir_senha_nova(nome), chave, usuarios["iteracoes"], ident,
                                atual)
    usuarios["usuarios"] = [nova if u["id"] == ident else u for u in usuarios["usuarios"]]
    _salvar(ctx, usuarios, nomes)
    ctx.escrever(f"Senha de '{nome}' alterada.")
    ctx.escrever("Se a senha antiga foi vista por quem não deve, use também 'trocar-chave'.")
    ctx.escrever(PUBLICAR)


def trocar_perfil(ctx: Contexto, nome: str, perfil: str = None) -> None:
    nome = _nome_valido(nome)
    chave = ctx.chave()
    usuarios, nomes = ctx.usuarios(), ctx.nomes()
    ident = ctx.achar_id(nome, usuarios, nomes)
    if ident is None:
        raise ErroCripto(f"Não existe o usuário '{nome}' (neste computador). Veja: python usuarios.py listar")
    atual = next(u["perfil"] for u in usuarios["usuarios"] if u["id"] == ident)
    ctx.escrever(f"Perfil atual de '{nome}': {NOMES_PERFIL[atual]}.")
    novo = cripto.validar_perfil(perfil) if perfil else ctx.pedir_perfil(atual)
    ctx.escrever("Para trocar o perfil é preciso digitar a senha de novo: a senha não fica guardada "
                 "em lugar nenhum, e a chave do perfil novo precisa ser cifrada com ela.")
    entrada = cripto.criar_entrada(nome, ctx.pedir_senha_nova(nome), chave, usuarios["iteracoes"], ident, novo)
    usuarios["usuarios"] = [entrada if u["id"] == ident else u for u in usuarios["usuarios"]]
    _salvar(ctx, usuarios, nomes)
    ctx.escrever(f"Perfil de '{nome}' agora é {NOMES_PERFIL[novo]}.")
    if atual == "completo" and novo == "tv":
        ctx.escrever("Aparelhos em que ele já entrou com o perfil completo continuam vendo tudo até tocarem "
                     "em 'Sair' (ou até 'trocar-chave').")
    ctx.escrever(PUBLICAR)


def remover(ctx: Contexto, nome: str) -> None:
    nome = _nome_valido(nome)
    usuarios, nomes = ctx.usuarios(), ctx.nomes()
    ident = ctx.achar_id(nome, usuarios, nomes)
    if ident is None:
        raise ErroCripto(f"Não existe o usuário '{nome}' (neste computador).")
    usuarios["usuarios"] = [u for u in usuarios["usuarios"] if u["id"] != ident]
    nomes.pop(ident, None)
    _salvar(ctx, usuarios, nomes)
    ctx.escrever(f"Usuário '{nome}' removido.")
    ctx.escrever("Atenção: aparelhos em que essa pessoa já entrou continuam com acesso até alguém "
                 "tocar em 'Sair' ou a chave ser trocada.")
    ctx.escrever("Se a pessoa não deve mais ver nada, use 'trocar-chave' (todos terão de ser recriados).")
    ctx.escrever(PUBLICAR)


def listar(ctx: Contexto) -> None:
    usuarios, nomes = ctx.usuarios(), ctx.nomes()
    if not usuarios["usuarios"]:
        ctx.escrever("Nenhum usuário cadastrado.")
        return
    ctx.escrever(f"{len(usuarios['usuarios'])} usuário(s):")
    for entrada in usuarios["usuarios"]:
        info = nomes.get(entrada["id"])
        if info:
            ctx.escrever(f" - {info['nome']} - perfil {NOMES_PERFIL[entrada['perfil']]} (criado em {info['criado']})")
        else:
            ctx.escrever(f" - (nome desconhecido neste computador) código {entrada['id'][:12]}… "
                         f"- perfil {NOMES_PERFIL[entrada['perfil']]}")


def trocar_chave(ctx: Contexto) -> None:
    nomes = ctx.nomes()
    ctx.escrever("ATENÇÃO: trocar a chave do painel invalida TODOS os usuários e senhas atuais.")
    ctx.escrever("Todos terão de ser criados de novo (e a chave nova precisa ir para o segredo")
    ctx.escrever("CHAVE_PAINEL do GitHub). Aparelhos já conectados deixam de abrir o painel.")
    ctx.escrever("O banco guardado no GitHub continua cifrado com a chave ANTIGA. Para a próxima coleta")
    ctx.escrever("conseguir abri-lo, cadastre também o segredo CHAVE_PAINEL_ANTERIOR com a chave antiga")
    ctx.escrever("(a cópia da chave antiga ficará na pasta segredo). Veja o README.")
    if ctx.ler_texto("Para continuar digite SIM: ").strip().upper() != "SIM":
        ctx.escrever("Nada foi alterado.")
        return
    copia = guardar_chave_antiga(ctx)
    cripto.gravar_chave(ctx.arquivo_chave, cripto.gerar_chave())
    cripto.gravar_json(ctx.arquivo_usuarios, cripto.usuarios_vazio())
    cripto.gravar_json(ctx.arquivo_nomes, {})
    ctx.escrever(f"Chave nova criada em {ctx.arquivo_chave}. Usuários apagados.")
    if copia:
        ctx.escrever(f"Chave antiga guardada em: {copia}")
    if nomes:
        ctx.escrever("Recrie estes usuários: " + ", ".join(i["nome"] for i in nomes.values()))
    ctx.escrever("Cadastre a chave nova como segredo CHAVE_PAINEL no GitHub.")
    ctx.escrever(PUBLICAR)


def main(argv=None, ctx: Contexto = None) -> int:
    analisador = argparse.ArgumentParser(description="Usuários do painel protegido por senha.")
    sub = analisador.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("iniciar", help="cria a chave do painel (uma vez)")
    p.add_argument("--forcar", action="store_true", help="sobrescreve a chave existente")
    for comando, ajuda in (("adicionar", "cria um usuário"), ("senha", "troca a senha de um usuário"),
                           ("perfil", "troca o perfil (completo ou tv) de um usuário"),
                           ("remover", "remove um usuário")):
        sub.add_parser(comando, help=ajuda).add_argument("nome")
    sub.add_parser("listar", help="mostra os usuários")
    sub.add_parser("trocar-chave", help="gera uma chave nova e apaga todos os usuários")
    args = analisador.parse_args(argv)
    ctx = ctx or Contexto()
    try:
        if args.comando == "iniciar":
            iniciar(ctx, args.forcar)
        elif args.comando == "adicionar":
            adicionar(ctx, args.nome)
        elif args.comando == "senha":
            trocar_senha(ctx, args.nome)
        elif args.comando == "perfil":
            trocar_perfil(ctx, args.nome)
        elif args.comando == "remover":
            remover(ctx, args.nome)
        elif args.comando == "listar":
            listar(ctx)
        else:
            trocar_chave(ctx)
    except ErroCripto as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado. Nada foi alterado.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
