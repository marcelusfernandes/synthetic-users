"""Relatório das percepções de uma rodada, separado por usuário.

Sobe o servidor real (`python3 -m app.server --porta 0 --dados <tmp>`) e
fala HTTP com ele. O relatório sai de `python3 -m relatorio`, que lê o
JSON da navegação (versão 1). Os percursos deste arquivo são de exemplo:
a navegação em navegador real é a #39 e não faz parte desta prova.

Negative control: sem `relatorio/`, a asserção de relatório separado por
usuário falha.

Rodar: python3 -m unittest discover -s app/tests -t .   (ou via `make test`)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXEMPLO = os.path.join(REPO_ROOT, "relatorio", "exemplo", "rodada.json")

OBJETIVO = "Verificar se o preço do plano anual aparece antes do cadastro"
LINK_EXEMPLO = "http://127.0.0.1:9/pagina-local"


def rodada_exemplo():
    """Percursos de exemplo no formato da navegação (versão 1), N = 2.

    Nomes e falas são fictícios. Não são pessoas reais nem registro de
    navegador.
    """
    return {
        "versao": 1,
        "link": LINK_EXEMPLO,
        "objetivo": OBJETIVO,
        "usuarios": [
            {
                "id": "u1",
                "nome": "Lia Campos",
                "percurso": [
                    {
                        "turno": 1,
                        "pagina": "Planos",
                        "acao": "leu a tabela de preços na primeira dobra",
                        "percebeu": (
                            "o preço do plano anual está visível na primeira dobra, "
                            "antes de qualquer pedido de cadastro"
                        ),
                        "instrucoes": (
                            "Abrir o detalhe do plano anual e conferir se o preço "
                            "continua visível antes do cadastro"
                        ),
                    },
                    {
                        "turno": 2,
                        "pagina": "Detalhe do plano anual",
                        "acao": "abriu o detalhe do plano anual",
                        "percebeu": (
                            "no detalhe, o valor anual segue visível e o cadastro "
                            "só aparece depois do preço"
                        ),
                        "instrucoes": (
                            "Encerrar: o preço anual apareceu antes do cadastro "
                            "nas duas páginas"
                        ),
                    },
                ],
            },
            {
                "id": "u2",
                "nome": "Rui Pacheco",
                "percurso": [
                    {
                        "turno": 1,
                        "pagina": "Início",
                        "acao": "procurou o preço pelo menu principal",
                        "percebeu": (
                            "na página inicial não há preço do plano anual, "
                            "só um convite para ver os planos"
                        ),
                        "instrucoes": (
                            "Entrar em Planos e rolar até achar o valor anual, "
                            "sem cadastrar"
                        ),
                    },
                    {
                        "turno": 2,
                        "pagina": "Planos",
                        "acao": "rolou a página de planos até o fim da tabela",
                        "percebeu": (
                            "o preço do plano anual só aparece depois de rolar, "
                            "ainda antes do cadastro, num trecho fácil de perder"
                        ),
                        "instrucoes": (
                            "Encerrar: o preço existe antes do cadastro, "
                            "mas não está visível de imediato"
                        ),
                    },
                ],
            },
        ],
    }


class ServidorTestCase(unittest.TestCase):
    """Base: sobe um servidor novo, com dados isolados, para cada teste."""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="phb-relatorio-teste-")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "app.server", "--porta", "0", "--dados", self.tmp_dir],
            cwd=REPO_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        primeira_linha = self.proc.stdout.readline()
        try:
            info = json.loads(primeira_linha)
        except json.JSONDecodeError:
            self.proc.terminate()
            saida_err = self.proc.stderr.read()
            raise RuntimeError(f"servidor não subiu: {primeira_linha!r}\n{saida_err}")
        self.porta = info["porta"]
        self.base_url = f"http://127.0.0.1:{self.porta}"

    def tearDown(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        self.proc.stdout.close()
        self.proc.stderr.close()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _get(self, path):
        req = urllib.request.Request(self.base_url + path, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                corpo = resp.read().decode("utf-8")
                return resp.status, corpo, dict(resp.headers)
        except urllib.error.HTTPError as e:
            corpo = e.read().decode("utf-8")
            return e.code, corpo, dict(e.headers)

    def _rodar(self, rodada):
        caminho = os.path.join(self.tmp_dir, "rodada.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(rodada, f, ensure_ascii=False)
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(
            [sys.executable, "-m", "relatorio", caminho],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env=env,
        )
        return proc

    def _afirmar_separado_por_usuario(self, texto, rodada):
        usuarios = rodada["usuarios"]
        self.assertGreater(len(usuarios), 1, "a rodada de prova precisa de N maior que 1")
        ids = [u["id"] for u in usuarios]
        nomes = [u["nome"] for u in usuarios]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(nomes), len(set(nomes)))

        falas = []
        for usuario in usuarios:
            for passo in usuario["percurso"]:
                falas.append(passo["percebeu"])
                falas.append(passo["acao"])
        for i, fala in enumerate(falas):
            for outra in falas[i + 1:]:
                self.assertNotIn(fala, outra)
                self.assertNotIn(outra, fala)

        objetivo = rodada["objetivo"]
        self.assertIn(
            objetivo,
            texto,
            "relatório separado por usuário não contém o objetivo informado",
        )
        self.assertIn(rodada["link"], texto)
        self.assertIn("não foram validadas com pessoas reais", texto)
        self.assertEqual(texto.count("pessoas reais"), 1)

        partes = texto.split("\n## ")
        self.assertEqual(
            len(partes),
            len(usuarios) + 1,
            "relatório não separa um bloco por usuário",
        )
        preambulo = partes[0]
        self.assertIn(objetivo, preambulo)
        self.assertIn("não foram validadas com pessoas reais", preambulo)

        for parte, usuario in zip(partes[1:], usuarios, strict=True):
            titulo, _, corpo = parte.partition("\n")
            self.assertEqual(titulo, f"{usuario['nome']} ({usuario['id']})")
            bloco = titulo + "\n" + corpo
            self.assertIn(f"em relação ao objetivo «{objetivo}»", bloco)
            for passo in usuario["percurso"]:
                self.assertIn(passo["percebeu"], bloco)
                self.assertIn(passo["acao"], bloco)
                self.assertIn(passo["pagina"], bloco)
                self.assertNotIn(passo["percebeu"], preambulo)
            for outro in usuarios:
                if outro["id"] == usuario["id"]:
                    continue
                self.assertNotIn(outro["nome"], bloco)
                self.assertNotIn(f"({outro['id']})", bloco)
                for passo in outro["percurso"]:
                    self.assertNotIn(passo["percebeu"], bloco)
                    self.assertNotIn(passo["acao"], bloco)


class TestRelatorioRodada(ServidorTestCase):
    def test_relatorio_separa_percepcoes_por_usuario(self):
        status, pagina, _ = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("PHB v3", pagina)

        rodada = rodada_exemplo()
        rodada["link"] = self.base_url + "/"
        proc = self._rodar(rodada)
        self._afirmar_separado_por_usuario(proc.stdout, rodada)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_exemplo_gravado_separa_os_mesmos_usuarios(self):
        with open(EXEMPLO, encoding="utf-8") as f:
            gravado = json.load(f)
        self.assertEqual(gravado, rodada_exemplo())
        proc = self._rodar(gravado)
        self._afirmar_separado_por_usuario(proc.stdout, gravado)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_versao_errada_nao_publica_relatorio(self):
        rodada = rodada_exemplo()
        rodada["versao"] = 2
        proc = self._rodar(rodada)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("versão", proc.stderr)
        self.assertNotIn(rodada["objetivo"], proc.stdout)

    def test_id_repetido_nao_mistura_percurso(self):
        rodada = rodada_exemplo()
        rodada["usuarios"][1]["id"] = rodada["usuarios"][0]["id"]
        proc = self._rodar(rodada)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("\n## ", "\n" + proc.stdout)
        self.assertNotIn(rodada["usuarios"][0]["nome"], proc.stdout)


if __name__ == "__main__":
    unittest.main()
