# Troubleshooting

## O player abriu, mas não reproduziu

- Tente outro player quando houver alternativas.
- Teste outro navegador.
- Verifique bloqueadores ou extensões.
- Use o painel de diagnóstico apenas com `DEBUG=True`.
- Não tente extrair stream ou acessar o vídeo interno do iframe.

## Pomfy não aparece

- Verifique `POMFY_ENABLED`.
- Rode:

```powershell
python manage.py refresh_provider_availability --provider pomfy
```

- Confirme que o ID aparece nas listas Pomfy.
- Animes e doramas dependem da lista `series`.

## BetterFlix não aparece

- Verifique `BETTERFLIX_ENABLED`.
- Verifique `BETTERFLIX_SHOW_UNKNOWN_PROVIDER`.
- Títulos nem sempre são confirmados pelos recentes.
- Chaves opcionais devem ficar somente no `.env`.

## Sem capa ou sinopse

- Configure `TMDB_API_TOKEN`.
- Rode:

```powershell
python manage.py warm_metadata --missing-only --limit 100
```

- Verifique se o cache está expirado.

## Busca não encontra título

- Atualize o catálogo:

```powershell
python manage.py refresh_catalog --all
```

- Limpe cache expirado.
- Lembre que a disponibilidade principal vem do catálogo SuperFlix.

## Canais não aparecem

- Rode:

```powershell
python manage.py refresh_channels
```

- Teste `?refresh=1`.
- Verifique se o modo família/bloqueio adulto removeu a categoria.
- Tente outra categoria ou busca.

## Erro `database is locked`

- Feche servidores duplicados.
- Aguarde comandos de cache terminarem.
- Evite rodar comandos pesados enquanto navega.

## Logs

Logs locais ficam em `logs/cinelocal.log`.

Não compartilhe logs sem revisar tokens, chaves e dados sensíveis.
