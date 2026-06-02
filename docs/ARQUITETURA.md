# Arquitetura

## Visao geral

CineLocal sera uma aplicacao Django server-rendered. O backend renderiza paginas com Django Templates, HTMX atualiza partes da interface sem transformar a aplicacao em SPA, e SQLite armazena somente dados locais de preferencia e historico.

```text
Navegador local
    |
    | HTTP em 127.0.0.1
    v
Django + Waitress
    |
    | Templates + HTMX
    v
Interface web local
    |
    +--> SQLite local
    |
    +--> Servicos de integracao
             |
             +--> SuperFlixAPI
             +--> TMDB opcional futuro
```

## Camadas

### Interface

- Django Templates para paginas completas.
- Partials de template para respostas HTMX.
- Tailwind CSS 4 compilado via Tailwind CLI.
- Componentes simples de interface reutilizados por includes de template.

### Views

- Views Django responsaveis por coordenar requisicoes, servicos e templates.
- Views nao devem montar URLs externas manualmente quando isso pertencer a servicos.
- Views nao devem conter regras complexas de negocio.

### Servicos

- Classes de servico para chamadas externas.
- `SuperFlixService` como fachada principal para catalogo, busca, generos e URLs de player.
- `TmdbService` reservado para integracao opcional futura.
- Servicos devem usar HTTPX.
- Servicos devem normalizar respostas externas em estruturas internas previsiveis.

### Dominio local

- Models Django para preferencias locais:
  - item salvo;
  - favorito;
  - lista para assistir;
  - historico;
  - progresso episodico.
- Regras de negocio locais devem ficar em funcoes, managers ou servicos internos testaveis.

### Persistencia

- SQLite como banco local.
- Migrations Django para evolucao do schema.
- Sem armazenamento de arquivos de video.

### Estaticos

- Tailwind CLI gera CSS compilado.
- WhiteNoise serve arquivos estaticos compilados.
- Assets locais devem ser versionaveis quando fizer sentido.

### Execucao local

- Waitress sera usado para rodar a aplicacao no Windows.
- O servidor deve escutar apenas em `127.0.0.1`.
- Configuracoes sensiveis devem vir de `.env`.

## Apps Django implementados

- `catalogo`: navegacao, busca, detalhes e referencias de midia.
- `catalogo`: tambem renderiza a area de canais ao vivo, sem misturar canais ao
  modelo local de midias.
- `biblioteca`: favoritos e Minha Lista.
- `player`: player, historico, progresso e Continuar Assistindo.
- `integracoes`: clientes e servicos externos.
- `core`: base do projeto e testes gerais.

Esta divisao evita uma SPA e mantem regras externas isoladas.

## Fluxo de catalogo

1. Usuario acessa uma categoria.
2. View chama `SuperFlixCatalogService`.
3. O servico usa cache curto local quando valido.
4. Quando necessario, o servico chama `SuperFlixClient`.
5. `SuperFlixClient` consulta endpoint JSON da SuperFlixAPI e normaliza a resposta.
6. View aplica filtros e pagina a lista server-side.
7. `VisibleMetadataEnricher` complementa somente os itens visiveis da pagina atual usando cache
   local e TMDB opcional.
8. Cards ainda sem metadados podem solicitar preenchimento progressivo em lotes
   pequenos por HTMX.
9. View renderiza template completo ou partial HTMX.

## Fluxo de busca

1. Usuario envia termo para `/buscar/`.
2. `CatalogSearchService` normaliza o termo e ignora consultas muito curtas.
3. O servico consulta primeiro `Midia` e `CachePesquisa` no SQLite.
4. Quando ha `TMDB_API_TOKEN`, o servico usa `/search/movie` e `/search/tv` do
   TMDB e cruza os IDs retornados com os IDs dos catalogos SuperFlix em cache.
5. A busca limitada da SuperFlixAPI (`category=busca&limit=...`) fica como
   fallback, com timeout curto.
6. Se provedores externos falharem, a view usa cache expirado ou resultados
   locais quando existirem.

TMDB nao define disponibilidade: ele apenas encontra titulo, poster e ano para
IDs que ja aparecem no catalogo SuperFlix salvo em cache.

## Fluxo de player

1. Usuario seleciona filme ou episodio.
2. View valida tipo de conteudo e identificadores.
3. `PlaybackResolver` consulta providers habilitados.
4. Se houver uma opcao, a view abre direto; se houver duas ou mais, renderiza a
   tela de escolha.
5. O provider escolhido monta a URL autorizada do iframe.
6. Template renderiza iframe.
7. Sistema registra historico e progresso local somente na abertura real do
   player.

Providers atuais:

- SuperFlix como principal e fallback;
- Pomfy como alternativa confirmada por listas de IDs;
- BetterFlix como alternativa confirmada por recentes.

## Fluxo de canais ao vivo

1. Usuario acessa `/canais/`, busca por termo ou filtra por categoria.
2. View chama `SuperFlixChannelsService`.
3. O servico usa `CacheCatalogo` com chaves namespaced para listas e categorias
   de canais.
4. Quando necessario, o servico chama os endpoints JSON documentados de canais.
5. `SuperFlixClient` normaliza a resposta para objetos de canal.
6. `SuperFlixChannelsService` remove categorias e canais adultos quando o filtro
   local estiver habilitado.
7. A view pagina os canais no servidor e renderiza cards.
8. `/assistir/canal/<identificador>/` abre iframe somente quando o JSON oficial
   trouxe uma URL incorporavel ou de navegacao clara.

Canais nao entram em `Midia`, favoritos, Minha Lista, historico ou progresso
episodico nesta etapa.

## Tratamento de falhas

- Timeout e erro HTTP devem ser tratados no servico.
- Views devem receber erros normalizados.
- Interface deve exibir estado vazio ou mensagem de indisponibilidade.
- Falha ou ausencia de token TMDB nao impede catalogo e player principal.
- Catalogo pode exibir cache local temporario quando a SuperFlixAPI falha.

## Limites de seguranca

- Aplicacao local em `127.0.0.1`.
- Sem autenticacao no MVP.
- Sem download ou armazenamento de videos.
- Sem rotas para proxy de stream.
- Sem contorno de limitacoes do provedor.
