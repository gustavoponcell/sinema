"""User-facing messages for integration failures."""

from integracoes.exceptions import (
    SuperFlixConnectionError,
    SuperFlixHTTPError,
    SuperFlixResponseError,
    SuperFlixTimeoutError,
    TmdbConnectionError,
    TmdbHTTPError,
    TmdbResponseError,
    TmdbTimeoutError,
)


def superflix_message(exc: Exception) -> str:
    if isinstance(exc, SuperFlixTimeoutError):
        return (
            "A consulta demorou mais que o esperado. "
            "Verifique sua conexao ou tente novamente."
        )
    if isinstance(exc, SuperFlixConnectionError):
        return (
            "Nao foi possivel carregar novos titulos agora. "
            "Confirme se ha internet disponivel."
        )
    if isinstance(exc, SuperFlixHTTPError):
        return (
            "Este catalogo esta temporariamente indisponivel. "
            "Tente novamente em instantes."
        )
    if isinstance(exc, SuperFlixResponseError):
        return (
            "Nao foi possivel interpretar os titulos recebidos. "
            "Tente novamente em instantes."
        )
    return "Titulos indisponiveis no momento. Tente novamente."


def tmdb_message(exc: Exception) -> str:
    if isinstance(exc, TmdbTimeoutError):
        return (
            "As informacoes completas demoraram para carregar. "
            "Voce ainda pode assistir ao titulo."
        )
    if isinstance(exc, TmdbConnectionError):
        return "As informacoes deste titulo nao puderam ser carregadas agora."
    if isinstance(exc, TmdbHTTPError):
        return "As informacoes deste titulo estao temporariamente indisponiveis."
    if isinstance(exc, TmdbResponseError):
        return "As informacoes deste titulo chegaram em formato inesperado."
    return "Informacoes deste titulo indisponiveis no momento."
