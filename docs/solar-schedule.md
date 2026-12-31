# Solar time and house modes

By the time the sun reaches the horizon, the kitchen can already feel
dark. How early should the lights come on?

A fixed offset from sunset assumes the sun takes the same amount of time
to cover the last few degrees every evening. Its path across the horizon
changes with the seasons. Here the useful reference is the sun's elevation.
The house enters **Sunset** as the sun descends through +6°, while there's
still enough daylight to ease into indoor lighting.

On the way up, the same +6° means there's enough daylight for **Day**.
The angles below stay fixed as the time between them changes with the
seasons.

![The sun rises through −18° into Morning and +6° into Day, then falls through +6° into Sunset and −0.3° into Night. First Light falls within Morning.](figures/solar-day.svg)

## Five crossings, four phases

The solar calculation knows when the sun crosses an angle. The mode
controller gives that crossing meaning in the house.

| Direction | Elevation | What changes | Date and time helper |
| --- | ---: | --- | --- |
| Rising | −18° | Morning begins. Someone waking early gets low light. | `night_ends` |
| Rising | −0.3° | The Home dashboard reaches First Light. Morning continues. | `sunrise_starts` |
| Rising | +6° | Day begins. The kitchen can rely on daylight. | `sunrise_ends` |
| Falling | +6° | Sunset begins. The dashboard calls this Golden Hour. | `sunset_starts` |
| Falling | −0.3° | Night begins. [Progressive dimming](lighting.md) starts. | `sunset_ends` |

First Light is a good example of the difference between information
someone might want and a reason for a room to change. It matters to the
person looking at the dashboard. The kitchen has the same job on either
side of that minute.

The four phases occupy one dropdown. Sleep, Guest and Home Theater each
have an independent switch. Morning can arrive while someone is asleep,
and turning Sleep off leaves the house in the right phase of daylight.

Solar elevation is a useful common reference across seasons. It can't
measure cloud cover, the orientation of a window or the shade from a
neighboring building. The thresholds reflect how daylight feels in this
home. Each room still decides how much that information matters.

## Why calculate a schedule?

A room that only needs to react when the sun crosses +6° could use an
elevation trigger. Two other questions make the time of the crossing
worth knowing in advance.

- **When is the next First Light or Golden Hour?** The dashboard shows
  the next of the two and changes labels at the displayed minute. After
  Golden Hour it can show tomorrow's First Light without moving today's
  controls to tomorrow.
- **How far through the evening are we?** The lighting curve needs the
  time Night began to measure elapsed time. A light turned on an hour
  later should start at the level appropriate then.

A small Pyscript service uses Astral from Home Assistant Core to calculate
the crossings for a local date and location. It assumes a level horizon
and uses Astral's default refraction correction. Each `input_datetime`
stores the date as well as the clock time. Home Assistant schedules the
four transitions directly.

## Knowing which day the schedule describes

Five helpers mean five separate writes. During a refresh, each time can
look perfectly reasonable while some still belong to yesterday.

The service marks the update in progress, writes changed values and reads
all five back. It then publishes the date and the complete schedule. The
mode controller waits for today's publication and checks that every helper
agrees with it. Tomorrow's dashboard forecast is optional.

A scheduled transition and a fresh publication both prompt the same
question. **Which phase contains the current time?** If Home Assistant
comes back online halfway through Sunset, it can go directly to Sunset.
If the phase is already correct, there's nothing to change.

This design assumes all five crossings occur in order on the same local
date. At latitudes where the sun stays above −18° all night, for example,
the schedule can't meet that condition. The controller holds its phase,
Home Assistant reports the problem and the refresh automation retries
every 15 minutes. A retry can recover from an unavailable service. A
season without a crossing would need a different definition of Morning.

## Implementation

| Responsibility | Source |
| --- | --- |
| Calculate and publish the crossing times | [Solar schedule service](../pyscript/solar_schedule.py) |
| Request a missing or stale schedule | [Refresh solar schedule](../automations.yaml#L2420) |
| Verify today's publication | [Shared schedule check](../custom_templates/solar_schedule.jinja) |
| Select the current phase | [Mode - Update Current Mode](../automations.yaml#L2030) |
| Display the next crossing | [Next light calculation](../custom_templates/dashboard_solar.jinja) and [Home dashboard](../.storage/lovelace.dashboard_home#L299) |

[State-driven, event-based home automation](architecture.md) · [Progressive dimming](lighting.md)
