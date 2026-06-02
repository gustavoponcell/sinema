# Diagnostico do 404 no Player SuperFlixAPI

## Sintoma

Depois da ativacao do iframe com `sandbox`, o player externo passou a exibir
`404 | NOT FOUND` dentro da area de reproducao. O erro apareceu de forma global,
nao somente em um tipo de midia.

## O que foi verificado

- O CineLocal continua gerando filme como `/filme/{external_id}`.
- O CineLocal continua gerando serie, anime e dorama como
  `/serie/{external_id}/{temporada}/{episodio}`.
- A string `sandbox.php` nao existe no repositorio.
- `sandbox.php` nao aparece nos templates, servicos, JavaScript ou settings.
- `sandbox.php` nao aparece no `src` final do iframe.
- Requisicoes diretas para documentos oficiais da SuperFlixAPI retornaram HTTP
  200 durante a auditoria.

## Conclusao tecnica

O CineLocal nao cria nem redireciona para `sandbox.php`. Quando essa rota aparece
na aba Network, ela surge depois que o documento remoto da SuperFlixAPI comeca a
executar ou por interferencia do navegador/extensao.

A regressao mais provavel e incompatibilidade do player remoto com o atributo
HTML `sandbox` em alguns fluxos internos. Por isso, a aplicacao passou a expor
modos reversiveis:

- `baseline_original`: URL oficial sem hashes e sem sandbox, apenas diagnostico.
- `nolink_only`: sem sandbox, com `#noLink` quando configurado.
- `protected_minimal`: sandbox sem pop-ups, downloads ou navegacao superior.
- `protected_forms`: igual ao anterior, adicionando `allow-forms`.

O modo padrao atual e `nolink_only` para restaurar reproducao. Os modos
protegidos continuam disponiveis para teste manual.

## O que nao foi feito

- Nao houve scraping do player.
- Nao houve proxy reverso.
- Nao houve extracao de `.mp4`, `.m3u8`, DASH ou links internos.
- Nao houve tentativa de remover anuncios internos ou burlar verificacoes do
  provedor.
