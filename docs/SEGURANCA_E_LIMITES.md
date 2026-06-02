# Segurança e Limites

## Uso Local

O Sínema foi projetado para uso local/pessoal. Não exponha o servidor publicamente sem revisar `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, HTTPS, cookies e demais políticas de segurança.

## Providers Externos

Providers externos podem mudar, falhar, bloquear acesso, exigir validação ou alterar formatos de resposta.

Use APIs e players externos respeitando termos de uso e legislação aplicável.

## O Que o Projeto Não Faz

- Não baixa vídeos.
- Não armazena vídeos.
- Não proxyia streams.
- Não extrai links internos.
- Não contorna DRM, anúncios, CAPTCHA, autenticação ou bloqueios.
- Não faz scraping de players.

## Segredos

- Tokens e chaves ficam somente no `.env`.
- `.env` é ignorado pelo Git.
- Não commit banco SQLite local, logs, caches, `.venv`, `node_modules` ou `staticfiles`.
- Logs aplicam redação de segredos, mas ainda devem ser revisados antes de compartilhamento.

## Diagnóstico

O painel de diagnóstico fica disponível apenas com `DEBUG=True`. Ele não deve expor tokens, cookies, headers sensíveis, streams ou HTML remoto completo.

## Canais

Canais adultos são bloqueados por padrão usando categorias, palavras-chave, título, descrição e slug.
