"""Deterministic bounded single-producer/single-consumer channel primitives."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Any


class ChannelError(RuntimeError):
    """A channel operation violated its runtime ownership or payload contract."""


class ChannelStatus(str, Enum):
    READY = "ready"
    PENDING = "pending"


@dataclass(frozen=True)
class ReceiveResult:
    status: ChannelStatus
    value: Any = None


class SPSCChannel:
    """A bounded FIFO with one permanently claimed sender and receiver actor.

    There are no locks: a Scheduler is single-threaded and actors only run when
    the scheduler is explicitly pumped. The sender and receiver claims are
    independent endpoints, so one actor may own each direction.
    """

    DEFAULT_CAPACITY = 8

    def __init__(self, payload_type: str, capacity: int = DEFAULT_CAPACITY):
        if not isinstance(payload_type, str) or not payload_type:
            raise ValueError("channel payload_type must be a non-empty type name")
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("channel capacity must be a positive integer")
        self.payload_type = payload_type
        self.capacity = capacity
        self._items = deque()
        self._sender_owner: int | None = None
        self._receiver_owner: int | None = None
        self._closed = False

    @property
    def size(self) -> int:
        return len(self._items)

    @property
    def sender_owner(self) -> int | None:
        return self._sender_owner

    @property
    def receiver_owner(self) -> int | None:
        return self._receiver_owner

    def _claim(self, direction: str, actor_id: int) -> None:
        if isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id < 0:
            raise ChannelError("actor id must be a non-negative integer")
        attribute = "_sender_owner" if direction == "sender" else "_receiver_owner"
        current = getattr(self, attribute)
        if current is None:
            setattr(self, attribute, actor_id)
        elif current != actor_id:
            raise ChannelError(
                f"SPSC {direction} endpoint is owned by actor {current}, "
                f"not actor {actor_id}"
            )

    def transfer_endpoint(self, direction: str, current_actor: int, next_actor: int) -> None:
        """Move one endpoint explicitly; the old owner loses access immediately."""
        if direction not in ("sender", "receiver"):
            raise ValueError("endpoint direction must be 'sender' or 'receiver'")
        self._claim(direction, current_actor)
        if isinstance(next_actor, bool) or not isinstance(next_actor, int) or next_actor < 0:
            raise ChannelError("next actor id must be a non-negative integer")
        attribute = "_sender_owner" if direction == "sender" else "_receiver_owner"
        setattr(self, attribute, next_actor)

    def _validate_payload(self, value: Any) -> None:
        if self.payload_type == "Bool":
            valid = isinstance(value, bool)
        elif self.payload_type in ("Int", "Int8", "Int16", "Int32", "Int64"):
            valid = isinstance(value, int) and not isinstance(value, bool)
        else:
            # Bond payloads are opaque runtime values. Their ownership is moved
            # by the interpreter rather than copied or inspected by the channel.
            valid = True
        if not valid:
            raise ChannelError(
                f"channel<{self.payload_type}> received incompatible payload "
                f"{type(value).__name__}"
            )

    def send(self, value: Any, actor_id: int = 0) -> ChannelStatus:
        """Enqueue and transfer the value, or return PENDING without mutation."""
        self._claim("sender", actor_id)
        if self._closed:
            raise ChannelError("send on a closed channel")
        self._validate_payload(value)
        if len(self._items) >= self.capacity:
            return ChannelStatus.PENDING
        self._items.append(value)
        return ChannelStatus.READY

    def receive(self, actor_id: int = 0) -> ReceiveResult:
        """Receive the oldest value, or return PENDING without blocking."""
        self._claim("receiver", actor_id)
        if self._items:
            return ReceiveResult(ChannelStatus.READY, self._items.popleft())
        if self._closed:
            raise ChannelError("receive on a drained, closed channel")
        return ReceiveResult(ChannelStatus.PENDING)

    def close(self, actor_id: int = 0) -> None:
        """Close the producer endpoint; buffered values remain receivable."""
        self._claim("sender", actor_id)
        self._closed = True


Channel = SPSCChannel

__all__ = ["Channel", "ChannelError", "ChannelStatus", "ReceiveResult", "SPSCChannel"]
