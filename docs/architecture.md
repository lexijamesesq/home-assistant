# State-Driven, Event-Based Home Automation

Home Assistant publishes shared state, room scripts decide how to respond, and device feedback is kept separate from commands.

The architecture distributes responsibility for behavior across independent subsystems, allowing lighting, audio and occupancy simulation to interpret shared state according to their own requirements. For example, while the [mode controller](solar-schedule.md) establishes when the house enters Sunset, each room independently determines how that transition affects its lighting.

## State ownership and event distribution

Home Assistant's state machine and event bus give us two ways to use the same information. An automation can subscribe to changes in an entity, or a script can read its current value when some other event requires a decision. Since Home Assistant already distributes state changes to interested consumers, publishing a custom Sunset event would duplicate the notification path for a transition that the mode selector fully describes.

```mermaid
flowchart TD
    A[Solar schedule] --> B[Mode controller]
    B --> C[Time-of-day mode]
    C -->|State change| D[Home Assistant event bus]
    D --> E[Room lighting automation]
    D --> F[Occupancy simulation]
    G[Motion event] --> H[Hallway automation]
    E --> I[Room script]
    H --> J[Hallway script]
    C -. Current state .-> I
    C -. Current state .-> J
```

The distinction between a **trigger** and a **state dependency** is particularly useful in lighting. A change in mode prompts the kitchen to reevaluate its lighting immediately, whereas the hallway waits for motion before consulting the same mode. During Night, the hallway also reads [dimming progress](lighting.md) to determine how bright the lights should be. Neither a mode change nor an update to the curve can, by itself, illuminate the hallway.

We apply the same selectivity within an entity. Although a media player reports both playback state and artwork, only a playback transition warrants reevaluating theater lighting. Subscribing to every attribute change would allow a metadata refresh to override a manual adjustment.

### Loose coupling

Consumers depend on the meaning and availability of a shared value. Replacing the astronomical library can leave the interface to every room intact, provided the new calculation preserves the definition of Sunset. Changing that definition has consequences across the installation even if the entity name and its possible values remain identical.

## Composition and local decision-making

Combining four time-of-day modes with five binary conditions (sleep, theater mode, active playback, presence and guest status) yields 128 possible combinations before accounting for individual rooms or brightness. While scenes work well for fixed combinations of device states, enumerating the entire lighting policy this way would duplicate many of the same decisions across scenes.

We keep these dimensions independent until a [room script](../scripts.yaml) evaluates the conditions relevant to that room. The script establishes their precedence locally, allowing sleep to affect bedroom lighting differently from kitchen lighting without introducing additional household modes.

Occupancy simulation extends this model by supplying an additional input to existing lighting decisions. A room can apply its usual sleep behavior to a simulated occupant without changing the sleep or presence information available to other subsystems. Subsequent refinements to the room's lighting policy apply to both uses.

## Observation, intent and command

A control that accepts user input and displays device state presents a particular risk in an event-driven system. If the automation interprets a display update as a new request, reflecting the result of a command can initiate another command.

| System | User intent | Command | Source of feedback |
| --- | --- | --- | --- |
| Lighting | Physical paddle input | Set the bulb group level | Reported bulb brightness |
| Audio | Dashboard selection | Change speaker group membership | Reported speaker topology |

The [wall controls](lighting.md#physical-controls-and-feedback) expose paddle events separately from level reports, so successive presses can express distinct requests even when the reported level remains unchanged.

For audio, the same dashboard switch represents both the requested and observed membership of a speaker. The [automation](../automations.yaml) therefore compares the selection with the reported group before initiating a change. When the switch merely reflects a successful join, the two already agree.

## Consistency and recovery

Independent consumers of an event can run in either order. A transition to Night, for example, can initiate both a room lighting decision and a recalculation of dimming progress. If the room reads the previous value, the subsequent change in progress gives it another opportunity to adjust.

Whether that intermediate result is acceptable determines how much coordination an operation requires.

| Strategy | Application | Tradeoff |
| --- | --- | --- |
| Reevaluate on a derived state change | A lit room adjusts again when dimming progress changes. | Allows a transient brightness target. |
| Verify a complete set of inputs | The mode controller waits for a consistent daily schedule. | Delays a transition if a timestamp is unavailable. |
| Serialize and verify operations | [Sonos grouping](../pyscript/sonos_group.py) checks the resulting topology between speaker moves. | Adds latency to protect the preconditions of each move. |

### Recovery after an interruption

The mode controller can reconstruct the current phase from the time and a valid schedule, skipping any missed transitions and their side effects. Occupancy simulation presents a different problem because the decision to resume a plan also depends on prior intent.

An empty home is consistent with both an active simulation and a deliberate decision to leave it inactive. Persisting the plan allows the system to distinguish those cases on startup and resume an active simulation once it confirms that the home is still unoccupied.

## Architectural patterns and implementation

These patterns follow Home Assistant's native programming model, with integrations supplying observations, helpers and sensors representing state, and automations and scripts coordinating the response.

| Pattern | Application in Home Assistant |
| --- | --- |
| Single source of truth | One selector represents the current time-of-day mode. |
| Publish/subscribe | Independent automations receive state changes through the native event bus. |
| Reactive state management | Selected events prompt room scripts to evaluate current conditions. |
| Derived state | A template sensor calculates dimming progress from time and the lighting schedule. |
| Separation of concerns | Automations select when to act. Room scripts determine the response. |
| Unidirectional data flow | Paddle events control the bulbs. Bulb reports update the wall indicator. |
| State reconciliation | The mode controller recovers the current phase after a missed transition. |

We use Pyscript where the calculation requires a specialized library, as with Astral, or where each operation depends on the verified result of the previous one, as with speaker grouping. Home Assistant retains responsibility for scheduling and event delivery in both cases, so the same entity history and automation traces remain available across the boundary with Python.
