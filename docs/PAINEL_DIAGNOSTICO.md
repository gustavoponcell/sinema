# Painel de Diagnostico

## Objetivo

O painel local de diagnostico ajuda a entender problemas de busca, providers,
caches, TMDB e canais durante desenvolvimento ou investigacao local.

Ele existe apenas para ambiente de debug:

- com `DEBUG=True`, as rotas respondem normalmente;
- com `DEBUG=False`, as views retornam 404;
- a interface comum do usuario nao exibe links para o painel.

## Rotas

- `/debug/sinema/`;
- `/debug/sinema/providers/<tipo>/<id>/`;
- `/debug/sinema/providers/<tipo>/<id>/<temporada>/<episodio>/`;
- `/debug/sinema/search/?q=...`;
- `/debug/sinema/cache/`;
- `/debug/sinema/channels/`;
- `/debug/sinema/tmdb/<tipo>/<id>/`.

## Telas

### Resumo

Mostra:

- `DEBUG` ativo;
- se o TMDB esta configurado, apenas como sim/nao;
- contagens de `Midia`, caches de catalogo, busca, metadados e temporadas;
- estado dos caches principais;
- configuracoes operacionais sem secrets;
- caminho do log local.

### Providers

Mostra a disponibilidade de SuperFlix, Pomfy e BetterFlix para uma midia.

O painel exibe `ProviderAvailability`, `status`, `reason`, `source`,
`selectable`, `confirmed`, `priority`, `allow`, `referrerpolicy`, `sandbox` e uma
URL de iframe mascarada. A tela nao registra historico e nao atualiza progresso.

### Busca

Mostra:

- termo normalizado;
- cache key de `CachePesquisa`;
- hit/miss do cache de busca;
- tempo de busca local, cache e servico;
- origem final;
- se TMDB search ou fallback SuperFlix foram usados;
- resultados locais;
- badges de providers calculados em modo cache-only.

### Cache

Mostra caches validos e expirados. A limpeza de busca, metadados, catalogo,
providers e canais usa somente POST com CSRF. Limpeza por GET nao e permitida.

### Canais

Mostra contagens antes/depois do filtro adulto e quantidade bloqueada. A tela nao
lista nomes adultos explicitamente e nao consulta a API automaticamente.

### TMDB

Mostra status de token, cache local e resultado de metadados para uma midia. Sem
token, retorna estado indisponivel sem chamar a API.

## Protecao de secrets

O painel nao exibe:

- tokens TMDB;
- BetterFlix key/app_id;
- cookies;
- headers Authorization;
- HTML remoto completo;
- streams ou URLs internas de video.

URLs de iframe exibidas em diagnostico mascaram parametros sensiveis como
`key`, `app_id`, `token`, `api_key` e `authorization`.

## Limites

- O painel nao deve ser usado com `DEBUG=False`.
- A tela de busca pode chamar os mesmos servicos da busca normal quando um termo
  e informado explicitamente.
- A tela de canais usa caches locais para diagnostico e nao faz auditoria remota
  automatica.
