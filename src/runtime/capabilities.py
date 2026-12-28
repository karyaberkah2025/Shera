from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


HostHandler = Callable[[tuple[Any, ...], Any], Any]


@dataclass(frozen=True)
class HostFunction:
    """Host implementation plus the effects required by its Shera declaration."""

    handler: HostHandler
    effects: frozenset[str]


class HostFunctionRegistry:
    """Explicit allow-list of host functions exposed to a Shera interpreter.

    The default registry is empty. A Python callable becomes reachable only when
    the host registers its foreign name and the corresponding Shera act declares
    every effect required by that binding.
    """

    def __init__(self) -> None:
        self._functions: dict[str, HostFunction] = {}

    def register(
        self,
        name: str,
        handler: HostHandler,
        effects: tuple[str, ...] | list[str] | set[str] | frozenset[str] = (),
    ) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("host binding name must be a non-empty string")
        if name in self._functions:
            raise ValueError(f"host binding already registered: {name}")
        if not callable(handler):
            raise TypeError("host binding handler must be callable")
        if isinstance(effects, str):
            raise TypeError("host effects must be a collection of effect names")
        normalized = frozenset(effects)
        if any(not isinstance(effect, str) or not effect.strip() for effect in normalized):
            raise ValueError("host effect names must be non-empty strings")
        self._functions[name] = HostFunction(handler=handler, effects=normalized)

    def resolve(self, name: str | None) -> HostFunction | None:
        if name is None:
            return None
        return self._functions.get(name)

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._functions))
