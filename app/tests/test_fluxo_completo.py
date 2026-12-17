"""Fluxo completo: rodada, navegação real e relatório, num comando só.

Sobe o servidor real (`python3 -m app.server`) e roda
`python3 -m app.fluxo` com N=3. Sem provedor pago e sem dado real.

Negative control: sem `app/fluxo.py`, a asserção de que o fluxo produz o
relatório separado por usuário a partir de N, link e objetivo falha.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OBJETIVO = "Entender como começar uma simulação no laboratório local"
MENSAGEM_N = "N deve ser um inteiro maior ou igual a 1"
LINK_FECHADO = "http://127.0.0.1:9/pagina-local"


def _ambiente():
    env = os.environ.copy()
    for chave in (
        "ANTHROPIC_API_KEY",
        "OPENROUTER_API_KEY",
        "PHB_LLM_PROVIDER",
        "PHB_LLM_URL",
        "PHB_MODEL",
    ):
        env.pop(chave, None)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _rodar(args, timeout):
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.fluxo", *args],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=_ambiente(),
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        stdout, stderr = proc.communicate()
        return subprocess.CompletedProcess(proc.args, 124, stdout, stderr)
    return subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)


def _mensagem(proc) -> str:
    return ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()


class TestFluxoErros(unittest.TestCase):
    def setUp(self):
        self.saida = tempfile.mkdtemp(prefix="phb-fluxo-erro-")

    def tearDown(self):
        shutil.rmtree(self.saida, ignore_errors=True)

    def test_recusa_n_menor_que_um(self):
        for n in ("0", "-1"):
            with self.subTest(n=n):
                proc = _rodar(
                    ["--n", n, "--link", LINK_FECHADO, "--objetivo", OBJETIVO, "--saida", self.saida],
                    timeout=20,
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(MENSAGEM_N, _mensagem(proc))
                self.assertNotIn("Traceback", _mensagem(proc))
                self.assertFalse(os.path.isfile(os.path.join(self.saida, "rodada.json")))

    def test_recusa_link_invalido(self):
        for link in ("ftp://arquivos.local/x", "nao-e-url", ""):
            with self.subTest(link=link):
                args = ["--n", "1", "--objetivo", OBJETIVO, "--saida", self.saida]
                if link == "":
                    args[2:2] = ["--link"]
                else:
                    args[2:2] = ["--link", link]
                proc = _rodar(args, timeout=20)
                self.assertNotEqual(proc.returncode, 0)
                texto = _mensagem(proc)
                self.assertTrue(
                    "link inválido" in texto or "link não pode ser vazio" in texto,
                    texto,
                )
                self.assertNotIn("Traceback", texto)

    def test_recusa_objetivo_vazio(self):
        proc = _rodar(
            ["--n", "1", "--link", LINK_FECHADO, "--objetivo", "--saida", self.saida],
            timeout=20,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("objetivo não pode ser vazio", _mensagem(proc))
        self.assertNotIn("Traceback", _mensagem(proc))

    def test_navegacao_em_porta_fechada_falha_em_portugues(self):
        proc = _rodar(
            ["--n", "1", "--link", LINK_FECHADO, "--objetivo", OBJETIVO, "--saida", self.saida],
            timeout=90,
        )
        texto = _mensagem(proc)
        self.assertNotEqual(proc.returncode, 0, texto)
        self.assertIn("falha na navegação", texto)
        self.assertTrue("não" in texto or "falha" in texto, texto)
        self.assertNotIn("Traceback", texto)
        self.assertTrue(os.path.isfile(os.path.join(self.saida, "rodada.json")))
        self.assertFalse(os.path.isfile(os.path.join(self.saida, "relatorio.md")))


class TestFluxoCompleto(unittest.TestCase):
    def setUp(self):
        self.dados = tempfile.mkdtemp(prefix="phb-fluxo-dados-")
        self.saida = tempfile.mkdtemp(prefix="phb-fluxo-saida-")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "app.server", "--porta", "0", "--dados", self.dados],
            cwd=REPO_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=_ambiente(),
        )
        linha = self.proc.stdout.readline()
        try:
            info = json.loads(linha)
        except json.JSONDecodeError:
            self.proc.terminate()
            err = self.proc.stderr.read()
            raise RuntimeError(f"servidor não subiu: {linha!r}\n{err}")
        self.base = f"http://127.0.0.1:{info['porta']}/"

    def tearDown(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        self.proc.stdout.close()
        self.proc.stderr.close()
        shutil.rmtree(self.dados, ignore_errors=True)
        shutil.rmtree(self.saida, ignore_errors=True)

    def test_n3_relatorio_separado_por_usuario(self):
        proc = _rodar(
            ["--n", "3", "--link", self.base, "--objetivo", OBJETIVO, "--saida", self.saida],
            timeout=360,
        )
        relatorio_path = os.path.join(self.saida, "relatorio.md")
        if proc.returncode != 0 or not os.path.isfile(relatorio_path):
            self.fail(
                "o fluxo completo deveria produzir o relatório separado por usuário "
                "a partir de N, link e objetivo\n"
                + (proc.stdout or "")
                + "\n"
                + (proc.stderr or "")
            )

        rodada = self._ler("rodada.json")
        percurso = self._ler("percurso.json")
        with open(relatorio_path, encoding="utf-8") as arquivo:
            relatorio = arquivo.read()
        self.assertEqual(proc.stdout, relatorio)
        self.assertEqual(proc.stderr, "")

        self.assertEqual(rodada["versao"], 1)
        self.assertEqual(rodada["n"], 3)
        self.assertEqual(rodada["link"], self.base)
        self.assertEqual(rodada["objetivo"], OBJETIVO)
        usuarios = rodada["usuarios"]
        self.assertEqual(len(usuarios), 3)
        self.assertEqual(len({u["id"] for u in usuarios}), 3)
        self.assertEqual(len({u["nome"] for u in usuarios}), 3)
        self.assertEqual(
            len({json.dumps(u["parametros"], sort_keys=True) for u in usuarios}),
            3,
        )
        for usuario in usuarios:
            self.assertIn(OBJETIVO, usuario["instrucoes"])

        self.assertEqual(percurso["versao"], 1)
        self.assertEqual(percurso["link"], self.base)
        self.assertEqual(percurso["objetivo"], OBJETIVO)
        self.assertEqual([u["id"] for u in percurso["usuarios"]], [u["id"] for u in usuarios])
        self.assertEqual([u["nome"] for u in percurso["usuarios"]], [u["nome"] for u in usuarios])
        self._afirmar_sessoes_isoladas(percurso, usuarios)
        self._afirmar_instrucoes_mudam(percurso, usuarios)

        partes = relatorio.split("\n## ")
        self.assertEqual(len(partes), 4, "relatório não separa um bloco por usuário")
        self.assertIn(OBJETIVO, partes[0])
        self.assertIn("não foram validadas com pessoas reais", partes[0])
        for usuario, parte in zip(usuarios, partes[1:]):
            self.assertTrue(parte.startswith(f"{usuario['nome']} ({usuario['id']})"), parte[:80])
            self.assertIn(OBJETIVO, parte)
            self.assertIn(usuario["nome"], parte)
            for outro in usuarios:
                if outro["id"] == usuario["id"]:
                    continue
                self.assertNotIn(f"({outro['id']})", parte)

    def _ler(self, nome):
        with open(os.path.join(self.saida, nome), encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def _afirmar_sessoes_isoladas(self, percurso, usuarios):
        """O percurso registra um percurso por usuário, sem misturar turnos."""
        self.assertEqual(len(percurso["usuarios"]), 3)
        vistos = set()
        for origem, item in zip(usuarios, percurso["usuarios"]):
            self.assertEqual(item["id"], origem["id"])
            self.assertNotIn(item["id"], vistos)
            vistos.add(item["id"])
            passos = item["percurso"]
            self.assertGreaterEqual(len(passos), 2, item["id"])
            self.assertEqual(passos[0]["turno"], 1, "cada usuário recomeça o percurso na própria sessão")
            self.assertEqual([p["turno"] for p in passos], list(range(1, len(passos) + 1)))
            for passo in passos:
                self.assertIn(self.base.rstrip("/"), passo["pagina"])
                self.assertTrue(passo["acao"].startswith("Clicou em «"), passo["acao"])
                self.assertTrue(passo["percebeu"].strip())
            outros = [u for u in percurso["usuarios"] if u["id"] != item["id"]]
            for outro in outros:
                self.assertIsNot(passos, outro["percurso"])
        sequencias = [
            tuple(passo["acao"] for passo in item["percurso"]) for item in percurso["usuarios"]
        ]
        self.assertGreater(
            len(set(sequencias)),
            1,
            "os percursos registraram a mesma sequência: as sessões não ficaram isoladas",
        )

    def _afirmar_instrucoes_mudam(self, percurso, usuarios):
        for origem, item in zip(usuarios, percurso["usuarios"]):
            anterior = origem["instrucoes"]
            for passo in item["percurso"]:
                self.assertNotEqual(
                    passo["instrucoes"],
                    anterior,
                    f"{item['id']}: instruções do turno {passo['turno']} repetiram o turno anterior",
                )
                self.assertIn(passo["percebeu"], passo["instrucoes"])
                anterior = passo["instrucoes"]


if __name__ == "__main__":
    unittest.main()
