from __future__ import annotations

import unittest

from src.runtime.channels import ChannelError, ChannelStatus, SPSCChannel
from src.runtime.scheduler import ActorStep, Scheduler, SchedulerDeadlock


class CooperativeRuntimePrimitiveTests(unittest.TestCase):
    def test_channel_is_bounded_and_claims_one_actor_per_endpoint(self):
        channel = SPSCChannel("Int32", capacity=1)
        self.assertIs(channel.send(7, actor_id=0), ChannelStatus.READY)
        self.assertIs(channel.send(8, actor_id=0), ChannelStatus.PENDING)
        received = channel.receive(actor_id=1)
        self.assertIs(received.status, ChannelStatus.READY)
        self.assertEqual(received.value, 7)
        self.assertIs(channel.receive(actor_id=1).status, ChannelStatus.PENDING)
        with self.assertRaisesRegex(ChannelError, "sender endpoint is owned"):
            channel.send(9, actor_id=2)
        with self.assertRaisesRegex(ChannelError, "receiver endpoint is owned"):
            channel.receive(actor_id=3)

    def test_scheduler_owns_registered_channel_mailboxes_and_reset_clears_them(self):
        scheduler = Scheduler()
        channel = scheduler.create_channel("Int32", capacity=2)
        self.assertEqual(scheduler.mailbox, [channel])
        scheduler.reset()
        self.assertEqual(scheduler.mailbox, [])

    def test_scheduler_runs_ready_actors_only_when_explicitly_pumped(self):
        scheduler = Scheduler()
        channel = SPSCChannel("Int32")
        observed = []

        def producer(actor_id):
            observed.append(("producer", actor_id))
            channel.send(42, actor_id=actor_id)

        scheduler.spawn(producer, name="producer")
        self.assertEqual(observed, [])
        self.assertEqual(scheduler.await_receive(channel, actor_id=0), 42)
        self.assertEqual(observed, [("producer", 1)])

    def test_pending_actor_is_requeued_in_fifo_order(self):
        scheduler = Scheduler()
        observed = []

        def pending(actor_id):
            observed.append(("pending", actor_id))
            return ActorStep.PENDING

        def complete(actor_id):
            observed.append(("complete", actor_id))

        scheduler.spawn(pending)
        scheduler.spawn(complete)
        self.assertFalse(scheduler.run_one())
        self.assertEqual([name for name, _ in observed], ["pending"])
        self.assertTrue(scheduler.run_one())
        self.assertEqual([name for name, _ in observed], ["pending", "complete"])
        self.assertEqual(len(scheduler.ready_queue), 1)

    def test_await_reports_deadlock_when_no_actor_can_supply_value(self):
        scheduler = Scheduler()
        channel = SPSCChannel("Bool")
        with self.assertRaises(SchedulerDeadlock):
            scheduler.await_receive(channel, actor_id=0)

    def test_explicit_endpoint_transfer_invalidates_previous_owner(self):
        channel = SPSCChannel("Int32")
        channel.transfer_endpoint("sender", 0, 1)
        with self.assertRaisesRegex(ChannelError, "owned by actor 1"):
            channel.send(3, actor_id=0)
        self.assertIs(channel.send(3, actor_id=1), ChannelStatus.READY)


if __name__ == "__main__":
    unittest.main()
