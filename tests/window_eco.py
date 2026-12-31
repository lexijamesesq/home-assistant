# /// script
# requires-python = ">=3.14,<3.15"
# dependencies = ["homeassistant==2026.12.4", "time-machine==3.6.0", "pyyaml"]
# ///
"""Run with uv run tests/window_eco.py against an isolated Core and simulated devices."""

import asyncio
import datetime as dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import time_machine
import yaml
from homeassistant import bootstrap, config_entries, core, loader, setup
from homeassistant.exceptions import HomeAssistantError

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT = "lexijamesesq/window_eco.yaml"
WINDOWS = "group.all_windows"
DOWN, UP = "climate.downstairs", "climate.upstairs"
CONTACTS = ["binary_sensor.one", "binary_sensor.two"]
HELPERS = ["window_eco_downstairs", "window_eco_upstairs"]


class WindowEco(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = self.enterContext(
            time_machine.travel(
                dt.datetime.now(dt.UTC).replace(minute=1, second=0, microsecond=0)
            )
        )
        loop = asyncio.get_running_loop()
        loop.slow_callback_duration = float("inf")
        real = loop.time
        self.elapsed = 0
        self.enterContext(patch.object(loop, "time", lambda: real() + self.elapsed))
        path = Path("blueprints/automation") / BLUEPRINT
        (self.folder / path).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / path, self.folder / path)
        self.calls = []
        self.reject = set()
        self.hold = set()
        self.slow = asyncio.Event()
        self.pause = None
        self.addAsyncCleanup(self.stop)
        await self.boot()

    async def boot(self, windows="off", presets=("none", "none")):
        rows = yaml.safe_load((ROOT / "automations.yaml").read_text())
        autos = [a for a in rows if a.get("use_blueprint", {}).get("path") == BLUEPRINT]
        entries = json.loads((ROOT / ".storage/input_select").read_text())["data"][
            "items"
        ]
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
            "input_select": {
                r["id"]: {k: r[k] for k in ("options", "initial") if k in r}
                for r in entries
                if r["id"] in HELPERS
            },
            "automation": autos,
        }
        (self.folder / "configuration.yaml").write_text(
            yaml.safe_dump({"automation": autos})
        )
        self.h = core.HomeAssistant(str(self.folder))
        h = self.h
        h.config.skip_pip = True
        loader.async_setup(h)
        h.config_entries = config_entries.ConfigEntries(h, config)
        await loader.async_get_custom_components(h)
        self.assertTrue(await bootstrap.async_load_base_functionality(h))
        await bootstrap.async_process_ha_core_config(h, config["homeassistant"])

        async def dispatch(call):
            # Reboots share this test loop. Retired instances cannot command the new devices.
            if self.h is h:
                await self.command(call)

        h.services.async_register("climate", "set_preset_mode", dispatch)
        h.states.async_set("group.residents", "not_home")
        h.states.async_set("input_boolean.mode_guest", "off")
        self.windows(windows)
        for z, p in zip((DOWN, UP), presets, strict=True):
            self.report(z, p)
        for domain in (
            "homeassistant",
            "persistent_notification",
            "input_select",
            "automation",
        ):
            self.assertTrue(
                await setup.async_setup_component(h, domain, config), domain
            )
        await h.async_start()
        await self.tick()
        self.assertEqual(
            [s.state for s in h.states.async_all("automation")], ["on", "on"]
        )

    async def stop(self):
        self.slow.set()
        await asyncio.sleep(0.05)
        await self.h.async_stop()

    async def command(self, call):
        zone = call.data["entity_id"]
        if isinstance(zone, list):
            (zone,) = zone
        pair = zone, call.data["preset_mode"]
        self.calls.append(pair)
        if pair in self.reject:
            raise HomeAssistantError("Simulated thermostat rejection")
        if pair == self.pause:
            await self.slow.wait()
        if pair not in self.hold:
            self.report(*pair)

    def windows(self, first, second="off"):
        for entity, value in zip(CONTACTS, (first, second), strict=True):
            self.h.states.async_set(entity, value)
        group = "on" if "on" in (first, second) else "off"
        self.h.states.async_set(WINDOWS, group, {"entity_id": CONTACTS})

    def report(self, zone, preset="none", state="heat_cool"):
        self.h.states.async_set(zone, state, {"preset_mode": preset} if preset else {})

    def presets(self):
        return tuple(
            self.h.states.get(z).attributes.get("preset_mode") for z in (DOWN, UP)
        )

    async def tick(self, seconds=0):
        self.elapsed += seconds
        self.clock.shift(seconds)
        for _ in range(80):
            await asyncio.sleep(0)

    async def open(self):
        self.windows("on")
        await self.tick()
        await self.tick(16)

    async def close(self):
        self.windows("off")
        await self.tick()

    async def test_away_and_last_close(self):
        self.windows("on")
        await self.tick()
        await self.tick(14)
        self.assertEqual(self.calls, [])
        await self.tick(1.1)
        self.assertEqual(self.presets(), ("eco", "eco"))
        self.windows("on", "on")
        self.windows("off", "on")
        await self.tick()
        self.assertEqual(self.presets(), ("eco", "eco"))
        await self.close()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_restart_during_opening(self):
        self.windows("on")
        await self.tick()
        await self.tick(5)
        await self.stop()
        await self.boot(windows="on")
        await self.tick(14)
        self.assertFalse(self.calls)
        await self.tick(2)
        self.assertEqual(self.presets(), ("eco", "eco"))

    async def test_no_takeover_on_startup_without_an_opening(self):
        await self.stop()
        await self.boot(windows="on")
        await self.tick(301)
        self.assertEqual(self.calls, [])

    async def test_reload_during_opening(self):
        self.windows("on")
        await self.tick()
        await self.tick(4)
        await self.h.services.async_call("automation", "reload", {}, blocking=True)
        await self.tick(10)
        self.assertFalse(self.calls)
        await self.tick(2)
        self.assertEqual(self.presets(), ("eco", "eco"))

    async def test_contact_lost_and_restored_after_restart(self):
        await self.open()
        await self.stop()
        await self.boot(windows="unavailable", presets=("eco", "eco"))
        self.assertEqual(self.presets(), ("eco", "eco"))
        await self.close()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_eco_before_window_stays_manual(self):
        self.report(DOWN, "eco")
        self.h.states.async_set("input_boolean.mode_guest", "on")
        await self.open()
        self.h.states.async_set("input_boolean.mode_guest", "off")
        await self.close()
        self.assertEqual(self.calls, [(UP, "eco"), (UP, "none")])

    async def test_brief_opening(self):
        self.windows("on")
        await self.tick(10)
        await self.close()
        await self.tick(20)
        self.assertFalse(self.calls)

    async def test_preserve_manual_eco_and_off(self):
        self.report(UP, "eco")
        self.report(DOWN, state="off")
        await self.open()
        await self.close()
        self.assertFalse(self.calls)

    async def test_manual_exit_then_reentry(self):
        await self.open()
        self.report(UP)
        self.report(UP, "eco")
        await self.tick()
        await self.close()
        self.assertEqual(self.presets(), ("none", "eco"))
        self.assertNotIn((UP, "none"), self.calls)

    async def test_close_during_command(self):
        self.pause = DOWN, "eco"
        await self.open()
        await self.close()
        self.assertIn((UP, "none"), self.calls)
        self.slow.set()
        await self.tick()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_independent_restoration(self):
        self.pause = DOWN, "none"
        await self.open()
        await self.close()
        self.assertEqual(self.presets(), ("eco", "none"))
        self.report(UP, "eco")
        self.slow.set()
        await self.tick()
        self.assertEqual(self.presets(), ("none", "eco"))

    async def test_rejection_does_not_claim_manual_eco(self):
        self.reject.add((UP, "eco"))
        await self.open()
        self.report(UP, "eco")
        await self.close()
        self.assertEqual(self.presets(), ("none", "eco"))

    async def test_offline_zone(self):
        self.report(UP, None, "unavailable")
        await self.open()
        self.assertEqual(self.calls, [(DOWN, "eco")])
        self.report(UP)
        await self.tick()
        self.assertEqual(self.presets(), ("eco", "eco"))
        self.report(DOWN, None, "unavailable")
        await self.close()
        self.assertNotIn((DOWN, "none"), self.calls)
        self.report(DOWN, "eco")
        await self.tick()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_partial_contact_data(self):
        await self.open()
        self.windows("off", "unavailable")
        await self.tick()
        self.assertEqual(self.presets(), ("eco", "eco"))
        await self.close()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_restart_preserves_only_our_override(self):
        self.report(UP, "eco")
        await self.open()
        await self.stop()
        self.calls.clear()
        await self.boot(presets=("eco", "eco"))
        self.assertEqual(self.calls, [(DOWN, "none")])

    async def test_failed_restore_retries_on_reload(self):
        await self.open()
        self.reject.add((DOWN, "none"))
        await self.close()
        self.assertEqual(self.presets(), ("eco", "none"))
        self.reject.clear()
        await self.h.services.async_call("automation", "reload", {}, blocking=True)
        await self.tick()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_reopen_before_restore_feedback(self):
        await self.open()
        self.hold.add((DOWN, "none"))
        await self.close()
        await self.open()
        self.report(DOWN, "none")
        await self.tick()
        self.assertEqual(self.presets(), ("eco", "eco"))

    async def test_retry_after_missing_restore_feedback(self):
        await self.open()
        self.hold.add((UP, "none"))
        await self.close()
        self.assertEqual(self.presets(), ("none", "eco"))
        self.hold.clear()
        await self.tick(31)
        await self.tick(255)
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_restart_while_open_and_occupied(self):
        self.h.states.async_set("group.residents", "home")
        await self.open()
        self.assertEqual(self.presets(), ("eco", "eco"))
        await self.stop()
        self.calls.clear()
        await self.boot(windows="on", presets=("eco", "eco"))
        self.assertFalse(self.calls)
        await self.close()
        self.assertEqual(self.presets(), ("none", "none"))

    async def test_recovery_after_short_open(self):
        self.report(UP, None, "unavailable")
        await self.open()
        await self.close()
        self.report(UP)
        await self.tick()
        self.assertFalse(any(zone == UP for zone, _ in self.calls))

    async def test_late_unconfirmed_feedback(self):
        self.hold.add((DOWN, "eco"))
        await self.open()
        await self.tick(31)
        self.report(DOWN, "eco")
        await self.close()
        self.assertEqual(self.presets(), ("eco", "none"))


if __name__ == "__main__":
    unittest.main()
