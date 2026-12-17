"""Fluxo completo: rodada, navegação real e relatório.

Um comando só. Gera os N usuários (`app.rodada`), abre o link num navegador
real por usuário (`navegacao/navegar.mjs`) e grava o relatório em português
(`relatorio.gerar`). Não chama provedor e não calcula estado do motor.

    python3 -m app.fluxo --n 3 --link http://127.0.0.1:8000/ \\
        --objetivo "texto do objetivo" --saida diretorio

`--saida` é um diretório (`rodada.json`, `percurso.json`, `relatorio.md`)
ou um arquivo `.md`/`.txt` do relatório, com os JSON no mesmo diretório.
"""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from relatorio.gerar import RodadaInvalida, carregar_rodada, gerar_relatorio

from .rodada import ErroDeRodada, gerar_rodada

RAIZ = Path(__file__).resolve().parent.parent
NAVEGAR = RAIZ / "navegacao" / "navegar.mjs"
_FLAGS = ("n", "link", "objetivo", "saida")
_CHAVES_PROVEDOR = (
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "PHB_LLM_PROVIDER",
    "PHB_LLM_URL",
    "PHB_MODEL",
)
_TIMEOUT_NAVEGACAO = 600


class ErroDeFluxo(Exception):
    """O fluxo não completou. A mensagem já está em português."""

    def __init__(self, mensagem: str, codigo: int = 1):
        super().__init__(mensagem)
        self.codigo = codigo


def ler_args(argv) -> dict:
    if not isinstance(argv, list):
        raise ErroDeFluxo("argumentos inválidos", 2)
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
            raise ErroDeFluxo(f"argumento desconhecido: {item}", 2)
        if nome not in valores:
            raise ErroDeFluxo(f"argumento desconhecido: --{nome}", 2)
        if valores[nome] is not None:
            raise ErroDeFluxo(f"argumento repetido: --{nome}", 2)
        valores[nome] = bruto
    return valores


def executar(pedido: dict) -> str:
    """Roda as três etapas e devolve o relatório. Grava os artefatos em `--saida`."""
    rodada = gerar_rodada(pedido.get("n"), pedido.get("link"), pedido.get("objetivo"))
    diretorio, rodada_path, percurso_path, relatorio_path = _destinos(pedido.get("saida"))
    diretorio.mkdir(parents=True, exist_ok=True)
    _gravar_json(rodada_path, rodada)
    _navegar(rodada_path, percurso_path)
    if not percurso_path.is_file():
        raise ErroDeFluxo("falha na navegação: o percurso não foi gravado")
    try:
        texto = gerar_relatorio(carregar_rodada(str(percurso_path)))
    except RodadaInvalida as exc:
        raise ErroDeFluxo(f"falha ao gerar o relatório: {exc}") from exc
    except OSError as exc:
        raise ErroDeFluxo(f"falha ao gerar o relatório: {exc}") from exc
    relatorio_path.write_text(texto, encoding="utf-8")
    return texto


def main(argv=None) -> int:
    try:
        texto = executar(ler_args(list(sys.argv[1:] if argv is None else argv)))
    except ErroDeRodada as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except ErroDeFluxo as exc:
        print(str(exc), file=sys.stderr)
        return exc.codigo
    sys.stdout.write(texto)
    return 0


def _destinos(bruto) -> tuple:
    if bruto is None or not str(bruto).strip():
        raise ErroDeFluxo("informe o diretório de saída com --saida", 2)
    caminho = Path(str(bruto).strip())
    if caminho.suffix.lower() in {".md", ".txt"}:
        diretorio = caminho.parent
        relatorio = caminho
    else:
        if caminho.exists() and not caminho.is_dir():
            raise ErroDeFluxo("a saída precisa ser um diretório", 2)
        diretorio = caminho
        relatorio = diretorio / "relatorio.md"
    if diretorio == Path(""):
        diretorio = Path(".")
    return diretorio, diretorio / "rodada.json", diretorio / "percurso.json", relatorio


def _gravar_json(caminho: Path, corpo: dict) -> None:
    with caminho.open("w", encoding="utf-8") as arquivo:
        json.dump(corpo, arquivo, ensure_ascii=False, indent=2)
        arquivo.write("\n")


def _navegar(rodada_path: Path, percurso_path: Path) -> None:
    if not NAVEGAR.is_file():
        raise ErroDeFluxo("falha na navegação: navegacao/navegar.mjs não encontrado")
    argv = [
        "node",
        str(NAVEGAR),
        "--rodada",
        str(rodada_path),
        "--saida",
        str(percurso_path),
    ]
    try:
        proc = subprocess.Popen(
            argv,
            cwd=RAIZ,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=_ambiente_sem_provedor(),
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        raise ErroDeFluxo("falha na navegação: o comando node não está disponível") from exc
    try:
        stdout, stderr = proc.communicate(timeout=_TIMEOUT_NAVEGACAO)
    except subprocess.TimeoutExpired:
        _encerrar_grupo(proc)
        raise ErroDeFluxo("falha na navegação: tempo esgotado")
    if proc.returncode != 0:
        detalhe = _detalhe_navegacao(stderr, stdout)
        raise ErroDeFluxo(f"falha na navegação: {detalhe}")


def _ambiente_sem_provedor() -> dict:
    env = os.environ.copy()
    for chave in _CHAVES_PROVEDOR:
        env.pop(chave, None)
    return env


def _encerrar_grupo(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        proc.kill()
    except ProcessLookupError:
        pass
    proc.communicate()


def _detalhe_navegacao(stderr: str, stdout: str) -> str:
    candidatos = []
    for bruto in (stderr or "").splitlines():
        linha = bruto.strip()
        if not linha or linha.startswith("at ") or linha.startswith("node:"):
            continue
        if linha.startswith("Error:"):
            linha = linha.split(":", 1)[1].strip()
        candidatos.append(linha)
    for linha in reversed(candidatos):
        if any(trecho in linha.lower() for trecho in ("não", "nao", "falha", "erro", "inválid")):
            return linha[:400]
    if candidatos:
        return candidatos[-1][:400]
    texto = (stdout or "").strip()
    if texto:
        return texto.splitlines()[-1][:400]
    return "a navegação encerrou com erro"


if __name__ == "__main__":
    sys.exit(main())
