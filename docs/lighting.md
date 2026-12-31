# Context-aware lighting and progressive dimming

Halfway through the evening fade, someone pauses a movie. How bright
should the living room be? Restoring the level from the start of the
movie would put the room an hour or two behind the rest of the house.

We treat brightness as a function of current conditions. The house
publishes how far the evening has progressed. The living room can sit
out the entire fade and still choose an appropriate level on pause.
That ability to rejoin the curve at any point is the main benefit of
[shared state and local decisions](architecture.md).

## Two clocks define the evening

The [solar schedule](solar-schedule.md) sets the start. Sunset mode
brings up the lights while there is still daylight. Night begins when
the sun falls through −0.3°, and progressive dimming starts there.
The [deadline] follows a household preference, 20:00 local time on
most nights and 21:00 on Friday and Saturday. An earlier winter sunset
therefore produces a longer, gentler fade.

A [template sensor] publishes `sensor.brightness_curve_position` on a
scale from 0 to 1. During the fade, it divides elapsed time by the
duration of the interval and rounds to two decimal places. It evaluates
every five minutes, on mode changes and at startup. Each evaluation uses
the clock directly, so missed updates don't accumulate timing error.

![Living room and kitchen brightness decline at different rates toward their own floors and hold through midnight.](images/dimming.svg)

## One position, several responses

Each room interpolates between its own ceiling and floor in Home
Assistant brightness units. The interpolation is linear in the command
value. Perceived brightness also depends on the lamps and the room.

```text
target = round(floor + (ceiling − floor) × (1 − position))
```

| Room and context | Start | Halfway | Deadline |
| --- | ---: | ---: | ---: |
| [Kitchen] | 145 | 90 | 35 |
| [Living room], normal | 190 | 120 | 50 |
| Living room, theater paused | 100 | 62 | 25 |
| [Downstairs hallway], on demand | 75 | 50 | 25 |

During Night, with Sleep off, theater playback darkens the living room
and leaves the kitchen at 13. A pause halfway through the fade brings
the living room to 62 and the kitchen to 90. Turning theater mode off
at that same instant would bring the living room to 120. Only the room
scripts know those priorities.

## What can turn a light on?

The [kitchen and living room automations] distinguish the reason for
running from the calculation of the target. A curve update can adjust
a lit room. It cannot relight a room someone switched off. The living
room also ignores curve updates during theater playback. A change of
mode or playback state can still bring the lights back. A manual
brightness adjustment while the lights remain on can yield to the next
curve update.

When someone opens the front door or walks into a dark hallway, the
[hallway automations] invoke the room script. It samples the curve at
that moment. The hallway has no subscription to curve changes. Rooms
can share timing without sharing a power policy.

## Midnight is inside Night

An earlier version of the curve reset from 1 to 0 after midnight
while the house was still in Night. Both rooms recalculated their
targets. The solar schedule and deadline already described the coming
evening, so the current time fell *before* the start of the fade. For
a lit kitchen that meant a target of 145 where we expected 35. Every
component agreed on the wrong answer.

The missing invariant was that **one evening can span two calendar
dates**. A schedule refresh has no authority to begin a new evening.

While the mode is Night and local time is before noon, the sensor
holds at 1 even if the timestamps are unavailable. Morning ends the
hold and each room applies its morning policy. This relies on two local
assumptions. Dimming finishes before midnight, and Morning begins
before noon.

The [wall dimmer](smart-bulb-dimmer.md) illustrates a related question.
When a device reports a new level, who has authority to change the room?

[deadline]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L1784-L1805
[template sensor]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/template/sensors.yaml#L304-L346
[Kitchen]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/scripts.yaml#L182-L231
[Living room]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/scripts.yaml#L232-L293
[Downstairs hallway]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/scripts.yaml#L343-L375
[kitchen and living room automations]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L3177-L3271
[hallway automations]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L186-L219
