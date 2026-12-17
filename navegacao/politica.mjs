// Escolhe o que o usuário sintético percebe e faz, a partir do que está
// visível e das instruções parametrizadas. Não chama LLM e não calcula
// estado do motor PHB.

const TERMOS = {
  sensibilidade_preco: ['oferta', 'desconto', 'preço', 'preco', 'promo', 'condiç', 'condic', 'r$'],
  sensibilidade_tempo: ['voltar', 'pular', 'rápido', 'rapido'],
  orientacao_social: ['comunidade', 'avalia', 'coment'],
  nivel_planejamento: ['condiç', 'condic', 'regra', 'limita', 'unidade'],
  tendencia_exploratoria: ['detalhe', 'especial', 'origem', 'descob', 'avalia', 'comunidade', 'cacau'],
  conhecimento_produtos: ['origem', 'nota', 'torra', 'descri', 'caracter', 'informa'],
};

const CHAVES = Object.keys(TERMOS);

export function foco(parametros) {
  let melhor = null;
  let valor = Number.NEGATIVE_INFINITY;
  for (const chave of CHAVES) {
    const atual = Number(parametros?.[chave]);
    if (!Number.isFinite(atual)) continue;
    if (atual > valor) {
      valor = atual;
      melhor = chave;
    }
  }
  return melhor;
}

export function controlesParaAvancar(botoes) {
  return (botoes || []).filter((botao) => botao?.texto && !botao.texto.startsWith('Voltar'));
}

function pontuar(chave, texto) {
  if (!chave) return 0;
  const base = String(texto || '').toLowerCase();
  return (TERMOS[chave] || []).reduce((total, termo) => total + (base.includes(termo) ? 1 : 0), 0);
}

function linhaSoDeRotulos(linha, rotulos) {
  let resto = linha.trim();
  const ordenados = rotulos.filter(Boolean).sort((a, b) => b.length - a.length);
  let avancou = true;
  while (resto && avancou) {
    avancou = false;
    for (const rotulo of ordenados) {
      if (!resto.startsWith(rotulo)) continue;
      resto = resto.slice(rotulo.length).trim();
      avancou = true;
      break;
    }
  }
  return resto.length === 0;
}

function rotulosDe(visivel) {
  return (visivel?.botoes || []).map((botao) => botao.texto);
}

function linhaRuido(linha, visivel) {
  if (!linha) return true;
  const titulo = visivel?.titulo || '';
  if (linha === titulo) return true;
  if (titulo.startsWith(linha) && linha.length + 1 < titulo.length) return true;
  return linhaSoDeRotulos(linha, rotulosDe(visivel));
}

export function linhasVisiveis(visivel) {
  return String(visivel.texto || '')
    .split(/\n+/)
    .map((linha) => linha.trim())
    .filter((linha) => !linhaRuido(linha, visivel));
}

export function linhasNovas(textoAntes, textoDepois) {
  const contagem = new Map();
  for (const linha of String(textoAntes || '').split(/\n+/).map((item) => item.trim()).filter(Boolean)) {
    contagem.set(linha, (contagem.get(linha) || 0) + 1);
  }
  const novas = [];
  for (const linha of String(textoDepois || '').split(/\n+/).map((item) => item.trim()).filter(Boolean)) {
    const resta = contagem.get(linha) || 0;
    if (resta > 0) contagem.set(linha, resta - 1);
    else novas.push(linha);
  }
  return novas;
}

function tokens(texto) {
  return String(texto || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .split(/[^a-z0-9]+/)
    .filter((parte) => parte.length >= 4);
}

function pontuarObjetivo(objetivo, texto) {
  const base = String(texto || '').toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
  return tokens(objetivo).reduce((total, termo) => total + (base.includes(termo) ? 1 : 0), 0);
}

export function escolherPorFoco(parametros, botoes, contexto = {}) {
  const opcoes = controlesParaAvancar(botoes);
  if (opcoes.length === 0) return null;
  const usadas = new Set(contexto.jaFeitas || []);
  const pool = opcoes.some((botao) => !usadas.has(botao.texto))
    ? opcoes.filter((botao) => !usadas.has(botao.texto))
    : opcoes;
  const chave = foco(parametros);
  let melhorPerfil = null;
  let notaPerfil = 0;
  for (const botao of pool) {
    const atual = pontuar(chave, botao.texto);
    if (atual > notaPerfil) {
      notaPerfil = atual;
      melhorPerfil = botao;
    }
  }
  if (melhorPerfil) return melhorPerfil;
  let melhorObjetivo = null;
  let notaObjetivo = 0;
  for (const botao of pool) {
    const atual = pontuarObjetivo(contexto.objetivo, botao.texto);
    if (atual > notaObjetivo) {
      notaObjetivo = atual;
      melhorObjetivo = botao;
    }
  }
  return melhorObjetivo || pool[0];
}

export function escolherAcao(instrucoes, parametros, botoes, contexto = {}) {
  const opcoes = controlesParaAvancar(botoes);
  if (opcoes.length === 0) return null;
  const usadas = new Set(contexto.jaFeitas || []);
  const citados = [...String(instrucoes || '').matchAll(/«([^»]+)»/g)].map((achado) => achado[1]);
  for (let i = citados.length - 1; i >= 0; i -= 1) {
    const botao = opcoes.find((candidato) => candidato.texto === citados[i]);
    if (botao && !usadas.has(botao.texto)) return botao;
  }
  return escolherPorFoco(parametros, opcoes, contexto);
}

export function perceber(parametros, visivel, textoAntes = '') {
  const linhas = linhasVisiveis(visivel);
  const novas = linhasNovas(textoAntes, visivel.texto).filter((linha) => linhas.includes(linha));
  const pool = novas.length ? novas : linhas;
  const chave = foco(parametros);
  const casadas = pool.filter((linha) => pontuar(chave, linha) > 0);
  casadas.sort((a, b) => pontuar(chave, b) - pontuar(chave, a) || b.length - a.length);
  const escolhida = casadas[0] || pool[pool.length - 1] || pool[0] || visivel.titulo;
  return `Na página «${visivel.titulo}», chamou atenção: ${escolhida}`;
}

export function atualizarInstrucoes(parametros, percebeu, visivelDepois, visivelAntes = {}, contexto = {}) {
  const novas = linhasNovas(visivelAntes.texto, visivelDepois.texto)
    .filter((linha) => !linhaRuido(linha, visivelDepois));
  const trecho = novas.slice(-2).join(' ').replace(/\s+/g, ' ').trim().slice(0, 220);
  const vezes = trecho
    ? linhasNovas('', visivelDepois.texto).filter((linha) => linha === novas[novas.length - 1]).length
    : 0;
  const mostrado = trecho
    ? `«${visivelDepois.titulo}»: ${trecho}${vezes > 1 ? ` (${vezes} vezes)` : ''}`
    : `«${visivelDepois.titulo}»`;
  const proximo = escolherPorFoco(parametros, visivelDepois.botoes, contexto);
  const convite = proximo
    ? `Próximo passo: acione «${proximo.texto}».`
    : 'Não restou controle para avançar alinhado ao perfil.';
  return `${percebeu} Depois da ação, a interface mostrou ${mostrado}. ${convite}`;
}
