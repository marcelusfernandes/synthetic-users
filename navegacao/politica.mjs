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

export function escolherPorFoco(parametros, botoes) {
  const opcoes = controlesParaAvancar(botoes);
  if (opcoes.length === 0) return null;
  const chave = foco(parametros);
  let melhor = null;
  let nota = 0;
  for (const botao of opcoes) {
    const atual = pontuar(chave, botao.texto);
    if (atual > nota) {
      nota = atual;
      melhor = botao;
    }
  }
  return melhor || opcoes[0];
}

export function escolherAcao(instrucoes, parametros, botoes) {
  const opcoes = controlesParaAvancar(botoes);
  if (opcoes.length === 0) return null;
  const citados = [...String(instrucoes || '').matchAll(/«([^»]+)»/g)].map((achado) => achado[1]);
  for (let i = citados.length - 1; i >= 0; i -= 1) {
    const botao = opcoes.find((candidato) => candidato.texto === citados[i]);
    if (botao) return botao;
  }
  return escolherPorFoco(parametros, opcoes);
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

export function linhasVisiveis(visivel) {
  const rotulos = (visivel.botoes || []).map((botao) => botao.texto);
  return String(visivel.texto || '')
    .split(/\n+/)
    .map((linha) => linha.trim())
    .filter((linha) => linha && linha !== visivel.titulo && !linhaSoDeRotulos(linha, rotulos));
}

export function perceber(parametros, visivel) {
  const chave = foco(parametros);
  const linhas = linhasVisiveis(visivel);
  const casadas = linhas.filter((linha) => pontuar(chave, linha) > 0);
  casadas.sort((a, b) => pontuar(chave, b) - pontuar(chave, a) || b.length - a.length);
  const escolhida = casadas[0] || linhas[0] || visivel.titulo;
  return `Na página «${visivel.titulo}», chamou atenção: ${escolhida}`;
}

export function atualizarInstrucoes(parametros, percebeu, visivelDepois) {
  const proximo = escolherPorFoco(parametros, visivelDepois.botoes);
  const convite = proximo
    ? `Próximo passo: acione «${proximo.texto}».`
    : 'Não restou controle para avançar alinhado ao perfil.';
  return `${percebeu} Depois da ação, a interface mostrou «${visivelDepois.titulo}». ${convite}`;
}
