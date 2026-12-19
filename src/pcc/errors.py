"""Error types shared by every stage of the pipeline."""

from __future__ import annotations


class PCCError(Exception):
    """Base class for every diagnostic this package raises."""

    def __init__(self, message: str, line: int | None = None, col: int | None = None):
        self.message = message
        self.line = line
        self.col = col
        super().__init__(self.render())

    def render(self) -> str:
        loc = ""
        if self.line is not None:
            loc = f"line {self.line}"
            if self.col is not None:
                loc += f":{self.col}"
            loc += ": "
        return loc + self.message


class LexError(PCCError):
    pass


class ParseError(PCCError):
    pass


class TypeCheckError(PCCError):
    pass


class VerificationError(PCCError):
    """Raised when a program cannot be certified."""

    def __init__(self, failures: list[object], message: str = ""):
        self.failures = failures
        first = failures[0] if failures else None
        line = getattr(first, "line", None)
        text = message or f"{len(failures)} claim(s) could not be proven"
        super().__init__(text, line=line)


class CheckError(PCCError):
    """Raised when a certificate is rejected."""


class Trap(PCCError):
    """A runtime fault in the toy machine."""

    def __init__(self, message: str, line: int | None = None, pc: int | None = None):
        self.pc = pc
        super().__init__(message, line=line)


class Diagnostics:
    """Collects type-check errors so a user sees all of them at once."""

    def __init__(self) -> None:
        self.errors: list[PCCError] = []

    def add(self, message: str, line: int | None = None, col: int | None = None) -> None:
        self.errors.append(TypeCheckError(message, line=line, col=col))

    def __bool__(self) -> bool:
        return bool(self.errors)

    def raise_if_any(self) -> None:
        if not self.errors:
            return
        if len(self.errors) == 1:
            raise self.errors[0]
        joined = "\n".join("  " + e.render() for e in self.errors)
        err = TypeCheckError(f"{len(self.errors)} type errors:\n{joined}")
        err.errors = self.errors  # type: ignore[attr-defined]
        raise err
