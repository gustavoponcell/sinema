# Configuração das APIs

## Visão Geral

O Sínema usa providers externos apenas por endpoints documentados e players incorporados. Nenhum vídeo é baixado, armazenado, proxyado ou extraído.

- SuperFlix é o provider principal de catálogo e player.
- TMDB é opcional e melhora metadados, busca e episódios.
- Pomfy é alternativa de reprodução para IDs TMDB confirmados nas listas Pomfy.
- BetterFlix é alternativa de reprodução confirmada por recentes ou tentativa manual configurada.
- Canais ao vivo usam endpoints JSON documentados da SuperFlix.

## `.env`

Copie o arquivo de exemplo:

```powershell
copy .env.example .env
```

Preencha valores reais somente no `.env` local. Não commit tokens, keys ou secrets.

## SuperFlix

Variáveis principais:

- `SUPERFLIX_BASE_URL`
- `SUPERFLIX_TIMEOUT`
- `SUPERFLIX_CATALOG_CACHE_MINUTES`
- `SUPERFLIX_SEARCH_TIMEOUT_SECONDS`
- `SUPERFLIX_PLAYER_SECURITY_MODE`
- `SUPERFLIX_PLAYER_HIDE_EXTERNAL_LINK`
- `SUPERFLIX_HIDE_INTERNAL_EPISODE_LIST`

O modo funcional padrão do player é `nolink_only`. O Sínema preserva as rotas oficiais do provider para filmes e episódios.

## TMDB

Variáveis principais:

- `TMDB_API_TOKEN`
- `TMDB_LANGUAGE`
- `TMDB_REGION`
- `TMDB_CACHE_TTL_HOURS`
- `TMDB_TIMEOUT`
- `TMDB_SEARCH_TIMEOUT_SECONDS`

Sem token, a aplicação funciona com metadados limitados e placeholders. Com token, o TMDB melhora capas, sinopses, busca, temporadas e lista local de episódios.

## Pomfy

Variáveis principais:

- `POMFY_ENABLED`
- `POMFY_BASE_URL`
- `POMFY_CATALOG_CACHE_MINUTES`
- `POMFY_TIMEOUT_SECONDS`
- `POMFY_PLAYER_COLOR`
- `POMFY_SHOW_EPISODE_LIST`

Pomfy usa IDs TMDB. Filmes são confirmados por `filmes`; séries, animes e doramas são confirmados por `series`.

Atualize a disponibilidade com:

```powershell
python manage.py refresh_provider_availability --provider pomfy
```

## BetterFlix

Variáveis principais:

- `BETTERFLIX_ENABLED`
- `BETTERFLIX_BASE_URL`
- `BETTERFLIX_TIMEOUT_SECONDS`
- `BETTERFLIX_RECENTS_CACHE_MINUTES`
- `BETTERFLIX_SHOW_UNKNOWN_PROVIDER`
- `BETTERFLIX_DEFAULT_SOURCE`
- `BETTERFLIX_B2B_KEY`
- `BETTERFLIX_APP_ID`

BetterFlix é confirmado por endpoints de recentes. Chaves B2B/App são opcionais, dependem de autorização do provider e devem permanecer somente no `.env`.

## Canais

Variáveis principais:

- `SUPERFLIX_CHANNELS_CACHE_MINUTES`
- `SUPERFLIX_CHANNELS_TIMEOUT_SECONDS`
- `CHANNELS_PAGE_SIZE`
- `CHANNELS_MAX_PROVIDER_PAGES`
- `CHANNELS_BLOCK_ADULT_CONTENT`
- `CHANNELS_BLOCKED_CATEGORIES`
- `CHANNELS_BLOCKED_KEYWORDS`

O bloqueio adulto fica ativado por padrão. Categorias são normalizadas a partir do endpoint de categorias e dos próprios canais.

Atualize canais com:

```powershell
python manage.py refresh_channels
```

## Diagnóstico e Manutenção

Comandos úteis:

```powershell
python manage.py check
python manage.py refresh_catalog --all
python manage.py refresh_provider_availability --all
python manage.py warm_metadata --missing-only --limit 100
python manage.py clear_expired_cache
```
