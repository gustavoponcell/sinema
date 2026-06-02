# Decisoes Tecnicas

## Django 5.2 LTS

O projeto usara Django `>=5.2.8,<5.3`, garantindo a linha LTS e compatibilidade planejada com Python 3.14.

Motivos:

- framework completo para views, templates, models, migrations e testes;
- bom suporte a aplicacoes server-rendered;
- manutencao de longo prazo;
- simplicidade para uso local.

## Django Templates e HTMX

A interface sera renderizada no servidor com Django Templates. HTMX sera usado para interacoes pontuais, como busca, filtros, alternancia de favoritos e atualizacao parcial de listas.

Motivos:

- reduz complexidade de frontend;
- evita criar SPA desnecessaria;
- combina bem com Django;
- facilita manutencao local.

## Tailwind CSS 4 via Tailwind CLI

Tailwind sera usado para construir a interface visual. A compilacao sera feita pelo Tailwind CLI.

Motivos:

- evita stack JavaScript pesada;
- gera CSS estatico compilado;
- permite evoluir o design sem framework frontend.

## SQLite

SQLite sera o banco principal.

Motivos:

- ideal para uso local;
- nao exige servidor separado;
- integrado ao Django;
- suficiente para preferencias, historico e progresso.

## HTTPX

HTTPX sera usado para chamadas externas.

Motivos:

- API moderna;
- suporte claro a timeouts;
- facil de testar com mocks;
- adequado para encapsular clientes HTTP em servicos.

## Waitress no Windows

Waitress sera usado para servir a aplicacao localmente no Windows.

Motivos:

- funciona bem em Windows;
- evita depender do servidor de desenvolvimento em uso cotidiano;
- permite limitar a aplicacao a `127.0.0.1`.

## WhiteNoise

WhiteNoise sera usado para servir arquivos estaticos compilados.

Motivos:

- configuracao simples;
- adequado para aplicacao local;
- evita servidor separado para assets.

## SuperFlixAPI como integracao principal

A SuperFlixAPI sera usada para catalogo e player.

Motivos:

- fornece endpoints de catalogo para filmes, series, animes e doramas;
- fornece URLs de player incorporado;
- atende ao objetivo central do MVP.

Restricoes:

- nao baixar videos;
- nao armazenar videos;
- nao proxyar streams;
- nao contornar limitacoes do provedor;
- consumir somente conteudos cuja reproducao seja autorizada.

## Providers alternativos de reproducao

Pomfy e BetterFlix foram adicionados como alternativas de player, sem substituir
SuperFlix como catalogo principal.

Decisoes:

- `ProviderAvailability` e a estrutura unica para diagnosticar por que uma
  opcao aparece ou nao.
- Status possiveis: `confirmed`, `unknown`, `unavailable`, `error` e
  `unsupported`.
- Fontes possiveis: `superflix_catalog`, `pomfy_catalog`,
  `betterflix_recents`, `manual_try`, `cache` e `error`.
- A disponibilidade nao monta iframe, nao registra historico e nao atualiza
  progresso.
- `PlaybackResolver` decide se abre direto ou mostra selecao.
- Com uma opcao selecionavel, o player abre direto.
- Com duas ou mais opcoes, o usuario escolhe.
- `PREFERRED_PLAYBACK_PROVIDER` permite preferencia global local, mas somente
  reordena providers confirmados.
- `PreferenciaReproducao` permite preferencia por titulo quando o usuario marca
  essa opcao na tela de escolha.
- `PlayerFeedback` registra se uma opcao funcionou ou nao, sem bloquear player
  nem alterar disponibilidade automaticamente.
- Historico e progresso sao gravados apenas quando o iframe real e aberto.
- Pomfy confirma disponibilidade por `/lista?tipo=filmes&formato=json` e
  `/lista?tipo=series&formato=json`.
- BetterFlix confirma disponibilidade por `/api/recents/movies` e
  `/api/recents/series`.
- BetterFlix sem confirmacao fica oculto por padrao; pode aparecer como
  tentativa manual com `BETTERFLIX_SHOW_UNKNOWN_PROVIDER=true`.
- Cache de disponibilidade usa `CacheCatalogo` com chaves namespaced.
- Nenhum provider faz download, proxy, scraping ou extracao de stream.

## Canais ao vivo via SuperFlixAPI

Canais ao vivo foram adicionados como extensao explicita ao escopo original,
mantendo a SuperFlixAPI como unica fonte externa.

Decisoes:

- usar somente `/lista?category=canais&format=json` e variacoes documentadas;
- usar `/lista?category=channel_categories&format=json` para categorias;
- nao implementar eventos esportivos;
- nao extrair `.m3u8`, `.mp4`, DASH ou links internos;
- nao proxyar ou baixar stream;
- nao adicionar `canal` ao modelo `Midia` nesta etapa;
- nao registrar canais em historico, progresso, favoritos ou Minha Lista;
- cachear apenas dados de navegacao/listagem e URLs oficiais retornadas pelo
  JSON;
- ignorar como player campos que parecam stream direto.
- unir categorias vindas de `channel_categories` com categorias observadas nos
  canais, usando normalizacao central para acentos, slugs e plural simples;
- aplicar fallback local por categoria quando `genre` remoto estiver vazio,
  incompleto ou indisponivel;
- manter o bloqueio adulto depois da uniao de categorias e antes da renderizacao.

Na auditoria de 2026-05-30, uma primeira tentativa retornou HTML 404/421, mas
nova verificacao na mesma data retornou JSON valido com campos `id`, `name`,
`description`, `logo_url`, `embed_url`, `category` e `is_active`. A
implementacao ficou defensiva e mockavel: funciona com o JSON documentado e
mostra estado amigavel quando o provedor nao responde com JSON.

Em 2026-06-02, logs locais mostraram respostas HTTP 301 para `/lista` e filtros
por categoria retornando zero itens mesmo quando a lista geral tinha canais da
categoria. O cliente HTTP da SuperFlix passou a seguir redirects e o filtro de
canais passou a usar a lista geral cacheada como fallback local.

## Protecao do iframe SuperFlixAPI

O player externo e incorporado por iframe e deve permanecer isolado do restante
da aplicacao local.

Decisoes:

- `SuperFlixEmbedProvider` centraliza URL, hashes, `allow`, `sandbox` e
  `referrerpolicy`.
- O modo padrao e `nolink_only` para preservar a reproducao apos regressao em
  navegadores onde o player remoto retorna 404 quando executado com sandbox.
- Modos protegidos usam listas fixas de sandbox no codigo.
- Variavel de ambiente nao pode informar tokens arbitrarios de sandbox.
- `baseline_original` remove sandbox e hashes apenas para comparacao manual.
- `nolink_only` aplica apenas `#noLink`, sem sandbox.
- `protected_minimal` usa `allow-scripts allow-same-origin allow-presentation`.
- `protected_forms` adiciona apenas `allow-forms`.
- Nenhum modo protegido permite pop-ups, downloads ou navegacao da aba principal.
- `#noLink` e aplicado quando configurado, mas remove somente o botao externo
  documentado pela SuperFlixAPI.
- A pagina do player oferece links para alternar o titulo atual entre modo
  compativel e modos protegidos, sem aceitar tokens arbitrarios de sandbox.

Tokens proibidos em modos protegidos:

- `allow-popups`;
- `allow-popups-to-escape-sandbox`;
- `allow-top-navigation`;
- `allow-top-navigation-by-user-activation`;
- `allow-top-navigation-to-custom-protocols`;
- `allow-downloads`;
- `allow-modals`.

Motivos:

- reduzir abertura de novas abas e redirecionamentos externos;
- preservar o player incorporado sem alterar o conteudo remoto;
- manter configuracao clara para diagnostico quando o sandbox impedir reproducao.

## Escritas SQLite em metadados

Metadados TMDB sao melhoria visual e nao podem derrubar catalogo ou player.

Decisoes:

- o SQLite usa timeout configuravel por `DJANGO_SQLITE_TIMEOUT_SECONDS`;
- falhas `database is locked` durante gravacao de cache/metadados sao tratadas
  como falha nao critica;
- quando o banco estiver ocupado, a tela segue com dados em memoria ou
  placeholders;
- nao ha perda de preferencia pessoal por ignorar uma escrita de cache TMDB.

## TMDB opcional

TMDB e uma integracao opcional apenas para enriquecer metadados.

Decisao:

- TMDB nao pode bloquear o funcionamento principal.
- A aplicacao deve funcionar sem chave TMDB.
- Chaves devem vir de `.env`.
- Falhas no TMDB devem degradar a experiencia sem quebrar catalogo e player.
- SuperFlixAPI continua sendo a fonte do catalogo disponivel e do player.
- TMDB nao deve substituir IDs por busca textual incerta.
- TMDB nao deve sincronizar favoritos ou conta de usuario.

Configuracao:

- `TMDB_API_TOKEN`: token opcional de leitura.
- `TMDB_LANGUAGE`: idioma dos metadados, padrao `pt-BR`.
- `TMDB_REGION`: regiao, padrao `BR`.
- `TMDB_CACHE_TTL_HOURS`: validade do cache local, padrao `168`.
- `TMDB_TIMEOUT`: timeout das chamadas HTTP.

Cache:

- Metadados TMDB ficam em `CacheMetadata` com `provider_metadata=tmdb`.
- O cache tem expiracao configuravel.
- A atualizacao de `Midia` e controlada por chamada explicita do servico.
- Ausencia de poster ou sinopse deve ser tratada pela interface com fallback visual.

Enriquecimento de cards:

- A SuperFlixAPI continua definindo quais IDs existem no catalogo.
- O TMDB enriquece apenas os cards ja limitados para renderizacao.
- Home consulta no maximo 6 itens por secao.
- Paginas de catalogo e busca consultam no maximo 24 itens visiveis.
- O enriquecimento remoto de detalhes TMDB para cards e limitado por
  `CARD_METADATA_REMOTE_LIMIT`, padrao `4`, para evitar dezenas de chamadas
  sequenciais durante uma unica pagina.
- Cards visiveis que continuam sem metadados sao preenchidos por HTMX em lotes
  pequenos, mantendo a primeira renderizacao rapida sem enriquecer o catalogo
  inteiro.
- Listagens de catalogo e busca sao paginadas server-side com 24 cards por
  pagina por padrao. A paginacao ocorre antes do enriquecimento, garantindo que
  apenas a pagina atual passe por cache/TMDB.
- Sem `TMDB_API_TOKEN`, nenhuma chamada TMDB e feita e a interface usa placeholders.
- Falha em um item TMDB nao bloqueia os demais cards.
- A abordagem escolhida e server-side limitada, porque combina com Django Templates
  e evita criar fluxo HTMX adicional apenas para metadados.

## Estrategia de busca resiliente

A busca textual da SuperFlixAPI foi medida como instavel: os endpoints
`category=pesquisa` e `category=busca&limit=24` podem demorar ate o timeout ou
retornar formatos que representam canais/eventos, nao midias do MVP.

Decisao:

- buscar primeiro em `Midia` local;
- usar `CachePesquisa` valido antes de qualquer rede;
- ordenar a busca local por relevancia simples, priorizando titulo exato e
  prefixo;
- quando houver token TMDB, usar busca textual TMDB e cruzar IDs com
  `CacheCatalogo`;
- usar busca limitada SuperFlix apenas como fallback;
- usar cache expirado ou resultados locais quando a rede falhar.

Com isso, a SuperFlixAPI continua sendo a fonte da disponibilidade e do player,
enquanto TMDB ajuda somente a localizar titulos e metadados visuais.

## Cache curto da SuperFlixAPI

O catalogo da SuperFlixAPI usa `CacheCatalogo`, salvo em SQLite.

Decisoes:

- cache por categoria (`filme`, `serie`, `anime`, `dorama`);
- validade curta configurada por `SUPERFLIX_CATALOG_CACHE_MINUTES`, padrao `30`;
- busca textual usa `CachePesquisa` com validade configurada por
  `SEARCH_CACHE_MINUTES`, padrao `15`;
- se a API falhar e houver cache anterior, a interface pode exibir esse cache com aviso;
- o usuario pode forcar recarga com `?refresh=1`.

Motivos:

- manter a home e paginas de catalogo uteis quando a internet estiver lenta;
- reduzir chamadas repetidas a cada navegacao local;
- evitar cache permanente de catalogo externo.

## Logging local

Logs locais usam `logs/cinelocal.log` e console.

Decisoes:

- loggers separados para `integracoes`, `catalogo`, `player` e `cinelocal`;
- nivel configuravel por `CINELOCAL_LOG_LEVEL`;
- filtro `RedactSecretsFilter` remove tokens Bearer e valores de `TMDB_API_TOKEN`;
- mensagens de erro registram caminho/endpoint, status e tipo de falha, sem corpo sensivel.

Motivos:

- facilitar diagnostico local sem expor chaves;
- registrar falhas externas sem poluir a interface;
- preservar uso pessoal e local.

## Testes de contrato e checks locais

As integracoes externas podem retornar formatos diferentes, HTML de erro, JSON
invalido ou timeout. Por isso foram adicionadas fixtures sanitizadas e testes de
contrato sem rede real.

Decisoes:

- fixtures ficam em `tests/fixtures/providers/`;
- respostas sao reduzidas ao contrato necessario e nao incluem tokens, cookies,
  streams ou HTML sensivel;
- `httpx.MockTransport` simula respostas e timeouts;
- contratos cobrem SuperFlix, Pomfy, BetterFlix e TMDB;
- `core/constants.py` centraliza tipos de midia, tipos episodicos, providers e
  sources BetterFlix;
- `core/checks.py` valida configuracoes nao sensiveis em `python manage.py check`;
- logs tambem mascaram `key` e `app_id` quando aparecem em URLs.

Motivos:

- detectar mudancas de formato antes que afetem a interface;
- manter clientes externos isolados e testaveis;
- impedir vazamento acidental de segredos em logs;
- reforcar configuracoes locais sem criar painel publico.

## Painel de diagnostico local

O painel `/debug/sinema/` foi criado para investigar problemas locais de
providers, busca, cache, TMDB e canais.

Decisoes:

- todas as views retornam 404 quando `DEBUG=False`;
- a interface comum nao exibe links para o painel;
- configuracoes sensiveis aparecem apenas como booleanos, nunca como valor;
- URLs de iframe sao mascaradas antes de renderizar;
- limpeza de cache usa apenas POST com CSRF;
- telas de provider nao registram historico nem atualizam progresso;
- diagnostico de canais usa contagens e caches, sem listar nomes adultos
  bloqueados.

Motivos:

- permitir suporte local sem transformar diagnostico em funcionalidade publica;
- reduzir risco de vazamento de tokens;
- manter fluxo normal do usuario separado de investigacoes tecnicas.

## Sem autenticacao no MVP

O MVP nao tera cadastro, login ou permissoes.

Motivos:

- uso pessoal e local;
- menor superficie de complexidade;
- foco em catalogo, player e preferencias locais.

## Isolamento de integracoes

Chamadas externas devem ficar em classes de servico.

Motivos:

- facilita testes;
- reduz acoplamento;
- permite trocar ou ajustar endpoints;
- evita regras externas espalhadas em views e templates.

## Testes

Testes devem cobrir regras de negocio e integracoes.

Prioridades:

- servicos externos com mocks;
- montagem de URLs;
- normalizacao de respostas;
- favoritos e lista para assistir;
- historico e progresso episodico;
- views principais com estados de sucesso e erro.

## Historico e continuidade local

Historico e progresso permanecem no SQLite local.

Decisoes:

- `HistoricoReproducao` guarda acessos reais ao player, ordenados por acesso mais recente.
- `ProgressoSerie` guarda apenas o ultimo episodio conhecido para serie, anime ou dorama.
- Filmes nao geram `ProgressoSerie`; entram em Continuar Assistindo pelo acesso recente no historico.
- Acessos repetidos ao mesmo filme ou episodio dentro de `HISTORY_CONSOLIDATION_MINUTES` sao consolidados atualizando `acessado_em`.
- Acessos a episodios diferentes continuam gerando linhas distintas de historico.
- Limpar historico nao remove progresso episodico, porque sao estados locais diferentes.
- Reiniciar progresso remove `ProgressoSerie` da midia episodica e preserva o historico.

Motivos:

- evitar ruído por reloads, duplo clique ou reabertura imediata do iframe;
- manter rastreio util quando o usuario muda de filme ou episodio;
- permitir retomar exatamente a ultima temporada e episodio salvos;
- preservar simplicidade sem jobs, filas ou sincronizacao externa.

## Lista local de episodios

Series, animes e doramas usam a rota SuperFlixAPI unificada
`/serie/{external_id}/{temporada}/{episodio}` para reproducao. A lista local de
episodios exibida no player usa TMDB apenas como metadado visual opcional.

Decisoes:

- `TmdbClient` consulta `/tv/{id}/season/{season}` somente para a temporada
  aberta.
- `CacheTemporada` guarda a temporada por midia, provider, temporada e idioma.
- O seletor de temporada e unificado para serie, anime e dorama; quando ha
  metadados de temporadas, a UI usa `<select>` mesmo com uma unica temporada.
- Sem token TMDB ou em falha externa, o player continua abrindo com controles
  numericos e navegacao manual basica.
- Progresso continua significando ultimo episodio acessado, nao episodio
  concluido.
- A URL externa do iframe continua sendo criada exclusivamente pelo provider da
  SuperFlixAPI.
- `#noEpList` pode ser aplicado em conteudo episodico quando a lista local esta
  ativa e a configuracao permite.

## Autoplay real

O Sínema nao acessa o DOM interno do iframe externo. Portanto, detectar o fim de
um episodio so e aceitavel se a SuperFlixAPI enviar uma mensagem confiavel via
`window.postMessage()`.

Decisoes:

- `SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS=false` por padrao.
- Quando habilitado em `DEBUG=True`, o JavaScript local aceita mensagens somente
  se `event.origin` corresponde a origem do iframe e `event.source` corresponde
  ao `contentWindow` do iframe.
- O diagnostico registra apenas horario, origem e tipo seguro do evento no
  console do navegador.
- Nenhuma navegacao automatica foi implementada porque ainda nao ha evidencia de
  evento confiavel de termino enviado pelo provider.

## Configuracao sensivel

Configuracoes sensiveis devem usar `.env`.

Exemplos:

- `SECRET_KEY`;
- chaves futuras do TMDB;
- ajustes de timeout;
- flags locais.

Nenhuma chave deve ser versionada em codigo.

## Publicacao no GitHub

O repositorio deve versionar apenas codigo, templates, assets estaticos fonte,
fixtures sanitizadas, scripts e documentacao. Arquivos locais como `.env`,
`db.sqlite3`, `logs/`, `.venv/`, `node_modules/`, `staticfiles/`, caches e
certificados ficam fora do Git.

Segredos reais devem existir somente no `.env` local. O `.env.example` contem
apenas placeholders e comentarios de configuracao. A licenca ainda nao foi
definida; antes de uso publico ou colaborativo amplo, uma licenca deve ser
escolhida e registrada no repositorio.
