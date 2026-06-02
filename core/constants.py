"""Project-wide constants shared by lightweight validation code."""

MEDIA_TYPES = frozenset({"filme", "serie", "anime", "dorama"})
ORDERED_MEDIA_TYPES = ("filme", "serie", "anime", "dorama")
EPISODIC_MEDIA_TYPES = frozenset({"serie", "anime", "dorama"})
PROVIDER_IDS = frozenset({"superflix", "pomfy", "betterflix"})
BETTERFLIX_SOURCES = frozenset({"source1", "server2", "source2", "source3", "source4"})
