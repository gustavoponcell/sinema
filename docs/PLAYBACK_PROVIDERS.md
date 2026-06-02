# Providers de reproducao

## Objetivo

Permitir que o usuario escolha entre opcoes de player quando o mesmo titulo
estiver disponivel em mais de um provider documentado.

## Providers atuais

Ordem padrao:

1. SuperFlix;
2. Pomfy;
3. BetterFlix.

Configuracao:

```env
DEFAULT_PLAYBACK_PROVIDER=superflix
PREFERRED_PLAYBACK_PROVIDER=
PROVIDER_PRIORITY=superflix,pomfy,betterflix
```

`PREFERRED_PLAYBACK_PROVIDER` e uma preferencia local opcional. Valores aceitos:
`superflix`, `pomfy`, `betterflix` ou vazio. Ela coloca a opcao confirmada em
primeiro lugar, mas nao forca provider indisponivel e nao abre BetterFlix
`unknown` automaticamente.

## Fluxo

1. O usuario clica em `Assistir`.
2. A rota antiga continua sendo usada.
3. `PlaybackResolver` consulta os providers habilitados.
4. Se houver somente uma opcao selecionavel, o player abre direto.
5. Se houver duas ou mais opcoes selecionaveis, a tela de escolha aparece.
6. Historico e progresso sao gravados somente quando o player real e aberto.

Quando o usuario marca `Preferir este player para este titulo` na tela de
escolha, o Sínema grava uma preferencia local por tipo e ID externo. Essa
preferencia tem prioridade sobre a preferencia global, mas segue as mesmas
regras: so e usada quando a opcao esta confirmada.

Na pagina do player, o usuario pode registrar manualmente se a opcao funcionou.
Esse feedback fica local e serve apenas como dado futuro de ordenacao; ele nao
bloqueia nenhum player automaticamente.

## Disponibilidade

A disponibilidade agora usa uma estrutura explicita (`ProviderAvailability`) antes
de qualquer montagem de iframe. Ela registra:

- `provider_id` e nome exibido;
- tipo, ID externo e tipo do identificador;
- `status`: `confirmed`, `unknown`, `unavailable`, `error` ou `unsupported`;
- `reason`: texto curto para interface/logica;
- `source`: `superflix_catalog`, `pomfy_catalog`, `betterflix_recents`,
  `manual_try`, `cache` ou `error`;
- `is_selectable`, `is_confirmed`, prioridade e expiracao quando vier de cache.

Essa camada nao monta URL de iframe, nao registra historico e nao atualiza
progresso. A URL externa continua sendo criada somente quando o player real e
aberto.

### SuperFlix

Continua sendo a opcao principal e fallback funcional. A URL segue as rotas
documentadas:

- `/filme/{id}`;
- `/serie/{id}/{temporada}/{episodio}`.

O modo atual `nolink_only` foi preservado.

Status: `confirmed`.
Fonte: `superflix_catalog`.

### Pomfy

Disponibilidade confirmada por listas de IDs:

- `pomfy:filmes`;
- `pomfy:series`.

Animes e doramas podem usar Pomfy quando o ID aparece na lista de series.
IDs vindos da API ou do cache sao normalizados como string. Cache expirado pode
ser usado como fallback quando a API Pomfy falhar.

Status quando o ID aparece: `confirmed`.
Fonte: `pomfy_catalog` quando consultado remotamente; `cache` quando reutilizado
de `CacheCatalogo`.

Diagnostico de 2026-06-01: Takt Op. Destiny (`anime`, TMDB `121787`) nao aparece
em `pomfy:series`, entao Pomfy nao e exibido para esse titulo no estado atual do
provider.

### BetterFlix

Disponibilidade confirmada por recentes:

- `betterflix:recents:movies:page:1:limit:100`;
- `betterflix:recents:series:page:1:limit:100`.

Providers com status desconhecido nao contam como confirmados. Se
`BETTERFLIX_SHOW_UNKNOWN_PROVIDER=true`, podem aparecer como tentativa manual.
Esse estado exige clique do usuario e nunca abre sozinho quando for a unica
opcao nao confirmada.

Status confirmado: `confirmed`.
Fonte confirmada: `betterflix_recents` ou `cache`.
Tentativa manual: `unknown` com fonte `manual_try`.

## Badges na interface

Resultados de busca e a pagina de detalhes podem mostrar um resumo discreto das
opcoes de reproducao:

- `SuperFlix` quando o item vem do catalogo principal;
- `Pomfy` quando o ID aparece nas listas Pomfy;
- `BetterFlix` quando confirmado por recentes ou quando a tentativa manual esta
  habilitada.

Os badges nao montam iframe, nao registram historico e nao atualizam progresso.
Eles usam a mesma camada de providers e caches de disponibilidade.

## Rotas

Rotas antigas preservadas:

- `/assistir/filme/<id>/`;
- `/assistir/<tipo>/<id>/<temporada>/<episodio>/`.

Novas rotas:

- `/assistir/escolher/filme/<id>/`;
- `/assistir/escolher/<tipo>/<id>/<temporada>/<episodio>/`;
- `/assistir/<provider>/filme/<id>/`;
- `/assistir/<provider>/<tipo>/<id>/<temporada>/<episodio>/`.

## Iframe

Todos os providers usam iframe com permissao minima:

```text
autoplay *; encrypted-media *; picture-in-picture *; fullscreen *
```

Sandbox nao foi reativado como padrao.

## Limites

- Nao ha download.
- Nao ha proxy de stream.
- Nao ha extracao de `.m3u8`, `.mp4`, DASH ou links internos.
- TMDB nao define disponibilidade.
- Pomfy e BetterFlix nao adicionam catalogo principal nesta etapa.
