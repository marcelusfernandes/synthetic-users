# Rodada de usuários sintéticos

Entrada que recebe um inteiro `N` maior ou igual a 1, um link e um objetivo, e gera `N` usuários sintéticos distintos. A saída é o JSON versão 1 que a navegação consome. Esta etapa ainda não abre o link.

## Comando

Na raiz do repositório:

```sh
python3 -m app.rodada --n 2 --link http://127.0.0.1:9/pagina-local --objetivo "texto do objetivo"
```

| Campo | Regra |
|---|---|
| `--n` | Inteiro maior ou igual a 1. Zero, negativo, fração, texto ou ausência do campo são recusados. |
| `--link` | Endereço `http` ou `https`, sem espaço. A rodada guarda o link e não o acessa. |
| `--objetivo` | Texto obrigatório. Entra nas instruções de cada usuário. |

A saída de sucesso vai para o stdout, com código 0. O stderr fica vazio. O mesmo pedido produz o mesmo JSON.

## Recusa de N inválido

Código de saída 2 e um objeto com `erro` em português, sem a lista de usuários:

```json
{"erro": "N deve ser um inteiro maior ou igual a 1"}
```

Link vazio, link sem `http`/`https` e objetivo vazio também terminam com código 2 e `erro` em português (`link não pode ser vazio`, `link inválido: informe um endereço http ou https`, `objetivo não pode ser vazio`).

## JSON versão 1

Contrato consumido pela navegação:

```json
{
  "versao": 1,
  "n": 2,
  "link": "http://127.0.0.1:9/pagina-local",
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

`usuarios` tem exatamente `n` itens.

| Campo | Significado |
|---|---|
| `versao` | Sempre `1` nesta etapa. |
| `id` | `u1`, `u2`, … Não se repete na rodada. |
| `nome` | Nome distinto. A primeira persona em `personas/` (hoje `mariana.json`) nomeia um único usuário. Os demais recebem o título do arquétipo; quando o arquétipo reaparece, o nome ganha `variação 2`, `variação 3`, e assim por diante. |
| `arquetipo` | Nome do arquivo em `arquetipos/`, sem `.md`. Os parâmetros saem da faixa publicada nesse arquivo. |
| `parametros` | Os seis inteiros do contrato. O conjunto não se repete entre usuários. |
| `instrucoes` | Texto inicial daquele usuário, com o perfil, os valores dos parâmetros, o link e o objetivo. A navegação seguinte reescreve esse texto a cada turno. |

Os números do exemplo acima ilustram o formato. O comando escolhe, em cada faixa real, um ponto determinístico que ainda não apareceu na mesma rodada.

## De onde vêm os perfis

Arquétipos em `arquetipos/*.md` (faixas, descrição, padrões de compra, comportamentos). Personas em `personas/*.json` (nome, bio e voz de um usuário da rodada). Nada é buscado em provedor externo e nenhum dado fora desses arquivos entra na rodada. O comando não calcula OCEAN, eixo, goodwill nem ruptura.

## Fora desta etapa

Abrir o link, percorrer a interface e entregar o relatório final ficam para a navegação e para o relatório. O motor (`phb/engine_v3.py`) e a calibração (`phb/config_v3_ideal.json`) não participam desta geração.
