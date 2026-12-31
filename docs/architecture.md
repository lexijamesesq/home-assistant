# State-driven, event-based home automation

When the house enters Sunset, how much does the mode controller need to
know about the kitchen?

It could check whether anyone is watching a movie, look up the brightness
of the kitchen lights and decide whether to turn them on. It would need
a different set of answers for the living room. Adding a motorized shade
to the kitchen would give the controller one more decision to make.

In this house the controller's work ends when it selects **Sunset**.
Home Assistant publishes the change. The kitchen lighting automation
responds, and the kitchen script decides what to do about it. A shade
could use the same signal without a change to the controller.

## The meaning of a change and its consequences

The time of day is a single entity, `input_select.time_of_day_mode`.
It serves two purposes. Its change from Day to Sunset is an event that
can prompt an immediate response. Its value remains available to a room
that has no reason to act until much later.

```mermaid
flowchart TD
    Solar["Sun descends through +6°"] --> Mode["House mode becomes Sunset"]
    Mode -->|State changes| K["Kitchen lighting automation"]
    Mode -->|State changes| L["Living room lighting automation"]
    Motion["Motion or door opens"] --> H["Downstairs hallway automation"]
    K --> KS["Kitchen script"]
    L --> LS["Living room script"]
    H -->|Hallway is off| HS["Downstairs hallway script"]
    Mode -. Current value .-> HS
```

The downstairs hallway illustrates why both properties matter. Sunset
can pass without the hallway doing anything. When someone opens the door
ten minutes later, the hallway script has the same information
about daylight as the kitchen. It never had to hear the Sunset event.

Home Assistant's [state machine and event bus](https://contributors.home-assistant.io/architecture/core/)
provide the publish/subscribe mechanism. An automation listening to the
mode entity already gets a notification when its value changes. Sending a
second custom event to announce Sunset would leave two ways to communicate
the same fact.

## Which decisions belong together?

[The solar schedule](solar-schedule.md) answers when the sun will reach a
particular elevation. The mode controller gives that crossing meaning in
the house. [The brightness curve](lighting.md) measures how far the evening
has progressed. The kitchen decides how bright the kitchen should be.

A useful way to see the boundaries is to consider what changes on a Friday.
The house dims later. The sun follows its usual course, Sunset retains its
meaning and the kitchen still has the same comfortable range of light.
Only the preferred end of dimming changes.

There is a similar division within a room. **The automation decides when
to reconsider the lighting. The script decides what the lighting should
be.** Starting a movie deserves another look. An update to the artwork
on a movie that's already playing shouldn't undo a lighting adjustment
someone just made.

## Combining independent conditions

Morning, Day, Sunset and Night exclude one another. Sleep can overlap any
of them. So can Home Theater. A person can be awake before Morning, and
starting a movie doesn't make the sun set.

Even a simplified model with four phases and five yes-or-no questions
about sleep, theater, playback, presence and guests has 128 possible
combinations. Few of those distinctions matter to every room.

The kitchen cares whether a movie is playing. The downstairs hallway
cares whether someone just woke up. Each room can express its priorities
without a scene for every combination the house can be in.

This also gives new sources of information a place to participate.
Virtual Lexi, the occupancy simulation, can represent a movie playing
while the house is empty. The kitchen and living room interpret that
input alongside actual playback. The simulation doesn't need its own
definition of good lighting for a movie.

## An observation, an intention and a command

A person pressing a paddle twice can mean two requests, even if the light
reports the same brightness throughout. A bulb reporting two different
levels during a fade can mean a single request is still in progress.

That distinction appears in two quite different parts of the house.

- A [wall dimmer](smart-bulb-dimmer.md) displays the brightness the bulbs
  report. The paddle is the source of commands from the wall.
- A Sonos dashboard switch reflects membership in a speaker group. When
  the switch changes to match the group, the automation has no reason to
  send another join command.

Sometimes feedback determines whether it's safe to continue. When grouping
several Sonos speakers, the next move depends on which speakers now belong
together. The grouping service reads membership back after each move and
stops if it can't confirm the result.

Pyscript handles the sequence of speaker moves. It also gives the house
access to Astral's solar calculations. Both jobs have a clear endpoint,
a confirmed group or a day's schedule. Home Assistant owns the clock,
the observable state and the automations that respond to it.

## Events provide responsiveness. Current state provides recovery

Suppose Home Assistant is offline when Sunset begins. On startup the
controller can compare the current time with today's verified schedule
and select the phase already in effect. Replaying every missed transition
would briefly give rooms reasons to act on conditions that no longer exist.

The same reasoning has a limit. The current brightness of a bulb can't
tell us whether someone pressed a paddle while the system was offline.
The indicator can catch up to the bulb. The house has no basis for
inventing a button press.

## Implementation

| Decision | Where it lives |
| --- | --- |
| Which phase applies now? | [Mode - Update Current Mode](../automations.yaml#L2030) |
| Which changes matter to the kitchen? | [Lighting - Kitchen Brightness Update](../automations.yaml#L3178) |
| How should the room respond? | [Lighting - Kitchen](../scripts.yaml#L183) and [Lighting - Downstairs Hallway](../scripts.yaml#L344) |
| Where does simulated activity originate? | [Virtual Lexi](../pyscript/virtual_lexi.py) |
| Does a switch change require a command? | [Toggle Sonos Speaker State](../automations.yaml#L1502) |
| Did each speaker move succeed? | [Sonos grouping service](../pyscript/sonos_group.py) |
