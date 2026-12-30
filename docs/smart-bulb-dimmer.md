# A wall dimmer that follows smart bulbs

A bulb group is fading up to 170. A wall dimmer reports 60 a moment later.
If every change on either side commands the other, the bulbs reverse
direction. A bigger tolerance can hide small rounding differences, but it
cannot tell an old report from a new request.

The useful distinction is what a person did. A paddle press commands
the bulbs. A brightness report tells the indicator what to display.

```text
Paddle tap or hold ──► room light group ──► dimmer indicator
Scene or dashboard ──► room light group ──► dimmer indicator
Late dimmer report ──► compare with group ──► correct indicator if needed
```

## Pair the two blueprints

This setup uses an Inovelli Red dimmer in Smart Bulb Mode and a LIFX light
group. The bulbs must stay powered. Check that your dimmer can display a
level without changing power to the bulbs and that it exposes separate
paddle events. The paddle blueprint requires Home Assistant 2026.7 or later.

1. Create an automation from [Room paddle](../blueprints/automation/lexijamesesq/room_paddle.yaml).
   Select the bulb group, the up event (scene 002) and the down event
   (scene 001). Verify the device reports `KeyPressed`, `KeyHeldDown`
   and `KeyReleased`. Save the automation so the second blueprint can see it.
2. Create another from [Room dimmer indicator](../blueprints/automation/lexijamesesq/room_dimmer_indicator.yaml).
   Choose the same bulb group, the paddle automation you just saved and
   the dimmer's light entity. The dimmer is the display target.
3. Point dashboards and voice assistants at the bulb group. Check for an
   older automation that sends dimmer level changes back to the group.
   Running both control paths recreates the original problem.

## Why a hold feels smooth

On hold, the paddle automation requests one fade toward the limit. On
release it reads the bulbs and holds the level they reached. A stream of
small network commands would make the speed depend on round-trip latency.

The indicator automation waits for reports to settle and checks that the
paddle automation is idle. It tolerates a difference of three brightness
units to account for scale conversion. A delayed report can cause another
comparison, but the only device this automation writes to is the dimmer.

## Test the direction of control

Use a room where a temporary light change is welcome. Record its original
state and restore it afterward.

| Try | Look for |
| --- | --- |
| Tap up and down | The group follows the paddle. The indicator catches up. |
| Hold and release midway | The fade stops without a second jump. Check individual bulbs if they disagree. |
| Set the group to 170, then set only the indicator to 60 | The group stays at 170. The indicator returns near 170. |
| Turn the group off, then send a stale level to the indicator | The bulbs stay off. The indicator returns to off. |

If the bulbs reverse, compare both automation traces and look for a second
writer. If only the bar moves, the correction is doing its job. The next
real lighting event can still change the room normally.

See [how the house reacts to a change](architecture.md) for the same
approach applied to room scripts and shared daylight information.
