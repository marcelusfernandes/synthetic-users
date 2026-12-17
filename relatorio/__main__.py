"""`python3 -m relatorio <rodada.json>` imprime o relatório da rodada."""
import sys

from .gerar import RodadaInvalida, carregar_rodada, gerar_relatorio


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: python3 -m relatorio <rodada.json>", file=sys.stderr)
        return 2
    try:
        sys.stdout.write(gerar_relatorio(carregar_rodada(argv[1])))
    except OSError as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1
    except RodadaInvalida as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
