# Integracao BetterFlix

## Papel

BetterFlix entra como opcao alternativa de player para titulos ja existentes no
SÃ­nema. Como nao ha catalogo completo de filmes/series no documento de
referencia, a disponibilidade confirmada depende dos endpoints JSON de
recentes.

## Endpoints documentados

Base:

```text
https://betterflix.click
```

Player:

```text
GET /api/player?id=TMDB_ID&type=movie
GET /api/player?id=TMDB_ID&type=tv&season=1&episode=1
GET /api/player?id=CANAL_ID&type=channel
```

Recentes:

```text
GET /api/recents
GET /api/recents/movies
GET /api/recents/series
GET /api/recents/episodes
```

Parametros documentados de player:

- `id`;
- `type`;
- `season`;
- `episode`;
- `source`;
- `key`;
- `app_id`.

## Disponibilidade

- Filmes: disponivel quando o ID aparece em `/api/recents/movies`.
- Series, animes e doramas: disponivel quando o ID aparece em
  `/api/recents/series`.
- Quando o ID nao aparece nos recentes, o status padrao e indisponivel.
- Se `BETTERFLIX_SHOW_UNKNOWN_PROVIDER=true`, o SÃ­nema pode mostrar
  BetterFlix como opcao "Pode funcionar", mas esse estado nao conta como
  disponibilidade confirmada para abertura direta.

- A disponibilidade retorna `ProviderAvailability`.
- IDs encontrados nos recentes usam `status=confirmed` com fonte
  `betterflix_recents` ou `cache`.
- A tentativa manual usa `status=unknown` com fonte `manual_try`.
- A camada de disponibilidade nao monta iframe; a URL e gerada apenas quando o
  usuario abre uma opcao de reproducao.

## Cache

As listas de recentes usam `CacheCatalogo` com chaves como:

- `betterflix:recents:movies:page:1:limit:100`;
- `betterflix:recents:series:page:1:limit:100`.

TTL configuravel:

```env
BETTERFLIX_RECENTS_CACHE_MINUTES=30
```

## Configuracao

```env
BETTERFLIX_ENABLED=true
BETTERFLIX_BASE_URL=https://betterflix.click
BETTERFLIX_TIMEOUT_SECONDS=6.0
BETTERFLIX_RECENTS_CACHE_MINUTES=30
BETTERFLIX_SHOW_UNKNOWN_PROVIDER=true
BETTERFLIX_DEFAULT_SOURCE=
BETTERFLIX_B2B_KEY=
BETTERFLIX_APP_ID=
```

## Seguranca e licencas

`BETTERFLIX_B2B_KEY` e `BETTERFLIX_APP_ID` devem ficar apenas no `.env`. Se uma
chave for necessaria na query string do iframe, ela sera enviada ao navegador
local por exigencia do proprio player. Use somente em ambiente autorizado.

O SÃ­nema nao registra chaves em logs e nao exibe esses valores como texto de
interface.

## Limites

- O acesso direto pode depender de Referer/dominio em licencas B2B/Ad-Free.
- Canais BetterFlix e jogos/eventos nao foram integrados nesta etapa.
- Nao ha scraping, proxy, download ou extracao de stream.

## Diagnostico de exibicao

BetterFlix pode nao aparecer quando `BETTERFLIX_SHOW_UNKNOWN_PROVIDER=false` e o
ID nao esta nos recentes cacheados. A configuracao local atual usa
`BETTERFLIX_SHOW_UNKNOWN_PROVIDER=true` para exibir BetterFlix como tentativa
manual. Esse estado aparece como "Pode funcionar" e nao conta como
disponibilidade confirmada para abertura direta.

BetterFlix nao participa da filtragem de canais adultos nesta etapa. A filtragem
implementada fica na camada de canais SuperFlix, que e a fonte atual da pagina
`/canais/`.
