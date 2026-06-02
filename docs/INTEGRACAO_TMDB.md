# Integracao TMDB

## Papel da integracao

TMDB e uma fonte opcional de metadados visuais e textuais. A SuperFlixAPI
continua sendo a fonte oficial de catalogo disponivel e player.

O CineLocal nao usa TMDB para decidir quais conteudos existem, nao faz busca
textual incerta para substituir IDs e nao exige conta de usuario TMDB.

## Configuracao

Variaveis:

```text
TMDB_API_TOKEN=
TMDB_LANGUAGE=pt-BR
TMDB_REGION=BR
TMDB_CACHE_TTL_HOURS=168
TMDB_TIMEOUT=10.0
TMDB_SEARCH_TIMEOUT_SECONDS=4.0
```

`TMDB_API_TOKEN` deve ser preenchido somente no `.env` local. Sem token, o
servico retorna estado indisponivel e nenhuma requisicao HTTP e feita ao TMDB.

## Endpoints usados

Filmes:

```text
GET https://api.themoviedb.org/3/movie/{movie_id}?language=pt-BR
```

Series, animes e doramas:

```text
GET https://api.themoviedb.org/3/tv/{series_id}?language=pt-BR
```

Temporada de series, animes e doramas:

```text
GET https://api.themoviedb.org/3/tv/{series_id}/season/{season_number}?language=pt-BR
```

O token e enviado como Bearer Token no header `Authorization`.

## Normalizacao

O cliente TMDB retorna objetos internos normalizados, nunca respostas HTTP
brutas.

Campos normalizados:

- `external_id`;
- `tipo`;
- `titulo`;
- `poster_url`;
- `backdrop_url`;
- `sinopse`;
- `ano`;
- `generos`;
- `provider_metadata=tmdb`.

Mapeamento de filmes:

- `title` para titulo;
- `release_date` para ano;
- `overview` para sinopse;
- `poster_path` para poster;
- `backdrop_path` para backdrop.

Mapeamento de TV:

- `name` para titulo;
- `first_air_date` para ano;
- `overview` para sinopse;
- `poster_path` para poster;
- `backdrop_path` para backdrop.

## Enriquecimento de cards

`catalogo.services.metadata_enrichment.VisibleMetadataEnricher` recebe somente
os itens que ja foram limitados para renderizacao.

Limites:

- home: ate 6 cards por secao;
- paginas de catalogo: ate 24 cards;
- busca: ate 24 resultados.
- detalhes remotos por ciclo de cards: ate `CARD_METADATA_REMOTE_LIMIT`, padrao
  `4`.
- cards que continuam sem titulo/poster na pagina visivel sao enriquecidos
  progressivamente por HTMX em lotes pequenos configurados por
  `CARD_METADATA_ASYNC_BATCH_SIZE` e
  `CARD_METADATA_ASYNC_MAX_BATCHES_PER_PAGE`.

O servico:

- cria ou reutiliza `Midia` apenas para itens visiveis;
- busca `CacheMetadata` valido antes de chamar TMDB;
- chama TMDB somente com token configurado;
- salva metadados retornados em `Midia` e `CacheMetadata`;
- preserva placeholders quando o token esta ausente ou quando uma chamada falha;
- nao interrompe a pagina quando uma midia falha individualmente.

## Aquecimento manual

O comando `warm_metadata` permite preparar metadados antes de navegar:

```powershell
python manage.py warm_metadata --category filme --pages 5
python manage.py warm_metadata --missing-only
python manage.py warm_metadata --limit 100
```

Ele usa somente IDs ja existentes em `CacheCatalogo`, respeita paginacao local e
nao executa se `TMDB_API_TOKEN` nao estiver configurado. Falhas sao tratadas item
a item para evitar abortar todo o lote.

## Busca textual

A busca da interface pode usar `/search/movie` e `/search/tv` quando
`TMDB_API_TOKEN` esta configurado. Esse uso nao transforma o TMDB em catalogo:
os IDs retornados sao cruzados com os catalogos SuperFlix em cache e somente IDs
disponiveis na SuperFlix aparecem.

Para busca, o CineLocal reutiliza os campos ja presentes na resposta TMDB
(titulo, poster, backdrop, sinopse e ano) e nao chama detalhes item a item para
montar cards.

## Cache

Metadados TMDB usam `CacheMetadata` com `provider_metadata=tmdb`.

Padrao:

- validade configuravel por `TMDB_CACHE_TTL_HOURS`;
- valor inicial de 168 horas, equivalente a 7 dias;
- cache expirado permite nova tentativa;
- ausencia de token nao e salva como erro permanente;
- falhas temporarias nao bloqueiam tentativas futuras.

Metadados de temporada usam `CacheTemporada`, separado de `CacheMetadata`, porque
uma mesma midia pode ter varias temporadas no mesmo idioma. A chave local e:

- midia;
- provider `tmdb`;
- temporada;
- idioma.

O TTL segue `TMDB_CACHE_TTL_HOURS`. O cache guarda apenas dados normalizados de
episodios, como numero, nome, sinopse, miniatura, data de exibicao e duracao.
Ele nao guarda video, HTML remoto ou qualquer URL de stream.

A selecao de temporadas no player usa os metadados de detalhes de TV
(`/tv/{id}`), incluindo `seasons` e `number_of_seasons`, quando disponiveis.
Especiais/temporada 0 sao omitidos por padrao. Series, animes e doramas usam a
mesma experiencia: quando ha ao menos uma temporada conhecida, o campo
`Temporada` e renderizado como seletor. Se o TMDB falhar, o player segue
funcionando com fallback manual.

## Comportamento sem token

Sem `TMDB_API_TOKEN`:

- catalogo e player continuam funcionando;
- nenhuma chamada TMDB e feita;
- cards usam identificador, tipo e placeholder;
- a interface mostra aviso discreto para configurar o TMDB.

## Limites

- Nao consultar TMDB para todos os IDs retornados pela SuperFlixAPI.
- Nao usar TMDB como fonte do catalogo disponivel.
- Nao armazenar videos, streams ou HTML remoto.
- Nao registrar tokens em logs.
