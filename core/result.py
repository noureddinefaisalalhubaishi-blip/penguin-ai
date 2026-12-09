"""One result type: a value or an error, never both.

Callers stop mixing return values and exceptions. A function that can fail in a
way the caller must handle returns ``Result``; a programmer error still raises.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Generic, TypeVar

from .errors import CoreError

T = TypeVar("T")
U = TypeVar("U")


@dataclass(frozen=True)
class Result(Generic[T]):
    """A success with a value, or a failure with one error."""

    value: T | None = None
    error: CoreError | None = None

    def __post_init__(self) -> None:
        if self.error is not None and not isinstance(self.error, CoreError):
            raise TypeError("error must be a CoreError")
        if self.error is not None and self.value is not None:
            raise ValueError("a result carries a value or an error, not both")

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def failed(self) -> bool:
        return self.error is not None

    @classmethod
    def success(cls, value: T) -> "Result[T]":
        return cls(value=value, error=None)

    @classmethod
    def failure(cls, error: CoreError) -> "Result[T]":
        return cls(value=None, error=error)

    def unwrap(self) -> T:
        """The value, or the error raised."""
        if self.error is not None:
            raise self.error
        return self.value  # type: ignore[return-value]

    def unwrap_or(self, default: T) -> T:
        return self.value if self.error is None else default  # type: ignore[return-value]

    def map(self, function: Callable[[T], U]) -> "Result[U]":
        """Apply a function to a success; a failure passes through."""
        if self.error is not None:
            return Result(value=None, error=self.error)
        return Result.success(function(self.value))  # type: ignore[arg-type]

    def map_error(self, function: Callable[[CoreError], CoreError]) -> "Result[T]":
        """Replace the error; a success passes through."""
        if self.error is None:
            return self
        return Result.failure(function(self.error))

    def __bool__(self) -> bool:
        return self.ok

    def __repr__(self) -> str:
        if self.error is not None:
            return f"Result.failure({self.error.code!r})"
        return f"Result.success({self.value!r})"


def ok(value: T) -> Result[T]:
    """Short form of :meth:`Result.success`."""
    return Result.success(value)


def failed(error: CoreError) -> Result[T]:
    """Short form of :meth:`Result.failure`."""
    return Result.failure(error)
