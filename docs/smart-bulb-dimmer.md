# Smart bulbs and physical controls

The studio lights are fading up to 170. Halfway through the fade, the
wall dimmer reports 60. Should the bulbs go back to 60?

If someone used the paddle to dim the room, the lights should respond.
If the switch is reporting a level it displayed a moment ago, the fade
should continue. The number alone can't tell us which happened.

An Inovelli Red dimmer in Smart Bulb Mode keeps power available to the
LIFX bulbs. That lets the same piece of hardware do two independent jobs.
The paddle tells Home Assistant what a person wants. The indicator tells
the person what the bulbs are doing.

## Which way does information travel?

```mermaid
flowchart TD
    P["Paddle tap or hold"] -->|Command| B["Studio bulbs"]
    S["Dashboard or room script"] -->|Command| B
    B -->|Reported power and brightness| C["Compare settled levels"]
    I["Wall indicator"] -. Reported level .-> C
    C -->|Correct a mismatch| I
```

A report from either side can prompt a comparison. Only the indicator
can change as a result. If the bulbs reach 170 and the switch still
reports 60, the indicator catches up to 170. Even a very late report
has no path back to the bulbs.

This makes it possible for [room lighting](lighting.md) to change
gradually over an evening and for the switch to show the result,
regardless of where the last command originated.

## Why holding the paddle feels different from tapping it

A tap asks the group to turn on or off. A hold asks for a change whose
endpoint the person chooses by letting go. Sending a succession of small
brightness commands would make the speed of the fade depend on how quickly
those commands travel through the network.

Instead, the bulbs perform one transition toward the upper or lower
limit. The duration depends on the distance to that limit, so a hold
starting near the top changes brightness at roughly the same rate as
one starting near the bottom.

On release, Home Assistant refreshes the member bulbs, reads the group
level and requests that level with no transition. The accuracy of the
stop depends on how promptly the bulbs report. If the release event
never arrives, the original fade can run to its limit.

## How closely should the indicator follow?

During a hold, both devices can be reporting intermediate values. The
indicator automation waits for the paddle automation to finish and for
reports to settle. A small difference of up to three brightness units
is acceptable because Z-Wave and Home Assistant use different scales.

The delay reduces unnecessary writes. The tolerance handles rounding.
Neither could determine whether a report of 60 meant someone wanted to
change the room. The separate paddle event answers that question.

The [Sonos grouping controls](architecture.md#an-observation-an-intention-and-a-command)
face the same problem. A switch can change because a person wants a
speaker in the group or because the speaker has already joined it.

## Implementation

| Responsibility | Blueprint | Studio instance |
| --- | --- | --- |
| Interpret taps, holds and releases | [Room paddle](../blueprints/automation/lexijamesesq/room_paddle.yaml) | [Studio Dimmer Paddle](../automations.yaml#L4428) |
| Follow the bulbs | [Room dimmer indicator](../blueprints/automation/lexijamesesq/room_dimmer_indicator.yaml) | [Studio Dimmer Lights Sync](../automations.yaml#L3149) |
