# Smart bulb dimmers and the direction of control

A group of LIFX bulbs is fading up to 170. An Inovelli Red wall
dimmer reports 60 a moment later. In a bidirectional synchronization
scheme, that stale report can send the bulbs straight back to 60.
Increasing the tolerance handles rounding errors, but the size of the
discrepancy tells us nothing about who requested a change.

In Smart Bulb Mode the bulbs stay powered. The switch has two distinct
roles in the [lighting system](lighting.md). Its paddle supplies input.
Its level indicator displays the state of the bulbs. Home Assistant
exposes the paddle events separately from the dimmer level, which lets
us give each role its own automation.

```mermaid
flowchart TD
    P[Paddle events] -->|Tap or hold| B[Bulb group]
    A[Room script or dashboard] -->|Command| B
    B -->|Reported state| R[Compare levels]
    I[Wall indicator] -->|Reported state| R
    R -->|Correct display| I
```

## A gesture has a beginning and an end

The [paddle blueprint](../blueprints/automation/lexijamesesq/room_paddle.yaml)
translates taps into on and off commands. A hold starts a single
transition toward the upper or lower limit. The remaining distance
sets the duration, giving a nominal rate of 75 brightness units per
second. The bulbs perform the fade, so its speed doesn't depend on a
sequence of network round trips.

On release, the automation requests fresh readings from the group
members and uses the reported group level to stop the fade. Latency
still matters at release. If the release event is lost, the fade ends
at the limit and the automation times out.

## Feedback can correct the display

The [indicator blueprint](../blueprints/automation/lexijamesesq/room_dimmer_indicator.yaml)
compares both sides after reports settle and the paddle automation
goes idle. It tolerates three brightness units of scale conversion
between Z-Wave and Home Assistant. The bulb group determines both
power and level for the display.

The bar may briefly lag behind the room. In exchange, even a late
report that restarts the comparison can only cause a write to the
indicator. The feedback path has no authority to command the bulbs.

The den's [paddle binding] and [indicator binding] show how the two
automations share a bulb group. Only the second needs the dimmer's
light entity.

[paddle binding]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L4436-L4444
[indicator binding]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L2882-L2890
