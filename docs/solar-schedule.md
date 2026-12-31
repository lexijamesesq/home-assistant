# Solar time and house modes

The kitchen can need light roughly half an hour before sunset. An automation
tied to the sunset event would be punctual every day and consistently
late for the people in the room.

We use **solar elevation** as a proxy for available daylight. As the sun
descends through +6°, the house enters Sunset. The interval between that
crossing and the horizon varies with the season. A fixed offset from
sunset would assume the sun covers those last six degrees at a constant
rate throughout the year. Elevation follows the geometry, though it
cannot account for cloud cover or the orientation of a particular window.

![Solar elevation across a day, with four mode boundaries and the First Light display cue](images/solar.svg)

## Four phases, five crossings

Home Assistant publishes the phase as [shared state](architecture.md)
in a single selector, `input_select.time_of_day_mode`. Exactly one phase
applies at a time.

```mermaid
stateDiagram-v2
    direction LR
    Night --> Morning: −18° rising
    Morning --> Day: +6° rising
    Day --> Sunset: +6° falling
    Sunset --> Night: −0.3° falling
```

Sleep, Guest and Home Theater are independent dimensions. Someone can
sleep through the transition to Morning. When they wake, the current
daylight phase is already available. There is no previous mode to restore.
The [kitchen script](https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/scripts.yaml#L182-L231)
gives sleep priority over its usual Morning nightlight.

The fifth crossing, −0.3° rising, is **First Light** on the Home dashboard.
It falls inside Morning and has no effect on the mode. The
[dashboard](../custom_templates/dashboard_solar.jinja) alternates between
First Light and Golden Hour (+6° falling) at the displayed minute.
After Golden Hour it needs tomorrow's First Light. That forecast is
optional, so a failure to calculate it leaves today's controls intact.

## Why publish a schedule?

An elevation trigger can tell us when a crossing happens. The dashboard
needs to know when it *will* happen. [Progressive dimming](lighting.md)
needs to know when Night *began*, even after a restart. All three uses
share one set of timestamps.

A [Pyscript service](../pyscript/solar_schedule.py) calculates the crossings
with Home Assistant Core's Astral library, the configured coordinates and
local time zone. It assumes a level horizon and uses Astral's default
refraction correction. The distinction between apparent and geometric
elevation matters most near the horizon. Two implementations can agree
on the angle and still disagree on the time. Here the calculation and
its dependencies follow Core's release cycle. The choice of angles
remains a household decision.

The model requires five ordered crossings on the same local date, a
condition some latitudes cannot meet year-round.

## Consistency and recovery

Home Assistant updates five date and time helpers individually. During
a refresh, some can still describe yesterday. The service marks the
schedule as updating, reads back all five values after writing them,
then publishes the verified set and its date. A
[shared check](../custom_templates/solar_schedule.jinja) requires today's
date and agreement between the publication and every helper.

The [refresh automation](https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L2419-L2462)
checks at startup, when the service becomes ready and every 15 minutes.
It requests a calculation only if verification fails. The
[mode controller](https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L2029-L2118)
holds the current phase until a verified schedule is available.

Each scheduled boundary and each new publication prompts the same
question. **Which interval contains the current time?** After an outage
spanning dawn, the controller can go directly from Night to Day without
running Morning routines. If Day is already selected, it makes no change.
