# AGENTS.md

Regras permanentes para tarefas futuras no projeto CineLocal.

## Direcao do projeto

- Preservar sempre a arquitetura com Django 5.2 LTS, Django Templates e HTMX.
- Nao introduzir React, Vue, Electron, FastAPI ou PostgreSQL sem solicitacao explicita.
- Manter SQLite como banco de dados principal.
- Manter a aplicacao voltada para uso local em `127.0.0.1`.
- Nao transformar o MVP em sistema publico, multiusuario ou com autenticacao, salvo pedido explicito.
- Nao avancar para funcionalidades nao pedidas.

## Stack obrigatoria

- Python 3.14.
- Django `>=5.2.8,<5.3`, compativel com Python 3.14.
- SQLite.
- Django Templates.
- Tailwind CSS 4 via Tailwind CLI.
- HTMX.
- HTTPX.
- Waitress para execucao local no Windows.
- WhiteNoise para servir arquivos estaticos compilados.

## Integracoes

- Manter integracoes externas isoladas em classes de servico.
- A integracao principal de catalogo e player e a SuperFlixAPI.
- TMDB deve permanecer opcional e futuro; a aplicacao deve funcionar sem chave TMDB.
- Nunca expor chaves, tokens ou credenciais no codigo.
- Usar `.env` para configuracoes sensiveis.

## Conteudo e limites

- Nao implementar download de videos.
- Nao armazenar arquivos de video.
- Nao contornar DRM, bloqueios, anuncios, autenticacao ou limitacoes do provedor.
- Canais ao vivo podem existir somente via endpoints JSON publicos documentados
  da SuperFlixAPI, sem eventos esportivos, download, proxy ou extracao de
  streams.
- Construir a plataforma para consumir somente conteudos cuja reproducao seja autorizada.

## Qualidade

- Criar testes para regras de negocio e integracoes.
- Preferir testes unitarios para servicos, modelos e regras de estado local.
- Usar mocks/fakes para chamadas externas sempre que possivel.
- Nao espalhar chamadas HTTP em views, models ou templates.

## Git e entrega

- Nunca fazer push remoto automaticamente.
- Nao reverter alteracoes do usuario sem autorizacao explicita.
- Ao fim de cada tarefa, listar:
  - arquivos alterados;
  - comandos executados;
  - testes realizados;
  - pendencias.
