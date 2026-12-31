# Schedule a room's first light

A room with a shaded window can need help while the sun is still above
the horizon. Start with an observation. At the moment you reach for a
switch, check the elevation on `sun.sun` and whether the sun is rising.
If you only need a reaction as the sun crosses an angle, try a native
[Sun elevation trigger](https://www.home-assistant.io/triggers/sun.elevation_crossed_threshold/).

Here the dashboard also needs to answer “When will that happen today?”
and the evening curve needs a start time. That makes a forecast useful.

## Turn an angle into a time

[The Pyscript service](../pyscript/solar_schedule.py) uses Astral from
Home Assistant Core, the configured location and the local date. It uses
Astral's standard refraction correction and measures from a level horizon.
Site altitude alone cannot tell us how far below the observer the horizon
lies. Two models can give different times for the same angle, especially
near the horizon. Check the result in the room across seasons.

| Direction | Elevation | Date and time helper | Use |
| --- | ---: | --- | --- |
| Rising | −18° | `input_datetime.night_ends` | Morning starts |
| Rising | −0.3° | `input_datetime.sunrise_starts` | Tablet forecast |
| Rising | +6° | `input_datetime.sunrise_ends` | Day starts |
| Falling | +6° | `input_datetime.sunset_starts` | Sunset starts |
| Falling | −0.3° | `input_datetime.sunset_ends` | Night starts |

In Developer Tools → Actions, try a preview with a date in your local
summer and another in winter. The service uses Pyscript with `hass_is_global` and
`allow_all_imports` enabled. Review the permissions this gives every
Pyscript file before enabling them. A preview leaves the schedule and helpers alone.

```yaml
action: pyscript.solar_schedule
data:
  local_date: "2027-06-21"
  publish: false
```

Look for five increasing times on the requested date. At high latitudes a
crossing can be absent. This design rejects that day. Decide how the house
should behave in that season before using these thresholds there.

## Let Home Assistant own the clock

In [automations.yaml](../automations.yaml), **Refresh solar schedule**
requests today's times at startup and after the local date changes. It
checks every 15 minutes and skips the calculation when the published
date and all five helpers agree. Only today's schedule can be published.

A write to five helpers produces up to five separate state changes.
The service marks the schedule as updating, writes only changed values
and reads them back. Only then does it put today's date and the complete
schedule on `pyscript.solar_schedule_status`. The individual helpers can
show intermediate values. Consumers that need the whole set should check
the date and compare the helpers with the published schedule.

**Mode - Update Current Mode** checks that agreement at each scheduled
boundary and when a schedule becomes available. It selects the phase that
applies now, skipping a selection if the phase is already correct. For
example, a restart during Day can catch up directly to Day without running
the Morning lighting routine first. The preferred dimming deadline follows
the local weekday independently.

In a test instance, make one helper unavailable before a refresh.
The previous phase should hold and a notification should appear. Restore
the helper after a boundary. On retry, check the five times, the phase
and the trace of the room automation. An unchanged phase should leave
the room alone.

## Show the next light cue

The tablet shows first light through the minute of the morning −0.3°
crossing and switches back to it after evening golden hour starts.
Between those times it shows the start of golden hour. The morning
label uses `sunrise_starts`. The dashboard clock has a separate
`first_light` attribute that uses `sunrise_ends`, when Day begins.

In Settings → Devices & services → Helpers, create three Template sensors.
Use the names below and paste each expression into State. Both source
helpers need a local date and time. Leave units and device classes empty.

**First Light** (`sensor.first_light`)

```jinja
{% set first = as_timestamp(states('input_datetime.sunrise_starts'), none) %}
{{ first | timestamp_custom('%-I:%M %p') if first is not none else 'undefined' }}
```

**Golden Hour** (`sensor.golden_hour`)

```jinja
{% set gold = as_timestamp(states('input_datetime.sunset_starts'), none) %}
{{ gold | timestamp_custom('%-I:%M %p') if gold is not none else 'undefined' }}
```

**First Light Show** (`sensor.first_light_show`)

```jinja
{% set first = as_timestamp(states('input_datetime.sunrise_starts'), none) %}
{% set gold = as_timestamp(states('input_datetime.sunset_starts'), none) %}
{% set local = now() %}
{{ 'on' if first is not none and gold is not none and
   (local.strftime('%H:%M') <= first | timestamp_custom('%H:%M:%S') or
    local.strftime('%H:%M:%S') > gold | timestamp_custom('%H:%M:%S'))
   else 'off' }}
```

Use `sensor.first_light_show` to choose which label to show. The clock
expression refreshes at the start of each minute. Check the assigned entity
IDs before connecting the cards. HA may add a suffix if a name is taken.
