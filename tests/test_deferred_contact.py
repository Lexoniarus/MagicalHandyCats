"""Contact is delivered by real core owners only after safe supported arrival."""

from __future__ import annotations

import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from magical_handy_cats.application.deferred_contact import (
    ContactIntent,
    ContactIntentPorts,
    DeferredContactCoordinator,
)
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.world.contracts import ObjectFootprint
from magical_handy_cats.world.portrait import PortraitPoint
from magical_handy_cats.world.room import RoomPoint
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class DeferredContactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = (
            Path(self.enterContext(tempfile.TemporaryDirectory())) / "contact.db"
        )
        self.clock = FakeClock()
        self.session = self.open()
        self.session.update_settings(auto_walk=False, spontaneous_talk=False)
        self.session._activity.next_rest = self.session._activity.next_box = 100000

    def open(self) -> CatSession:
        return CatSession.open(
            self.path,
            clock=self.clock,
            rng=random.Random(23),
            worker=ManualSocialWorker(),
        )

    def step(self, count: int = 1) -> None:
        for _ in range(count):
            self.clock.advance(0.25)
            self.session.tick()

    def start_flight(self) -> None:
        spatial = self.session._spatial
        spatial._locate(spatial.geometry.support("tree_hub").point)
        spatial.support_id = "tree_hub"
        spatial.start("tree", "chill", {}, support="tree_top")
        self.step()
        assert spatial.motion is not None
        self.assertEqual(spatial.motion.phase[0], "flight")

    def assert_supported_idle(self) -> None:
        self.assertTrue(self.session._spatial.idle_ready)
        self.assertIsNotNone(self.session._spatial.resting_support)
        self.assertFalse(self.session._activity.active)

    def test_midflight_tap_waits_for_safe_landing_before_contact(self) -> None:
        self.start_flight()
        spatial = self.session._spatial
        before = spatial.point
        real_click = self.session._contact.click
        deliveries: list[PortraitPoint] = []

        def click(button: str) -> None:
            self.assert_supported_idle()
            deliveries.append(spatial.point)
            self.assertEqual(button, "left")
            real_click("left")

        with patch.object(self.session._contact, "click", side_effect=click):
            self.session.contact()
            self.assertEqual(spatial.point, before)
            self.assertEqual(deliveries, [])
            self.assertTrue(self.session._deferred_contact.pending)
            for _ in range(60):
                self.step()
                if deliveries:
                    break
        self.assertEqual(len(deliveries), 1)
        self.assertEqual(deliveries[0].elevation, 0)
        self.assertFalse(self.session._deferred_contact.pending)

    def test_explicit_talk_waits_for_box_hide_and_checked_exit_hop(self) -> None:
        spatial = self.session._spatial
        spatial._locate(PortraitPoint(130, 30))
        self.assertTrue(self.session._activity.enter_box())
        for _ in range(80):
            self.step()
            if self.session._activity.box_phase == "occupied":
                break
        self.assertEqual(self.session._activity.box_phase, "occupied")
        real_care = self.session.perform_care
        deliveries: list[str] = []

        def care(action: str) -> object:
            self.assert_supported_idle()
            deliveries.append(action)
            return real_care(action)

        with patch.object(self.session, "perform_care", side_effect=care):
            reply = self.session.execute_browser("care", {"action": "talk"})
            self.assertTrue(reply["queued"])
            self.assertEqual(deliveries, [])
            self.assertEqual(spatial.point, PortraitPoint(78, 28))
            for _ in range(40):
                self.step()
                if deliveries:
                    break
        self.assertEqual(deliveries, ["talk"])
        self.assertEqual(spatial.point, PortraitPoint(78, 48))

    def test_explicit_talk_has_no_effect_in_air_and_optional_roam_cannot_starve_it(
        self,
    ) -> None:
        self.session.update_settings(auto_walk=True)
        self.session._behavior.next_roam = 0
        self.start_flight()
        before = self.session._state.friendship_history
        with patch.object(
            self.session, "perform_care", wraps=self.session.perform_care
        ) as care:
            self.assertTrue(
                self.session.execute_browser("care", {"action": "talk"})["queued"]
            )
            self.assertEqual(self.session._state.friendship_history, before)
            self.assertEqual(care.call_count, 0)
            for _ in range(60):
                self.step()
                if care.called:
                    break
            self.assertEqual(care.call_count, 1)
            care.assert_called_once_with("talk")
            self.assert_supported_idle()

    def test_covering_modal_cancels_pending_contact_without_delayed_replay(
        self,
    ) -> None:
        self.start_flight()
        with patch.object(
            self.session._contact, "click", wraps=self.session._contact.click
        ) as click:
            self.session.contact()
            self.session.execute_browser(
                "frontend_activity", {"kind": "presentation_pause"}
            )
            self.step(30)
            self.session.execute_browser(
                "frontend_activity", {"kind": "presentation_resume"}
            )
            self.step(4)
            self.assertEqual(click.call_count, 0)
        self.assertFalse(self.session._deferred_contact.pending)

    def test_cold_restart_does_not_replay_pending_talk(self) -> None:
        self.start_flight()
        self.session.execute_browser("care", {"action": "talk"})
        self.session.save()
        self.session = self.open()
        self.assertFalse(self.session._deferred_contact.pending)
        with patch.object(
            self.session, "perform_care", wraps=self.session.perform_care
        ) as care:
            self.step(30)
            self.assertEqual(care.call_count, 0)

    def test_critical_water_is_consumed_before_queued_contact(self) -> None:
        self.start_flight()
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), hydration=10)
        )
        real_click = self.session._contact.click
        delivered: list[int] = []

        def click(_button: str) -> None:
            self.assert_supported_idle()
            self.assertGreater(self.session._state.hydration, 20)
            self.assertLess(len(self.session._stations.snapshot().water), 4)
            delivered.append(1)
            real_click("left")

        with patch.object(self.session._contact, "click", side_effect=click):
            self.session.contact()
            for _ in range(80):
                self.step()
                if delivered:
                    break
        self.assertEqual(delivered, [1])

    def test_necessary_sleep_cancels_old_contact_instead_of_waking_later(self) -> None:
        self.start_flight()
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), energy=10)
        )
        with patch.object(
            self.session._contact, "click", wraps=self.session._contact.click
        ) as click:
            self.session.contact()
            self.step(80)
            self.assertTrue(self.session._state.sleeping)
            self.assertFalse(self.session._deferred_contact.pending)
            self.assertEqual(click.call_count, 0)

    def test_expiration_and_repeated_delivery_do_not_replay_contact(self) -> None:
        delivered: list[ContactIntent] = []
        blocked = {"critical": True}
        owner = DeferredContactCoordinator(
            ContactIntentPorts(
                supported_idle=lambda: True,
                sleeping=lambda: False,
                critical_care=lambda: blocked["critical"],
                visible=lambda: True,
                prepare_stop=lambda: None,
                deliver=delivered.append,
            )
        )
        owner.request("talk", 5)
        self.assertFalse(owner.advance(34.9))
        self.assertTrue(owner.pending)
        self.assertFalse(owner.advance(35))
        self.assertFalse(owner.pending)
        self.assertEqual(delivered, [])
        owner.request("contact", 40)
        blocked["critical"] = False
        self.assertTrue(owner.advance(41))
        self.assertFalse(owner.advance(42))
        self.assertEqual(delivered, ["contact"])

    def test_completed_offline_food_contact_allows_talk_on_checked_ground(self) -> None:
        self.session.save()
        self.clock.advance(3600)
        self.session = self.open()
        self.session.tick()
        self.assertEqual(self.session._spatial.support_id, "food")
        self.assertEqual(self.session._spatial.point.elevation, 0)
        self.assertTrue(self.session._contact_supported_idle())
        with patch.object(
            self.session._router, "dispatch", wraps=self.session._router.dispatch
        ) as dispatch:
            reply = self.session.perform_care("talk")
        self.assertEqual(reply.result.action, "talk")
        self.assertEqual(dispatch.call_count, 1)

    def test_floor_contact_does_not_ignore_obstacles_or_unsupported_heights(
        self,
    ) -> None:
        spatial, world = self.session._spatial, self.session._world
        spatial._locate(PortraitPoint(130, 30))
        item = world.place_resting("dry_food", 130, ObjectFootprint(3, 3))
        world.move_in_room(
            item.instance_id, RoomPoint(130, 30), 0, expected_revision=item.revision
        )
        self.assertFalse(self.session._contact_supported_idle())
        with self.assertRaises(ValueError):
            self.session.perform_care("talk")
        spatial._locate(spatial.geometry.support("tree_top").point)
        spatial.support_id = "tree_top"
        self.assertTrue(self.session._contact_supported_idle())
        spatial._locate(spatial.geometry.support("tree_lower").point)
        spatial.support_id = "tree_lower"
        self.assertFalse(self.session._contact_supported_idle())

    def test_new_menu_talk_waits_through_hidden_ticks_until_resume(self) -> None:
        self.start_flight()
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_pause"}
        )
        with patch.object(
            self.session, "perform_care", wraps=self.session.perform_care
        ) as care:
            self.assertTrue(
                self.session.execute_browser("care", {"action": "talk"})["queued"]
            )
            self.step(16)
            self.assertTrue(self.session._deferred_contact.pending)
            self.assertEqual(care.call_count, 0)
            self.session.execute_browser(
                "frontend_activity", {"kind": "presentation_resume"}
            )
            self.step(2)
            care.assert_called_once_with("talk")
        self.assertFalse(self.session._deferred_contact.pending)

    def test_later_pause_cancels_a_new_hidden_menu_talk(self) -> None:
        self.start_flight()
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_pause"}
        )
        self.session.execute_browser("care", {"action": "talk"})
        self.step()
        self.assertTrue(self.session._deferred_contact.pending)
        with patch.object(
            self.session, "perform_care", wraps=self.session.perform_care
        ) as care:
            self.session.execute_browser(
                "frontend_activity", {"kind": "presentation_pause"}
            )
            self.session.execute_browser(
                "frontend_activity", {"kind": "presentation_resume"}
            )
            self.step(24)
            self.assertEqual(care.call_count, 0)
        self.assertFalse(self.session._deferred_contact.pending)

    def test_hidden_menu_talk_expires_before_resume(self) -> None:
        self.start_flight()
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_pause"}
        )
        self.session.execute_browser("care", {"action": "talk"})
        self.clock.advance(31)
        with patch.object(
            self.session, "perform_care", wraps=self.session.perform_care
        ) as care:
            self.session.tick()
            self.session.execute_browser(
                "frontend_activity", {"kind": "presentation_resume"}
            )
            self.step(24)
            self.assertEqual(care.call_count, 0)
        self.assertFalse(self.session._deferred_contact.pending)
