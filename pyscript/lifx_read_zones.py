"""Read LIFX zone colors in unique chunks."""


@service
async def lifx_read_zones(entity_id="light.living_room_tv", tag="unknown"):
    """Read and log LIFX zone colors in tagged chunks of ten, without changing the light."""
    manager = hass.data["lifx"]
    coordinator = manager.entity_id_to_coordinator.get(entity_id)
    read = (
        getattr(coordinator.device, "get_extended_color_zones", None)
        if coordinator
        else None
    )
    if read is None:
        raise ValueError(f"No extended multizone LIFX device for {entity_id}")

    colors = await read()
    if not colors:
        raise RuntimeError(f"No LIFX zone colors returned for {entity_id}")

    zones = []
    for color in colors:
        native = color.to_protocol()
        zones.append([native.hue, native.saturation, native.brightness, native.kelvin])
    for start in range(0, len(zones), 10):
        chunk = chr(ord("A") + start // 10)
        log.warning(f"ZD_{tag}_{chunk}:{zones[start : start + 10]}")
