"""Domain errors, rendered as RFC 9457 problem details by the handlers in main.py."""


class DomainError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFound(DomainError):
    status = 404
    code = "not_found"


class Unauthenticated(DomainError):
    status = 401
    code = "unauthenticated"


class Conflict(DomainError):
    status = 409
    code = "conflict"


class PolicyViolation(DomainError):
    status = 422
    code = "policy_violation"


class InvalidAudio(DomainError):
    status = 422
    code = "invalid_audio"


class RateLimited(DomainError):
    status = 429
    code = "rate_limited"


class ModelUnavailable(DomainError):
    status = 503
    code = "model_unavailable"
