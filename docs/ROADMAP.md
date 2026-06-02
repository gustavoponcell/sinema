# Roadmap

Status geral: MVP concluido para uso pessoal local.

## Proximas decisoes de publicacao

- Definir licenca antes de uso publico ou colaboracao aberta.
- Avaliar CI no GitHub Actions quando o runner com Python 3.14 estiver
  consistentemente disponivel.
- Manter `.env`, banco local, logs, caches e artefatos gerados fora do Git.

## Etapa 0: Planejamento - concluida

- Documentacao inicial criada.
- Escopo do MVP definido.
- Arquitetura definida.
- Modelo de dados inicial definido.
- Limites da SuperFlixAPI documentados.

Resultado: projeto documentado antes da implementacao funcional.

## Etapa 1: Base do projeto - concluida

- Projeto Django `config`.
- Apps `core`, `catalogo`, `biblioteca`, `player` e `integracoes`.
- Python 3.14 e Django `>=5.2.8,<5.3`.
- SQLite.
- `.env.example`.
- Settings locais.
- Templates e estaticos.
- Tailwind CSS 4 via CLI.
- HTMX local.
- WhiteNoise.
- Waitress local.

Resultado: aplicacao Django rodando localmente.

## Etapa 2: Integracoes - concluida

- `SuperFlixClient` com HTTPX, timeout e normalizacao.
- `SuperFlixCatalogService` com cache curto de catalogo.
- URLs de player centralizadas no client.
- `TmdbClient` opcional, sem bloquear o MVP quando nao ha token.
- Cache local de metadados TMDB.
- Tratamento de timeout, conexao, HTTP e JSON inesperado.

Resultado: integracoes testaveis e isoladas.

## Etapa 3: Catalogo e busca - concluida

- Home com secoes por categoria.
- Paginas de filmes, series, animes e doramas.
- Busca global.
- Paginacao server-side em catalogos e busca.
- Pagina de detalhes.
- Placeholders de poster/backdrop.
- Estados vazio, erro e cache.
- Busca resiliente com cache local, fallback offline e intersecao TMDB +
  catalogo SuperFlix quando `TMDB_API_TOKEN` existe.

Resultado: usuario navega e busca conteudos.

## Etapa 4: Player - concluida

- Player de filme por iframe.
- Player episodico por iframe.
- Selecao local de temporada e episodio.
- Lista local de episodios para serie, anime e dorama.
- Navegacao manual por episodio anterior e proximo episodio.
- Personalizacoes permitidas da SuperFlixAPI.
- Historico e progresso local.

Resultado: player incorporado funcionando sem armazenar videos.

## Etapa 5: Biblioteca local - concluida

- Favoritos.
- Minha Lista.
- Status da lista.
- Paginas `/favoritos/` e `/minha-lista/`.
- Acoes HTMX com fallback por POST tradicional.

Resultado: preferencias locais persistentes.

## Etapa 6: Historico e continuidade - concluida

- Pagina `/historico/`.
- Pagina `/continuar-assistindo/`.
- Remocao individual do historico.
- Limpeza do historico.
- Reinicio de progresso episodico.
- Consolidacao de acessos repetidos em janela curta.

Resultado: usuario consegue retomar filmes e episodios.

## Etapa 7: Resiliencia e empacotamento local - concluida

- Mensagens amigaveis de falha externa.
- Logging local com redacao de tokens.
- Paginas 404 e 500 estilizadas.
- Scripts Windows:
  - `instalar_cinelocal.bat`;
  - `iniciar_cinelocal.bat`;
  - `atualizar_estilos.bat`.
- `collectstatic` validado.
- Waitress validado em `127.0.0.1:8000`.

Resultado: MVP pronto para uso pessoal local no Windows.

## Etapa 8: Canais ao vivo - concluida

- Pagina `/canais/`.
- Busca de canais por termo.
- Filtro por categoria/genero de canal.
- Paginacao server-side.
- Cache curto de canais e categorias.
- Player de canal quando o JSON oficial fornece URL incorporavel.
- Sem eventos esportivos, download, proxy ou extracao de stream.

Resultado: canais ao vivo integrados de forma defensiva, sem alterar o player
de filmes, series, animes e doramas.

## Etapa 9: Providers alternativos de reproducao - concluida

- Pomfy como alternativa para filmes e series.
- Pomfy tambem aparece para anime/dorama quando o ID esta na lista `series`.
- BetterFlix como alternativa confirmada por recentes.
- BetterFlix como tentativa manual quando configurado sem confirmacao por
  recentes.
- SuperFlix preservada como provider principal.
- Tela de escolha quando houver mais de uma opcao selecionavel.
- Badges de players em busca/detalhes.
- Historico e progresso registrados somente na abertura real do player.

Resultado: o usuario pode escolher outro player quando o mesmo titulo estiver
disponivel em mais de um provider documentado.

## Ajustes pos-MVP recentes

- Bloqueio defensivo de conteudo adulto em canais.
- Seletor de temporada unificado para serie, anime e dorama.
- Busca local otimizada com `SearchIndexService` em memoria, aliases,
  normalizacao de acentos, ranking por relevancia e badges cache-only.
- Diagnostico Pomfy documentado para IDs ausentes das listas do provider.
- Painel local `/debug/sinema/` para diagnosticar providers, busca, caches,
  canais e TMDB somente quando `DEBUG=True`.

## Pos-MVP

As ideias futuras ficam em [Proximas melhorias](PROXIMAS_MELHORIAS.md).
