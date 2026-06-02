# Integracao SuperFlixAPI

## Papel da integracao

A SuperFlixAPI sera a fonte principal de catalogo e player do CineLocal. Toda comunicacao com a API deve ficar isolada em classes de servico, evitando chamadas HTTP espalhadas pelo projeto.

No fluxo de reproducao atual, SuperFlix tambem participa da camada comum de
providers. Ela permanece como opcao principal e fallback funcional; Pomfy e
BetterFlix apenas adicionam alternativas quando ha disponibilidade confirmada
ou configurada.

Na interface, SuperFlix pode aparecer como badge de player disponivel para itens
do catalogo principal. Esse badge e apenas informativo e nao abre o player nem
registra historico.

Base URL:

```text
https://superflixapi.best
```

## Endpoints de catalogo

### Filmes

```text
/lista?category=filme&type=tmdb&format=json
```

### Series

```text
/lista?category=serie&type=tmdb&format=json
```

### Animes

```text
/lista?category=anime&type=tmdb&format=json
```

### Doramas

```text
/lista?category=dorama&type=tmdb&format=json
```

## Busca publica

```text
/lista?category=pesquisa&q=TERMO&format=json
```

O termo de busca deve ser enviado como parametro codificado. A view nao deve concatenar query string manualmente.

Tambem foi validado o endpoint documentado com limite:

```text
/lista?category=busca&q=TERMO&limit=24&format=json
```

Na medicao local de 2026-05-26, ambos os endpoints textuais ficaram sujeitos a
`ReadTimeout` para termos reais do catalogo. Em alguns casos,
`category=pesquisa` retornou um objeto de `channels/events`, que nao representa
midias do CineLocal. Por isso a busca da interface usa esse endpoint apenas como
fallback controlado, com timeout curto e cache local.

A disponibilidade continua vindo da SuperFlix: resultados encontrados via TMDB
so aparecem se o ID existir nos catalogos SuperFlix salvos em `CacheCatalogo`.

## Generos

### Filmes

```text
/lista?category=filme&type=generos&format=json
```

### Series

```text
/lista?category=serie&type=generos&format=json
```

Generos de animes e doramas nao fazem parte dos endpoints definidos para o MVP, salvo confirmacao futura.

## Canais ao vivo

Endpoints documentados:

```text
/lista?category=canais&format=json
/lista?category=canais&q=TERMO&format=json
/lista?category=canais&genre=GENERO&limit=20&format=json
/lista?category=channel_categories&format=json
```

Tambem sao aceitas variacoes documentadas de categoria, como `canal`,
`channels` e `channel`.

Auditoria local em 2026-05-30:

| Endpoint | Status | Formato | Campo de player encontrado? | Estrategia |
|---|---:|---|---|---|
| `category=canais` | 200 | JSON com 297 canais | Sim, `embed_url` | Cliente defensivo e cache curto. |
| `category=canais&limit=20` | 200 | JSON com 20 canais | Sim, `embed_url` | Usar `limit` para reduzir carga. |
| `category=canais&q=sportv` | 200 | JSON com 3 canais | Sim, `embed_url` | Suportar busca por `q`. |
| `category=canais&genre=esportes&limit=20` | 200 | JSON com 20 canais | Sim, `embed_url` | Suportar filtro por `genre`. |
| `category=channel_categories` | 200 | JSON com 19 categorias | Nao | Popular categorias. |

Campos reais observados em canais: `id`, `name`, `description`, `logo_url`,
`embed_url`, `category` e `is_active`.

Campos normalizados quando o JSON estiver disponivel:

- `external_id`;
- `slug`;
- `title`;
- `logo_url`;
- `categories`;
- `genre`;
- `description`;
- `watch_url`;
- `embed_url`;
- `source_url`;
- `provider=superflix`;
- `media_type=canal`.

O player de canal so usa campos oficiais retornados no JSON. URLs que parecam
streams diretos, como `.m3u8`, `.mp4` ou DASH, nao sao usadas.

Cache:

- `superflix:channels:list:{hash}`;
- `superflix:channels:categories`;
- validade por `SUPERFLIX_CHANNELS_CACHE_MINUTES`;
- timeout por `SUPERFLIX_CHANNELS_TIMEOUT_SECONDS`.

A camada local remove categorias e canais adultos antes da paginacao e antes de
abrir `/assistir/canal/...`, quando `CHANNELS_BLOCK_ADULT_CONTENT=true`.
Logs registram apenas contagens filtradas.

Categorias de canais sao normalizadas e unidas a partir de duas fontes: endpoint
`channel_categories` e categorias presentes nos objetos de canais. A comparacao
aceita acentos, slugs e variacoes simples de plural, por exemplo
`Noticias`/`Notícias`, `Series`/`Séries`, `Ingles`/`Inglês` e
`Canais aberto`/`Canais Abertos`.

Quando o filtro remoto `genre` retorna vazio, incompleto ou falha, o servico usa
a lista geral de canais em cache como fallback e aplica o filtro localmente. A
paginacao ocorre depois desse filtro local.

## Player

### Filmes

```text
/filme/ID_DO_FILME
```

### Series, animes e doramas

```text
/serie/ID_TMDB
/serie/ID_TMDB/TEMPORADA
/serie/ID_TMDB/TEMPORADA/EPISODIO
```

O player deve ser incorporado por iframe. A aplicacao nao deve baixar, proxyar ou armazenar video.

## Personalizacoes suportadas

Fragmentos aceitos:

- `#noEpList`
- `#color:hex`
- `#noLink`
- `#transparent`

As personalizacoes devem ser montadas por uma funcao centralizada do servico, validando valores configuraveis como cor hexadecimal.

`#noEpList` pode ser aplicado para serie, anime e dorama quando a interface
local controla a lista de episodios. Ele nao deve ser usado em filmes.

`#noLink` remove apenas o botao de link externo documentado pela SuperFlixAPI.
Ele nao garante bloqueio de pop-ups, novas abas ou redirecionamentos iniciados
pelo conteudo remoto. A protecao por `sandbox` fica disponivel para diagnostico,
mas pode ser incompativel com o player remoto em alguns navegadores ou titulos.

## Sandbox do iframe

O CineLocal usa `SuperFlixEmbedProvider` para centralizar atributos do iframe.

Modos:

- `baseline_original`: sem sandbox e sem hashes, apenas para diagnostico.
- `nolink_only`: sem sandbox, aplicando `#noLink` quando configurado.
- `protected_minimal`: `allow-scripts allow-same-origin allow-presentation`.
- `protected_forms`: `allow-scripts allow-same-origin allow-presentation allow-forms`.

Os modos protegidos nao incluem tokens de pop-up, download ou navegacao da aba
principal.

## Servico proposto

Classe sugerida:

```text
SuperFlixService
```

Responsabilidades:

- armazenar a base URL;
- executar requisicoes com HTTPX;
- aplicar timeout;
- consultar catalogos;
- consultar busca;
- consultar generos;
- montar URL de player;
- normalizar respostas;
- retornar erros previsiveis para a camada de views.

Metodos sugeridos:

- `list_catalog(category)`
- `search(query)`
- `list_genres(media_type)`
- `build_movie_player_url(movie_id, options=None)`
- `build_episode_player_url(tmdb_id, season=None, episode=None, options=None)`

## Normalizacao

O servico deve converter respostas externas para uma estrutura interna estavel, por exemplo:

- `external_id`
- `media_type`
- `title`
- `poster_url`
- `year`
- `raw`

O campo `raw` pode guardar a resposta original normalizada para depuracao e uso futuro, sem acoplar templates ao formato externo.

Os endpoints de catalogo por TMDB podem retornar uma lista simples de IDs, por exemplo:

```json
["501624", "491480"]
```

Nesse caso, cada ID deve ser tratado como uma midia disponivel, usando a categoria consultada como tipo (`filme`, `serie`, `anime` ou `dorama`). Titulo, poster e ano permanecem vazios ate que outra fonte opcional, como TMDB, complemente os metadados.

## Tratamento de erros

Casos previstos:

- timeout;
- erro de rede;
- resposta HTTP inesperada;
- JSON invalido;
- categoria invalida;
- resultado vazio.

O servico deve transformar esses casos em excecoes ou objetos de erro conhecidos pela aplicacao.

## Testes

Testes devem cobrir:

- montagem correta de URLs de catalogo;
- codificacao de termo de busca;
- montagem de URLs de player de filme;
- montagem de URLs de player episodico;
- aplicacao de fragmentos de personalizacao;
- timeout e erro HTTP;
- normalizacao de resposta valida;
- tratamento de resposta vazia ou invalida.

## Limites

- Nao fazer scraping fora dos endpoints definidos.
- Nao contornar limitacoes do provedor.
- Nao implementar download.
- Nao armazenar arquivos de video.
- Nao incluir canais ao vivo ou esportes no MVP.

## Relacao com TMDB

SuperFlixAPI permanece como fonte principal para catalogo disponivel e player.
TMDB e opcional e pode enriquecer apenas metadados de itens que ja possuam ID TMDB.
Sem `TMDB_API_TOKEN`, catalogo e player devem continuar funcionando.
