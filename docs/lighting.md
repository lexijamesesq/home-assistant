# Context-aware lighting and progressive dimming

Halfway through dimming, the kitchen is at 90 and the living room
is at 120. The downstairs hallway is dark. Someone walks into the hallway
and the lights come on at 50.

All three rooms are at the same point in the evening. What they share
is **how far dimming has progressed**. Each has its own idea of how much
light is comfortable, and its own reason to turn on.

![Kitchen and living room brightness decline at different rates toward their evening minimums, which hold across midnight until Morning.](figures/evening-light.svg)

## An astronomical start and a human deadline

[The sun determines when Night begins](solar-schedule.md). The preferred
time to finish dimming is a household choice, 8 pm most evenings and
9 pm on Fridays and Saturdays.

That combination has a useful consequence. When daylight lasts longer,
the lights spend less time dimming. An early winter sunset stretches the
same change in brightness over a longer evening. A later Friday deadline
slows the pace in every participating room.

Home Assistant calculates the fraction of that interval that has elapsed.
It samples the clock every five minutes and also evaluates the curve at
startup and on a phase change. Each room interpolates between two levels
on Home Assistant's 0–255 brightness scale.

```text
brightness = round(ceiling × (1 − progress) + floor × progress)
```

| Room under ordinary Night conditions | Start | Halfway | Fully dimmed |
| --- | ---: | ---: | ---: |
| Kitchen | 145 | 90 | 35 |
| Living room | 190 | 120 | 50 |
| Downstairs hallway, when activated | 75 | 50 | 25 |

These are target levels. The kitchen and living room follow the curve
while lit. The hallway samples it when motion or an opening door calls
for light. Its first command already has the right brightness for that
point in the evening.

## What gives the house a reason to turn on a light?

Suppose someone turns off the kitchen lights halfway through dinner.
Five minutes later, the brightness calculation changes. Should the
kitchen come back on at a slightly lower level?

A curve update can adjust a lit kitchen. It has no authority to light a
dark one. The automation checks whether the kitchen is on **only when
the curve prompted the decision**. Applying that condition to every
trigger would also prevent Sunset from bringing up the lights.

That distinction gives a manual choice a useful lifetime. It survives
routine adjustments. A new phase or a change in playback can give the
room a fresh reason to act.

## What happens when a movie starts?

With Home Theater selected and playback paused, the living room uses a
lower range, from 100 to 25. The evening continues to progress at the
same rate as in the kitchen.

When playback starts in the evening with Sleep off, the living room goes
dark and the kitchen drops to a nightlight level of 13. When playback
pauses, the room scripts read the current curve again. A two-hour movie
can end with much dimmer lighting than it began with. There's no scene
to save and restore.

The same room scripts can interpret simulated playback from Virtual Lexi.
The occupancy simulation supplies activity. The rooms already know how
that activity affects the lights.

## An evening can span two calendar dates

At 1 am the solar schedule may already describe the coming evening.
Calculating progress against that schedule would put the house hours
*before* the start of dimming, at the brightest end of the range.

For someone still awake, the evening continues across midnight. As long
as the house remains in Night, the curve holds at its fully dimmed end
through the schedule refresh. Morning ends the hold. A room can still choose a lower level
for someone just waking up.

The calculation distinguishes the two sides of Night using local noon.
It assumes dimming finishes before midnight and Morning arrives before
noon. Those assumptions matter as much to the result as the formula.

## Implementation

| Decision | Source |
| --- | --- |
| When does dimming finish? | [DateTime - Update Preferred Lighting Times](../automations.yaml#L1785) |
| How far has it progressed? | [Brightness Curve Position](../template/sensors.yaml#L320) |
| Can this update change the lights? | [Kitchen Brightness Update](../automations.yaml#L3178) and [Living Room Brightness Update](../automations.yaml#L3217) |
| What brings up the hallway lights? | [Motion](../automations.yaml#L187) and [Door Open](../automations.yaml#L204) |
| What level suits the room? | [Kitchen](../scripts.yaml#L183), [Living Room](../scripts.yaml#L233) and [Downstairs Hallway](../scripts.yaml#L344) |

[Shared state and room decisions](architecture.md) · [Smart bulbs and physical controls](smart-bulb-dimmer.md)
