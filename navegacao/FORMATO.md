# Navegação da rodada

Cada usuário sintético da rodada abre o `link` num navegador real (Chrome em modo headless, controlado pelo fluxo via DevTools), com perfil e sessão próprios. Ele lê o que está visível e age na interface. As instruções parametrizadas mudam a cada turno conforme o que ele percebeu. Não é navegação por MCP. O controlador fica em Node e não entra como dependência pip do servidor Python.

A integração com a rodada (#38) e com o relatório (#40) fica para quando essas etapas estiverem na `main`. Até lá, a entrada é um JSON de exemplo neste formato e a saída é o percurso que o relatório vai ler.

## Entrada — rodada, versão 1

Arquivo de exemplo: `navegacao/exemplo/rodada.json`. O `link` desse arquivo é ilustrativo (`127.0.0.1:9`); a prova troca a porta pela da página local.

```json
{
  "versao": 1,
  "n": 2,
  "link": "http://127.0.0.1:porta/pagina-local",
  "objetivo": "texto do objetivo",
  "usuarios": [
    {
      "id": "u1",
      "nome": "nome distinto",
      "arquetipo": "explorador_produtos",
      "parametros": {
        "sensibilidade_preco": 4,
        "sensibilidade_tempo": 3,
        "orientacao_social": 6,
        "nivel_planejamento": 5,
        "tendencia_exploratoria": 9,
        "conhecimento_produtos": 8
      },
      "instrucoes": "instruções parametrizadas próprias, derivadas do perfil e do objetivo"
    }
  ]
}
```

- `usuarios` tem exatamente `n` itens, `n` >= 1.
- `id`, `nome` e o conjunto de `parametros` não se repetem entre usuários.
- `arquetipo` é o nome de um arquivo em `arquetipos/`, sem `.md`.
- `instrucoes` é o texto inicial daquele usuário. A navegação substitui esse texto a cada turno.
- O link precisa ser `http` ou `https`. A prova usa uma página local, sem provedor pago e sem dado real.

## Saída — percurso por usuário, versão 1

É o que a #40 lê para o relatório. Um item por usuário, com o mesmo `id` da rodada. Os percursos não se misturam.

```json
{
  "versao": 1,
  "link": "http://127.0.0.1:porta/pagina-local",
  "objetivo": "texto do objetivo",
  "usuarios": [
    {
      "id": "u1",
      "nome": "nome distinto",
      "percurso": [
        {
          "turno": 1,
          "pagina": "título visto — url",
          "acao": "o que o usuário fez na interface",
          "percebeu": "o que esse usuário percebeu neste turno",
          "instrucoes": "instruções dele depois desta interação"
        }
      ]
    }
  ]
}
```

- `pagina` junta o título visto e a URL, no formato `título — url`.
- `acao` descreve o controle acionado, em português, no formato `Clicou em «rótulo».`
- `percebeu` cita o título e o trecho visível que o perfil daquele usuário notou.
- `instrucoes` é o texto já atualizado depois do turno: inclui o que ele percebeu, o título que a interface mostrou em seguida e, quando ainda há um controle para avançar, `Próximo passo: acione «rótulo».`
- O fluxo para quando não há controle para avançar (botões cujo rótulo começa com `Voltar` não contam) ou ao chegar a 4 turnos.
- Textos em português.

## Comando

```sh
node navegacao/navegar.mjs --rodada navegacao/exemplo/rodada.json --saida /tmp/percurso.json
```

O navegador é o Chrome do ambiente (`CHROME_PATH` ou os binários conhecidos). Se não houver Chrome no Linux, o fluxo baixa o `chrome-headless-shell` público só para a prova local. Cada usuário abre um processo com `--user-data-dir` novo, então cookie e `localStorage` não passam de um usuário para o outro.

O controle lido não precisa de `id`: entram botões, links, itens de lista sem formulário dentro e controles com `role="button"` que estejam visíveis. Uma ação conta quando o título, a URL ou o texto visível mudam. O próximo controle evita repetir o que esse usuário já acionou e, quando algum controle combina com o perfil, o perfil decide antes do objetivo. As instruções citam o texto que apareceu depois da ação, sem linha formada só por rótulos de botões. A ação feita entra no percurso mesmo quando a página não muda. Se um usuário falha, o percurso dos outros ainda é gravado.
