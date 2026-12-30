"""Failure categories and context-local opt-in for strict decisions."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from enum import Enum


class Reason(str, Enum):
    SOLVED = "solved"
    UNSUPPORTED = "unsupported"
    EXHAUSTED = "exhausted"
    INVALID_INPUT = "invalid_input"
    INVALID_SOURCE = "invalid_source"
    INDETERMINATE = "indeterminate"


class ExpectedIssue(ValueError):
    reason: Reason = Reason.INDETERMINATE


class InvalidInput(ExpectedIssue):
    reason = Reason.INVALID_INPUT


class Exhausted(ExpectedIssue):
    reason = Reason.EXHAUSTED


class Unsupported(ExpectedIssue):
    reason = Reason.UNSUPPORTED


class InvalidSource(ExpectedIssue):
    reason = Reason.INVALID_SOURCE


_strict = ContextVar("strict_decisions", default=False)


@contextmanager
def strict_decisions() -> Iterator[None]:
    token = _strict.set(True)
    try:
        yield
    finally:
        _strict.reset(token)


def is_strict() -> bool:
    return _strict.get()


def legacy_failure(exc: ValueError | RecursionError) -> str:
    """Return a legacy diagnostic or propagate the failure in strict mode."""
    if isinstance(exc, RecursionError):
        message = "nesting limit exceeded"
        if is_strict():
            raise Exhausted(message) from exc
        return message
    if is_strict():
        raise exc
    return str(exc)
