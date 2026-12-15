"""Public exception types used by the ForgeMesh package."""


class ForgeMeshError(Exception):
    """Base exception for expected ForgeMesh failures."""


class ConfigurationError(ForgeMeshError):
    """Raised when configuration is invalid or incomplete."""


class ProviderError(ForgeMeshError):
    """Raised when a model provider cannot complete a request."""


class ProviderRateLimitError(ProviderError):
    """Raised when a provider rejects a request due to rate limits."""


class TokenLimitError(ForgeMeshError):
    """Raised when a run exhausts its configured completion-token budget."""


class PrivacyPolicyError(ConfigurationError):
    """Raised when configured routes violate the selected privacy policy."""
