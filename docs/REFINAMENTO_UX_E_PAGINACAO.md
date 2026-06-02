# Refinamento UX e Paginacao

## Objetivo

Refinar a interface comum do Sínema para reduzir textos técnicos, remover
controles redundantes e permitir navegar por mais titulos sem perder desempenho.

## Redundancias removidas

- A home deixou de exibir um segundo painel de busca, mantendo a busca na navbar
  e o CTA do hero.
- A pagina de player deixou de exibir controles de diagnostico de iframe e
  mensagens sobre modos internos. Esses modos continuam disponiveis por
  configuracao e query string para diagnostico, mas nao aparecem no fluxo comum.
- Cards deixaram de mostrar provider ou estado tecnico de metadados.
- Paginas de catalogo e busca deixaram de sugerir configuracao TMDB para o
  usuario comum.

## Linguagem da interface

Mensagens visiveis passam a falar em titulos, informacoes e reproducao, sem
expor nomes de API, cache, sandbox, provider ou localhost. Detalhes tecnicos
permanecem em logs e documentacao.

## Catalogos

As paginas `/filmes/`, `/series/`, `/animes/` e `/doramas/` usam paginacao
server-side:

1. obter catalogo normalizado;
2. aplicar filtros existentes;
3. paginar com `?page=N`;
4. enriquecer somente os itens da pagina atual;
5. renderizar cards e navegacao.

O tamanho padrao e `SEARCH_PAGE_SIZE=24`.

## Busca

A busca preserva a estrategia resiliente existente: local, cache, TMDB
intersectado com catalogo SuperFlix e fallback SuperFlix limitado. Para permitir
paginacao, a view solicita um lote seguro de resultados, definido por
`SEARCH_PAGE_SIZE * SEARCH_MAX_PROVIDER_PAGES`, e pagina esse lote no servidor.

O cache de pesquisa continua salvando resultados normalizados e nao armazena
tokens, streams ou respostas brutas.

## Generos e filtros

Nao ha rota visual de genero ativa nesta versao. Quando filtros forem expostos,
a mesma regra deve ser mantida: filtrar antes de paginar e enriquecer somente a
pagina atual.

## Performance

- Home continua limitada a 6 cards por secao.
- Catalogos e busca renderizam 24 cards por pagina por padrao.
- `VisibleMetadataEnricher` recebe apenas os itens visiveis.
- `CARD_METADATA_REMOTE_LIMIT` continua limitando chamadas de detalhes TMDB.
- Quando uma pagina possui mais cards sem cache do que esse limite inicial, a
  interface solicita metadados dos cards restantes por HTMX em lotes pequenos.
- A troca de pagina preserva query params e reutiliza cache quando disponivel.

## Limites

A busca paginada depende da quantidade de resultados retornados pelas camadas
atuais. Em consultas com poucos resultados disponiveis, pode haver apenas uma
pagina. A SuperFlixAPI continua sendo a fonte da disponibilidade do catalogo e
do player.
