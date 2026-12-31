"""Exercise solar publication through the service with simulated helper feedback."""

import runpy
import unittest
from datetime import datetime
from itertools import cycle
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class SolarScheduleTests(unittest.TestCase):
    def test_dropped_write_blocks_readiness_until_retry(self):
        today = datetime(2027, 1, 8)
        day = today.date().isoformat()
        status = "pyscript.solar_schedule_status"
        dropped = "input_datetime.sunrise_ends"
        states = {status: "ready"}
        writes = []
        ready = []

        def set_datetime(entity_id, datetime, blocking):
            writes.append(entity_id)
            if entity_id != dropped or writes.count(dropped) > 1:
                states[entity_id] = datetime

        def signal(entity_id, value, attributes):
            states[entity_id] = value
            if entity_id == status and value == day:
                ready.append(attributes)

        # Fixed crossings keep the failure isolated to helper feedback.
        times = cycle(today.replace(hour=h) for h in (5, 6, 7, 17, 18))
        forecast = []

        def crossing(observer, angle, when, direction, zone):
            if when == today.date():
                return next(times)
            if not forecast:
                raise ValueError("No crossing tomorrow")
            return forecast[0]

        modules = {
            "astral": Mock(),
            "astral.sun": Mock(time_at_elevation=crossing),
            "homeassistant.util": Mock(dt=Mock(now=lambda: today)),
        }
        helper = SimpleNamespace(attributes={"has_date": True, "has_time": True})
        hass = Mock()
        hass.states.get.return_value = helper
        with patch.dict("sys.modules", modules):
            script = runpy.run_path(
                str(Path(__file__).parents[1] / "pyscript/solar_schedule.py"),
                init_globals={
                    "hass": hass,
                    "service": lambda **kwargs: lambda fn: fn,
                    "time_trigger": lambda event: lambda fn: fn,
                    "state": SimpleNamespace(get=states.get, set=signal),
                    "input_datetime": SimpleNamespace(set_datetime=set_datetime),
                    "task": Mock(name2id=lambda: {}),
                    "log": Mock(),
                },
            )

        schedule = script["solar_schedule"]
        preview = schedule(day)
        self.assertTrue(preview["ok"])
        self.assertEqual(states, {status: "ready"})
        self.assertEqual(writes, [])

        self.assertFalse(schedule(day, publish=True)["ok"])
        self.assertEqual(states[status], "failed")
        self.assertEqual(ready, [])

        first_attempt = len(writes)
        self.assertTrue(schedule(day, publish=True)["ok"])
        self.assertEqual(writes[first_attempt:], [dropped])
        self.assertEqual(states[dropped], preview["schedule"]["sunrise_ends"])
        self.assertEqual(states[status], day)
        self.assertNotIn("tomorrow_sunrise_starts", ready[-1])
        self.assertEqual(ready[-1]["schedule"], preview["schedule"])

        # A later forecast can populate the card without moving a single helper.
        forecast.append(datetime(2027, 1, 9, 6, 12))
        before = writes.copy()
        self.assertTrue(schedule(day, publish=True)["ok"])
        self.assertEqual(writes, before)
        self.assertEqual(ready[-1]["tomorrow_sunrise_starts"], "2027-01-09 06:12:00")
        self.assertEqual(ready[-1]["schedule"], preview["schedule"])
