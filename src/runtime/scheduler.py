"""Single-threaded cooperative actor scheduler for Shera."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

from src.runtime.channels import ChannelStatus, SPSCChannel


class SchedulerError(RuntimeError):
    """The cooperative scheduler cannot make progress safely."""


class SchedulerDeadlock(SchedulerError):
    """An awaited operation has no runnable actor that can make it ready."""


class ActorStep(str, Enum):
    COMPLETE = "complete"
    PENDING = "pending"


@dataclass
class _Actor:
    actor_id: int
    callback: Callable[..., Any]
    args: tuple[Any, ...]
    name: str


class Scheduler:
    """FIFO cooperative scheduler. No OS threads and no implicit preemption.

    An actor callback runs until it completes or explicitly returns PENDING.
    Awaiting a channel is the only operation here that pumps other ready actors.
    """

    def __init__(self, max_steps: int = 100_000):
        if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 1:
            raise ValueError("max_steps must be a positive integer")
        self.max_steps = max_steps
        self.ready_queue = deque()
        self.mailbox: list[SPSCChannel] = []
        self._next_actor_id = 1
        self._steps = 0
        self.results: dict[int, Any] = {}

    def reset(self) -> None:
        self.ready_queue.clear()
        self.mailbox.clear()
        self._next_actor_id = 1
        self._steps = 0
        self.results.clear()

    def register_channel(self, channel: SPSCChannel) -> SPSCChannel:
        """Register a bounded channel mailbox owned by this scheduler."""
        if not isinstance(channel, SPSCChannel):
            raise TypeError("scheduler mailbox entries must be SPSCChannel instances")
        if channel in self.mailbox:
            raise SchedulerError("channel is already registered with this scheduler")
        self.mailbox.append(channel)
        return channel

    def create_channel(
        self, payload_type: str, capacity: int = SPSCChannel.DEFAULT_CAPACITY
    ) -> SPSCChannel:
        return self.register_channel(SPSCChannel(payload_type, capacity))

    def spawn(self, callback: Callable[..., Any], *args: Any, name: str = "actor") -> int:
        if not callable(callback):
            raise TypeError("spawn callback must be callable")
        actor_id = self._next_actor_id
        self._next_actor_id += 1
        self.ready_queue.append(_Actor(actor_id, callback, tuple(args), name))
        return actor_id

    def run_one(self) -> bool:
        """Run one ready actor; return True only when that actor completes."""
        if not self.ready_queue:
            return False
        actor = self.ready_queue.popleft()
        self._steps += 1
        if self._steps > self.max_steps:
            raise SchedulerError("scheduler step limit exceeded")
        outcome = actor.callback(actor.actor_id, *actor.args)
        if outcome is ActorStep.PENDING:
            self.ready_queue.append(actor)
            return False
        if outcome is not None:
            self.results[actor.actor_id] = outcome
        return True

    def run_ready_cycle(self) -> bool:
        """Give each actor currently ready one cooperative turn."""
        batch_size = len(self.ready_queue)
        progressed = False
        for _ in range(batch_size):
            progressed = self.run_one() or progressed
        return progressed

    def run_ready(self) -> None:
        while self.ready_queue:
            if not self.run_ready_cycle():
                raise SchedulerDeadlock("all ready actors are pending")

    def await_receive(self, channel: SPSCChannel, actor_id: int = 0) -> Any:
        """Retry receive between deterministic actor turns."""
        while True:
            result = channel.receive(actor_id)
            if result.status is ChannelStatus.READY:
                return result.value
            if not self.ready_queue:
                raise SchedulerDeadlock(
                    "await receive is pending and no actor is ready to produce a value"
                )
            if not self.run_ready_cycle():
                raise SchedulerDeadlock(
                    "all ready actors are pending; awaited receive cannot make progress"
                )

    def send(self, channel: SPSCChannel, value: Any, actor_id: int = 0) -> ChannelStatus:
        return channel.send(value, actor_id)


__all__ = [
    "ActorStep", "Scheduler", "SchedulerDeadlock", "SchedulerError",
]
