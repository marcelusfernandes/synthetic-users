"""
Prova da navegação real (#39).

Sobe uma página local num servidor HTTP de verdade e pede ao fluxo em
`navegacao/navegar.mjs` que cada usuário da rodada abra o link num
navegador isolado. O navegador lê o que está visível e age na página;
o servidor registra a sessão, a prova calculada pelo JavaScript da
página e a ação. Nada é mockado e não há provedor pago nem dado real.

Negative control: sem o fluxo de navegação, a asserção de que cada
usuário abriu o link e agiu na página falha.
"""
import base64
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(REPO_ROOT, "navegacao", "navegar.mjs")
POLITICA = os.path.join(REPO_ROOT, "navegacao", "politica.mjs")
EXEMPLO = os.path.join(REPO_ROOT, "navegacao", "exemplo", "rodada.json")
FORMATO = os.path.join(REPO_ROOT, "navegacao", "FORMATO.md")
TITULO_PRODUTO = "PHB v3 — Personas, Sessões e Turnos"
ROTULOS_COLADOS = (
    "Ver promoção do chá verdeConhecer a origem do chá pretoLer opiniões da comunidade"
)

TITULO_CATALOGO = "Catálogo local de prova"
TITULO_DETALHES = "Detalhes do café especial"
TITULO_OFERTAS = "Ofertas do dia"
TITULO_AVALIACOES = "Avaliações da comunidade"
TITULO_CONDICOES = "Condições da oferta"
BOTAO_DETALHES = "Ver detalhes do café especial"
BOTAO_OFERTAS = "Ver ofertas do dia"
BOTAO_AVALIACOES = "Ler avaliações da comunidade"
BOTAO_CONDICOES = "Ver condições da oferta"
BOTAO_VOLTAR = "Voltar ao catálogo"
FRASE_EXPLORACAO = (
    "Café especial da casa. Origem única, notas de cacau e descrição longa para quem explora."
)
FRASE_PRECO = (
    "Oferta relâmpago: café tradicional com desconto de 30%. Preço promocional: R$ 18,00."
)
FRASE_DETALHES = (
    "Origem única no cerrado, notas de cacau e torra média. A comunidade descreve aroma doce."
)
FRASE_OFERTA = (
    "Desconto de 30% no café tradicional. Preço promocional: R$ 18,00. "
    "A condição da oferta limita uma unidade."
)
FRASE_AVALIACOES = "A comunidade destaca o aroma de cacau e a origem única deste café."
FRASE_CONDICOES = (
    "O desconto de 30% vale para uma unidade por sessão e não acumula com outro cupom."
)

PAGINAS = {
    "catalogo": {
        "titulo": TITULO_CATALOGO,
        "paragrafos": [FRASE_EXPLORACAO, FRASE_PRECO],
        "botoes": [
            {"id": "ver-detalhes", "texto": BOTAO_DETALHES, "destino": "detalhes"},
            {"id": "ver-ofertas", "texto": BOTAO_OFERTAS, "destino": "ofertas"},
        ],
    },
    "detalhes": {
        "titulo": TITULO_DETALHES,
        "paragrafos": [FRASE_DETALHES],
        "botoes": [
            {"id": "ler-avaliacoes", "texto": BOTAO_AVALIACOES, "destino": "avaliacoes"},
            {"id": "voltar-catalogo", "texto": BOTAO_VOLTAR, "destino": "catalogo"},
        ],
    },
    "ofertas": {
        "titulo": TITULO_OFERTAS,
        "paragrafos": [FRASE_OFERTA],
        "botoes": [
            {"id": "ver-condicoes", "texto": BOTAO_CONDICOES, "destino": "condicoes"},
            {"id": "voltar-ofertas", "texto": BOTAO_VOLTAR, "destino": "catalogo"},
        ],
    },
    "avaliacoes": {
        "titulo": TITULO_AVALIACOES,
        "paragrafos": [FRASE_AVALIACOES],
        "botoes": [
            {"id": "voltar-avaliacoes", "texto": BOTAO_VOLTAR, "destino": "detalhes"},
        ],
    },
    "condicoes": {
        "titulo": TITULO_CONDICOES,
        "paragrafos": [FRASE_CONDICOES],
        "botoes": [
            {"id": "voltar-condicoes", "texto": BOTAO_VOLTAR, "destino": "ofertas"},
        ],
    },
}

OBJETIVO = "Entender se o catálogo local deixa claro o produto especial e a oferta do dia."

USUARIOS = [
    {
        "id": "u1",
        "nome": "Clara Exploradora",
        "arquetipo": "explorador_produtos",
        "parametros": {
            "sensibilidade_preco": 4,
            "sensibilidade_tempo": 3,
            "orientacao_social": 6,
            "nivel_planejamento": 5,
            "tendencia_exploratoria": 9,
            "conhecimento_produtos": 8,
        },
        "instrucoes": (
            "Você busca descoberta e informação rica sobre o produto. "
            f"No primeiro passo, acione «{BOTAO_DETALHES}»."
        ),
    },
    {
        "id": "u2",
        "nome": "Bruno Caçador",
        "arquetipo": "cacador_ofertas",
        "parametros": {
            "sensibilidade_preco": 9,
            "sensibilidade_tempo": 3,
            "orientacao_social": 7,
            "nivel_planejamento": 8,
            "tendencia_exploratoria": 6,
            "conhecimento_produtos": 7,
        },
        "instrucoes": (
            "Você caça promoção e compara preço antes de seguir. "
            f"No primeiro passo, acione «{BOTAO_OFERTAS}»."
        ),
    },
]


def _escapar(texto):
    return (
        texto.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _html(parte_a, parte_b):
    catalogo = PAGINAS["catalogo"]
    paragrafos = "".join(f"<p>{_escapar(p)}</p>" for p in catalogo["paragrafos"])
    botoes = "".join(
        (
            f'<button id="{_escapar(b["id"])}" type="button" '
            f'data-destino="{_escapar(b["destino"])}">{_escapar(b["texto"])}</button>'
        )
        for b in catalogo["botoes"]
    )
    dados = json.dumps(PAGINAS, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>{_escapar(catalogo["titulo"])}</title>
</head>
<body data-parte-a="{parte_a}" data-parte-b="{parte_b}">
<main id="painel">
<h1>{_escapar(catalogo["titulo"])}</h1>
{paragrafos}
{botoes}
</main>
<script id="dados-paginas" type="application/json">{dados}</script>
<script>
const nonce = document.body.dataset.parteA + document.body.dataset.parteB;
let marca = localStorage.getItem("marca");
if (!marca) {{
  marca = nonce;
  localStorage.setItem("marca", marca);
}}
const paginas = JSON.parse(document.getElementById("dados-paginas").textContent);
function escapar(texto) {{
  return texto.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}}
function mostrar(id) {{
  const pagina = paginas[id];
  if (!pagina) return;
  document.title = pagina.titulo;
  const partes = ["<h1>" + escapar(pagina.titulo) + "</h1>"];
  for (const paragrafo of pagina.paragrafos) partes.push("<p>" + escapar(paragrafo) + "</p>");
  for (const botao of pagina.botoes) {{
    partes.push(
      '<button id="' + escapar(botao.id) + '" type="button" data-destino="'
      + escapar(botao.destino) + '">' + escapar(botao.texto) + "</button>"
    );
  }}
  document.getElementById("painel").innerHTML = partes.join("");
}}
function prova(titulo) {{
  return btoa(unescape(encodeURIComponent(nonce + "|" + titulo + "|" + location.href)));
}}
async function registrar(botao) {{
  const titulo = document.title;
  const resposta = await fetch("/interacao", {{
    method: "POST",
    credentials: "same-origin",
    headers: {{ "Content-Type": "application/json" }},
    body: JSON.stringify({{
      acao: botao.id,
      rotulo: botao.textContent.trim(),
      prova: prova(titulo),
      titulo: titulo,
      marca: marca,
    }}),
  }});
  if (!resposta.ok) throw new Error("interação recusada");
}}
document.addEventListener("click", (evento) => {{
  const botao = evento.target.closest("button");
  if (!botao) return;
  registrar(botao).then(() => mostrar(botao.dataset.destino));
}});
</script>
</body>
</html>
"""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.pagina.responder_get(self)

    def do_POST(self):
        self.server.pagina.responder_post(self)

    def log_message(self, formato, *args):
        return


class PaginaControlada:
    """Servidor HTTP real da página local que os usuários navegam."""

    def __init__(self):
        self.sessoes = {}
        self._lock = threading.Lock()
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.pagina = self
        self.porta = self._httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.porta}/pagina-local"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def parar(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)

    def resumo(self):
        with self._lock:
            return [
                {"gets": s["gets"], "acoes": list(s["acoes"]), "ua": s["ua"][:80]}
                for s in self.sessoes.values()
            ]

    def responder_get(self, handler):
        caminho = urlsplit(handler.path).path
        if caminho != "/pagina-local":
            self._enviar(handler, 404, "não encontrado", "text/plain; charset=utf-8")
            return
        cookie = self._cookie(handler)
        with self._lock:
            sessao = self.sessoes.get(cookie)
            nova = sessao is None
            if nova:
                sessao = self._nova_sessao()
                self.sessoes[sessao["cookie"]] = sessao
            sessao["gets"] += 1
            if not sessao["ua"]:
                sessao["ua"] = handler.headers.get("User-Agent", "")
                sessao["destino_documento"] = handler.headers.get("Sec-Fetch-Dest", "")
            html = _html(sessao["parte_a"], sessao["parte_b"])
            cookie_valor = sessao["cookie"]
        extras = []
        if nova:
            extras.append(
                ("Set-Cookie", f"sessao={cookie_valor}; Path=/; HttpOnly; SameSite=Lax")
            )
        self._enviar(handler, 200, html, "text/html; charset=utf-8", extras)

    def responder_post(self, handler):
        caminho = urlsplit(handler.path).path
        if caminho != "/interacao":
            self._enviar(handler, 404, "não encontrado", "text/plain; charset=utf-8")
            return
        tamanho = int(handler.headers.get("Content-Length", "0") or "0")
        bruto = handler.rfile.read(tamanho) if tamanho else b""
        try:
            corpo = json.loads(bruto.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._enviar(handler, 400, "json inválido", "text/plain; charset=utf-8")
            return
        cookie = self._cookie(handler)
        with self._lock:
            sessao = self.sessoes.get(cookie)
            if sessao is None:
                self._enviar(handler, 400, "sessão ausente", "text/plain; charset=utf-8")
                return
            titulo = corpo.get("titulo", "")
            esperado = base64.b64encode(
                f"{sessao['nonce']}|{titulo}|{self.url}".encode("utf-8")
            ).decode("ascii")
            if corpo.get("prova") != esperado or corpo.get("marca") != sessao["nonce"]:
                sessao["provas_ok"] = False
                sessao["marcas_ok"] = corpo.get("marca") == sessao["nonce"]
                self._enviar(handler, 400, "prova recusada", "text/plain; charset=utf-8")
                return
            sessao["marca"] = corpo.get("marca")
            sessao["acoes"].append(corpo.get("acao"))
            sessao["rotulos"].append(corpo.get("rotulo"))
            sessao["provas_ok"] = True
            sessao["marcas_ok"] = True
        self._enviar(handler, 200, '{"ok":true}', "application/json")

    def _nova_sessao(self):
        parte_a = os.urandom(8).hex()
        parte_b = os.urandom(8).hex()
        return {
            "cookie": os.urandom(18).hex(),
            "parte_a": parte_a,
            "parte_b": parte_b,
            "nonce": parte_a + parte_b,
            "gets": 0,
            "ua": "",
            "destino_documento": "",
            "acoes": [],
            "rotulos": [],
            "marca": None,
            "provas_ok": True,
            "marcas_ok": True,
        }

    def _cookie(self, handler):
        cabecalho = handler.headers.get("Cookie", "")
        for parte in cabecalho.split(";"):
            nome, _, valor = parte.strip().partition("=")
            if nome == "sessao" and valor:
                return valor
        return None

    def _enviar(self, handler, status, corpo, content_type, extras=None):
        dados = corpo.encode("utf-8") if isinstance(corpo, str) else corpo
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(dados)))
        handler.send_header("Cache-Control", "no-store")
        for chave, valor in extras or []:
            handler.send_header(chave, valor)
        handler.end_headers()
        if handler.command != "HEAD":
            handler.wfile.write(dados)


class TestNavegacao(unittest.TestCase):
    def setUp(self):
        self.pagina = PaginaControlada()
        self.tmp = tempfile.mkdtemp(prefix="phb-navegacao-")
        self.rodada = {
            "versao": 1,
            "n": len(USUARIOS),
            "link": self.pagina.url,
            "objetivo": OBJETIVO,
            "usuarios": USUARIOS,
        }
        self.rodada_path = os.path.join(self.tmp, "rodada.json")
        self.saida_path = os.path.join(self.tmp, "percurso.json")
        with open(self.rodada_path, "w", encoding="utf-8") as arquivo:
            json.dump(self.rodada, arquivo, ensure_ascii=False)

    def tearDown(self):
        self.pagina.parar()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cada_usuario_abre_o_link_e_age_na_pagina(self):
        registro = self._executar()
        resumo = self.pagina.resumo()
        for usuario in self.rodada["usuarios"]:
            self.assertTrue(
                self._abriu_e_agiu(registro, usuario),
                f"{usuario['nome']} não abriu o link nem agiu na página "
                f"(sessões no servidor: {resumo})",
            )

        self.assertEqual(len(self.pagina.sessoes), self.rodada["n"])
        itens = self._itens(registro)
        sessoes = [self._sessao_do_percurso(item["percurso"]) for item in itens]
        self.assertEqual(len({s["cookie"] for s in sessoes}), self.rodada["n"])
        self.assertEqual(len({s["marca"] for s in sessoes}), self.rodada["n"])
        for sessao in sessoes:
            self.assertEqual(sessao["marca"], sessao["nonce"])
            self.assertNotEqual(sessao["destino_documento"], "")
            self.assertIn("Chrome", sessao["ua"])

        self.assertNotEqual(itens[0]["percurso"][0]["acao"], itens[1]["percurso"][0]["acao"])
        self.assertNotEqual(itens[0]["percurso"][0]["percebeu"], itens[1]["percurso"][0]["percebeu"])
        self.assertNotEqual(itens[0]["percurso"][1]["pagina"], itens[1]["percurso"][1]["pagina"])
        self.assertIn(BOTAO_DETALHES, itens[0]["percurso"][0]["acao"])
        self.assertIn(BOTAO_OFERTAS, itens[1]["percurso"][0]["acao"])
        self.assertIn(FRASE_EXPLORACAO, itens[0]["percurso"][0]["percebeu"])
        self.assertIn(FRASE_PRECO, itens[1]["percurso"][0]["percebeu"])
        self.assertIn(BOTAO_AVALIACOES, itens[0]["percurso"][1]["acao"])
        self.assertIn(BOTAO_CONDICOES, itens[1]["percurso"][1]["acao"])
        self.assertIn(FRASE_DETALHES, itens[0]["percurso"][1]["percebeu"])
        self.assertIn(FRASE_OFERTA, itens[1]["percurso"][1]["percebeu"])
        self.assertIn(TITULO_DETALHES, itens[0]["percurso"][1]["pagina"])
        self.assertIn(TITULO_OFERTAS, itens[1]["percurso"][1]["pagina"])
        self.assertIn(TITULO_AVALIACOES, itens[0]["percurso"][1]["instrucoes"])
        self.assertIn(TITULO_CONDICOES, itens[1]["percurso"][1]["instrucoes"])

        self.assertEqual(registro["versao"], 1)
        self.assertEqual(registro["link"], self.pagina.url)
        self.assertEqual(registro["objetivo"], OBJETIVO)
        self.assertEqual(set(registro), {"versao", "link", "objetivo", "usuarios"})
        for origem, item in zip(USUARIOS, itens):
            self.assertEqual(set(item), {"id", "nome", "percurso"})
            self.assertEqual(item["id"], origem["id"])
            self.assertEqual(item["nome"], origem["nome"])
            self.assertEqual(len(item["percurso"]), 2)
            anterior = origem["instrucoes"]
            for indice, passo in enumerate(item["percurso"], start=1):
                self.assertEqual(set(passo), {"turno", "pagina", "acao", "percebeu", "instrucoes"})
                self.assertEqual(passo["turno"], indice)
                self.assertIn(self.pagina.url, passo["pagina"])
                self.assertNotEqual(passo["instrucoes"], anterior)
                self.assertIn(passo["percebeu"], passo["instrucoes"])
                self.assertTrue(passo["acao"].startswith("Clicou em «"))
                anterior = passo["instrucoes"]
            proximo = re.search(r"Próximo passo: acione «([^»]+)»", item["percurso"][0]["instrucoes"])
            self.assertIsNotNone(proximo)
            self.assertIn(proximo.group(1), item["percurso"][1]["acao"])
            self.assertNotEqual(item["percurso"][0]["instrucoes"], item["percurso"][1]["instrucoes"])

        with open(EXEMPLO, encoding="utf-8") as arquivo:
            exemplo = json.load(arquivo)
        self.assertEqual(exemplo["versao"], 1)
        self.assertGreaterEqual(exemplo["n"], 2)
        self.assertEqual(len(exemplo["usuarios"]), exemplo["n"])
        self.assertEqual(
            [(u["id"], u["nome"], u["parametros"], u["instrucoes"]) for u in exemplo["usuarios"]],
            [(u["id"], u["nome"], u["parametros"], u["instrucoes"]) for u in USUARIOS],
        )
        with open(FORMATO, encoding="utf-8") as arquivo:
            formato = arquivo.read()
        self.assertIn("percurso", formato)
        self.assertIn("instrucoes", formato)
        self.assertIn("percebeu", formato)

    def _executar(self):
        if not os.path.isfile(SCRIPT):
            return None
        proc = subprocess.Popen(
            ["node", SCRIPT, "--rodada", self.rodada_path, "--saida", self.saida_path],
            cwd=REPO_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            self.fail("tempo esgotado: cada usuário deveria abrir o link e agir na página")
        if proc.returncode != 0:
            self.fail(
                "cada usuário deveria abrir o link e agir na página, mas a navegação falhou\n"
                + (stdout or "")
                + "\n"
                + (stderr or "")
            )
        with open(self.saida_path, encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def _abriu_e_agiu(self, registro, usuario):
        if not isinstance(registro, dict):
            return False
        item = next(
            (u for u in registro.get("usuarios") or [] if u.get("id") == usuario["id"]),
            None,
        )
        percurso = (item or {}).get("percurso") or []
        if not percurso:
            return False
        if not any(self.pagina.url in (passo.get("pagina") or "") for passo in percurso):
            return False
        if not any((passo.get("acao") or "").startswith("Clicou em «") for passo in percurso):
            return False
        rotulos = []
        for passo in percurso:
            achado = re.search(r"«([^»]+)»", passo.get("acao") or "")
            if not achado:
                return False
            rotulos.append(achado.group(1))
        achadas = [
            s
            for s in self.pagina.sessoes.values()
            if s["rotulos"] == rotulos and s["gets"] >= 1 and s["provas_ok"] and s["marcas_ok"]
        ]
        if len(achadas) != 1:
            return False
        sessao = achadas[0]
        if "Chrome" not in sessao["ua"] or sessao["destino_documento"] != "document":
            return False
        if sessao["marca"] != sessao["nonce"]:
            return False
        return True

    def _itens(self, registro):
        por_id = {u["id"]: u for u in registro["usuarios"]}
        return [por_id[u["id"]] for u in USUARIOS]

    def _sessao_do_percurso(self, percurso):
        rotulos = []
        for passo in percurso:
            achado = re.search(r"«([^»]+)»", passo["acao"])
            self.assertIsNotNone(achado, passo["acao"])
            rotulos.append(achado.group(1))
        achadas = [s for s in self.pagina.sessoes.values() if s["rotulos"] == rotulos]
        self.assertEqual(len(achadas), 1, rotulos)
        return achadas[0]


class TestProdutoReal(unittest.TestCase):
    """A interface do produto não tem id nos botões e o título não muda."""

    def test_cada_usuario_age_na_interface_do_produto(self):
        if not os.path.isfile(SCRIPT):
            self.fail("cada usuário deveria abrir o link do produto e agir na página")
        dados = tempfile.mkdtemp(prefix="phb-navegacao-produto-")
        proc = subprocess.Popen(
            [sys.executable, "-m", "app.server", "--porta", "0", "--dados", dados],
            cwd=REPO_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            info = json.loads(proc.stdout.readline())
            base = f"http://127.0.0.1:{info['porta']}/"
            tmp = tempfile.mkdtemp(prefix="phb-navegacao-rodada-")
            try:
                rodada = {
                    "versao": 1,
                    "n": len(USUARIOS),
                    "link": base,
                    "objetivo": "como começar uma simulação",
                    "usuarios": USUARIOS,
                }
                rodada_path = os.path.join(tmp, "rodada.json")
                saida_path = os.path.join(tmp, "percurso.json")
                with open(rodada_path, "w", encoding="utf-8") as arquivo:
                    json.dump(rodada, arquivo, ensure_ascii=False)
                nav = subprocess.run(
                    ["node", SCRIPT, "--rodada", rodada_path, "--saida", saida_path],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                self.assertEqual(
                    nav.returncode,
                    0,
                    "a rodada não agiu na interface do produto\n"
                    + (nav.stdout or "")
                    + "\n"
                    + (nav.stderr or ""),
                )
                self.assertTrue(os.path.isfile(saida_path), "nenhum percurso foi gravado")
                with open(saida_path, encoding="utf-8") as arquivo:
                    registro = json.load(arquivo)
                self.assertEqual(registro["versao"], 1)
                self.assertEqual(registro["link"], base)
                for usuario in USUARIOS:
                    item = next(u for u in registro["usuarios"] if u["id"] == usuario["id"])
                    self.assertGreaterEqual(len(item["percurso"]), 1, usuario["nome"])
                    passo = item["percurso"][0]
                    self.assertIn(TITULO_PRODUTO, passo["pagina"])
                    self.assertIn(base.rstrip("/"), passo["pagina"])
                    self.assertTrue(
                        any("Criar persona" in passo_item["acao"] for passo_item in item["percurso"]),
                        usuario["nome"],
                    )
                    self.assertNotIn("Criar personaNova sessão", passo["percebeu"])
                    self.assertTrue(passo["percebeu"].strip())
                    self.assertNotEqual(passo["instrucoes"], usuario["instrucoes"])
                    self.assertGreaterEqual(len(item["percurso"]), 2, usuario["nome"])
                    self.assertEqual(
                        [passo_item["turno"] for passo_item in item["percurso"]],
                        [1, 2, 3, 4],
                        f"{usuario['nome']}: uma ação feita sumiu do percurso",
                    )
                    for anterior, atual in zip(item["percurso"], item["percurso"][1:]):
                        self.assertNotEqual(
                            atual["instrucoes"],
                            anterior["instrucoes"],
                            f"{usuario['nome']}: as instruções do turno {atual['turno']} "
                            f"repetiram o turno {anterior['turno']}",
                        )
                with urllib.request.urlopen(base + "api/personas", timeout=5) as resp:
                    corpo = json.loads(resp.read().decode("utf-8"))
                nomes = {p["nome"] for p in corpo["personas"]}
                for usuario in USUARIOS:
                    self.assertIn(usuario["nome"], nomes)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()
            shutil.rmtree(dados, ignore_errors=True)


class TestPercebeu(unittest.TestCase):
    def test_percebeu_nao_cola_rotulos_de_botoes(self):
        if not os.path.isfile(POLITICA):
            self.fail("o percebeu colou os rótulos dos botões: " + ROTULOS_COLADOS)
        codigo = """
import { perceber } from './navegacao/politica.mjs';
const visivel = {
  titulo: 'Chá local',
  texto: 'O chá verde está em promoção nesta semana.\\n' + process.argv[1],
  botoes: [
    { id: 'c0', texto: 'Ver promoção do chá verde' },
    { id: 'c1', texto: 'Conhecer a origem do chá preto' },
    { id: 'c2', texto: 'Ler opiniões da comunidade' },
  ],
};
const parametros = {
  sensibilidade_preco: 9,
  sensibilidade_tempo: 3,
  orientacao_social: 4,
  nivel_planejamento: 5,
  tendencia_exploratoria: 4,
  conhecimento_produtos: 5,
};
process.stdout.write(perceber(parametros, visivel));
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", codigo, ROTULOS_COLADOS],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(ROTULOS_COLADOS, proc.stdout)
        self.assertIn("O chá verde está em promoção nesta semana.", proc.stdout)


class TestInstrucoesEPerfil(unittest.TestCase):
    def test_instrucoes_nao_trazem_rotulos_colados(self):
        if not os.path.isfile(POLITICA):
            self.fail("as instruções trouxeram rótulos colados: Adicionar chá verde ao carrinhoVoltar à loja")
        codigo = """
import { atualizarInstrucoes } from './navegacao/politica.mjs';
const colados = 'Adicionar chá verde ao carrinhoVoltar à loja';
const botoes = [
  { id: 'c0', texto: 'Adicionar chá verde ao carrinho' },
  { id: 'c1', texto: 'Voltar à loja' },
  { id: 'c2', texto: 'Ver promoção do chá verde' },
];
const visivel = {
  titulo: 'Loja de chá',
  texto: 'O chá verde está em promoção nesta semana.\\n' + colados,
  botoes,
};
const instrucoes = atualizarInstrucoes(
  { sensibilidade_preco: 9, orientacao_social: 3 },
  'Na página «Loja de chá», chamou atenção: O chá verde está em promoção nesta semana.',
  visivel,
  { texto: 'antes' },
  { objetivo: 'entender a promoção do chá verde', jaFeitas: [] },
);
process.stdout.write(instrucoes);
if (instrucoes.includes(colados)) process.exitCode = 2;
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", codigo],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertNotIn("Adicionar chá verde ao carrinhoVoltar à loja", proc.stdout)
        self.assertIn("O chá verde está em promoção nesta semana.", proc.stdout)

    def test_perfil_social_nao_repete_o_primeiro_passo_do_preco(self):
        if not os.path.isfile(SCRIPT):
            self.fail("qa3 seguiu o mesmo primeiro passo de qa1")
        pagina = PaginaDoCha()
        try:
            rodada = {
                "versao": 1,
                "n": 3,
                "link": pagina.url,
                "objetivo": "entender a promoção do chá verde",
                "usuarios": USUARIOS_CHA,
            }
            registro = self._rodar(rodada)
            acoes = {
                item["id"]: item["percurso"][0]["acao"]
                for item in registro["usuarios"]
            }
            self.assertIn("promoção", acoes["qa1"])
            self.assertIn("opiniões", acoes["qa3"])
            self.assertNotEqual(acoes["qa1"], acoes["qa3"])
            for item in registro["usuarios"]:
                for passo in item["percurso"]:
                    self.assertNotIn("Adicionar chá verde ao carrinhoVoltar à loja", passo["instrucoes"])
                    self.assertNotIn("Ler opiniões da comunidade sobre o chá pretoVoltar à loja", passo["instrucoes"])
        finally:
            pagina.parar()

    def test_acao_feita_entra_no_percurso_mesmo_sem_mudar_a_pagina(self):
        if not os.path.isfile(SCRIPT):
            self.fail("a ação feita sumiu do percurso")
        pagina = PaginaSemEfeito()
        try:
            rodada = {
                "versao": 1,
                "n": 1,
                "link": pagina.url,
                "objetivo": "abrir o detalhe e tocar de novo",
                "usuarios": [USUARIOS_CHA[0]],
            }
            registro = self._rodar(rodada)
            acoes = [passo["acao"] for passo in registro["usuarios"][0]["percurso"]]
            self.assertTrue(
                any("Tocar sem efeito" in acao for acao in acoes),
                acoes,
            )
        finally:
            pagina.parar()

    def _rodar(self, rodada):
        tmp = tempfile.mkdtemp(prefix="phb-navegacao-cha-")
        try:
            rodada_path = os.path.join(tmp, "rodada.json")
            saida_path = os.path.join(tmp, "percurso.json")
            with open(rodada_path, "w", encoding="utf-8") as arquivo:
                json.dump(rodada, arquivo, ensure_ascii=False)
            nav = subprocess.run(
                ["node", SCRIPT, "--rodada", rodada_path, "--saida", saida_path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=180,
            )
            self.assertEqual(nav.returncode, 0, (nav.stdout or "") + "\n" + (nav.stderr or ""))
            with open(saida_path, encoding="utf-8") as arquivo:
                return json.load(arquivo)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


USUARIOS_CHA = [
    {
        "id": "qa1",
        "nome": "Marta Pechincheira",
        "arquetipo": "cacador_ofertas",
        "parametros": {
            "sensibilidade_preco": 9,
            "sensibilidade_tempo": 3,
            "orientacao_social": 4,
            "nivel_planejamento": 5,
            "tendencia_exploratoria": 4,
            "conhecimento_produtos": 5,
        },
        "instrucoes": "Leia a loja e escolha o caminho do seu perfil.",
    },
    {
        "id": "qa2",
        "nome": "Caio Origem",
        "arquetipo": "explorador_produtos",
        "parametros": {
            "sensibilidade_preco": 3,
            "sensibilidade_tempo": 3,
            "orientacao_social": 4,
            "nivel_planejamento": 5,
            "tendencia_exploratoria": 9,
            "conhecimento_produtos": 8,
        },
        "instrucoes": "Leia a loja e escolha o caminho do seu perfil.",
    },
    {
        "id": "qa3",
        "nome": "Lia Social",
        "arquetipo": "organizador_role",
        "parametros": {
            "sensibilidade_preco": 3,
            "sensibilidade_tempo": 4,
            "orientacao_social": 9,
            "nivel_planejamento": 5,
            "tendencia_exploratoria": 5,
            "conhecimento_produtos": 5,
        },
        "instrucoes": "Leia a loja e escolha o caminho do seu perfil.",
    },
]


class _HandlerCha(BaseHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path != "/loja":
            self.send_response(404)
            self.end_headers()
            return
        corpo = _html_cha().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, formato, *args):
        return


def _html_cha():
    return """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Loja de chá</title></head>
<body>
<h1>Loja de chá</h1>
<p id="painel">O chá verde está em promoção nesta semana. A comunidade descreve o aroma do chá preto.</p>
<p id="colados">Adicionar chá verde ao carrinhoVoltar à loja</p>
<button type="button" id="promo">Ver promoção do chá verde</button>
<button type="button" id="opinioes">Ler opiniões da comunidade</button>
<button type="button" id="carrinho">Adicionar chá verde ao carrinho</button>
<button type="button" id="voltar">Voltar à loja</button>
<script>
document.addEventListener('click', (evento) => {
  const botao = evento.target.closest('button');
  if (!botao || botao.id === 'voltar') return;
  document.getElementById('painel').textContent = 'Você abriu ' + botao.textContent.trim() + '.';
});
</script>
</body></html>
"""


class PaginaDoCha:
    def __init__(self):
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerCha)
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}/loja"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def parar(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)


class PaginaSemEfeito:
    def __init__(self):
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerSemEfeito)
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}/loja"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def parar(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)


class _HandlerSemEfeito(BaseHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path != "/loja":
            self.send_response(404)
            self.end_headers()
            return
        corpo = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Detalhe local</title></head>
<body>
<h1>Detalhe local</h1>
<p id="painel">O detalhe ainda não foi aberto.</p>
<button type="button" id="abrir">Abrir o detalhe</button>
<button type="button" id="tocar">Tocar sem efeito</button>
<script>
document.getElementById('abrir').addEventListener('click', () => {
  document.getElementById('painel').textContent = 'O detalhe foi aberto.';
});
</script>
</body></html>
""".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, formato, *args):
        return
