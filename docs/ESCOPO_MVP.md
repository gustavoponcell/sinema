# Escopo do MVP

## Objetivo

Construir uma aplicacao web local para organizar e acessar conteudos de filmes, series, animes e doramas por meio da SuperFlixAPI, com preferencias salvas localmente em SQLite.

## Incluido no MVP

- Pagina inicial com navegacao por categorias:
  - filmes;
  - series;
  - animes;
  - doramas.
- Area de canais ao vivo por endpoints JSON documentados da SuperFlixAPI.
- Listagem de catalogo consumindo endpoints JSON da SuperFlixAPI.
- Busca publica por termo.
- Visualizacao de detalhes basicos de um item com dados retornados pela integracao principal.
- Abertura de player incorporado via iframe.
- Opcoes alternativas de player por iframe via SuperFlix, Pomfy e BetterFlix,
  quando houver disponibilidade documentada.
- Suporte a filmes por ID.
- Suporte a series, animes e doramas por temporada e episodio.
- Suporte a player de canal quando o JSON oficial trouxer URL incorporavel.
- Favoritos locais.
- Lista local "para assistir".
- Historico local de itens acessados.
- Registro do ultimo episodio acessado para conteudos episodicos.
- Interface com Django Templates, Tailwind CSS e HTMX.
- Execucao local no Windows com Waitress.
- Servico de estaticos compilados com WhiteNoise.

## Fora do MVP

- Cadastro de usuarios.
- Login, autenticacao ou permissoes.
- Deploy publico.
- Sincronizacao em nuvem.
- PostgreSQL ou outro banco externo.
- React, Vue, Electron ou FastAPI.
- Download de videos.
- Armazenamento de videos.
- Eventos esportivos.
- Contorno de DRM, anuncios, bloqueios, autenticacao ou limitacoes do provedor.
- Dependencia obrigatoria de TMDB.
- Sistema de recomendacao avancado.
- Edicao manual completa de metadados.

## Requisitos funcionais

- O usuario deve conseguir navegar por categorias de conteudo.
- O usuario deve conseguir buscar conteudos por termo.
- O usuario deve conseguir abrir o player de um filme em iframe.
- O usuario deve conseguir abrir o player de um episodio especifico em iframe.
- O usuario deve conseguir escolher entre players quando houver mais de uma
  opcao disponivel.
- O usuario deve conseguir listar e buscar canais ao vivo quando o endpoint de
  canais estiver disponivel.
- O usuario deve conseguir favoritar e desfavoritar itens.
- O usuario deve conseguir adicionar ou remover itens da lista para assistir.
- O sistema deve registrar historico de acesso.
- O sistema deve registrar o ultimo episodio acessado por item episodico.
- A aplicacao deve funcionar sem chave TMDB.

## Requisitos nao funcionais

- Rodar localmente em `127.0.0.1`.
- Usar SQLite como persistencia local.
- Isolar chamadas externas em servicos.
- Evitar chamadas HTTP diretas em views, models e templates.
- Ter testes para regras de negocio e integracoes.
- Tratar falhas da SuperFlixAPI com mensagens claras na interface.
- Nao expor configuracoes sensiveis em codigo.

## Criterios de aceite do MVP

- Usuario consegue listar e buscar conteudos.
- Usuario consegue abrir player incorporado.
- Usuario consegue salvar favoritos, lista para assistir, historico e ultimo episodio.
- Dados locais persistem apos reiniciar a aplicacao.
- Falha externa nao quebra a aplicacao inteira.
- Aplicacao executa localmente no Windows.
