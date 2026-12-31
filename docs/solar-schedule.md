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
| Rising | −0.3° | `input_datetime.sunrise_starts` | Morning label cutoff |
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
the date and compare the helpers with the published schedule. Both the
refresh automation and the mode controller use the [same verification
macro](../custom_templates/solar_schedule.jinja). Load it with
`homeassistant.reload_custom_templates` before enabling those automations.
A missing import prevents both checks from running, including the path
that would normally raise a notification.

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

The Home dashboard gets the two display times from the
[dashboard clock](../template/date_time.yaml). Its `first_light` attribute
shows when Day starts (+6° rising). Its `golden_hour` attribute shows
when Sunset starts (+6° falling).

The card asks a separate question. When should it switch labels?
Here it stops showing First Light after the earlier −0.3° crossing
minute. It switches back after golden hour starts. That means it can
show Golden Hour before the displayed Day time arrives. To adapt this
card, decide whether the switch and the displayed time should coincide.

In Settings → Devices & services → Helpers, create a Template sensor
named **First Light Show** with this state. Check that Home Assistant
assigned `sensor.first_light_show`. The expression refreshes on minute
ticks and when either input changes.

```jinja
{% set first = as_timestamp(states('input_datetime.sunrise_starts'), none) %}
{% set gold = as_timestamp(states('input_datetime.sunset_starts'), none) %}
{% set local = now() %}
{{ 'on' if first is not none and gold is not none and
   (local.strftime('%H:%M') <= first | timestamp_custom('%H:%M:%S') or
    local.strftime('%H:%M:%S') > gold | timestamp_custom('%H:%M:%S'))
   else 'off' }}
```

A card that supports templates can now choose the label and time together.

```jinja
{% set early = is_state('sensor.first_light_show', 'on') %}
{{ 'First Light' if early else 'Golden Hour' }}
{{ state_attr('sensor.dashboard_date_time', 'first_light' if early else 'golden_hour') }}
```

The retired wall display used a different morning time. Only its legacy
[YAML cards](../lovelace/dashboard/partials/home.yaml) need the separate
`sensor.first_light` and `sensor.golden_hour` aliases. Skip those when
building the Home card.
