"""Rodada de usuários sintéticos: comando local real, sem mock.

A entrada é `python3 -m app.rodada`. O teste sobe esse artefato de verdade.
Na base, sem `app/rodada.py`, as asserções de usuários distintos e de recusa
de N inválido falham — o módulo ainda não existe e não há erro em português.
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LINK = "http://127.0.0.1:9/pagina-local"
OBJETIVO = "encontrar o preço do frete"
MENSAGEM_N = "N deve ser um inteiro maior ou igual a 1"
N = 8
FAIXA_RE = re.compile(r"^\|([^|]+)\|(\d+)-(\d+)\|\s*$")
CHAVES_RODADA = {"versao", "n", "link", "objetivo", "usuarios"}
CHAVES_USUARIO = {"id", "nome", "arquetipo", "parametros", "instrucoes"}
CHAVES_PARAMETROS = {
    "sensibilidade_preco",
    "sensibilidade_tempo",
    "orientacao_social",
    "nivel_planejamento",
    "tendencia_exploratoria",
    "conhecimento_produtos",
}
ROTULO_POR_CHAVE = {
    "sensibilidade_preco": "Sensibilidade a preço",
    "sensibilidade_tempo": "Sensibilidade a tempo",
    "orientacao_social": "Orientação social",
    "nivel_planejamento": "Nível de planejamento",
    "tendencia_exploratoria": "Tendência exploratória",
    "conhecimento_produtos": "Conhecimento de produtos",
}


def _rodar(*args):
    ambiente = os.environ.copy()
    ambiente.pop("ANTHROPIC_API_KEY", None)
    ambiente.pop("OPENROUTER_API_KEY", None)
    ambiente.pop("PHB_LLM_PROVIDER", None)
    ambiente.pop("PHB_LLM_URL", None)
    return subprocess.run(
        [sys.executable, "-m", "app.rodada", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=ambiente,
        timeout=20,
        check=False,
    )


def _usuarios(proc):
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        corpo = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(corpo, dict):
        return []
    usuarios = corpo.get("usuarios")
    return usuarios if isinstance(usuarios, list) else []


def _erro(proc):
    bruto = proc.stdout.strip()
    if not bruto:
        return ""
    try:
        corpo = json.loads(bruto)
    except json.JSONDecodeError:
        return ""
    if isinstance(corpo, dict) and isinstance(corpo.get("erro"), str):
        return corpo["erro"]
    return ""


def _faixas(caminho: Path) -> dict:
    faixas = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        encontrado = FAIXA_RE.match(linha.strip())
        if not encontrado:
            continue
        rotulo = encontrado.group(1).strip()
        if rotulo == "Parâmetro":
            continue
        faixas[rotulo] = (int(encontrado.group(2)), int(encontrado.group(3)))
    return faixas


class TestRodada(unittest.TestCase):
    def test_ids_nao_se_repetem(self):
        usuarios = _usuarios(_rodar("--n", str(N), "--link", LINK, "--objetivo", OBJETIVO))
        ids = [u.get("id") for u in usuarios if isinstance(u, dict)]
        self.assertEqual(len(set(ids)), N, ids)

    def test_nomes_nao_se_repetem(self):
        usuarios = _usuarios(_rodar("--n", str(N), "--link", LINK, "--objetivo", OBJETIVO))
        nomes = [u.get("nome") for u in usuarios if isinstance(u, dict)]
        self.assertEqual(len(set(nomes)), N, nomes)

    def test_parametros_nao_se_repetem(self):
        usuarios = _usuarios(_rodar("--n", str(N), "--link", LINK, "--objetivo", OBJETIVO))
        vetores = [
            json.dumps(u.get("parametros"), sort_keys=True, ensure_ascii=False)
            for u in usuarios
            if isinstance(u, dict)
        ]
        self.assertEqual(len(set(vetores)), N, vetores)

    def test_recusa_n_invalido_em_portugues(self):
        pedidos = [
            ["--n", "0", "--link", LINK, "--objetivo", OBJETIVO],
            ["--n=-1", "--link", LINK, "--objetivo", OBJETIVO],
            ["--n", "1.5", "--link", LINK, "--objetivo", OBJETIVO],
            ["--n", "abc", "--link", LINK, "--objetivo", OBJETIVO],
            ["--n", "true", "--link", LINK, "--objetivo", OBJETIVO],
            ["--link", LINK, "--objetivo", OBJETIVO],
        ]
        for argv in pedidos:
            with self.subTest(argv=argv):
                proc = _rodar(*argv)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(MENSAGEM_N, _erro(proc))
                self.assertNotIn("usuarios", proc.stdout)

    def test_contrato_json_versao_1(self):
        proc = _rodar("--n", str(N), "--link", LINK, "--objetivo", OBJETIVO)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        corpo = json.loads(proc.stdout)
        self.assertEqual(set(corpo), CHAVES_RODADA)
        self.assertEqual(corpo["versao"], 1)
        self.assertEqual(corpo["n"], N)
        self.assertEqual(corpo["link"], LINK)
        self.assertEqual(corpo["objetivo"], OBJETIVO)
        usuarios = corpo["usuarios"]
        self.assertEqual(len(usuarios), N)
        mariana = json.loads((REPO_ROOT / "personas" / "mariana.json").read_text(encoding="utf-8"))
        textos = []
        ancorados = []
        for indice, usuario in enumerate(usuarios):
            self.assertEqual(set(usuario), CHAVES_USUARIO)
            self.assertEqual(usuario["id"], f"u{indice + 1}")
            self.assertIsInstance(usuario["nome"], str)
            self.assertTrue(usuario["nome"].strip())
            self.assertIsInstance(usuario["instrucoes"], str)
            texto = usuario["instrucoes"]
            textos.append(texto)
            self.assertIn(OBJETIVO, texto)
            self.assertIn(LINK, texto)
            self.assertIn(usuario["nome"], texto)
            self.assertIn("cada turno", texto)
            fonte = REPO_ROOT / "arquetipos" / f"{usuario['arquetipo']}.md"
            self.assertTrue(fonte.is_file(), fonte)
            self.assertNotIn(".md", usuario["arquetipo"])
            self.assertEqual(set(usuario["parametros"]), CHAVES_PARAMETROS)
            faixas = _faixas(fonte)
            for chave, valor in usuario["parametros"].items():
                self.assertIsInstance(valor, int)
                self.assertNotIsInstance(valor, bool)
                lo, hi = faixas[ROTULO_POR_CHAVE[chave]]
                self.assertGreaterEqual(valor, lo)
                self.assertLessEqual(valor, hi)
                self.assertIn(f"{chave}={valor}", texto)
            if usuario["nome"] == mariana["nome"]:
                ancorados.append(usuario)
                self.assertIn(mariana["bio"], texto)
                self.assertIn(mariana["voz"], texto)
            else:
                self.assertNotIn(mariana["bio"], texto)
        self.assertEqual(len(ancorados), 1)
        self.assertEqual(len(set(textos)), N)
        self.assertEqual(len({u["id"] for u in usuarios}), N)
        self.assertEqual(len({u["nome"] for u in usuarios}), N)
        self.assertEqual(
            len({
                json.dumps(u["parametros"], sort_keys=True, ensure_ascii=False)
                for u in usuarios
            }),
            N,
        )

    def test_n_um_e_deterministico_sem_provedor(self):
        argv = ["--n", "1", "--link", LINK, "--objetivo", OBJETIVO]
        primeiro = _rodar(*argv)
        segundo = _rodar(*argv)
        self.assertEqual(primeiro.returncode, 0, primeiro.stderr)
        self.assertEqual(primeiro.stdout, segundo.stdout)
        corpo = json.loads(primeiro.stdout)
        self.assertEqual(corpo["versao"], 1)
        self.assertEqual(len(corpo["usuarios"]), 1)
        self.assertEqual(corpo["usuarios"][0]["id"], "u1")
        self.assertNotIn("anthropic", primeiro.stdout.lower())
        self.assertNotIn("openrouter", primeiro.stdout.lower())


if __name__ == "__main__":
    unittest.main()
