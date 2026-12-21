"""Sonos Grouping Service for pyscript.

Uses the privately configured node-sonos-http-api endpoint for speaker grouping.
The HTTP API handles transport state management internally, avoiding the
UPnP Error 800 and timeout issues with HA's media_player.join and SoCo.
"""

import requests
from urllib.parse import quote

SONOS_API = pyscript.config["global"]["sonos_api_url"].rstrip("/")

# Main group excludes Rec Room TV (Beam, TV-connected)
MAIN_GROUP_MEMBERS = ["Bathroom", "Kitchen", "Living Room", "Rec Room", "Den", "Move"]
DEFAULT_COORDINATOR = "Bedroom"


def _api_call(path):
    """Call node-sonos-http-api and return success status."""
    url = f"{SONOS_API}/{quote(path)}"
    try:
        resp = task.executor(requests.get, url, timeout=10)
        data = resp.json()
        return data.get("status") == "success"
    except Exception as e:
        log.warning(f"sonos_group: API call failed: {path}: {e}")
        return False


def _groups():
    """Read the bridge's current coordinator for each room."""
    response = task.executor(requests.get, f"{SONOS_API}/zones", timeout=10)
    response.raise_for_status()
    groups = {}
    for zone in response.json():
        for member in zone["members"]:
            groups[member["roomName"]] = zone["coordinator"]["roomName"]
    return groups


def _move(room, target, delay, known_rooms):
    """Wait for discovery to confirm one change before sending another."""
    detach = room == target
    path = f"{room}/leave" if detach else f"{room}/join/{target}"
    if not _api_call(path):
        raise RuntimeError(f"Sonos command failed for {room}")
    for _ in range(3):
        task.sleep(delay)
        groups = _groups()
        if not known_rooms.issubset(groups) or groups.get(room) != target:
            continue
        if detach and list(groups.values()).count(target) != 1:
            continue
        return groups
    raise RuntimeError(f"Sonos did not confirm {room} under {target}")


@service
def sonos_group_all(coordinator_name=None, delay=2):
    """Group the main speakers under Bedroom or another main room.

    Args:
        coordinator_name: Coordinator speaker name (default: Bedroom)
        delay: Seconds between topology checks (default: 2)
    """
    target = coordinator_name or DEFAULT_COORDINATOR
    rooms = [DEFAULT_COORDINATOR] + MAIN_GROUP_MEMBERS
    groups = _groups()
    if target not in rooms or not set(rooms).issubset(groups):
        raise RuntimeError("Check Sonos coordinator and main speaker discovery")

    known_rooms = set(groups)
    # Detach the target only if it follows another room or includes an outsider.
    outsiders = [
        room for room in groups if room not in rooms and groups[room] == target
    ]
    if groups[target] != target or outsiders:
        groups = _move(target, target, delay, known_rooms)

    # Move followers first so their old coordinator stays available until last.
    pending = [room for room in rooms if groups.get(room) != target]
    followers = [room for room in pending if groups.get(room) != room]
    leaders = [room for room in pending if groups.get(room) == room]
    for room in followers + leaders:
        if groups.get(room) != target:
            groups = _move(room, target, delay, known_rooms)

    actual = {room for room in groups if groups[room] == target}
    if actual != set(rooms):
        raise RuntimeError("Sonos reported unexpected final group membership")
    log.info(f"sonos_group_all: verified {len(rooms)} speakers under {target}")
