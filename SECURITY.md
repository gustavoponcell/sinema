# Segurança

## Segredos

Não publique tokens, chaves, cookies, headers Authorization, banco SQLite local ou logs sem revisão.

## Uso Local

O Sínema é uma aplicação local. Antes de expor em rede, revise:

- `DJANGO_DEBUG`
- `DJANGO_SECRET_KEY`
- `DJANGO_ALLOWED_HOSTS`
- HTTPS
- cookies seguros
- painel de diagnóstico

## Reporte

Se encontrar um problema de segurança, reporte de forma privada ao mantenedor do repositório antes de publicar detalhes.

## Limites

O projeto não deve ser usado para baixar, armazenar, proxyar ou extrair streams, nem para contornar proteções de providers externos.
