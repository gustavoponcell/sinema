# Testes Manuais de Protecao do Player

Use este roteiro no navegador usado no dia a dia, preferencialmente Brave ou
Chrome. Feche abas extras antes de cada teste para facilitar a verificacao.

## Preparacao

1. Pare o CineLocal.
2. Edite `.env`.
3. Ajuste `SUPERFLIX_PLAYER_SECURITY_MODE` conforme o teste.
4. Inicie novamente com `iniciar_cinelocal.bat`.

Nao use modos sem sandbox como configuracao permanente sem aceitar que novas
abas podem continuar ocorrendo.

## Teste 1 - Filme no modo baseline_original

Configuracao:

```env
SUPERFLIX_PLAYER_SECURITY_MODE=baseline_original
```

Passos:

1. Abra `/assistir/filme/259693/`.
2. Confirme que o iframe usa a URL oficial `/filme/259693`, sem hashes.
3. Interaja com idioma, servidor e play.
4. Registre se a reproducao inicia.
5. Registre se alguma nova aba e aberta.

Use este modo apenas para confirmar que o player remoto ainda funciona sem a
protecao nova.

## Teste 2 - Filme no modo nolink_only

Configuracao:

```env
SUPERFLIX_PLAYER_SECURITY_MODE=nolink_only
```

Passos:

1. Abra `/assistir/filme/259693/`.
2. Confirme que a URL usa `#noLink`.
3. Interaja com idioma, servidor e play.
4. Clique algumas vezes na area do player.
5. Registre se alguma nova aba e aberta.
6. Confirme se fullscreen funciona.

Este e o modo padrao atual porque preserva a reproducao e aplica a
personalizacao documentada `#noLink`.

## Teste 3 - Filme no modo protected_minimal

Configuracao:

```env
SUPERFLIX_PLAYER_SECURITY_MODE=protected_minimal
```

Passos:

1. Abra `/assistir/filme/259693/`.
2. Confirme que o iframe carrega.
3. Interaja com idioma, servidor e play.
4. Clique algumas vezes na area do player.
5. Confirme se alguma nova aba e aberta.
6. Confirme se a reproducao inicia.
7. Confirme se fullscreen funciona.

Resultado esperado quando compativel:

- nenhuma nova aba deve abrir por pop-up comum;
- a aba principal do CineLocal nao deve ser redirecionada;
- a reproducao deve funcionar se o provedor for compativel com o sandbox.

## Teste 4 - Episodio no modo protected_minimal

Configuracao:

```env
SUPERFLIX_PLAYER_SECURITY_MODE=protected_minimal
```

Passos:

1. Abra `/assistir/anime/121787/1/1/`.
2. Confirme se o iframe carrega.
3. Confirme se o episodio inicia.
4. Clique algumas vezes na area do player.
5. Confirme se nenhuma nova aba e aberta.
6. Acesse `/continuar-assistindo/` e confirme se o progresso foi atualizado.

## Teste 5 - Se o player nao reproduzir em protected_minimal

Configuracao:

```env
SUPERFLIX_PLAYER_SECURITY_MODE=protected_forms
```

Passos:

1. Reinicie o CineLocal.
2. Repita os testes de filme e episodio.
3. Verifique se o funcionamento e restaurado.
4. Confirme se novas abas continuam bloqueadas.

Resultado esperado:

- `protected_forms` pode restaurar fluxos que dependem de formularios internos;
- o modo ainda nao permite pop-ups, downloads ou navegacao da aba principal.

## Registro dos testes

| Titulo testado | Tipo | Modo | Player carregou? | Reproducao iniciou? | Nova aba abriu? | Fullscreen funcionou? | Observacoes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| | filme/serie/anime/dorama | baseline_original/nolink_only/protected_minimal/protected_forms | | | | | |
| | filme/serie/anime/dorama | baseline_original/nolink_only/protected_minimal/protected_forms | | | | | |
| | filme/serie/anime/dorama | baseline_original/nolink_only/protected_minimal/protected_forms | | | | | |

## Observacoes

- O CineLocal nao remove anuncios exibidos dentro do iframe.
- O CineLocal nao burla CAPTCHA ou verificacoes antirobo.
- `#noLink` remove apenas o botao externo documentado pela SuperFlixAPI.
- O sandbox reduz pop-ups e redirecionamentos, mas pode afetar recursos internos
  do player externo.
