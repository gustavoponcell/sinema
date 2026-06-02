# Canais ao vivo

## Objetivo

Adicionar navegacao de canais ao vivo ao Sínema usando somente os endpoints JSON
publicos documentados da SuperFlixAPI.

## Auditoria realizada

Data da auditoria local: 2026-05-30.

| Endpoint | Status observado | Formato observado | Campo de player encontrado? | Estrategia |
|---|---:|---|---|---|
| `/lista?category=canais&format=json` | 200 | JSON dict com 297 canais | Sim, `embed_url` | Listar canais com cache curto. |
| `/lista?category=canais&limit=20&format=json` | 200 | JSON dict com 20 canais | Sim, `embed_url` | Usar `limit` para reduzir carga. |
| `/lista?category=canais&q=sportv&format=json` | 200 | JSON dict com 3 canais | Sim, `embed_url` | Suportar busca por parametro `q`. |
| `/lista?category=canais&genre=esportes&limit=20&format=json` | 200 | JSON dict com 20 canais | Sim, `embed_url` | Suportar filtro por `genre`. |
| `/lista?category=channel_categories&format=json` | 200 | JSON dict com 19 categorias | Nao | Popular chips de categorias. |

Uma primeira tentativa retornou HTML 404/421 de forma transitoria. Em nova
auditoria na mesma data, os endpoints responderam JSON valido. A implementacao
permanece defensiva para degradar de forma clara quando o provedor falhar.

Campos reais observados nos canais:

- `id`;
- `name`;
- `description`;
- `logo_url`;
- `embed_url`;
- `category`;
- `is_active`.

Campos reais observados nas categorias:

- `id`;
- `name`.

## Campos normalizados

O Sínema normaliza canais para:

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

Respostas HTTP brutas e `raw` nao sao expostos nos templates. Campos que
parecem streams diretos, como `.m3u8`, `.mp4` ou DASH, nao sao usados como
player.

## Cache

O cache usa `CacheCatalogo` com chaves namespaced:

- `superflix:channels:list:{hash}` para lista, busca e filtro;
- `superflix:channels:categories` para categorias.

Configuracoes:

```env
SUPERFLIX_CHANNELS_CACHE_MINUTES=30
SUPERFLIX_CHANNELS_TIMEOUT_SECONDS=6.0
CHANNELS_PAGE_SIZE=40
CHANNELS_MAX_PROVIDER_PAGES=5
```

Cache valido evita chamada externa. Cache expirado pode ser usado como fallback
se a SuperFlixAPI falhar.

As categorias exibidas nos chips sao a uniao normalizada de duas fontes:

1. `/lista?category=channel_categories&format=json`;
2. categorias reais presentes nos canais de `/lista?category=canais&format=json`.

Essa uniao corrige casos em que o endpoint de categorias vem incompleto. A
normalizacao remove acentos, trata hifens/underscores, caixa alta/baixa e
variacoes simples como `Noticias`/`Notícias`, `Series`/`Séries`,
`Ingles`/`Inglês`, `Canais aberto`/`Canais Abertos` e
`Reality`/`Realitys`. A exibicao usa nomes amigaveis, como `Notícias`,
`Séries`, `Inglês` e `Casa do patrão`.

Ordem preferida dos chips principais:

- Todos;
- 24 horas;
- Canais aberto;
- Globo;
- Filmes;
- Séries;
- Animes;
- Infantil;
- Notícias;
- Reality;
- Variedades;
- Inglês;
- Casa do patrão.

Outras categorias aparecem depois em ordem alfabetica.

`?refresh=1` em `/canais/` força nova tentativa de atualizar lista geral e
categorias. Para manutencao manual:

```powershell
python manage.py refresh_channels
```

## Bloqueio de conteudo adulto

A area de canais aplica filtragem local defensiva antes de renderizar categorias,
cards ou abrir o player. O padrao e bloquear conteudo adulto:

```env
CHANNELS_BLOCK_ADULT_CONTENT=true
CHANNELS_BLOCKED_CATEGORIES=adulto,adult,xxx,18+,porn,pornô,porno,erótico,erotico
CHANNELS_BLOCKED_KEYWORDS=adulto,adult,xxx,18+,porn,pornô,porno,erótico,erotico,sex,sexy,playboy
```

O filtro normaliza caixa e acentos e verifica titulo, descricao, slug, genero e
categorias. Categorias bloqueadas nao aparecem nos chips, buscas por termos
bloqueados retornam vazio e `/assistir/canal/<identificador>/` nao abre iframe
para canal bloqueado. Logs registram apenas contagens filtradas.

O bloqueio adulto permanece ativo depois da uniao de categorias. Categorias
normais como Animes, Filmes, Globo, Infantil, Inglês, Notícias, Reality,
Séries, Variedades, Casa do patrão, Canais aberto e 24 horas nao sao removidas
por falso positivo.

## Rotas

- `/canais/`;
- `/canais/?q=sportv`;
- `/canais/?genre=esportes`;
- `/canais/categoria/<slug_ou_nome>/`;
- `/assistir/canal/<identificador>/`.

A filtragem por categoria aceita tanto slug quanto nome humano, com ou sem
acento. Exemplos equivalentes incluem `?genre=noticias`, `?genre=notícias`,
`?genre=series`, `?genre=séries`, `?genre=ingles`, `?genre=inglês` e
`?genre=canais-aberto`. Se a SuperFlix nao retornar dados corretos para o
`genre` remoto, o Sínema usa a lista geral cacheada e aplica filtro local antes
da paginacao.

O player de canal so abre se o JSON retornar um campo oficial de reproducao ou
navegacao incorporavel. Quando nao houver campo confiavel, a interface mostra
mensagem amigavel.

## Limites

- Canais nao entram em `Midia`, favoritos, Minha Lista, historico ou progresso
  nesta etapa.
- Eventos esportivos nao foram implementados.
- Nao ha download, proxy, scraping, extracao de stream ou engenharia reversa.
- A disponibilidade e o formato final dependem do JSON entregue pela
  SuperFlixAPI.
