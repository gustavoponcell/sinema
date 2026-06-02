# Modelo de Dados

## Objetivo

Persistir somente dados locais necessarios para preferencias, historico e progresso. O catalogo principal continua vindo da SuperFlixAPI.

## Entidades implementadas

### Midia

Representa uma referencia local a um conteudo externo.

Campos:

- `tipo`: `filme`, `serie`, `anime` ou `dorama`.
- `provider`: inicialmente `superflix`.
- `external_id`: ID usado pela SuperFlixAPI ou pelo tipo de fonte configurado.
- `id_type`: `tmdb` ou `imdb`.
- `titulo`: titulo conhecido no momento em que foi salvo.
- `poster_url`, `backdrop_url`, `sinopse`, `ano`: metadados opcionais.
- `metadata_atualizada_em`.
- `criado_em`, `atualizado_em`.

Restricao:

- unicidade por `provider`, `id_type`, `external_id` e `tipo`.

### Favorito

Marca um item como favorito.

Campos:

- `midia`: referencia unica para `Midia`.
- `criado_em`.

Restricao:

- Um favorito por item.

### ItemLista

Marca um item na lista para assistir.

Campos:

- `midia`: referencia unica para `Midia`.
- `status`: `quero_assistir`, `assistindo`, `concluido` ou `abandonado`.
- `criado_em`, `atualizado_em`.

Restricao:

- Um item de lista por conteudo.

### HistoricoReproducao

Registra acessos ao player.

Campos:

- `midia`: referencia para `Midia`.
- `temporada`: opcional.
- `episodio`: opcional.
- `acessado_em`.
- `origem_reproducao`.

Observacao:

- Para filmes, temporada e episodio ficam vazios.
- Para series, animes e doramas, temporada e episodio identificam o acesso.
- `origem_reproducao` diferencia `superflix_iframe`, `pomfy_iframe` e
  `betterflix_iframe`.

### ProgressoSerie

Guarda o ultimo episodio acessado para conteudos episodicos.

Campos:

- `midia`: referencia unica para `Midia`.
- `temporada_atual`.
- `episodio_atual`.
- `atualizado_em`.

Restricao:

- Um progresso por item episodico.

### PreferenciaReproducao

Guarda a preferencia local de player por titulo.

Campos:

- `tipo`: filme, serie, anime ou dorama.
- `external_id`: ID externo usado pela mídia.
- `provider`: `superflix`, `pomfy` ou `betterflix`.
- `criado_em`.
- `atualizado_em`.

Restricao:

- uma preferencia por `tipo` + `external_id`.

Essa preferencia apenas ordena opcoes confirmadas. Ela nao forca provider
indisponivel e nao altera disponibilidade de catalogo.

### PlayerFeedback

Guarda feedback manual do usuario sobre uma opcao de reproducao.

Campos:

- `tipo`.
- `external_id`.
- `temporada`, opcional.
- `episodio`, opcional.
- `provider`.
- `funcionou`.
- `criado_em`.

Restricao:

- episodio exige temporada;
- filmes nao devem ter temporada ou episodio.

Esse dado e informativo para ordenacao futura. Ele nao bloqueia players
automaticamente.

### CacheMetadata

Guarda metadados externos normalizados.

Campos:

- `midia`.
- `provider_metadata`: `tmdb` ou `superflix`.
- `payload_json`.
- `expiracao`.
- `atualizado_em`.

### CacheCatalogo

Guarda cache curto do catalogo SuperFlixAPI por categoria.

Campos:

- `cache_key`.
- `payload_json`.
- `expiracao`.
- `atualizado_em`.

Tambem e usado para canais ao vivo com chaves namespaced:

- `superflix:channels:list:{hash}`;
- `superflix:channels:categories`.

Tambem armazena disponibilidade de providers de reproducao:

- `pomfy:filmes`;
- `pomfy:series`;
- `betterflix:recents:movies:page:1:limit:100`;
- `betterflix:recents:series:page:1:limit:100`.

Esse cache guarda somente dados de listagem, categorias, logos e URLs oficiais
de navegacao/reproducao retornadas pelo JSON. Ele nao guarda video, stream ou
HTML remoto.

### CachePesquisa

Guarda cache curto de resultados de busca textual normalizados.

Campos:

- `cache_key`: chave derivada do termo normalizado e limite.
- `termo`: termo normalizado.
- `estrategia`: origem usada (`local_cache`, `tmdb_intersection` ou
  `remote_superflix`).
- `payload_json`: lista de resultados normalizados, sem tokens.
- `expiracao`.
- `atualizado_em`.

Observacao:

- nao ha model `SearchIndex` nesta etapa;
- a busca local monta um indice em memoria a partir de `Midia`, `CacheMetadata`,
  `CacheCatalogo`, favoritos e Minha Lista;
- SQLite FTS5 nao foi adotado para manter a instalacao Windows simples e evitar
  dependencia de suporte especifico no SQLite local.

## Tipos de midia

Valores previstos:

- `filme`
- `serie`
- `anime`
- `dorama`

Canais ao vivo nao foram adicionados a `Midia` nesta etapa. Eles nao entram em
favoritos, Minha Lista, historico ou progresso para evitar impacto no modelo
local de preferencias.

## Dados que nao devem ser armazenados

- Arquivos de video.
- Streams.
- Cookies ou tokens do provedor.
- Credenciais expostas.
- Conteudo protegido copiado.

## Regras locais importantes

- Favoritar um item deve criar ou reutilizar `MediaItem`.
- Adicionar a lista para assistir deve criar ou reutilizar `MediaItem`.
- Abrir player deve registrar historico.
- Abrir episodio deve atualizar `EpisodeProgress`.
- Remover favorito nao deve apagar historico automaticamente.
- Remover da lista para assistir nao deve apagar progresso automaticamente.

## Consideracoes para testes

- Testar unicidade de itens externos.
- Testar alternancia de favorito.
- Testar alternancia da lista para assistir.
- Testar registro de historico para filme.
- Testar registro de historico e progresso para episodio.
