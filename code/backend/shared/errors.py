"""Shared exception hierarchy. Adapters/use-cases raise these; the HTTP layer
maps them to status codes."""


class AppError(Exception):
    """Base for all application errors."""


class NotFoundError(AppError):
    """A requested entity does not exist."""


class ValidationError(AppError):
    """Input failed a domain or boundary validation rule."""


class ConfigurationError(AppError):
    """The application is misconfigured (e.g., unknown LLM provider)."""


class ProviderError(AppError):
    """An external provider (LLM / web / mail) failed at runtime."""
