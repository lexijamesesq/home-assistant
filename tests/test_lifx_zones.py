"""Exercise the Pyscript LIFX services without contacting lights."""

import ast
import runpy
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

PYSCRIPT = Path(__file__).parents[1] / "pyscript"
LIGHT = "light.patio_test"


class LifxZonesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.device = SimpleNamespace(
            set_extended_color_zones=AsyncMock(), get_extended_color_zones=AsyncMock()
        )
        self.service = lambda fn: fn
        self.calls = Mock()
        self.service.call = self.calls
        self.log = Mock()
        self.globals = {
            "hass": SimpleNamespace(
                data={
                    "lifx": SimpleNamespace(
                        entity_id_to_coordinator={
                            LIGHT: SimpleNamespace(device=self.device)
                        }
                    )
                }
            ),
            "log": self.log,
            "service": self.service,
            "task": SimpleNamespace(sleep=Mock()),
        }

    async def test_scene_replay_sends_ordered_unpadded_colors_before_power_on(self):
        lifx = ModuleType("lifx")
        expected_colors = [object(), object()]
        lifx.HSBK = Mock(side_effect=expected_colors)
        operations = []
        self.device.set_extended_color_zones.side_effect = lambda *args: (
            operations.append("zones")
        )
        self.calls.side_effect = lambda *args, **kwargs: operations.append("power")
        with patch.dict(sys.modules, {"lifx": lifx}):
            script = runpy.run_path(
                str(PYSCRIPT / "lifx_zones.py"), init_globals=self.globals
            )
        await script["lifx_set_zones"](
            LIGHT, [[32768, 65535, 0, 3500], [49152, 0, 65535, 6500]], power_on=True
        )
        self.assertEqual(
            [call.args for call in lifx.HSBK.call_args_list],
            [(180, 1, 0, 3500), (270, 0, 1, 6500)],
        )
        (index, colors), _ = self.device.set_extended_color_zones.await_args
        self.assertEqual(index, 0)
        self.assertEqual(colors, expected_colors)
        self.calls.assert_called_once_with("light", "turn_on", entity_id=LIGHT)
        self.assertEqual(operations, ["zones", "power"])

    async def test_capture_logs_native_colors_in_order_across_chunk_boundary(self):
        native = [[index, 35570, 64983, 3500] for index in range(11)]
        self.device.get_extended_color_zones.return_value = [
            SimpleNamespace(
                to_protocol=Mock(
                    return_value=SimpleNamespace(
                        hue=h, saturation=s, brightness=b, kelvin=k
                    )
                )
            )
            for h, s, b, k in native
        ]
        script = runpy.run_path(
            str(PYSCRIPT / "lifx_read_zones.py"), init_globals=self.globals
        )
        await script["lifx_read_zones"](LIGHT, tag="sample")

        self.device.get_extended_color_zones.assert_awaited_once_with()
        self.device.set_extended_color_zones.assert_not_called()
        self.calls.assert_not_called()
        records = [
            call.args[0].split(":", 1) for call in self.log.warning.call_args_list
        ]
        self.assertEqual([tag for tag, _ in records], ["ZD_sample_A", "ZD_sample_B"])
        self.assertEqual(
            [ast.literal_eval(values) for _, values in records],
            [native[:10], native[10:]],
        )
