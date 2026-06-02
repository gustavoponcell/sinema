# Sínema

Sínema é uma aplicação web local em Django para organizar, buscar e reproduzir mídias por meio de players externos, com catálogo, metadados, favoritos, histórico, progresso de episódios, canais ao vivo e interface inspirada em plataformas de streaming.

O projeto é voltado a uso local/pessoal em `127.0.0.1`. Ele não baixa vídeos, não armazena vídeos, não proxyia streams e não extrai URLs internas de mídia.

## Visão Geral

- Aplicação server-rendered com Django Templates e HTMX.
- SQLite para dados locais.
- Tailwind CSS 4 para a interface.
- SuperFlix como provider principal de catálogo/player.
- Pomfy e BetterFlix como alternativas de reprodução quando disponíveis.
- TMDB opcional para títulos, pôsteres, backdrops, sinopses, busca complementar e episódios.
- Cache local para reduzir chamadas externas.
- Execução local no Windows com Waitress e WhiteNoise.

## Funcionalidades

- Catálogos de filmes, séries, animes e doramas.
- Busca resiliente com cache, ranking local e interseção com catálogo disponível.
- Paginação server-side.
- Página de detalhes de mídia.
- Player por iframe.
- Seleção de player quando há mais de uma opção.
- Favoritos e Minha Lista.
- Histórico e Continuar Assistindo.
- Progresso de episódios.
- Lista local de episódios.
- Canais ao vivo com categorias, busca e bloqueio defensivo de conteúdo adulto.
- Metadados opcionais via TMDB.
- Comandos de manutenção local.
- Painel de diagnóstico local quando `DEBUG=True`.
- Testes de contrato para provedores externos.

## Stack

- Python 3.14.
- Django `>=5.2.8,<5.3`.
- SQLite.
- Django Templates.
- HTMX.
- Tailwind CSS 4 via CLI.
- HTTPX.
- Waitress.
- WhiteNoise.

## Aviso Importante

O Sínema apenas incorpora players externos quando disponíveis. O projeto não implementa download, armazenamento, proxy, extração de streams, remoção de anúncios, bypass de CAPTCHA, bypass de autenticação ou engenharia reversa de providers.

O uso de APIs e players externos deve respeitar os termos dos respectivos provedores e a legislação aplicável. O projeto é destinado a uso local/pessoal e estudo de integração web.

## Requisitos

- Windows recomendado.
- Python 3.14.
- Node.js/npm.
- Git.
- Navegador moderno.

## Instalação Rápida no Windows

```powershell
git clone https://github.com/gustavoponcell/sinema.git
cd sinema
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm install
copy .env.example .env
python manage.py migrate
npm run build
python manage.py runserver
```

Abra:

```text
http://127.0.0.1:8000/
```

Também existem scripts Windows para o fluxo local:

- `instalar_cinelocal.bat`
- `iniciar_cinelocal.bat`
- `atualizar_estilos.bat`

## Configuração

Copie `.env.example` para `.env` e ajuste apenas localmente. O `.env` real não deve ser commitado.

Principais grupos de configuração:

- Django: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`.
- SuperFlix: `SUPERFLIX_BASE_URL`, timeouts, cache e opções documentadas do player.
- TMDB: `TMDB_API_TOKEN`, idioma, região e cache.
- Pomfy: habilitação, URL base, cache e cor opcional do player.
- BetterFlix: habilitação, recentes, tentativa manual e chaves opcionais.
- Providers: prioridade e preferência local de reprodução.
- Busca: paginação, tamanho mínimo e cache.
- Canais: paginação, cache e bloqueio adulto.

`TMDB_API_TOKEN` é opcional. Sem token, a aplicação continua funcionando com placeholders e metadados limitados.

## Comandos Úteis

```powershell
python manage.py check
python manage.py makemigrations --check
pytest
ruff check .
npm run build
python manage.py collectstatic --noinput
```

Manutenção local:

```powershell
python manage.py refresh_catalog --all
python manage.py refresh_provider_availability --all
python manage.py refresh_channels
python manage.py warm_metadata --missing-only --limit 100
python manage.py clear_expired_cache
```

Esses comandos não devem ser executados automaticamente ao iniciar o servidor.

## Desenvolvimento

Para dependências de desenvolvimento:

```powershell
python -m pip install -r requirements-dev.txt
```

Validação antes de contribuir:

```powershell
python manage.py check
python manage.py makemigrations --check
pytest
ruff check .
npm run build
```

## Segurança Local

- Nunca commit `.env`, banco SQLite local, logs, caches, `.venv`, `node_modules` ou `staticfiles`.
- Não compartilhe logs sem revisar segredos.
- O painel `/debug/sinema/` só deve existir com `DEBUG=True`.
- Não exponha a aplicação publicamente sem revisar `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, HTTPS e política de segurança.

## Documentação

- [Instalação no Windows](docs/INSTALACAO_WINDOWS.md)
- [Configuração das APIs](docs/CONFIGURACAO_APIS.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Segurança e limites](docs/SEGURANCA_E_LIMITES.md)
- [Arquitetura](docs/ARQUITETURA.md)
- [Decisões técnicas](docs/DECISOES_TECNICAS.md)
- [Escopo do MVP](docs/ESCOPO_MVP.md)
- [Roadmap](docs/ROADMAP.md)
- [Modelo de dados](docs/MODELO_DE_DADOS.md)
- [Estratégia de busca](docs/ESTRATEGIA_BUSCA.md)
- [Otimização de performance](docs/OTIMIZACAO_PERFORMANCE.md)
- [Refinamento UX e paginação](docs/REFINAMENTO_UX_E_PAGINACAO.md)
- [Integração SuperFlix](docs/INTEGRACAO_SUPERFLIX.md)
- [Integração Pomfy](docs/INTEGRACAO_POMFY.md)
- [Integração BetterFlix](docs/INTEGRACAO_BETTERFLIX.md)
- [Integração TMDB](docs/INTEGRACAO_TMDB.md)
- [Canais ao vivo](docs/CANAIS_AO_VIVO.md)
- [Providers de reprodução](docs/PLAYBACK_PROVIDERS.md)
- [Manutenção local](docs/MANUTENCAO_LOCAL.md)
- [Qualidade e testes](docs/QUALIDADE_E_TESTES.md)
- [Painel de diagnóstico](docs/PAINEL_DIAGNOSTICO.md)

## Licença

Licença ainda não definida. Escolha uma licença antes de uso público ou colaboração aberta.
