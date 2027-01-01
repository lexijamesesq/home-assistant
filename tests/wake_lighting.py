# /// script
# requires-python = ">=3.14,<3.15"
# dependencies = ["homeassistant==2026.12.4", "time-machine==3.6.0", "pyyaml"]
# ///
"""Run with uv run tests/wake_lighting.py. Only the isolated Core sees these devices."""

import asyncio
import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import time_machine
import yaml
from homeassistant import bootstrap, config_entries, core, loader, setup
from homeassistant.helpers import template

ROOT = Path(__file__).resolve().parents[1]
TRANSIT = (
    "upstairs_hallway_group",
    "downstairs_hallway",
    "garage_stairs",
    "den_hallway",
)
SLEEP = "input_boolean.mode_sleep"
VIRTUAL = "input_boolean.virtual_sleep"
MODE = "input_select.time_of_day_mode"


class WakeLighting(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.clock = self.enterContext(
            time_machine.travel(dt.datetime(2026, 12, 31, 18, 14, tzinfo=dt.UTC))
        )
        loop = asyncio.get_running_loop()
        loop.slow_callback_duration = float("inf")
        real = loop.time
        self.elapsed = 0
        self.enterContext(patch.object(loop, "time", lambda: real() + self.elapsed))
        macro = Path("custom_templates/sleep.jinja")
        if (ROOT / macro).exists():
            (Path(self.folder) / macro.parent).mkdir()
            shutil.copyfile(ROOT / macro, Path(self.folder) / macro)
        self.calls = []
        await self.boot()
        self.addAsyncCleanup(self.stop)

    async def boot(self, mode="Night"):
        scripts = yaml.safe_load((ROOT / "scripts.yaml").read_text())
        rows = yaml.safe_load((ROOT / "automations.yaml").read_text())
        sensor = ROOT / "template/sleep_ended.yaml"
        wake_rules = {
            "Sleep Mode Ended Update Lights",
            "Sleep Mode Wake Up Time Ended Update Lights",
        }
        # Other wake targets are outside these tests and must never dispatch to a device.
        rooms = {
            f"lighting_{room}": scripts[f"lighting_{room}"]
            for room in (*TRANSIT, "bedroom")
        }
        for room in ("kitchen", "rec_room_canvas", "den", "den_cabinets"):
            rooms[f"lighting_{room}"] = {"sequence": [{"stop": "Simulated room"}]}
        config = {
            "homeassistant": {
                "time_zone": "UTC",
                "name": "Test",
                "country": "US",
                "unit_system": "metric",
                "latitude": 0,
                "longitude": 0,
                "elevation": 0,
            },
            "script": rooms,
            "automation": [row for row in rows if row.get("alias") in wake_rules],
            "template": yaml.safe_load(sensor.read_text()) if sensor.exists() else [],
        }
        self.h = h = core.HomeAssistant(self.folder)
        h.config.skip_pip = True
        loader.async_setup(h)
        h.config_entries = config_entries.ConfigEntries(h, config)
        await loader.async_get_custom_components(h)
        self.assertTrue(await bootstrap.async_load_base_functionality(h))
        await bootstrap.async_process_ha_core_config(h, config["homeassistant"])

        await template.async_load_custom_templates(h)

        async def light(call):
            if self.h is h:
                entity = call.data["entity_id"]
                if isinstance(entity, list):
                    (entity,) = entity
                self.calls.append((entity, call.service, call.data.get("brightness")))

        async def ignore(call):
            pass

        h.services.async_register("input_select", "select_option", ignore)
        h.services.async_register("number", "set_value", ignore)
        for service in ("turn_on", "turn_off"):
            h.services.async_register("light", service, light)
        h.states.async_set(SLEEP, "off")
        h.states.async_set(VIRTUAL, "off")
        h.states.async_set("group.residents", "home")
        h.states.async_set(MODE, mode)
        h.states.async_set("light.bedroom", "on")
        h.states.async_set("sensor.brightness_curve_position", "0.3")
        for domain in (
            "homeassistant",
            "persistent_notification",
            "template",
            "script",
            "automation",
        ):
            self.assertTrue(
                await setup.async_setup_component(h, domain, config), domain
            )
        await h.async_start()
        await self.tick()
        for rule in wake_rules:
            self.assertTrue(
                any(
                    a.name == rule and a.state == "on"
                    for a in h.states.async_all("automation")
                ),
                rule,
            )

    async def stop(self):
        await self.h.async_stop()

    async def tick(self, seconds=0):
        self.elapsed += seconds
        self.clock.shift(seconds)
        for _ in range(60):
            await asyncio.sleep(0)

    async def run_room(self, room):
        await self.h.services.async_call(
            "script", "turn_on", {"entity_id": f"script.lighting_{room}"}, blocking=True
        )
        await self.tick()

    async def transit(self, level):
        self.calls.clear()
        for room in TRANSIT:
            await self.run_room(room)
        self.assertCountEqual(
            self.calls, [(f"light.{r}", "turn_on", level) for r in TRANSIT]
        )

    async def wake(self):
        self.h.states.async_set(SLEEP, "on")
        await self.tick()
        self.h.states.async_set(SLEEP, "off")
        await self.tick()

    async def test_boot_awake(self):
        await self.transit(60)

    async def test_boot_awake_in_day(self):
        self.h.states.async_set(MODE, "Day")
        await self.run_room("bedroom")
        self.assertEqual(self.calls, [("light.bedroom", "turn_off", None)])

    async def test_late_availability_is_not_waking(self):
        self.h.states.async_set(SLEEP, "unavailable")
        await self.tick()
        self.h.states.async_set(SLEEP, "off")
        await self.tick()
        self.assertEqual(self.calls, [])
        await self.transit(60)

    async def test_virtual_sleep_only_while_active(self):
        await self.tick(610)
        self.h.states.async_set(VIRTUAL, "on")
        await self.tick()
        await self.transit(10)
        self.h.states.async_set(VIRTUAL, "off")
        await self.tick()
        await self.transit(60)

    async def test_hallways_keep_original_deadline_after_restart(self):
        await self.tick(610)
        await self.wake()
        await self.transit(10)
        await self.tick(240)
        await self.stop()
        await self.boot()
        await self.tick(355)
        await self.transit(10)
        await self.tick(6)
        await self.transit(60)

    async def test_bedroom_rechecks_at_original_deadline(self):
        self.h.states.async_set(MODE, "Day")
        await self.wake()
        await self.tick(3)
        self.assertEqual(self.calls, [("light.bedroom", "turn_on", 75)])
        self.calls.clear()
        await self.tick(1797)
        await self.stop()
        await self.boot("Day")
        await self.tick(3595)
        self.assertEqual(self.calls, [])
        await self.tick(6)
        self.assertEqual(self.calls, [("light.bedroom", "turn_off", None)])


if __name__ == "__main__":
    unittest.main()
