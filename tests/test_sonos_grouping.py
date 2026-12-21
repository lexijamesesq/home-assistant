"""Exercise Sonos grouping against an offline, stateful HTTP API."""

from pathlib import Path
import runpy
import types
import unittest
from unittest.mock import Mock, patch


API = "https://example.invalid/sonos/"


def zone(coordinator, *others):
    return {
        "coordinator": {"roomName": coordinator},
        "members": [{"roomName": room} for room in (coordinator, *others)],
    }


class SonosGroupingTests(unittest.TestCase):
    def setUp(self):
        self.move_grouped = False
        self.apply_join = True
        self.commands = []
        requests = types.ModuleType("requests")
        requests.get = Mock(side_effect=self.get)
        self.request = requests.get
        task = types.SimpleNamespace(
            executor=lambda fn, *args, **kwargs: fn(*args, **kwargs),
            sleep=Mock(),
        )
        with patch.dict("sys.modules", {"requests": requests}):
            script = runpy.run_path(
                str(Path(__file__).parents[1] / "pyscript/sonos_group.py"),
                init_globals={
                    "pyscript": types.SimpleNamespace(
                        config={"global": {"sonos_api_url": API}}
                    ),
                    "service": lambda fn: fn,
                    "task": task,
                    "log": Mock(),
                },
            )
        self.group_all = script["sonos_group_all"]

    def get(self, url, **kwargs):
        if url == API + "zones":
            members = ["Bathroom", "Kitchen", "Living Room", "Rec Room", "Den"]
            if self.move_grouped:
                members.append("Move")
            zones = [zone("Bedroom", *members), zone("Rec Room TV")]
            if not self.move_grouped:
                zones.append(zone("Move"))
            return Mock(json=lambda: zones)

        self.commands.append(url)
        if url == API + "Move/join/Bedroom" and self.apply_join:
            self.move_grouped = True
        return Mock(json=lambda: {"status": "success"})

    def test_correct_group_needs_no_commands(self):
        self.move_grouped = True
        self.group_all()
        self.assertEqual(self.commands, [])

    def test_only_standalone_move_joins_bedroom(self):
        self.group_all()
        self.assertEqual(self.commands, [API + "Move/join/Bedroom"])

    def test_acknowledged_join_without_membership_change_fails(self):
        self.apply_join = False
        with self.assertRaises(RuntimeError):
            self.group_all()
        self.assertIn(API + "Move/join/Bedroom", self.commands)
        self.assertEqual(set(self.commands), {API + "Move/join/Bedroom"})

    def test_split_group_moves_follower_before_its_coordinator(self):
        bedroom = ["Bathroom", "Den", "Move"]
        pending = ["Kitchen", "Living Room", "Rec Room"]

        def get(url, **kwargs):
            if url == API + "zones":
                zones = [zone("Bedroom", *bedroom), zone("Rec Room TV")]
                if "Kitchen" in pending:
                    zones.append(
                        zone(
                            "Kitchen",
                            *(["Living Room"] if "Living Room" in pending else []),
                        )
                    )
                if "Rec Room" in pending:
                    zones.append(zone("Rec Room"))
                return Mock(json=lambda: zones)
            self.commands.append(url)
            room = (
                url.removeprefix(API).removesuffix("/join/Bedroom").replace("%20", " ")
            )
            pending.remove(room)
            bedroom.append(room)
            return Mock(json=lambda: {"status": "success"})

        self.request.side_effect = get
        self.group_all()
        self.assertEqual(
            self.commands,
            [
                API + "Living%20Room/join/Bedroom",
                API + "Kitchen/join/Bedroom",
                API + "Rec%20Room/join/Bedroom",
            ],
        )

    def test_tv_detach_waits_for_standalone_bedroom_before_joining(self):
        stale = [zone("Bedroom", "Rec Room TV")]
        separated = [zone("Bedroom"), zone("Rec Room TV")]
        members = ["Bathroom", "Kitchen", "Living Room", "Rec Room", "Den", "Move"]
        snapshots = [stale, stale, [zone("Bedroom")], separated]
        joined = []

        def get(url, **kwargs):
            if url == API + "zones":
                if snapshots:
                    groups = snapshots.pop(0)
                else:
                    groups = [zone("Bedroom", *joined), zone("Rec Room TV")]
                return Mock(
                    json=lambda: groups + [zone(r) for r in members if r not in joined]
                )
            self.commands.append(url)
            if url != API + "Bedroom/leave":
                self.assertFalse(snapshots)
                joined.append(
                    url.removeprefix(API)
                    .removesuffix("/join/Bedroom")
                    .replace("%20", " ")
                )
            return Mock(json=lambda: {"status": "success"})

        self.request.side_effect = get
        self.group_all()
        self.assertEqual(self.commands[0], API + "Bedroom/leave")
        self.assertEqual(len(self.commands), 7)
        self.assertCountEqual(joined, members)

    def test_tv_still_attached_stops_before_any_join(self):
        def get(url, **kwargs):
            if url == API + "zones":
                return Mock(
                    json=lambda: [
                        zone(
                            "Bedroom",
                            "Rec Room TV",
                            "Bathroom",
                            "Kitchen",
                            "Living Room",
                            "Rec Room",
                            "Den",
                            "Move",
                        )
                    ]
                )
            self.commands.append(url)
            return Mock(json=lambda: {"status": "success"})

        self.request.side_effect = get
        with self.assertRaisesRegex(RuntimeError, "did not confirm"):
            self.group_all()
        self.assertEqual(self.commands, [API + "Bedroom/leave"])
