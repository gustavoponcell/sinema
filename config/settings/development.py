"""Local development settings for CineLocal."""

from .base import *  # noqa: F403
from .base import env_bool

DEBUG = env_bool("DJANGO_DEBUG", default=True)

INTERNAL_IPS = ["127.0.0.1"]
