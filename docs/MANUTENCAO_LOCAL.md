# Manutencao Local

## Objetivo

Comandos manuais ajudam a aquecer metadados, renovar catalogos e limpar caches
sem adicionar Celery, Redis, filas ou tarefas automaticas.

Eles nao rodam ao iniciar o servidor. Execute apenas quando quiser preparar o
banco local ou resolver cache expirado.

## Aquecer metadados TMDB

```powershell
python manage.py warm_metadata --category filme --pages 5
python manage.py warm_metadata --category serie --pages 3
python manage.py warm_metadata --missing-only
python manage.py warm_metadata --limit 100
```

Regras:

- usa IDs ja salvos em `CacheCatalogo`;
- respeita paginas locais de `SEARCH_PAGE_SIZE`;
- por padrao processa apenas uma pagina por categoria;
- `--limit` limita o total por categoria;
- nao chama TMDB se `TMDB_API_TOKEN` estiver vazio;
- com `--missing-only`, pula `CacheMetadata` TMDB ainda valido;
- falhas de um item sao registradas e nao abortam o lote inteiro;
- nao baixa, proxyia ou armazena video.

## Limpar caches expirados

```powershell
python manage.py clear_expired_cache
python manage.py clear_expired_cache --include-catalog
```

Sem flag, remove apenas:

- `CacheMetadata` expirado;
- `CachePesquisa` expirado;
- `CacheTemporada` expirado.

Com `--include-catalog`, remove tambem `CacheCatalogo` expirado.

## Atualizar catalogo SuperFlix

```powershell
python manage.py refresh_catalog --category filme
python manage.py refresh_catalog --category serie
python manage.py refresh_catalog --all
```

O comando chama `SuperFlixCatalogService` com `force_refresh=True` e atualiza
somente `CacheCatalogo`. Favoritos, Minha Lista, historico e progresso nao sao
alterados.

## Atualizar disponibilidade de providers

```powershell
python manage.py refresh_provider_availability --provider pomfy
python manage.py refresh_provider_availability --provider betterflix
python manage.py refresh_provider_availability --all
```

O comando atualiza apenas listas/recents:

- `pomfy:filmes`;
- `pomfy:series`;
- `betterflix:recents:movies:page:1:limit:100`;
- `betterflix:recents:series:page:1:limit:100`.

Ele nao monta iframe, nao abre player e nao registra historico/progresso.

## Quando usar

- Depois de configurar `TMDB_API_TOKEN`, rode `warm_metadata` para melhorar capas
  e titulos antes de navegar.
- Se catalogos estiverem desatualizados, rode `refresh_catalog`.
- Se opcoes de player alternativas nao aparecerem, rode
  `refresh_provider_availability`.
- Para reduzir dados expirados no SQLite, rode `clear_expired_cache`.

## Limites

- Os comandos dependem da disponibilidade externa dos provedores.
- `warm_metadata` nao busca catalogo novo; ele usa o cache local existente.
- `refresh_catalog` e `refresh_provider_availability` podem demorar se o
  provedor externo estiver lento.
- Nenhum comando deve ser usado para baixar, extrair ou armazenar streams.
