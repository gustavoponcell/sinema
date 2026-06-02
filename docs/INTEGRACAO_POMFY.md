# Integracao Pomfy

## Papel

Pomfy entra como opcao alternativa de reproducao para titulos que ja existem no
SÃ­nema. Ela nao substitui a SuperFlixAPI como catalogo principal e nao adiciona
itens novos automaticamente nas telas de catalogo ou busca.

## Endpoints documentados

Base URL:

```text
https://api.pomfy.stream
```

Players:

```text
GET /filme/{id}
GET /serie/{id}/{temp}/{ep}
```

Catalogos de disponibilidade:

```text
GET /lista?tipo=filmes&formato=json
GET /lista?tipo=series&formato=json
```

Hashes documentados:

- `#eplist`;
- `#cor:HEX`.

## Disponibilidade

- `filme`: disponivel quando o ID TMDB aparece em `tipo=filmes`.
- `serie`: disponivel quando o ID TMDB aparece em `tipo=series`.
- `anime` e `dorama`: podem aparecer como Pomfy quando o ID esta em
  `tipo=series`, com a decisao documentada de tratar o conteudo como serie no
  provider.
- IDs da resposta e do cache sao normalizados como string, aceitando valores
  numericos, strings ou objetos com campo `id`/`tmdb_id`.
- A disponibilidade pode aparecer como badge de player em resultados de busca e
  detalhes, sem abrir iframe ou registrar historico.
- A disponibilidade retorna `ProviderAvailability` com `status=confirmed` e
  `source=pomfy_catalog` quando a lista Pomfy atual confirma o ID.
- Quando a confirmacao vem de cache local valido ou expirado usado como
  fallback, a fonte informada e `cache`.
- A montagem da URL do iframe ocorre somente na abertura real do player, pelos
  metodos de embed do provider.

Em 2026-06-01, o ID `121787` de Takt Op. Destiny nao apareceu na lista real
`/lista?tipo=series&formato=json`, nem no cache local valido. Por isso Pomfy nao
e exibido para esse anime ate que a propria lista Pomfy passe a informar esse ID.

## Cache

As listas de IDs usam `CacheCatalogo` com chaves:

- `pomfy:filmes`;
- `pomfy:series`.

TTL configuravel:

```env
POMFY_CATALOG_CACHE_MINUTES=60
```

Cache expirado pode ser usado como fallback se a API falhar.

## Configuracao

```env
POMFY_ENABLED=true
POMFY_BASE_URL=https://api.pomfy.stream
POMFY_CATALOG_CACHE_MINUTES=60
POMFY_TIMEOUT_SECONDS=6.0
POMFY_PLAYER_COLOR=
POMFY_SHOW_EPISODE_LIST=false
```

## Limites

- Nao ha autenticacao, rate limit ou SLA documentado no material de referencia.
- O SÃ­nema usa somente iframe/webview documentado.
- Nao ha scraping, proxy, download ou extracao de stream.
