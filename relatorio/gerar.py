"""Gera o relatório das percepções de uma rodada.

Lê o JSON versão 1 registrado pela navegação e organiza, em português,
o que cada usuário sintético percebeu em relação ao objetivo. Não calcula
estado do motor e não chama LLM.
"""
import json

_CAMPOS_TEXTO = ("pagina", "acao", "percebeu", "instrucoes")


class RodadaInvalida(ValueError):
    """A rodada não segue o JSON versão 1 da navegação."""


def _encerrar(texto: str) -> str:
    return texto.rstrip(". ") + "."


def _texto(valor, campo: str) -> str:
    if not isinstance(valor, str):
        raise RodadaInvalida(f"{campo} ausente")
    limpo = valor.strip()
    if not limpo or "\n" in valor or "\r" in valor:
        raise RodadaInvalida(f"{campo} ausente")
    return limpo


def _validar(rodada: dict) -> None:
    if not isinstance(rodada, dict):
        raise RodadaInvalida("a rodada precisa ser um objeto JSON")
    if rodada.get("versao") != 1:
        raise RodadaInvalida("versão da navegação não suportada: use a versão 1")
    _texto(rodada.get("objetivo"), "objetivo")
    _texto(rodada.get("link"), "link")
    usuarios = rodada.get("usuarios")
    if not isinstance(usuarios, list) or not usuarios:
        raise RodadaInvalida("usuarios ausente")
    ids = set()
    for usuario in usuarios:
        if not isinstance(usuario, dict):
            raise RodadaInvalida("usuário inválido")
        uid = _texto(usuario.get("id"), "id")
        _texto(usuario.get("nome"), "nome")
        if uid in ids:
            raise RodadaInvalida(f"id repetido: {uid}")
        ids.add(uid)
        percurso = usuario.get("percurso")
        if not isinstance(percurso, list) or not percurso:
            raise RodadaInvalida(f"percurso ausente para {uid}")
        turnos = set()
        for passo in percurso:
            if not isinstance(passo, dict):
                raise RodadaInvalida(f"turno inválido em {uid}")
            turno = passo.get("turno")
            if isinstance(turno, bool) or not isinstance(turno, int) or turno < 1:
                raise RodadaInvalida(f"turno inválido em {uid}")
            if turno in turnos:
                raise RodadaInvalida(f"turno repetido em {uid}")
            turnos.add(turno)
            for campo in _CAMPOS_TEXTO:
                _texto(passo.get(campo), campo)


def gerar_relatorio(rodada: dict) -> str:
    """Devolve o relatório em português, um bloco por usuário."""
    _validar(rodada)
    objetivo = _texto(rodada.get("objetivo"), "objetivo")
    link = _texto(rodada.get("link"), "link")
    linhas = [
        "# Relatório de percepções da rodada",
        "",
        f"Objetivo informado: {objetivo}",
        "",
        f"Link da rodada: {link}",
        "",
        "Este relatório reúne o que cada usuário sintético percebeu em relação ao objetivo informado.",
        "Essas percepções não foram validadas com pessoas reais.",
        "",
    ]
    for usuario in rodada["usuarios"]:
        nome = _texto(usuario.get("nome"), "nome")
        uid = _texto(usuario.get("id"), "id")
        linhas.append(f"## {nome} ({uid})")
        linhas.append("")
        linhas.append(f"Percepções de {nome} em relação ao objetivo «{objetivo}»:")
        linhas.append("")
        for passo in usuario["percurso"]:
            pagina = _texto(passo.get("pagina"), "pagina")
            acao = _texto(passo.get("acao"), "acao")
            percebeu = _texto(passo.get("percebeu"), "percebeu")
            linhas.append(
                f"- Turno {passo['turno']}. Na página «{pagina}», "
                f"{nome} fez o seguinte: {_encerrar(acao)} "
                f"Em relação ao objetivo, {nome} percebeu: {_encerrar(percebeu)}"
            )
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


def carregar_rodada(caminho: str) -> dict:
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            rodada = json.load(arquivo)
    except json.JSONDecodeError as erro:
        raise RodadaInvalida(f"JSON inválido: {erro}") from erro
    if not isinstance(rodada, dict):
        raise RodadaInvalida("a rodada precisa ser um objeto JSON")
    return rodada
