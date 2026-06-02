"""Explicit playback provider availability model."""

from dataclasses import dataclass
from datetime import datetime

STATUS_CONFIRMED = "confirmed"
STATUS_UNKNOWN = "unknown"
STATUS_UNAVAILABLE = "unavailable"
STATUS_ERROR = "error"
STATUS_UNSUPPORTED = "unsupported"

SOURCE_SUPERFLIX_CATALOG = "superflix_catalog"
SOURCE_POMFY_CATALOG = "pomfy_catalog"
SOURCE_BETTERFLIX_RECENTS = "betterflix_recents"
SOURCE_MANUAL_TRY = "manual_try"
SOURCE_CACHE = "cache"
SOURCE_ERROR = "error"


@dataclass(frozen=True, slots=True)
class ProviderAvailability:
    """Availability for selection/badges without building iframe URLs."""

    provider_id: str
    display_name: str
    media_type: str
    external_id: str
    id_type: str
    status: str
    reason: str
    source: str
    is_selectable: bool | None = None
    is_confirmed: bool | None = None
    priority: int = 100
    checked_at: datetime | None = None
    expires_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.is_confirmed is None:
            object.__setattr__(
                self,
                "is_confirmed",
                self.status == STATUS_CONFIRMED,
            )
        if self.is_selectable is None:
            object.__setattr__(
                self,
                "is_selectable",
                self.status in {STATUS_CONFIRMED, STATUS_UNKNOWN},
            )

    @property
    def label(self) -> str:
        return self.display_name

    @property
    def status_label(self) -> str:
        labels = {
            STATUS_CONFIRMED: "Disponivel",
            STATUS_UNAVAILABLE: "Indisponivel",
            STATUS_UNKNOWN: "Pode funcionar",
            STATUS_UNSUPPORTED: "Nao suportado",
            STATUS_ERROR: "Indisponivel",
        }
        return labels.get(self.status, "Indisponivel")
