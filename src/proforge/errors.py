"""ProForge exceptions."""

from __future__ import annotations


class ProForgeError(Exception):
    """Expected operational failure."""


class RegistryError(ProForgeError):
    """Invalid or inaccessible ProForge registry state."""


class EngineError(ProForgeError):
    """SemVer Forge or pkgForge execution failure."""
