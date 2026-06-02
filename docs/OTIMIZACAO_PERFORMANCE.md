# Otimizacao de Performance

## Gargalos encontrados

- Busca textual dependia diretamente da SuperFlixAPI e podia esperar ate o
  timeout.
- Busca nao tinha cache local.
- Cards sem metadados podiam disparar ate 24 chamadas sequenciais de detalhes
  TMDB por pagina.
- Escritas de `Midia` e `CacheMetadata` durante GET aumentavam o risco de
  `database is locked` no SQLite.

## Correcoes aplicadas

- `CatalogSearchService` responde primeiro com dados locais/cacheados.
- `CachePesquisa` reduz chamadas repetidas para a mesma busca.
- Busca local usa `SearchIndexService` em memoria sobre `Midia`, `CacheMetadata`
  e caches de providers, sem migration nova.
- Ranking local prioriza titulo exato, prefixo, ocorrencia no titulo, alias ou
  titulo original, poster, quantidade de providers, ano compativel e pequeno
  bonus para itens da biblioteca local.
- Busca TMDB usa endpoints de search e reaproveita os metadados retornados, sem
  detalhes item a item.
- Resultados TMDB sao cruzados com `CacheCatalogo` para preservar SuperFlix como
  fonte da disponibilidade.
- `VisibleMetadataEnricher` limita chamadas remotas de detalhes por
  `CARD_METADATA_REMOTE_LIMIT`.
- Cards sem metadados depois da primeira renderizacao sao preenchidos por HTMX
  em lotes pequenos, limitados por `CARD_METADATA_ASYNC_BATCH_SIZE` e
  `CARD_METADATA_ASYNC_MAX_BATCHES_PER_PAGE`.
- Views de catalogo registram tempo total, itens renderizados e origem da busca
  em `logs/cinelocal.log`.
- Catalogos e busca agora usam paginacao server-side. A ordem e: obter lista,
  aplicar filtros existentes, paginar, enriquecer somente os cards da pagina
  atual e renderizar.
- Disponibilidade de Pomfy e BetterFlix usa cache curto em `CacheCatalogo` para
  evitar chamadas remotas repetidas a cada abertura do player.
- Disponibilidade Pomfy normaliza IDs como string e pode usar cache expirado
  como fallback quando a API falha.
- Badges de providers na busca usam modo cache-only para evitar chamadas remotas
  por card.
- Providers reutilizam consultas dentro da mesma requisicao para evitar chamadas
  repetidas quando a disponibilidade precisa ser verificada fora da busca.
- Canais adultos sao filtrados no servico antes da paginacao e do player,
  evitando que a interface conte ou renderize itens bloqueados.
- Comandos manuais de manutencao permitem aquecer metadados e renovar caches sem
  executar tarefas automaticas ao iniciar o servidor:
  - `warm_metadata`;
  - `clear_expired_cache`;
  - `refresh_catalog`;
  - `refresh_provider_availability`.

Esses comandos preservam a performance percebida porque movem trabalho pesado
para uma acao manual opcional e continuam respeitando limites, cache e timeouts.

## Benchmark local

Medições com Django test client em 2026-05-26, usando o estado local do cache:

| Rota | Estado do cache | Antes (ms) | Depois (ms) | Chamadas SuperFlix | Chamadas TMDB | Queries SQLite | Observacao |
|---|---|---:|---:|---:|---:|---:|---|
| `/` | quente/parcial | 3257 | 536 | 0 sem refresh | limitado | 26 | Home usa cache existente antes de tentar rede. |
| `/filmes/` | cache valido | 1148 | 183 | 0 sem refresh | 0-4 detalhes | 6 | Cache-first evita espera da SuperFlix expirada. |
| `/series/` | cache valido | 1047 | 81 | 0 sem refresh | 0-4 detalhes | 6 | Sem espera de rede. |
| `/animes/` | cache valido | 1044 | 66 | 0 sem refresh | 0-4 detalhes | 6 | Sem espera de rede. |
| `/doramas/` | cache valido | 8799 | 49 | 0 sem refresh | 0-4 detalhes | 6 | Queda principal: evitou 24 detalhes TMDB e 208 queries. |
| `/buscar/?q=DOM` | frio | 10919 | 2400 | 0 | 2 search | 36 | Nao dependeu da busca textual SuperFlix. |
| `/buscar/?q=DOM` | cache busca | 10919 | 16 | 0 | 0 | 5 | Servico de busca respondeu em 6 ms. |
| `/favoritos/` | local | 4 | 7 | 0 | 0 | 1 | Sem alteracao relevante. |
| `/historico/` | local | 13 | 19 | 0 | 0 | 1 | Sem alteracao relevante. |
| `/continuar-assistindo/` | local | 8 | 22 | 0 | 0 | 2 | Sem alteracao relevante. |
| `/midia/filme/259693/` | metadata cache | 564 | 193 | 0 | cache/detalhe se expirado | 10 | Cliente HTTP lazy reduziu custo fixo. |
| `/assistir/filme/259693/` | local | 467 | 141 | 0 | 0 | 5 | Player preservado. |

Os numeros dependem da maquina, estado do cache e disponibilidade externa.
