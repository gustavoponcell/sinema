"""SuperFlix iframe embed provider with fixed diagnostic security modes."""

from dataclasses import dataclass

from django.conf import settings

from integracoes.services.superflix_client import SuperFlixClient

IFRAME_ALLOW = "autoplay *; encrypted-media *; picture-in-picture *; fullscreen *"
PROTECTED_SANDBOX = "allow-scripts allow-same-origin allow-presentation"
PROTECTED_FORMS_SANDBOX = f"{PROTECTED_SANDBOX} allow-forms"
BASELINE_ORIGINAL_MODE = "baseline_original"
NOLINK_ONLY_MODE = "nolink_only"
PROTECTED_MINIMAL_MODE = "protected_minimal"
PROTECTED_FORMS_MODE = "protected_forms"
LEGACY_MODE = "legacy"
PROTECTED_MODE = "protected"
SUPPORTED_MODES = {
    BASELINE_ORIGINAL_MODE,
    NOLINK_ONLY_MODE,
    PROTECTED_MINIMAL_MODE,
    PROTECTED_FORMS_MODE,
}
LEGACY_ALIASES = {
    LEGACY_MODE: BASELINE_ORIGINAL_MODE,
    PROTECTED_MODE: PROTECTED_MINIMAL_MODE,
}
UNSANDBOXED_MODES = {BASELINE_ORIGINAL_MODE, NOLINK_ONLY_MODE}
FORBIDDEN_PROTECTED_TOKENS = {
    "allow-popups",
    "allow-popups-to-escape-sandbox",
    "allow-top-navigation",
    "allow-top-navigation-by-user-activation",
    "allow-top-navigation-to-custom-protocols",
    "allow-downloads",
    "allow-modals",
}


@dataclass(frozen=True, slots=True)
class SuperFlixEmbed:
    url: str
    allow: str
    referrer_policy: str
    security_mode: str
    sandbox: str = ""

    @property
    def is_unsandboxed_diagnostic(self) -> bool:
        return self.security_mode in UNSANDBOXED_MODES

    @property
    def is_legacy(self) -> bool:
        return self.is_unsandboxed_diagnostic

    @property
    def is_protected(self) -> bool:
        return not self.is_unsandboxed_diagnostic

    @property
    def label(self) -> str:
        if self.security_mode == BASELINE_ORIGINAL_MODE:
            return "Modo original"
        if self.security_mode == NOLINK_ONLY_MODE:
            return "Modo compativel"
        return "Player protegido"

    @property
    def message(self) -> str:
        if self.security_mode == BASELINE_ORIGINAL_MODE:
            return (
                "URL oficial sem sandbox e sem personalizacoes. Use apenas para "
                "diagnosticar compatibilidade do player externo; novas abas podem "
                "ser abertas."
            )
        if self.security_mode == NOLINK_ONLY_MODE:
            return (
                "Modo compativel sem sandbox, usando apenas #noLink. Ele prioriza "
                "reproducao, mas nao consegue bloquear novas abas abertas pelo "
                "player externo."
            )
        return (
            "Player protegido. O Sínema limita pop-ups e redirecionamentos do "
            "player externo; alguns recursos do provedor podem ser incompativeis."
        )


class SuperFlixEmbedProvider:
    def __init__(
        self,
        client: SuperFlixClient | None = None,
        security_mode: str | None = None,
    ):
        self.client = client or SuperFlixClient()
        self.security_mode = self._normalize_security_mode(
            security_mode or settings.SUPERFLIX_PLAYER_SECURITY_MODE
        )

    def movie(self, movie_id: str | int) -> SuperFlixEmbed:
        url = self.client.build_movie_player_url(
            movie_id,
            options=self._player_options(control_local_episode_list=False),
        )
        return self._embed(url)

    def episode(
        self,
        tmdb_id: str | int,
        *,
        season: int,
        episode: int,
    ) -> SuperFlixEmbed:
        url = self.client.build_episode_player_url(
            tmdb_id,
            season=season,
            episode=episode,
            options=self._player_options(control_local_episode_list=True),
        )
        return self._embed(url)

    def sandbox(self) -> str:
        if self.security_mode in UNSANDBOXED_MODES:
            return ""
        if self.security_mode == PROTECTED_FORMS_MODE:
            return PROTECTED_FORMS_SANDBOX
        return PROTECTED_SANDBOX

    def _embed(self, url: str) -> SuperFlixEmbed:
        return SuperFlixEmbed(
            url=url,
            allow=IFRAME_ALLOW,
            referrer_policy=settings.SUPERFLIX_IFRAME_REFERRER_POLICY,
            security_mode=self.security_mode,
            sandbox=self.sandbox(),
        )

    @staticmethod
    def _normalize_security_mode(value: str) -> str:
        mode = str(value or "").strip().lower()
        mode = LEGACY_ALIASES.get(mode, mode)
        if mode not in SUPPORTED_MODES:
            return PROTECTED_MINIMAL_MODE
        return mode

    def _player_options(self, control_local_episode_list: bool) -> dict[str, object]:
        if self.security_mode == BASELINE_ORIGINAL_MODE:
            return {}

        options: dict[str, object] = {}
        if self.security_mode != NOLINK_ONLY_MODE:
            options["color"] = settings.SUPERFLIX_PLAYER_COLOR
            if settings.SUPERFLIX_PLAYER_TRANSPARENT:
                options["transparent"] = True

        if (
            control_local_episode_list
            and settings.SUPERFLIX_PLAYER_HIDE_INTERNAL_EPISODE_LIST
        ):
            options["noEpList"] = True

        if settings.SUPERFLIX_PLAYER_HIDE_EXTERNAL_LINK:
            options["noLink"] = True
        return options


def assert_protected_sandbox_is_safe() -> None:
    for sandbox in (PROTECTED_SANDBOX, PROTECTED_FORMS_SANDBOX):
        tokens = set(sandbox.split())
        unsafe_tokens = tokens & FORBIDDEN_PROTECTED_TOKENS
        if unsafe_tokens:
            raise AssertionError(
                f"Sandbox protegido contem tokens inseguros: {unsafe_tokens}"
            )
