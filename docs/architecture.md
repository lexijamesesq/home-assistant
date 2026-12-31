# State-driven, event-based home automation

As the sun descends through +6° of elevation, the mode controller
publishes a single fact. The house has entered [Sunset](solar-schedule.md).
The controller has no list of lights, no concept of a movie in progress
and no opinion about how bright a kitchen ought to be.

**Home Assistant publishes shared state, room scripts decide how to
respond, and device feedback is kept separate from commands.**

Three architectural patterns work together here. *Publish/subscribe*
delivers changes to independent listeners. *Reactive state management*
lets those listeners derive behavior from current conditions. *Loose
coupling* comes from agreeing on the meaning of a small set of shared
entities while keeping decisions close to their effects.

## The meaning of a change and its consequences

The [mode controller] selects Sunset on `input_select.time_of_day_mode`.
[Home Assistant Core](https://contributors.home-assistant.io/architecture/core/)
already maintains the state machine and distributes changes on its event
bus. A custom sunset event would duplicate that delivery path.

```mermaid
flowchart TD
    M[Mode controller] -->|Select Sunset| S[Time-of-day mode]
    S -->|Day → Sunset| E[Home Assistant event bus]
    E --> K[Kitchen automation]
    E --> B[Bedroom automation]
    K --> KS[Kitchen script]
    B --> BS[Bedroom script]
    H[Hallway motion] --> HA[Hallway automation]
    HA --> HS[Hallway script]
    S -. Read on demand .-> HS
```

The [kitchen automation] and [bedroom automation] both respond to the change.
The [hallway motion automation] can run an hour later and its script can
read the same phase. This is the distinction between an **event** and
**state**. The transition happened once. The answer to “what time of day
is it?” remains available to a consumer that missed it or had no reason
to listen.

The dependency runs in one direction. Changing the solar calculation
behind that selector leaves the room interfaces intact. Adding a consumer
such as motorized shades would leave the controller intact. Changing the
*meaning* of Sunset, however, would affect every consumer. The definition
of a shared entity is part of its interface.

## Composition keeps the number of decisions manageable

Four daylight phases and five binary conditions already yield 128
combinations. Sleep, theater mode, playback, presence and guest status
can overlap. A scene for every combination would encode the same kitchen
decision many times.

Instead, each room considers the dimensions that matter there. The
[kitchen script] gives sleep priority over theater playback. During
ordinary Night operation it interpolates between two local brightness
limits using the house's [dimming progress](lighting.md). Simulated
sleep can enter that same calculation through a separate input. The
simulation inherits the lighting policy without having to impersonate
a sleeping resident throughout the rest of the system.

The split between *when* and *what* matters. The automation decides
whether an event warrants reevaluation. The script computes the target
from current state. An Apple TV playback transition warrants a decision.
A change to the artwork attribute alone does not. Subscribing too broadly
would let a metadata refresh override a person's lighting adjustment.

## Observation, intent and command

A paddle press expresses intent. A command asks the bulbs to change.
A brightness report describes what the integration observed. Two
identical presses can be two legitimate requests. Two identical reports
can describe one outcome.

The [wall dimmer](smart-bulb-dimmer.md) makes the distinction physical.
Its paddle controls the bulbs and its indicator follows them. The
feedback loop closes at the display. A late report can correct the bar
without reversing the fade.

Audio has the same problem in a different form. A dashboard switch
serves as both a control and a projection of Sonos group membership.
The [speaker toggle automation] ignores a switch update that already
agrees with the reported group. Otherwise, reflecting a successful join
in the UI could issue a second join.

## Where ordering matters

Independent listeners can run in either order. A change to Night can
prompt both a recalculation of dimming progress and a kitchen decision.
The kitchen also listens for a change in progress, so a lit room can
converge on the new target even if its first evaluation saw the previous
value. That still permits an intermediate command.

Some operations cannot tolerate an intermediate result. The
[solar schedule](solar-schedule.md) spans five helpers. Its controller
requires agreement with a verified publication before it changes mode.
The [Sonos grouping service](../pyscript/sonos_group.py) goes further.
Moving a coordinator can disrupt its followers, so it moves followers
first and checks the observed topology after each move. An accepted
request alone tells us too little to issue the next one.

Those dependencies explain where Pyscript earns its place. It handles
astronomical calculations and procedural work such as verified speaker
moves. Home Assistant retains the shared entities, schedules, triggers
and room decisions. A second scheduler or message bus would leave two
places to investigate the same transition.

## Recovery is a separate decision

> Events provide immediate responsiveness. Current state provides recovery.

If Home Assistant is offline across two solar boundaries, the controller
selects the phase that applies now. Replaying the missed transitions
could briefly put the house through an entire morning. The controller is
idempotent. Once the correct phase is selected, reevaluation requires no write.

There is a limit to what current conditions can establish. An
[occupancy simulation] can resume a previously active plan once its
inputs are available. Finding the home empty after a restart supplies
no evidence that someone wanted a new plan to begin.

This distinction also guides maintenance. For any proposed change we
can ask which fact changed, which consumer had authority to act, and
what should have stayed untouched. Those questions survive a change
of device, integration or [maintainer](development.md).

[mode controller]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L2029-L2118
[kitchen automation]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L3177-L3215
[bedroom automation]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L3346-L3358
[hallway motion automation]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L186-L202
[kitchen script]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/scripts.yaml#L182-L231
[speaker toggle automation]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L1501-L1535
[occupancy simulation]: https://github.com/lexijamesesq/home-assistant/blob/f195fea3dd58fa1f5fc65c10edcb2e5397994a49/automations.yaml#L3809-L3860
