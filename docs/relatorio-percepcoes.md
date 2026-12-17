# Relatório de percepções

Ao final da rodada, este relatório lê o JSON da navegação (versão 1) e
escreve, em português, o que cada usuário sintético percebeu em relação
ao objetivo informado. Há um bloco por usuário, com o `id` da rodada.
Percepção de usuário sintético não é apresentada como validada com
pessoas reais.

O gerador não calcula estado do motor e não chama LLM. Só organiza o
que já veio em `percebeu`, `pagina` e `acao`.

## Formato de entrada

Contrato da navegação para o relatório (`#39` → `#40`). Um item em
`usuarios` por usuário, com o mesmo `id` da rodada. O `percurso` de um
usuário não entra no item de outro. Cada turno traz `turno`, `pagina`,
`acao`, `percebeu` e `instrucoes` já atualizadas. Textos em português.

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
          "pagina": "url ou título visto",
          "acao": "o que o usuário fez na interface",
          "percebeu": "o que esse usuário percebeu neste turno",
          "instrucoes": "instruções dele depois desta interação"
        }
      ]
    }
  ]
}
```

| Campo | Papel |
|---|---|
| `versao` | Inteiro `1`. Outra versão não gera relatório. |
| `link` | URL da página da rodada. |
| `objetivo` | Objetivo informado. O relatório fala das percepções em relação a este texto. |
| `usuarios` | Lista com um item por usuário. `id` não se repete. |
| `usuarios[].id` | O mesmo `id` da rodada. |
| `usuarios[].nome` | Nome distinto daquele usuário. |
| `usuarios[].percurso` | Turnos só daquele usuário, na ordem registrada. |
| `percurso[].turno` | Inteiro ≥ 1, sem repetir dentro do usuário. |
| `percurso[].pagina` | URL ou título visto naquele turno. |
| `percurso[].acao` | O que o usuário fez na interface. |
| `percurso[].percebeu` | O que esse usuário percebeu nesse turno. |
| `percurso[].instrucoes` | Instruções dele depois desta interação. Obrigatório na entrada; o relatório não as trata como percepção. |

Campos extras são ignorados. `objetivo`, `link`, `id`, `nome` e os textos
do turno não podem ser vazios nem conter quebra de linha.

## Exemplo local

`relatorio/exemplo/rodada.json` é uma rodada fictícia com N = 2 (`u1` Lia
Campos e `u2` Rui Pacheco), link local e o objetivo «Verificar se o preço
do plano anual aparece antes do cadastro». Nomes, páginas e percepções
são de exemplo. Não são pessoas reais e não são registro de navegador.

```sh
python3 -m relatorio relatorio/exemplo/rodada.json
```

## Saída

Texto em português, nesta ordem:

1. Objetivo informado e link da rodada.
2. A ressalva «Essas percepções não foram validadas com pessoas reais.»
3. Uma seção por usuário, na ordem de `usuarios`, com o título
   `## Nome (id)`. A seção cita o objetivo e só o percurso daquele `id`:
   página, ação e o que o usuário sintético percebeu em relação ao objetivo.

## Prova e integração

`app/tests/test_relatorio_rodada.py` sobe o servidor real numa porta
efêmera, confere `GET /` e gera o relatório com `python3 -m relatorio`
sobre estes percursos de exemplo. O link da rodada no teste aponta para
esse servidor. Isso não abre navegador e não percorre a interface.

Quando a navegação (`#39`) estiver na `main`, o JSON real — neste mesmo
formato, com páginas vistas, ações e percepções separadas por usuário —
substitui o exemplo. O comando continua `python3 -m relatorio <rodada.json>`.
A prova com navegador real fica para essa integração.
