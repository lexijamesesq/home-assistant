"""Exercise Virtual Lexi services with a clock and simulated HA helpers."""

import datetime as dt
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ACTIVE = "input_boolean.virtual_lexi"
SLEEP = "input_boolean.virtual_sleep"
THEATER = "input_boolean.virtual_home_theater"
PLAYING = "input_boolean.virtual_home_theater_playing"
NEXT = "input_datetime.virtual_next_event_time"
RESIDENTS = "group.residents"
GUEST = "input_boolean.mode_guest"
DOWNSTAIRS = "group.downstairs_inside_lights"
BEDROOM = "light.bedroom"
BATH = "light.bathroom"
WC = "light.bathroom_wc_dimmer"


class VirtualLexiTests(unittest.TestCase):
    def setUp(self):
        class Clock(dt.datetime):
            @classmethod
            def now(cls):
                return self.now

        self.enterContext(patch.object(dt, "datetime", Clock))
        self.states = {
            ACTIVE: "off",
            SLEEP: "off",
            THEATER: "off",
            PLAYING: "off",
            RESIDENTS: "not_home",
            GUEST: "off",
            DOWNSTAIRS: "on",
            BEDROOM: "on",
            BATH: "off",
            WC: "on",
        }
        self.commands = []
        self.stop_on = None
        self.room_scripts = []

        def switch(value):
            def apply(entity_id, **kwargs):
                for target in [entity_id] if isinstance(entity_id, str) else entity_id:
                    self.commands.append((target, value))
                    self.states[target] = value
                    if (target, value) == self.stop_on:
                        self.services["virtual_lexi_stop"]()
                        self.commands.clear()  # Observe only commands after stop.

            return apply

        def set_value(entity_id, value=0, **kwargs):
            self.states[entity_id] = str(kwargs.get("datetime", value))

        switches = SimpleNamespace(turn_on=switch("on"), turn_off=switch("off"))
        self.services = runpy.run_path(
            str(Path(__file__).parents[1] / "pyscript/virtual_lexi.py"),
            init_globals={
                "service": lambda fn: fn,
                "time_trigger": lambda *args: lambda fn: fn,
                "state": self.states,
                "log": Mock(),
                "task": Mock(),
                "script": SimpleNamespace(
                    turn_on=lambda entity_id: self.room_scripts.extend(entity_id)
                ),
                "input_boolean": switches,
                "light": switches,
                "input_text": SimpleNamespace(set_value=set_value),
                "input_datetime": SimpleNamespace(set_datetime=set_value),
                "counter": SimpleNamespace(
                    reset=set_value,
                    set_value=set_value,
                    increment=lambda entity_id, **kw: set_value(
                        entity_id, int(self.states[entity_id]) + 1
                    ),
                ),
            },
        )
        self.recover = self.services["virtual_lexi_catchup"]
        self.fire = self.services["virtual_lexi_fire_next"]

    def start(self, shadow=False):
        self.now = dt.datetime(2025, 1, 1, 17)
        # Seed 4 watches a movie, prepares for bed at 20:23, switches the
        # lights off at 21:16 and wakes at 05:17 the following morning.
        with patch("random.randint", return_value=4):
            self.services["virtual_lexi_start"](shadow=shadow)
        self.commands.clear()

    def next_event(self):
        self.now = dt.datetime.fromisoformat(self.states[NEXT])
        self.fire()

    def test_movie_resumes_then_pauses_on_schedule(self):
        self.start()
        self.now = dt.datetime(2025, 1, 1, 18)
        self.recover()
        self.assertEqual(self.states[PLAYING], "on")
        self.assertEqual(self.states[NEXT], "2025-01-01 19:09:03")
        self.next_event()
        self.assertEqual(self.states[THEATER], "on")
        self.assertEqual(self.states[PLAYING], "off")

    def test_bedtime_before_lights_out(self):
        self.start()
        self.now = dt.datetime(2025, 1, 1, 21)
        self.recover()
        self.assertEqual(self.states[DOWNSTAIRS], "off")
        self.assertEqual(self.states[SLEEP], "on")
        self.assertEqual(self.states[BATH], "on")
        self.assertEqual(self.states[BEDROOM], "on")
        self.assertNotIn((THEATER, "on"), self.commands)
        self.next_event()
        self.assertEqual(self.states[BEDROOM], "off")
        self.assertEqual(self.states[BATH], "off")

    def test_movie_to_asleep_without_flashing_bathroom(self):
        self.start()
        self.next_event()
        self.next_event()
        self.assertEqual(self.states[PLAYING], "on")
        self.commands.clear()
        self.now = dt.datetime(2025, 1, 1, 23)
        self.recover()
        self.assertEqual(self.states[SLEEP], "on")
        for key in (THEATER, PLAYING, DOWNSTAIRS, BEDROOM, BATH, WC):
            self.assertEqual(self.states[key], "off", key)
        self.assertNotIn((BATH, "on"), self.commands)
        self.assertEqual(self.states[NEXT], "2025-01-02 05:17:39")
        self.commands.clear()
        self.recover()
        self.assertEqual(self.commands, [])
        self.next_event()
        self.assertEqual(self.states[ACTIVE], "off")
        self.assertEqual(self.states[SLEEP], "off")

    def test_entire_night_missed(self):
        self.start()
        self.now = dt.datetime(2025, 1, 2, 8)
        self.recover()
        self.assertEqual(self.states[ACTIVE], "off")
        for target, value in self.commands:
            self.assertFalse(target.startswith(("light.", "group.")), target)
            self.assertEqual(value, "off", target)

    def test_missed_lights_out_and_wake_after_bathroom_was_lit(self):
        self.start()
        for _ in range(6):
            self.next_event()
        self.assertEqual(self.states[BATH], "on")
        self.assertEqual(self.states[SLEEP], "on")
        self.commands.clear()
        self.now = dt.datetime(2025, 1, 2, 8)
        self.recover()
        self.assertEqual(self.states[BATH], "off")
        self.assertEqual(self.states[SLEEP], "off")
        self.assertEqual(self.states[ACTIVE], "off")
        self.assertNotIn((SLEEP, "on"), self.commands)

    def test_delayed_timer_and_recovery_can_arrive_in_either_order(self):
        for first, second in ((self.fire, self.recover), (self.recover, self.fire)):
            with self.subTest(first=first.__name__):
                self.start()
                self.now = dt.datetime(2025, 1, 1, 23)
                first()
                second()
                self.assertNotIn((THEATER, "on"), self.commands)
                self.assertNotIn((BATH, "on"), self.commands)
                self.assertEqual(self.states[SLEEP], "on")
                self.assertEqual(self.states[NEXT], "2025-01-02 05:17:39")
                self.next_event()
                self.assertEqual(self.states[ACTIVE], "off")

    def test_stop_during_sleep_update_prevents_further_commands(self):
        self.start()
        for _ in range(5):
            self.next_event()
        self.stop_on = (SLEEP, "on")
        self.now = dt.datetime(2025, 1, 1, 21)
        self.recover()
        self.assertEqual(self.states[ACTIVE], "off")
        self.assertEqual(self.states[SLEEP], "off")
        self.assertEqual(self.commands, [])
        self.assertLess(dt.datetime.fromisoformat(self.states[NEXT]), self.now)

    def test_downstairs_stays_dark_until_sleep_takes_over(self):
        self.start()
        self.next_event()
        self.next_event()
        self.commands.clear()
        self.now = dt.datetime(2025, 1, 1, 20, 22)
        self.recover()
        # Clearing the theater here would trigger a relight on the way upstairs.
        self.assertEqual(self.commands, [(DOWNSTAIRS, "off")])
        self.next_event()
        self.assertEqual(self.states[SLEEP], "on")
        self.assertEqual(self.states[BATH], "on")
        self.assertEqual(self.states[PLAYING], "off")
        self.assertEqual(self.states[THEATER], "off")

    def test_restored_sleep_cannot_retrigger_the_delayed_room_shutdown(self):
        self.start()
        self.now = dt.datetime(2025, 1, 1, 21)
        self.recover()
        self.now += dt.timedelta(hours=1)
        self.recover()
        self.assertIn("script.lighting_den", self.room_scripts)
        self.assertIn("script.lighting_patio", self.room_scripts)
        self.assertNotIn("script.lighting_bedroom", self.room_scripts)

    def test_scheduled_step_retries_an_unavailable_recipe(self):
        self.start()
        self.now = dt.datetime(2025, 1, 1, 18)
        with patch.dict(self.states, {"input_text.virtual_plan_recipe": "unavailable"}):
            self.fire()
            self.assertEqual(self.commands, [])
            self.assertEqual(self.states[ACTIVE], "on")
            retry = dt.datetime.fromisoformat(self.states[NEXT])
            self.assertGreater(retry, self.now)
        self.now = retry
        self.fire()
        self.assertEqual(self.states[PLAYING], "on")
        self.assertEqual(self.states[NEXT], "2025-01-01 19:09:03")

    def test_broken_recipe_retires_playback_without_another_action(self):
        self.start()
        self.next_event()
        self.next_event()
        self.states["input_text.virtual_plan_recipe"] = "{}"
        self.commands.clear()
        self.next_event()
        self.assertEqual(self.states[ACTIVE], "off")
        self.assertEqual(self.states[THEATER], "off")
        self.assertEqual(self.states[PLAYING], "off")
        self.assertFalse(
            any(target.startswith("light.") for target, _ in self.commands)
        )
        self.services["virtual_lexi_catchup"]()
        self.assertEqual(self.states[ACTIVE], "off")

    def test_shadow_advances_without_house_commands(self):
        self.start(shadow=True)
        self.now = dt.datetime(2025, 1, 1, 23)
        self.recover()
        self.assertEqual(self.states[NEXT], "2025-01-02 05:17:39")
        self.assertEqual(self.commands, [])

    def test_recovery_requires_confirmed_vacancy(self):
        for key, value in (
            (RESIDENTS, "home"),
            (RESIDENTS, "unknown"),
            (GUEST, "on"),
            (GUEST, "unavailable"),
        ):
            with self.subTest(key=key, value=value):
                self.start()
                self.now += dt.timedelta(hours=6)
                with patch.dict(self.states, {key: value}):
                    before = self.states.copy()
                    self.recover()
                    self.assertEqual(self.commands, [])
                    self.assertEqual(self.states, before)

    def test_late_callbacks_cannot_revive_a_stopped_plan(self):
        self.start()
        self.services["virtual_lexi_stop"]()
        self.commands.clear()
        self.now = dt.datetime(2025, 1, 1, 23)
        self.recover()
        self.fire()
        self.assertEqual(self.commands, [])
        self.assertEqual(self.states[ACTIVE], "off")
