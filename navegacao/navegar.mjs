// Cada usuário da rodada abre o link num navegador real, com perfil
// próprio, lê o que está visível e age na interface. As instruções
// parametrizadas são reescritas a cada turno com o que ele percebeu.
//
//   node navegacao/navegar.mjs --rodada rodada.json --saida percurso.json

import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { comNavegador } from './navegador.mjs';
import { atualizarInstrucoes, escolherAcao, perceber } from './politica.mjs';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');
const MAX_TURNOS = 4;

function lerArgs(argv) {
  const args = { rodada: '', saida: '' };
  for (let i = 2; i < argv.length; i += 1) {
    if (argv[i] === '--rodada') args.rodada = argv[++i] || '';
    else if (argv[i] === '--saida') args.saida = argv[++i] || '';
    else throw new Error(`Argumento desconhecido: ${argv[i]}`);
  }
  if (!args.rodada || !args.saida) {
    throw new Error('Uso: node navegacao/navegar.mjs --rodada <arquivo> --saida <arquivo>');
  }
  return args;
}

function validarRodada(rodada) {
  if (!rodada || rodada.versao !== 1) throw new Error('A rodada precisa estar na versão 1.');
  if (!Number.isInteger(rodada.n) || rodada.n < 1) {
    throw new Error('N precisa ser um inteiro maior ou igual a 1.');
  }
  if (!Array.isArray(rodada.usuarios) || rodada.usuarios.length !== rodada.n) {
    throw new Error('A lista de usuários precisa ter exatamente N itens.');
  }
  if (typeof rodada.link !== 'string' || !/^https?:\/\//.test(rodada.link)) {
    throw new Error('O link da rodada precisa ser http ou https.');
  }
  if (typeof rodada.objetivo !== 'string' || !rodada.objetivo.trim()) {
    throw new Error('O objetivo da rodada não pode ficar vazio.');
  }
  const ids = new Set();
  const nomes = new Set();
  const parametros = new Set();
  for (const usuario of rodada.usuarios) {
    if (typeof usuario?.id !== 'string' || !usuario.id.trim()) throw new Error('Cada usuário precisa de id.');
    if (typeof usuario.nome !== 'string' || !usuario.nome.trim()) throw new Error(`O usuário ${usuario.id} precisa de nome.`);
    if (typeof usuario.instrucoes !== 'string' || !usuario.instrucoes.trim()) {
      throw new Error(`O usuário ${usuario.id} precisa de instruções.`);
    }
    if (!usuario.parametros || typeof usuario.parametros !== 'object' || Array.isArray(usuario.parametros)) {
      throw new Error(`O usuário ${usuario.id} precisa de parâmetros.`);
    }
    if (typeof usuario.arquetipo !== 'string' || !/^[a-z0-9_]+$/.test(usuario.arquetipo)) {
      throw new Error(`Arquétipo inválido para ${usuario.id}.`);
    }
    const arquivo = join(RAIZ, 'arquetipos', `${usuario.arquetipo}.md`);
    if (!existsSync(arquivo)) {
      throw new Error(
        `Arquétipo desconhecido: ${usuario.arquetipo}. Esperado arquetipos/${usuario.arquetipo}.md.`,
      );
    }
    if (ids.has(usuario.id)) throw new Error(`Id repetido: ${usuario.id}.`);
    if (nomes.has(usuario.nome)) throw new Error(`Nome repetido: ${usuario.nome}.`);
    const chave = JSON.stringify(usuario.parametros, Object.keys(usuario.parametros).sort());
    if (parametros.has(chave)) throw new Error(`Parâmetros repetidos para ${usuario.id}.`);
    ids.add(usuario.id);
    nomes.add(usuario.nome);
    parametros.add(chave);
  }
}

function abriuOLink(visto, link) {
  return visto.replace(/\/+$/, '') === link.replace(/\/+$/, '');
}

async function navegarUsuario(usuario, link, objetivo) {
  return comNavegador(link, async (navegador) => {
    console.error(`Usuário ${usuario.id} (${usuario.nome}): navegador real isolado (${navegador.versao}).`);
    let instrucoes = usuario.instrucoes;
    let visivel = await navegador.ler();
    if (!abriuOLink(visivel.url, link)) {
      throw new Error(`${usuario.nome} não abriu o link informado. Viu ${visivel.url}.`);
    }
    const feitas = [];
    let textoAntes = '';
    const percurso = [];
    let tentativas = 0;
    while (percurso.length < MAX_TURNOS && tentativas < MAX_TURNOS * 3) {
      tentativas += 1;
      const contexto = { objetivo, jaFeitas: feitas };
      const botao = escolherAcao(instrucoes, usuario.parametros, visivel.botoes, contexto);
      if (!botao) break;
      const percebeuAgora = perceber(usuario.parametros, visivel, textoAntes);
      const tituloAntes = visivel.titulo;
      const urlAntes = visivel.url;
      const antes = visivel;
      try {
        await navegador.clicar(botao.id, usuario.nome);
      } catch (erro) {
        feitas.push(botao.texto);
        if (percurso.length === 0) throw erro;
        continue;
      }
      let depois = null;
      try {
        depois = await navegador.lerDepois(visivel);
      } catch {
        depois = null;
      }
      feitas.push(botao.texto);
      if (depois) {
        instrucoes = atualizarInstrucoes(usuario.parametros, percebeuAgora, depois, antes, {
          objetivo,
          jaFeitas: feitas,
        });
        textoAntes = antes.texto;
        visivel = depois;
      } else {
        instrucoes = `${percebeuAgora} A ação em «${botao.texto}» não alterou a página «${tituloAntes}».`;
      }
      percurso.push({
        turno: percurso.length + 1,
        pagina: `${tituloAntes} — ${urlAntes}`,
        acao: `Clicou em «${botao.texto}».`,
        percebeu: percebeuAgora,
        instrucoes,
      });
    }
    if (percurso.length === 0) throw new Error(`${usuario.nome} abriu o link, mas não agiu na página.`);
    return { id: usuario.id, nome: usuario.nome, percurso };
  });
}

async function main() {
  const args = lerArgs(process.argv);
  const rodada = JSON.parse(readFileSync(args.rodada, 'utf8'));
  validarRodada(rodada);
  const usuarios = [];
  const falhas = [];
  for (const usuario of rodada.usuarios) {
    try {
      usuarios.push(await navegarUsuario(usuario, rodada.link, rodada.objetivo));
    } catch (erro) {
      falhas.push(`${usuario.nome}: ${erro.message}`);
      console.error(erro?.stack || erro?.message || String(erro));
      usuarios.push({ id: usuario.id, nome: usuario.nome, percurso: [] });
    }
  }
  const saida = { versao: 1, link: rodada.link, objetivo: rodada.objetivo, usuarios };
  writeFileSync(args.saida, `${JSON.stringify(saida, null, 2)}\n`, 'utf8');
  if (falhas.length) process.exitCode = 1;
}

main().catch((erro) => {
  console.error(erro?.stack || erro?.message || String(erro));
  process.exit(1);
});
