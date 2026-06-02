# Diagnostico de Bloqueio do Navegador no Player

Erros como `net::ERR_BLOCKED_BY_CLIENT` normalmente indicam bloqueio feito pelo
proprio navegador, extensao de privacidade, Brave Shields ou adblock.

O Sínema nao deve tentar desativar esses bloqueios automaticamente. Use este
roteiro apenas para entender se o bloqueio atinge propaganda secundaria ou um
recurso essencial do player externo.

## Roteiro

1. Abra o Sínema em `http://127.0.0.1:8000/`.
2. Abra uma pagina de player, por exemplo `/assistir/filme/259693/`.
3. Abra as DevTools do navegador.
4. Na aba Network, marque `Preserve log`.
5. Recarregue a pagina.
6. Filtre por `blocked`, `ERR_BLOCKED_BY_CLIENT`, `superflix` e `sandbox.php`.
7. Registre:
   - URL exata bloqueada;
   - tipo do recurso: `document`, `script`, `fetch`, `media`, `iframe` ou `image`;
   - dominio;
   - initiator;
   - status.
8. Repita em janela anonima com extensoes desabilitadas, quando aplicavel.
9. No Brave, teste temporariamente com Shields desativado apenas para
   diagnostico e depois reative.

## Como interpretar

- Se o recurso bloqueado for publicidade secundaria e o player continuar
  reproduzindo, o bloqueio pode ser aceitavel.
- Se o recurso bloqueado for `document`, `script` ou `iframe` essencial ao
  player e a reproducao nao iniciar, o bloqueio do navegador pode explicar a
  falha.
- Se `sandbox.php` aparecer somente depois de carregar a URL oficial da
  SuperFlixAPI, ele pertence ao fluxo interno do provedor ou ao ambiente do
  navegador, nao ao Sínema.
- Se houver mais de uma opcao de reproducao para o titulo, use `Trocar player`
  antes de concluir que o conteudo esta indisponivel.

## Registro

| Titulo | Navegador | Shields/Adblock ativo? | URL bloqueada | Tipo do recurso | Player carregou? | Nova aba abriu? | Observacao |
| --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | |
| | | | | | | | |
| | | | | | | | |
