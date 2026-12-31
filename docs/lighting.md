# Lighting Architecture and Progressive Dimming

The lighting architecture separates the decision to activate a light from the calculation of its target brightness. By sharing a measure of how far the evening has progressed, rooms can follow the same dimming schedule while retaining independent brightness ranges and activation policies.

We express **dimming progress** as a normalized position from 0 at the start of the evening interval to 1 at the preferred dimming deadline. Each room interprets that position in the context of its current use, which allows even a room that has been dark for most of the evening to select an appropriate level on activation.

## Activation and adjustment

The distinction between a trigger and a state dependency in the [core architecture](architecture.md) determines how a room participates in progressive dimming. A lit kitchen follows changes in progress throughout the evening, whereas the hallway samples the same value when motion or a door opening prompts it to turn on.

| Lighting policy | Event that prompts a decision | Use of dimming progress |
| --- | --- | --- |
| General room lighting | A change in progress while the light is on | Recalculate the target throughout the evening. |
| Hallway lighting | Motion or a door opening while the light is off | Sample the current position once on activation. |
| Theater lighting | A change in playback | Suppress routine adjustments during playback and recalculate on pause. |

In the hallway, the [automation](#hallway-lighting-example) determines whether the light is eligible to turn on. The room script then evaluates the time-of-day mode and any higher-priority conditions, such as sleep, before selecting a target. Since the automation has no subscription to changes in progress, the hallway can remain at that level while other rooms continue to dim.

### Manual intervention

For rooms that follow the curve continuously, the distinction between power and level determines how long a manual adjustment persists. Switching a light off removes it from subsequent curve adjustments, although a mode or playback transition may still authorize activation.

Changing the brightness of an illuminated room leaves it eligible for the next adjustment. Preserving a manually selected level beyond that point would require an explicit override with a defined release condition.

## Temporal model

The start and end of the dimming interval reflect two independent requirements. The [solar schedule](solar-schedule.md) establishes when natural light has diminished enough to begin Night, while household preferences determine when lighting should reach its minimum level.

A fixed duration would move the end of dimming with the seasons. By fixing the deadline instead, the system accommodates an earlier winter sunset with a longer, more gradual transition over the same brightness range.

For a valid interval beginning at `s` and ending at `e`, the normalized position at time `t` is

```text
p(t) = clamp((t − s) / (e − s), 0, 1)
```

The [template sensor](../template/sensors.yaml) samples this function every five minutes and reevaluates it at startup and on mode changes. Because each evaluation uses elapsed time directly, a missed update reduces the resolution of the transition without shifting the deadline or introducing a cumulative timing error.

## Room-level interpolation

Each [room script](#hallway-lighting-example) selects a ceiling and floor for its current operating context. During normal Night operation, the script interpolates between these endpoints using the shared position `p`.

```text
brightness = round(ceiling × (1 − p) + floor × p)
```

The interpolation is linear in Home Assistant brightness units. Since the relationship between the command value and perceived brightness varies with the lamps and their surroundings, each room can be calibrated independently through its endpoints.

![Two lit rooms follow independent brightness ranges over the same interval. Hallway targets are sampled only on motion. All three retain their minimum targets after midnight.](images/dimming.svg)

At 19:00 in this example, the shared position of 0.5 produces targets of 120 in the living room, 90 in the kitchen and 50 in the hallway. The first two rooms reach those levels through regular adjustments, whereas the isolated hallway samples correspond to individual motion events.

The same calculation also accommodates a change of use within a room. A paused theater session uses a narrower brightness range than normal operation, but both ranges share the same position. When theater mode ends, the room can therefore calculate the level appropriate to the current time without restoring a potentially outdated pre-playback value.

## Continuity across midnight

The solar schedule advances to a new calendar date at midnight, while the house can remain in Night for several more hours. Once both timestamps describe the next evening, evaluating the elapsed-time formula against them would return 0 and bring any lit rooms following the curve back to their brightest targets.

The lighting policy therefore defines an invariant that takes precedence over the daily schedule. **Once dimming is complete, progress remains at 1 until Morning**, including across schedule refreshes and restarts.

Because dimming finishes before midnight and Morning begins before noon in this installation, any time spent in Night before local noon belongs to a completed dimming interval. An installation with a post-midnight deadline would need to retain the active evening's boundaries so that progress could continue across the date change.

## Physical controls and feedback

In smart bulb mode the bulbs remain powered, allowing both the wall control and room scripts to address the same bulb group. The wall control also displays the group's reported state, which introduces a risk of feedback if a delayed level report can issue a new command during a fade.

```mermaid
flowchart LR
    P[Paddle events] -->|Tap or hold| B[Bulb group]
    R[Room script] -->|Target level| B
    B -->|Reported level| C[Indicator comparison]
    I[Wall indicator] -->|Displayed level| C
    C -->|Correct display| I
```

The [paddle blueprint](../blueprints/automation/lexijamesesq/room_paddle.yaml) translates physical input into bulb commands, while the [indicator blueprint](../blueprints/automation/lexijamesesq/room_dimmer_indicator.yaml) reconciles the display against the reported bulb level once device reports settle. Restricting the feedback path to indicator updates allows the display to lag briefly without giving a stale report the ability to reverse a transition.

## Hallway lighting example

This example uses generic entity names and isolates the Night branch of the hallway policy. When motion begins, the automation invokes the room script only if the hallway light is off.

```yaml
automation:
  - alias: Hallway lighting on motion
    triggers:
      - trigger: state
        entity_id: binary_sensor.hallway_motion
        from: "off"
        to: "on"
    conditions:
      - condition: state
        entity_id: light.hallway
        state: "off"
    actions:
      - action: script.hallway_lighting
```

The room script evaluates the current mode and gives sleep precedence over the usual Night brightness range. It samples dimming progress once per invocation, using the midpoint as a fallback if the sensor is unavailable.

```yaml
script:
  hallway_lighting:
    sequence:
      - condition: state
        entity_id: input_select.time_of_day
        state: "Night"
      - variables:
          ceiling: 75
          floor: 25
          nightlight: 10
          p: "{{ states('sensor.dimming_progress') | float(0.5) }}"
      - action: light.turn_on
        target:
          entity_id: light.hallway
        data:
          brightness: >-
            {% if is_state('input_boolean.sleep', 'on') %}
              {{ nightlight }}
            {% else %}
              {{ (ceiling * (1 - p) + floor * p) | round(0) | int }}
            {% endif %}
```

At the midpoint illustrated in the chart, the same motion event produces a target of 50 under normal conditions or 10 during sleep. Neither a change in sleep state nor a subsequent update to dimming progress invokes this automation.
