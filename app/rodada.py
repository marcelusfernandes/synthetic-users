"""Rodada de usuários sintéticos, ainda sem navegação.

Entrada local: N, um link e um objetivo. Lê os arquétipos em `arquetipos/`
e as personas em `personas/`, e devolve o JSON versão 1 que a navegação
consome. Não chama provedor, não usa dado fora desses arquivos e não
calcula estado.
"""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIR_ARQUETIPOS = RAIZ / "arquetipos"
DIR_PERSONAS = RAIZ / "personas"
VERSAO = 1

MENSAGEM_N = "N deve ser um inteiro maior ou igual a 1"
_TITULO = re.compile(r"^# Arquétipo:\s*(.+?)\s*$")
_DESCRICAO = re.compile(r"^\*\*Descrição:\*\*\s*(.+?)\s*$")
_FAIXA = re.compile(r"^\|([^|]+)\|(\d+)-(\d+)\|\s*$")
_PRIMARIO = re.compile(r"^-\s+\*\*Primário:\*\*\s*(.+?)\s*$")
_SECUNDARIO = re.compile(r"^-\s+\*\*Secundário:\*\*\s*(.+?)\s*$")
_COMPORTAMENTOS = re.compile(r"^-\s+\*\*Comportamentos típicos:\*\*\s*(.+?)\s*$")
_FLAGS = ("n", "link", "objetivo")
_PARAMETROS = (
    ("Sensibilidade a preço", "sensibilidade_preco"),
    ("Sensibilidade a tempo", "sensibilidade_tempo"),
    ("Orientação social", "orientacao_social"),
    ("Nível de planejamento", "nivel_planejamento"),
    ("Tendência exploratória", "tendencia_exploratoria"),
    ("Conhecimento de produtos", "conhecimento_produtos"),
)
_CHAVE_POR_ROTULO = dict(_PARAMETROS)
_ORDEM_CHAVES = tuple(chave for _, chave in _PARAMETROS)


class ErroDeRodada(ValueError):
    """Pedido da rodada inválido. A mensagem já está em português."""


def interpretar_n(bruto) -> int:
    if isinstance(bruto, bool) or isinstance(bruto, float):
        raise ErroDeRodada(MENSAGEM_N)
    if isinstance(bruto, int):
        if bruto < 1:
            raise ErroDeRodada(MENSAGEM_N)
        return bruto
    texto = str(bruto).strip()
    if not re.fullmatch(r"[0-9]+", texto):
        raise ErroDeRodada(MENSAGEM_N)
    valor = int(texto)
    if valor < 1:
        raise ErroDeRodada(MENSAGEM_N)
    return valor


def ler_pedido(argv) -> dict:
    if not isinstance(argv, list):
        raise ErroDeRodada(MENSAGEM_N)
    valores = {chave: None for chave in _FLAGS}
    i = 0
    while i < len(argv):
        item = argv[i]
        if item.startswith("--") and "=" in item[2:]:
            nome, bruto = item[2:].split("=", 1)
            i += 1
        elif item.startswith("--") and item[2:] in _FLAGS:
            nome = item[2:]
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                bruto = ""
                i += 1
            else:
                bruto = argv[i + 1]
                i += 2
        else:
            raise ErroDeRodada(f"argumento desconhecido: {item}")
        if nome not in valores:
            raise ErroDeRodada(f"argumento desconhecido: --{nome}")
        if valores[nome] is not None:
            raise ErroDeRodada(f"argumento repetido: --{nome}")
        valores[nome] = bruto
    return {
        "n": interpretar_n(valores["n"]),
        "link": _validar_link(valores["link"]),
        "objetivo": _texto_obrigatorio(valores["objetivo"], "objetivo não pode ser vazio"),
    }


def gerar_rodada(n, link, objetivo) -> dict:
    pedido_n = interpretar_n(n)
    link_limpo = _validar_link(link)
    objetivo_limpo = _texto_obrigatorio(objetivo, "objetivo não pode ser vazio")
    arquetipos = carregar_arquetipos(DIR_ARQUETIPOS)
    if not arquetipos:
        raise ErroDeRodada("nenhum arquétipo encontrado em arquetipos/")
    personas = carregar_personas(DIR_PERSONAS)
    usuarios = []
    vetores_usados = set()
    nomes_usados = set()
    for indice in range(pedido_n):
        arquetipo = arquetipos[indice % len(arquetipos)]
        parametros = _parametros_distintos(arquetipo, indice, vetores_usados)
        persona = personas[indice] if indice < len(personas) else None
        variacao = indice // len(arquetipos) + 1
        nome = _nome_distinto(arquetipo["titulo"], persona, variacao, nomes_usados)
        usuarios.append({
            "id": f"u{indice + 1}",
            "nome": nome,
            "arquetipo": arquetipo["id"],
            "parametros": parametros,
            "instrucoes": _texto_inicial(
                f"u{indice + 1}", nome, arquetipo, parametros, persona, link_limpo, objetivo_limpo,
            ),
        })
    return {
        "versao": VERSAO,
        "n": pedido_n,
        "link": link_limpo,
        "objetivo": objetivo_limpo,
        "usuarios": usuarios,
    }


def carregar_arquetipos(diretorio: Path) -> list:
    if not diretorio.is_dir():
        return []
    arquetipos = []
    for caminho in sorted(diretorio.glob("*.md"), key=lambda p: p.name):
        arquetipo = _ler_arquetipo(caminho)
        if arquetipo is not None:
            arquetipos.append(arquetipo)
    return arquetipos


def carregar_personas(diretorio: Path) -> list:
    if not diretorio.is_dir():
        return []
    personas = []
    for caminho in sorted(diretorio.glob("*.json"), key=lambda p: p.name):
        with caminho.open(encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, dict):
            continue
        personas.append({
            "id": str(dados.get("id") or caminho.stem),
            "nome": str(dados.get("nome") or caminho.stem).strip(),
            "bio": str(dados.get("bio") or ""),
            "voz": str(dados.get("voz") or ""),
            "fonte": caminho.relative_to(RAIZ).as_posix(),
        })
    return personas


def main(argv=None) -> int:
    try:
        pedido = ler_pedido(list(sys.argv[1:] if argv is None else argv))
        rodada = gerar_rodada(pedido["n"], pedido["link"], pedido["objetivo"])
    except ErroDeRodada as exc:
        json.dump({"erro": str(exc)}, sys.stdout, ensure_ascii=False)
        sys.stdout.write("\n")
        return 2
    json.dump(rodada, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


def _validar_link(bruto) -> str:
    link = _texto_obrigatorio(bruto, "link não pode ser vazio")
    if not re.match(r"https?://\S+$", link):
        raise ErroDeRodada("link inválido: informe um endereço http ou https")
    return link


def _texto_obrigatorio(bruto, mensagem: str) -> str:
    if bruto is None:
        raise ErroDeRodada(mensagem)
    texto = str(bruto).strip()
    if not texto:
        raise ErroDeRodada(mensagem)
    return texto


def _ler_arquetipo(caminho: Path):
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    if not linhas:
        return None
    titulo = _TITULO.match(linhas[0].strip())
    if not titulo:
        return None
    descricao = ""
    primario = ""
    secundario = ""
    comportamentos = ""
    faixas = {}
    for linha in linhas:
        limpa = linha.strip()
        encontrado = _DESCRICAO.match(limpa)
        if encontrado:
            descricao = encontrado.group(1)
            continue
        encontrado = _PRIMARIO.match(limpa)
        if encontrado:
            primario = encontrado.group(1)
            continue
        encontrado = _SECUNDARIO.match(limpa)
        if encontrado:
            secundario = encontrado.group(1)
            continue
        encontrado = _COMPORTAMENTOS.match(limpa)
        if encontrado:
            comportamentos = encontrado.group(1)
            continue
        encontrado = _FAIXA.match(limpa)
        if not encontrado:
            continue
        rotulo = encontrado.group(1).strip()
        if rotulo == "Parâmetro":
            continue
        chave = _CHAVE_POR_ROTULO.get(rotulo)
        if chave is None:
            raise ErroDeRodada(f"parâmetro desconhecido em {caminho.name}: {rotulo}")
        lo = int(encontrado.group(2))
        hi = int(encontrado.group(3))
        if lo > hi:
            raise ErroDeRodada(f"faixa inválida em {caminho.name}: {rotulo}")
        if chave in faixas:
            raise ErroDeRodada(f"parâmetro repetido em {caminho.name}: {rotulo}")
        faixas[chave] = {"min": lo, "max": hi}
    if not faixas:
        return None
    faltando = [chave for chave in _ORDEM_CHAVES if chave not in faixas]
    if faltando:
        raise ErroDeRodada(
            f"parâmetros faltando em {caminho.name}: {', '.join(faltando)}"
        )
    return {
        "id": caminho.stem,
        "titulo": titulo.group(1),
        "descricao": descricao,
        "padrao_primario": primario,
        "padrao_secundario": secundario,
        "comportamentos": comportamentos,
        "faixas": faixas,
    }


def _parametros_distintos(arquetipo: dict, indice: int, usados: set) -> dict:
    faixas = arquetipo["faixas"]
    produto = 1
    for chave in _ORDEM_CHAVES:
        faixa = faixas[chave]
        produto *= faixa["max"] - faixa["min"] + 1
    fase = indice % produto
    for passo in range(produto):
        candidato = _valores_da_faixa(faixas, (fase + passo) % produto)
        chave_vetor = tuple(candidato[nome] for nome in _ORDEM_CHAVES)
        if chave_vetor in usados:
            continue
        usados.add(chave_vetor)
        return candidato
    raise ErroDeRodada("não há parâmetros distintos suficientes para esse N")


def _valores_da_faixa(faixas: dict, salto: int) -> dict:
    resto = salto
    valores = {}
    for chave in _ORDEM_CHAVES:
        faixa = faixas[chave]
        amplitude = faixa["max"] - faixa["min"] + 1
        valores[chave] = faixa["min"] + (resto % amplitude)
        resto //= amplitude
    return valores


def _nome_distinto(titulo: str, persona, variacao: int, usados: set) -> str:
    if persona is not None and persona.get("nome"):
        candidato = persona["nome"]
    elif variacao == 1:
        candidato = titulo
    else:
        candidato = f"{titulo} variação {variacao}"
    nome = candidato
    extra = 2
    while nome in usados:
        nome = f"{candidato} {extra}"
        extra += 1
    usados.add(nome)
    return nome


def _texto_inicial(uid, nome, arquetipo, parametros, persona, link, objetivo) -> str:
    partes = [
        f"Usuário sintético {uid}, {nome}, arquétipo {arquetipo['id']}.",
        arquetipo["descricao"],
        (
            "Padrões de compra do perfil: "
            f"primário {arquetipo['padrao_primario']}, "
            f"secundário {arquetipo['padrao_secundario']}."
        ),
    ]
    if arquetipo.get("comportamentos"):
        partes.append(f"Comportamentos do perfil: {arquetipo['comportamentos']}")
    if persona is not None:
        if persona.get("bio"):
            partes.append(f"Bio da persona: {persona['bio']}")
        if persona.get("voz"):
            partes.append(f"Voz da persona: {persona['voz']}")
    lista = [f"{chave}={valor}" for chave, valor in parametros.items()]
    partes.append("Parâmetros deste turno: " + "; ".join(lista) + ".")
    partes.append(f"Objetivo: {objetivo}.")
    partes.append(f"Link: {link}.")
    partes.append(
        "Texto inicial, antes de navegar. "
        "A cada turno da navegação seguinte, atualize estas instruções "
        "com o que este usuário percebeu."
    )
    return " ".join(parte for parte in partes if parte)


if __name__ == "__main__":
    sys.exit(main())
