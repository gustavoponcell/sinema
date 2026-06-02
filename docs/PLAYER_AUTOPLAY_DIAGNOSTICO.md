# Diagnostico de Autoplay do Player

## Conclusao atual

Autoplay real do proximo episodio nao foi implementado.

O player da SuperFlixAPI roda dentro de iframe externo. O Sínema nao pode acessar
o DOM interno, o elemento `<video>` remoto ou eventos como `ended` por politica
de mesma origem. A unica alternativa aceitavel seria o provider enviar um evento
confiavel ao documento pai usando `window.postMessage()`.

## Diagnostico opcional

Configuracao:

```env
SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS=true
```

O diagnostico so fica ativo quando `DEBUG=True`. Ele:

- procura o iframe marcado com `data-superflix-player`;
- calcula a origem confiavel a partir do `src` do iframe;
- ignora mensagens de outras origens;
- ignora mensagens que nao venham de `iframe.contentWindow`;
- registra no console apenas horario, origem e tipo seguro do evento.

Ele nao navega automaticamente, nao armazena payloads e nao tenta inspecionar o
conteudo interno do player.

## Roteiro manual

1. Ative `SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS=true` em `.env`.
2. Use `DJANGO_DEBUG=True` apenas durante o teste local.
3. Abra uma pagina episodica, por exemplo `/assistir/anime/121787/1/1/`.
4. Abra o console do navegador.
5. Reproduza o episodio ate o fim, sem clicar em proximo episodio manualmente.
6. Verifique se aparece uma mensagem confiavel do player externo.
7. Registre o tipo do evento e o momento em que ele apareceu.

| Titulo | URL | Evento recebido | Momento observado | Confiavel para fim? | Observacoes |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

## Limites

- Nao usar temporizador por duracao estimada como autoplay real.
- Nao acessar DOM interno do iframe.
- Nao extrair links de video.
- Nao proxyar ou baixar streams.
- Nao tentar contornar anuncios, CAPTCHA ou protecoes do provider.
