# /// script
# requires-python = ">=3.14,<3.15"
# dependencies = ["homeassistant==2026.12.4", "time-machine==3.6.0", "pyyaml"]
# ///
"""Run with uv run tests/guest_visits.py. Only the isolated instance receives events."""

import asyncio
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import time_machine
import yaml
from homeassistant import bootstrap, config_entries, core, loader, setup
from homeassistant.helpers import template

ROOT = Path(__file__).resolve().parents[1]
RESIDENTS = "group.residents"
GUEST = "input_boolean.mode_guest"
PERSON = "binary_sensor.main_floor_person_detected"
EXIT = "binary_sensor.garage_actual"
SIMULATION = "input_boolean.virtual_lexi"
START = "pyscript.virtual_lexi_start"
NOTIFY = "notify.lexi_phone"
SECURITY = "sensor.dashboard_home_state"
THEATER = "input_boolean.mode_home_theater"
ALIASES = {
    "Mode - Guest On",
    "Mode - Guest Off",
    "Guest - Evaluate presence",
    "Guest - Check sustained insecurity",
    "Virtual Lexi - Start",
    "Virtual Lexi - Stop (escape hatch)",
    "Start Welcome Lighting",
    "Notify of Guest Motion Detected",
    "Notify Security - Home Not Secure for Extended Period of Time When Away",
}


def configuration():
    rows = yaml.safe_load((ROOT / "automations.yaml").read_text())
    policies = [r for r in rows if r.get("alias") in ALIASES]
    if {r["alias"] for r in policies} != ALIASES:
        raise ValueError("Guest automation missing")
    entries = json.loads((ROOT / ".storage/input_select").read_text())["data"]["items"]
    evidence = next(item for item in entries if item["id"] == "guest_evidence")
    return {
        "homeassistant": {
            "time_zone": "UTC",
            "name": "Test",
            "country": "US",
            "unit_system": "metric",
            "latitude": 0,
            "longitude": 0,
            "elevation": 0,
        },
        "input_select": {
            "guest_evidence": {"options": evidence["options"]},
            "time_of_day_mode": {
                "options": ["Day", "Sunset", "Night"],
                "initial": "Night",
            },
        },
        "input_boolean": {
            name: {"initial": False}
            for name in (
                "mode_guest",
                "guest_continuing",
                "mode_home_theater",
                "virtual_lexi",
                "virtual_sleep",
                "virtual_home_theater",
                "virtual_home_theater_playing",
            )
        },
        "automation": policies,
    }


class GuestVisitTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = self.enterContext(time_machine.travel(dt.datetime.now(dt.UTC)))
        loop = asyncio.get_running_loop()
        # Advancing a simulated clock is not a slow asyncio callback.
        loop.slow_callback_duration = float("inf")
        real = loop.time
        self.elapsed = 0
        self.enterContext(patch.object(loop, "time", lambda: real() + self.elapsed))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        macro = ROOT / "custom_templates" / "residents.jinja"
        if macro.exists():
            (folder / "custom_templates").mkdir()
            (folder / "custom_templates" / macro.name).write_bytes(macro.read_bytes())
        config = configuration()
        # Let Core reload a separate unrelated automation through its real service.
        other = {
            "id": "unrelated",
            "alias": "Unrelated",
            "triggers": [{"trigger": "event", "event_type": "unrelated"}],
            "actions": [{"stop": "Done"}],
        }
        (folder / "configuration.yaml").write_text(
            yaml.safe_dump({"automation": [*config["automation"], other]})
        )
        self.hass = h = core.HomeAssistant(str(folder))
        h.config.skip_pip = True
        loader.async_setup(h)
        h.config_entries = config_entries.ConfigEntries(h, config)
        await loader.async_get_custom_components(h)
        self.assertTrue(await bootstrap.async_load_base_functionality(h))
        self.addAsyncCleanup(self.shutdown)
        await bootstrap.async_process_ha_core_config(h, config["homeassistant"])
        await template.async_load_custom_templates(h)
        for domain in (
            "homeassistant",
            "persistent_notification",
            "input_select",
            "input_boolean",
            "automation",
        ):
            self.assertTrue(
                await setup.async_setup_component(h, domain, config), domain
            )
        self.calls = []

        @core.callback
        def record(call):
            key = f"{call.domain}.{call.service}"
            self.calls.append(key)
            if key == START:
                h.states.async_set(SIMULATION, "on")

        for action in (NOTIFY, START, "pyscript.virtual_lexi_stop", "script.turn_on"):
            h.services.async_register(*action.split("."), record)
        for entity in (
            PERSON,
            EXIT,
            "binary_sensor.front_door",
            "binary_sensor.garage_door",
            "group.motion_guest_areas",
        ):
            h.states.async_set(entity, "off")
        h.states.async_set("pyscript.virtual_lexi_ready", "on")
        h.states.async_set(SECURITY, "Secure")
        for lock in ("lock.front_door_lock", "lock.august_web_garage_door"):
            h.states.async_set(lock, "locked")
        self.resident("home")
        await h.async_start()
        await self.advance(0)
        self.assertEqual(
            {e.name for e in h.states.async_all("automation") if e.state == "on"},
            ALIASES,
        )

    async def shutdown(self):
        await asyncio.sleep(0.05)
        await self.hass.async_stop()

    def resident(self, state):
        self.hass.states.async_set("person.test", state)
        self.hass.states.async_set(RESIDENTS, state, {"entity_id": ["person.test"]})

    async def advance(self, seconds):
        # Advance both HA timestamps and asyncio deadlines, draining ready tasks
        # without blocking on the long-lived inactivity and warning delays.
        self.elapsed += seconds
        self.clock.shift(seconds)
        for _ in range(80):
            await asyncio.sleep(0)

    async def reload_other(self):
        await self.hass.services.async_call(
            "automation", "reload", {"id": "unrelated"}, blocking=True
        )
        await self.advance(0)
        self.assertTrue(self.hass.states.is_state("automation.unrelated", "on"))

    def guest(self, value):
        self.assertTrue(self.hass.states.is_state(GUEST, value), self.calls)

    async def test_departure_during_reload(self):
        self.resident("not_home")
        await self.advance(60)
        await self.reload_other()
        await self.advance(179)
        self.assertNotIn(START, self.calls)
        await self.advance(2)
        self.assertEqual(self.calls, [START])

    async def test_quiet_visit_survives_reload_until_possible_exit(self):
        self.resident("not_home")
        await self.advance(35)
        self.hass.states.async_set(PERSON, "on")
        await self.advance(20)
        await self.reload_other()
        await self.advance(186)
        self.guest("on")
        await self.reload_other()
        await self.advance(1801)
        self.guest("on")
        self.assertEqual(self.calls, [])
        self.hass.states.async_set(EXIT, "on")
        await self.advance(3)
        self.hass.states.async_set(EXIT, "off")
        await self.advance(0)
        await self.advance(1799)
        self.guest("on")
        await self.advance(2)
        self.guest("off")
        self.assertEqual(self.calls, [START])

    async def test_manual_clear_cancels_a_stay(self):
        self.resident("not_home")
        await self.advance(15)
        self.hass.states.async_set(PERSON, "on")
        await self.advance(10)
        for service in ("turn_on", "turn_off"):
            await self.hass.services.async_call(
                "input_boolean", service, {"entity_id": GUEST}, blocking=True
            )
            await self.advance(5)
        await self.advance(206)
        self.guest("off")
        self.assertEqual(self.calls.count(START), 1)

    async def test_motion_alone_at_sunset(self):
        await self.hass.services.async_call(
            "input_select",
            "select_option",
            {"entity_id": "input_select.time_of_day_mode", "option": "Day"},
            blocking=True,
        )
        self.resident("not_home")
        await self.advance(60)
        self.hass.states.async_set("group.motion_guest_areas", "on")
        await self.hass.services.async_call(
            "input_select",
            "select_option",
            {"entity_id": "input_select.time_of_day_mode", "option": "Sunset"},
            blocking=True,
        )
        await self.advance(179)
        self.assertEqual(self.calls, [])
        await self.advance(2)
        self.guest("off")
        self.assertEqual(self.calls, [START])

    async def test_theater_preserves_the_warning(self):
        await self.hass.services.async_call(
            "input_boolean", "turn_on", {"entity_id": THEATER}, blocking=True
        )
        self.resident("not_home")
        self.hass.states.async_set(SECURITY, "Insecure")
        await self.advance(0)
        await self.advance(241)
        self.guest("on")
        self.assertEqual(self.calls, [])
        await self.advance(360)
        self.assertEqual(self.calls, [NOTIFY])

    async def test_no_expiry_during_loss_of_exit_coverage(self):
        self.resident("not_home")
        await self.advance(15)
        self.hass.states.async_set(EXIT, "on")
        await self.advance(8)
        self.hass.states.async_set(EXIT, "off")
        await self.advance(10)
        self.hass.states.async_set(PERSON, "on")
        await self.advance(230)
        await self.reload_other()
        await self.advance(1801)
        self.guest("on")
        self.hass.states.async_set(EXIT, "unavailable")
        await self.advance(5)
        await self.advance(1801)
        self.guest("on")
        self.assertNotIn(START, self.calls)

    async def test_warning_during_visit(self):
        self.resident("not_home")
        await self.advance(241)
        self.hass.states.async_set(EXIT, "on")
        self.hass.states.async_set(SECURITY, "Insecure")
        await self.advance(0)
        await self.advance(3)
        self.guest("on")
        self.assertEqual(self.calls.count(NOTIFY), 1)
        await self.advance(300)
        await self.reload_other()
        await self.advance(296)
        self.assertEqual(self.calls.count(NOTIFY), 1)
        await self.advance(2)
        self.assertEqual(self.calls.count(NOTIFY), 2)
        self.guest("on")


if __name__ == "__main__":
    unittest.main()
