// Controla um Chrome real por usuário, com perfil vazio. Não é MCP e não
// entra como dependência pip do servidor Python: só Node e o binário do
// navegador.

import { spawn, spawnSync } from 'node:child_process';
import { constants, createWriteStream, existsSync } from 'node:fs';
import { access, chmod, mkdtemp, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';

const CANDIDATOS = [
  process.env.CHROME_PATH,
  '/usr/bin/google-chrome-stable',
  '/usr/bin/google-chrome',
  '/usr/local/bin/google-chrome',
  '/opt/google/chrome/chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean);

async function executavel(caminho) {
  try {
    await access(caminho, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function versaoDe(binario) {
  const resultado = spawnSync(binario, ['--version'], { encoding: 'utf8' });
  return (resultado.stdout || resultado.stderr || binario).trim();
}

async function acharBinario(diretorio) {
  const entradas = await readdir(diretorio, { withFileTypes: true });
  for (const entrada of entradas) {
    const caminho = join(diretorio, entrada.name);
    if (entrada.isDirectory()) {
      const achado = await acharBinario(caminho);
      if (achado) return achado;
    } else if (entrada.name === 'chrome-headless-shell' || entrada.name === 'chrome') {
      await chmod(caminho, 0o755);
      return caminho;
    }
  }
  return null;
}

async function baixarChromeHeadless() {
  if (process.platform !== 'linux') {
    throw new Error('Não há Chrome neste ambiente. Defina CHROME_PATH com o binário do navegador.');
  }
  const resposta = await fetch(
    'https://googlechromelabs.github.io/chrome-for-testing/last-known-good-versions-with-downloads.json',
  );
  if (!resposta.ok) throw new Error('Não foi possível localizar o Chrome para a prova local.');
  const catalogo = await resposta.json();
  const estavel = catalogo.channels?.Stable;
  const item = estavel?.downloads?.['chrome-headless-shell']?.find((entrada) => entrada.platform === 'linux64');
  if (!estavel?.version || !item?.url) throw new Error('Não foi possível localizar o Chrome para a prova local.');
  const cache = join(tmpdir(), 'synthetic-users-chrome', estavel.version);
  const existente = existsSync(cache) ? await acharBinario(cache) : null;
  if (existente) return { binario: existente, versao: `chrome-headless-shell ${estavel.version}` };
  const zip = join(tmpdir(), `chrome-headless-shell-${estavel.version}.zip`);
  const baixado = await fetch(item.url);
  if (!baixado.ok) throw new Error('Não foi possível baixar o Chrome para a prova local.');
  await pipeline(Readable.fromWeb(baixado.body), createWriteStream(zip));
  await new Promise((resolve, reject) => {
    const extracao = spawn(
      'python3',
      ['-c', 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])', zip, cache],
      { stdio: ['ignore', 'pipe', 'pipe'] },
    );
    let erro = '';
    extracao.stderr.on('data', (pedaco) => { erro += pedaco; });
    extracao.on('exit', (codigo) => (codigo === 0 ? resolve() : reject(new Error(erro || 'falha ao extrair o Chrome'))));
  });
  const binario = await acharBinario(cache);
  if (!binario) throw new Error('O Chrome baixado não trouxe o binário esperado.');
  return { binario, versao: `chrome-headless-shell ${estavel.version}` };
}

export async function resolverChrome() {
  for (const caminho of CANDIDATOS) {
    if (await executavel(caminho)) return { binario: caminho, versao: versaoDe(caminho) };
  }
  return baixarChromeHeadless();
}

class ClienteCdp {
  constructor(soquete) {
    this.soquete = soquete;
    this.seq = 0;
    this.pendentes = new Map();
    soquete.addEventListener('message', (evento) => {
      const texto = typeof evento.data === 'string' ? evento.data : Buffer.from(evento.data).toString('utf8');
      const mensagem = JSON.parse(texto);
      if (!mensagem.id || !this.pendentes.has(mensagem.id)) return;
      const pendente = this.pendentes.get(mensagem.id);
      this.pendentes.delete(mensagem.id);
      if (mensagem.error) pendente.reject(new Error(mensagem.error.message));
      else pendente.resolve(mensagem.result || {});
    });
    soquete.addEventListener('close', () => {
      for (const pendente of this.pendentes.values()) pendente.reject(new Error('conexão com o navegador fechou'));
      this.pendentes.clear();
    });
  }

  enviar(method, params = {}, sessionId) {
    const id = ++this.seq;
    const mensagem = { id, method, params };
    if (sessionId) mensagem.sessionId = sessionId;
    this.soquete.send(JSON.stringify(mensagem));
    return new Promise((resolve, reject) => {
      this.pendentes.set(id, { resolve, reject });
    });
  }
}

function esperarPorta(proc) {
  return new Promise((resolve, reject) => {
    let saida = '';
    let aberto = false;
    const timer = setTimeout(() => {
      if (!aberto) reject(new Error(`o navegador não abriu a porta de depuração: ${saida.slice(-500)}`));
    }, 15000);
    const ler = (chunk) => {
      saida += chunk.toString();
      const achado = saida.match(/DevTools listening on (ws:\/\/\S+)/);
      if (achado && !aberto) {
        aberto = true;
        clearTimeout(timer);
        resolve(achado[1]);
      }
    };
    proc.stdout.on('data', ler);
    proc.stderr.on('data', ler);
    proc.once('exit', (codigo) => {
      if (aberto) return;
      clearTimeout(timer);
      reject(new Error(`navegador encerrou antes de abrir (código ${codigo}): ${saida.slice(-500)}`));
    });
  });
}

async function lerPagina(cdp, sessionId) {
  const avaliacao = await cdp.enviar('Runtime.evaluate', {
    expression: `(() => {
      if (!document.body || document.readyState === 'loading') return null;
      const visivel = (el) => {
        if (el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
        const estilo = getComputedStyle(el);
        if (estilo.display === 'none' || estilo.visibility === 'hidden') return false;
        const rect = el.getBoundingClientRect();
        return rect.width >= 1 && rect.height >= 1;
      };
      const candidatos = [...document.querySelectorAll('button, a[href], input[type="submit"], input[type="button"], [role="button"], li')];
      const controles = candidatos.filter((el) => {
        if (!visivel(el)) return false;
        if (el.tagName === 'LI' && el.querySelector('input, button, a, textarea, select')) return false;
        const texto = (el.innerText || el.value || el.textContent || '').replace(/\\s+/g, ' ').trim();
        return texto.length > 0 && texto.length <= 120;
      });
      controles.forEach((el, indice) => el.setAttribute('data-navegacao', 'c' + indice));
      const botoes = controles.map((el) => ({
        id: el.getAttribute('data-navegacao'),
        texto: (el.innerText || el.value || el.textContent || '').replace(/\\s+/g, ' ').trim(),
      })).filter((botao) => botao.texto);
      return {
        titulo: document.title,
        url: location.href,
        texto: document.body.innerText,
        botoes,
        pronto: document.readyState === 'complete',
      };
    })()`,
    returnByValue: true,
  }, sessionId);
  if (avaliacao.exceptionDetails) {
    throw new Error(avaliacao.exceptionDetails.text || 'falha ao ler a página');
  }
  return avaliacao.result?.value ?? null;
}

async function ate(fn, timeoutMs, descricao) {
  const inicio = Date.now();
  while (Date.now() - inicio < timeoutMs) {
    const valor = await fn();
    if (valor) return valor;
    await new Promise((resolver) => setTimeout(resolver, 50));
  }
  throw new Error(descricao);
}

async function clicar(cdp, sessionId, id, textoCampo) {
  const avaliacao = await cdp.enviar('Runtime.evaluate', {
    expression: `(() => {
      const el = document.querySelector('[data-navegacao=' + JSON.stringify(${JSON.stringify(id)}) + ']');
      if (!el) return null;
      const form = el.form || el.closest('form');
      if (form) {
        for (const campo of form.querySelectorAll('input, textarea')) {
          const tipo = (campo.type || 'text').toLowerCase();
          const editavel = campo.tagName === 'TEXTAREA' || ['text', 'search', 'email', 'url', 'tel', 'password'].includes(tipo);
          if (!editavel || campo.disabled || campo.readOnly) continue;
          if ((campo.value || '').trim()) continue;
          if (!campo.required && campo.getAttribute('aria-required') !== 'true') continue;
          campo.focus();
          campo.value = ${JSON.stringify(textoCampo || '')};
          campo.dispatchEvent(new Event('input', { bubbles: true }));
          campo.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }
      el.scrollIntoView({ block: 'center', inline: 'center' });
      const rect = el.getBoundingClientRect();
      return {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
        largura: rect.width,
        altura: rect.height,
      };
    })()`,
    returnByValue: true,
  }, sessionId);
  const caixa = avaliacao.result?.value;
  if (!caixa || caixa.largura < 1 || caixa.altura < 1) {
    throw new Error('o controle não está visível para o clique');
  }
  const base = { x: Math.round(caixa.x), y: Math.round(caixa.y), button: 'left', pointerType: 'mouse' };
  await cdp.enviar('Input.dispatchMouseEvent', { ...base, type: 'mouseMoved' }, sessionId);
  await cdp.enviar('Input.dispatchMouseEvent', { ...base, type: 'mousePressed', clickCount: 1, buttons: 1 }, sessionId);
  await cdp.enviar('Input.dispatchMouseEvent', { ...base, type: 'mouseReleased', clickCount: 1, buttons: 0 }, sessionId);
}

export async function comNavegador(link, fn) {
  const chrome = await resolverChrome();
  const dir = await mkdtemp(join(tmpdir(), 'navegacao-sessao-'));
  const proc = spawn(chrome.binario, [
    '--headless=new',
    '--disable-gpu',
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--remote-debugging-port=0',
    '--remote-debugging-address=127.0.0.1',
    '--remote-allow-origins=*',
    `--user-data-dir=${dir}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--disable-background-networking',
    '--disable-sync',
    '--disable-translate',
    '--mute-audio',
    '--window-size=1280,800',
    '--lang=pt-BR',
    'about:blank',
  ], { stdio: ['ignore', 'pipe', 'pipe'], detached: true });
  let soquete;
  try {
    const wsUrl = await esperarPorta(proc);
    soquete = new WebSocket(wsUrl);
    await new Promise((resolve, reject) => {
      soquete.addEventListener('open', resolve, { once: true });
      soquete.addEventListener('error', () => reject(new Error('não conectou ao navegador')), { once: true });
    });
    const cdp = new ClienteCdp(soquete);
    const { targetId } = await cdp.enviar('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await cdp.enviar('Target.attachToTarget', { targetId, flatten: true });
    await cdp.enviar('Page.enable', {}, sessionId);
    await cdp.enviar('Runtime.enable', {}, sessionId);
    await cdp.enviar('Emulation.setDeviceMetricsOverride', {
      width: 1280,
      height: 800,
      deviceScaleFactor: 1,
      mobile: false,
    }, sessionId);
    await cdp.enviar('Page.navigate', { url: link }, sessionId);
    return await fn({
      versao: chrome.versao,
      async ler() {
        return ate(
          async () => {
            const visivel = await lerPagina(cdp, sessionId);
            if (visivel?.pronto && visivel.texto?.trim() && visivel.botoes?.length) return visivel;
            return null;
          },
          10000,
          'não foi possível ler a página aberta',
        );
      },
      async clicar(id, textoCampo) {
        await clicar(cdp, sessionId, id, textoCampo);
      },
      async lerDepois(antes) {
        const textoAntes = String(antes.texto || '').replace(/\s+/g, ' ').trim();
        return ate(
          async () => {
            const visivel = await lerPagina(cdp, sessionId);
            if (!visivel?.texto?.trim()) return null;
            const texto = visivel.texto.replace(/\s+/g, ' ').trim();
            if (visivel.titulo !== antes.titulo || visivel.url !== antes.url || texto !== textoAntes) return visivel;
            return null;
          },
          8000,
          'a ação não mudou a página',
        );
      },
    });
  } finally {
    try { soquete?.close(); } catch { /* o processo encerra a conexão */ }
    try { process.kill(-proc.pid, 'SIGKILL'); } catch { /* o grupo já encerrou */ }
    try { proc.kill('SIGKILL'); } catch { /* o processo já encerrou */ }
    await new Promise((resolve) => {
      if (proc.exitCode !== null || proc.signalCode !== null) resolve();
      else proc.once('exit', resolve);
    });
    for (let tentativa = 0; tentativa < 5; tentativa += 1) {
      try {
        await rm(dir, { recursive: true, force: true });
        break;
      } catch {
        await new Promise((resolver) => setTimeout(resolver, 40));
      }
    }
  }
}
