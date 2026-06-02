# Qualidade e testes

## Objetivo

O Sínema depende de provedores externos que podem mudar formato, demorar ou
retornar HTML/JSON inesperado. A estrategia de qualidade evita que essas falhas
quebrem a aplicacao local.

## Fixtures sanitizadas

As fixtures ficam em `tests/fixtures/providers/` e representam contratos
minimos dos provedores:

- `superflix`: catalogos de IDs, canais, categorias e HTML inesperado;
- `pomfy`: listas de filmes/series e JSON invalido;
- `betterflix`: recentes de filmes/series e amostra de player;
- `tmdb`: detalhes de filme, TV, temporada e buscas.

Elas nao incluem tokens, cookies, streams, HTML sensivel ou URLs internas de
video.

As fixtures de canais incluem categorias com variacoes de acento e plural para
testar a normalizacao de chips e filtros, como `Noticias`/`Notícias`,
`Series`/`Séries`, `Ingles`/`Inglês` e `Canais Abertos`.

## Testes de contrato

`tests/test_provider_contracts.py` usa `httpx.MockTransport`, sem rede real, para
validar:

- normalizacao de IDs como string e numero;
- canais com `embed_url`;
- categorias;
- campos ausentes;
- ausencia de poster, backdrop e sinopse;
- HTML inesperado;
- JSON invalido;
- timeouts;
- redacao de `key` e `app_id` BetterFlix em logs.

Os testes de canais tambem cobrem:

- uniao de categorias do endpoint com categorias reais dos canais;
- deduplicacao por slug normalizado;
- preservacao do bloqueio adulto;
- garantia de que categorias normais nao sejam removidas por falso positivo;
- fallback local quando `genre` remoto falha ou retorna vazio;
- variacoes de slug/nome com e sem acento.

Esses testes verificam os clientes e normalizadores isolados. As views continuam
cobertas pelos testes dos apps.

## Checks customizados

`core/checks.py` roda junto com `python manage.py check` e valida configuracoes
locais nao sensiveis:

- `PROVIDER_PRIORITY`;
- `DEFAULT_PLAYBACK_PROVIDER`;
- `PREFERRED_PLAYBACK_PROVIDER`;
- URLs base HTTP/HTTPS;
- timeouts e page sizes positivos;
- `BETTERFLIX_DEFAULT_SOURCE`;
- `POMFY_PLAYER_COLOR`;
- listas de bloqueio adulto de canais.

Os checks nao exibem nem validam valores secretos.

## Constantes centrais

`core/constants.py` centraliza:

- `MEDIA_TYPES`;
- `ORDERED_MEDIA_TYPES`;
- `EPISODIC_MEDIA_TYPES`;
- `PROVIDER_IDS`;
- `BETTERFLIX_SOURCES`.

O objetivo e reduzir divergencia entre services, providers, resolver e checks
sem criar acoplamento com templates ou views.

## Redacao de logs

`RedactSecretsFilter` mascara:

- Bearer tokens;
- parametros `api_token`;
- parametros `key`;
- parametros `app_id`;
- valores de `TMDB_API_TOKEN`;
- valores de `BETTERFLIX_B2B_KEY`;
- valores de `BETTERFLIX_APP_ID`.

## Validacao recomendada

```powershell
python manage.py check
python manage.py makemigrations --check
pytest
ruff check .
npm run build
```
