# Estrategia de Busca

## Diagnostico

Em 2026-05-26, os endpoints textuais da SuperFlixAPI foram testados com termos
reais do catalogo, incluindo `DOM`, `dorama`, `Invocacao do Mal 2` e
`Takt Op. Destiny`.

Resultados observados:

- `/lista?category=pesquisa&q=TERMO&format=json` atingiu `ReadTimeout` em
  varias tentativas;
- `/lista?category=busca&q=TERMO&limit=24&format=json` tambem atingiu
  `ReadTimeout`;
- em uma resposta valida, `category=pesquisa` retornou `channels/events`, que
  nao representa filmes, series, animes ou doramas do MVP.

Conclusao: a busca nao pode depender exclusivamente da chamada textual da
SuperFlixAPI.

## Fluxo final

`CatalogSearchService` aplica camadas:

1. termo curto e ignorado sem chamar rede;
2. busca local otimizada com `SearchIndexService`;
3. cache valido em `CachePesquisa`;
4. busca TMDB por `/search/movie` e `/search/tv`, quando ha token;
5. intersecao dos IDs TMDB com `CacheCatalogo` da SuperFlixAPI;
6. fallback SuperFlix limitado com timeout curto;
7. cache expirado ou resultado local se a rede falhar.

SuperFlixAPI continua definindo disponibilidade. TMDB apenas ajuda a encontrar
titulo, capa e ano para IDs ja disponiveis no catalogo SuperFlix.

## Otimizacao local

A busca local continua sem migration nova. `SearchIndexService` monta um indice
em memoria a partir de `Midia`, `CacheMetadata`, `CacheCatalogo`, favoritos e
Minha Lista.

A normalizacao central remove acentos, coloca em lowercase, remove pontuacao
excessiva, normaliza espacos e separa ano do termo. Assim, `Invocacao` encontra
titulos com ou sem acento, e buscas como `Matrix 1999` usam `Matrix` para
correspondencia e `1999` como criterio de ranking.

Ranking aplicado:

1. titulo exato;
2. titulo comeca com o termo;
3. titulo contem o termo;
4. titulo original ou alias contem o termo;
5. item com poster antes de item sem poster;
6. mais opcoes de player confirmadas antes de menos opcoes;
7. ano compativel quando o termo contem ano;
8. pequeno bonus para favorito/Minha Lista.

`SearchIndex` persistente e SQLite FTS5 nao foram implementados. A decisao atual
evita migration e dependencia de suporte FTS5 no Windows enquanto o volume local
de `Midia` ainda e pequeno. Um model dedicado ou FTS5 permanece como melhoria
futura se o banco local crescer bastante.

## Cache

`CachePesquisa` salva somente resultados normalizados:

- chave por termo normalizado e limite;
- validade por `SEARCH_CACHE_MINUTES`, padrao `15`;
- `?refresh=1` forca nova tentativa;
- cache expirado pode ser usado como fallback quando provedores falham.

## Limites

- resultados visiveis: `SEARCH_RESULT_LIMIT`, padrao `24`;
- tamanho de pagina: `SEARCH_PAGE_SIZE`, padrao `24`;
- limite de lote para paginacao: `SEARCH_MAX_PROVIDER_PAGES`, padrao `5`;
- tamanho minimo do termo: `SEARCH_MIN_QUERY_LENGTH`, padrao `2`;
- timeout SuperFlix de busca: `SUPERFLIX_SEARCH_TIMEOUT_SECONDS`, padrao `4.0`;
- timeout TMDB de busca: `TMDB_SEARCH_TIMEOUT_SECONDS`, padrao `4.0`.

## Logs

Exemplo:

```text
catalogo.search query="takt" source=tmdb_intersection superflix_ms=0 tmdb_calls=2 total_ms=1349 results=3 superflix_timeout=false
```

Logs nao incluem tokens, headers Authorization, cookies ou corpos completos de
respostas.

## Paginacao

A view de busca solicita um lote limitado de resultados normalizados e pagina no
servidor com `?page=N`. O cache de pesquisa salva esse lote normalizado, nao
respostas HTTP brutas. Ao trocar de pagina, a interface renderiza somente os
cards da pagina atual e nao faz chamadas de detalhes TMDB item a item.

Badges de providers na busca usam modo cache-only: SuperFlix e inferida pelo
catalogo principal, Pomfy e BetterFlix sao lidos de `CacheCatalogo`, e nenhuma
chamada remota e disparada por card apenas para exibir badges.
