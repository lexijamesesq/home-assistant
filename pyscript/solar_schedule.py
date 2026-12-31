"""Calculate the house's solar crossings. Home Assistant schedules the refresh."""

from datetime import date, timedelta

from astral import Observer, SunDirection
from astral.sun import time_at_elevation
from homeassistant.util import dt as dt_util

STATUS = "pyscript.solar_schedule_status"
FIRST_LIGHT = ("sunrise_starts", -0.3, SunDirection.RISING)
CROSSINGS = (
    ("night_ends", -18, SunDirection.RISING),
    FIRST_LIGHT,
    ("sunrise_ends", 6, SunDirection.RISING),
    ("sunset_starts", 6, SunDirection.SETTING),
    ("sunset_ends", -0.3, SunDirection.SETTING),
)


@time_trigger("startup")
def solar_service_ready():
    # Let registration finish before signalling availability to HA.
    task.sleep(0)
    if not state.exist(STATUS) and service.has_service("pyscript", "solar_schedule"):
        state.set(STATUS, "ready")


def calculate(local_date, crossings=CROSSINGS):
    day = date.fromisoformat(local_date)
    if day.isoformat() != local_date:
        raise ValueError("Expected YYYY-MM-DD")

    # Use Astral's default refraction. Site altitude is not height above the horizon.
    observer = Observer(hass.config.latitude, hass.config.longitude, elevation=0)
    zone = dt_util.get_default_time_zone()
    schedule = {}
    previous = ""
    for name, angle, direction in crossings:
        try:
            crossing = time_at_elevation(observer, angle, day, direction, zone)
        except ValueError:
            raise ValueError(f"No solar crossing for {name} on {local_date}")
        stamp = crossing.replace(tzinfo=None).isoformat(sep=" ", timespec="seconds")
        if crossing.date() != day or stamp <= previous:
            raise ValueError("Crossings are out of order or outside the local day")
        schedule[name] = stamp
        previous = stamp
    return schedule


def publication_attributes(local_date, schedule):
    """A missing display forecast must never prevent today's controls from running."""
    attributes = {"schedule": schedule}
    try:
        tomorrow = date.fromisoformat(local_date) + timedelta(days=1)
        morning = calculate(tomorrow.isoformat(), (FIRST_LIGHT,))
        attributes["tomorrow_sunrise_starts"] = morning["sunrise_starts"]
    except Exception as exc:
        log.warning(f"solar_schedule: no first light forecast: {exc}")
    return attributes


def write_helpers(schedule, changed):
    for name in schedule:
        helper = hass.states.get(f"input_datetime.{name}")
        if (
            not helper
            or not helper.attributes.get("has_date")
            or not helper.attributes.get("has_time")
        ):
            raise ValueError(f"Expected a date and time helper for {name}")

    for name, stamp in schedule.items():
        entity = f"input_datetime.{name}"
        if state.get(entity) != stamp:
            input_datetime.set_datetime(entity_id=entity, datetime=stamp, blocking=True)
            changed.append(name)

    for name, stamp in schedule.items():
        if state.get(f"input_datetime.{name}") != stamp:
            raise ValueError(f"Readback failed for {name}")


@service(supports_response="only")
def solar_schedule(local_date, publish=False):
    """yaml
    name: Solar schedule
    description: Preview local solar crossings or update today's five solar helpers.
    fields:
      local_date:
        name: Local date
        required: true
        selector:
          date: {}
      publish:
        name: Update today's helpers
        default: false
        selector:
          boolean: {}
    """
    changed = []
    result = {
        "ok": False,
        "date": local_date,
        "schedule": {},
        "changed": changed,
        "error": "",
    }
    try:
        if not isinstance(publish, bool):
            raise ValueError("Publish must be a boolean")
        if publish:
            if local_date != dt_util.now().date().isoformat():
                result["error"] = "Only today's crossings may be published"
                return result
            if "publish" in task.name2id():
                result["error"] = "A solar update is already running"
                return result
            task.unique("publish", kill_me=True)
            state.set(STATUS, "updating", {})

        schedule = calculate(local_date)
        result["schedule"] = schedule
        if publish:
            write_helpers(schedule, changed)
            attributes = publication_attributes(local_date, schedule)
            if local_date != dt_util.now().date().isoformat():
                raise ValueError("Local date changed during publication")
            state.set(STATUS, local_date, attributes)
        result["ok"] = True
    except Exception as exc:
        result["error"] = str(exc)
        if publish is True:
            state.set(STATUS, "failed", {"error": str(exc)})
            log.error(f"solar_schedule: publication failed: {exc}")
    return result
