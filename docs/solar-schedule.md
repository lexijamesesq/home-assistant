# Solar Architecture and House Modes

The solar architecture separates astronomical calculation from the household's interpretation of daylight. Astral calculates when the sun reaches a specified elevation, while the mode controller assigns meaning to the intervals between those crossings. Home Assistant schedules the transitions and distributes mode changes to independent consumers.

## Solar elevation as an environmental input

The objective of the evening lighting policy is to compensate for fading daylight before indoor lighting becomes inadequate. A fixed offset from sunset approximates that point, but the time it takes the sun to descend through its last few degrees above the horizon varies with latitude and season. A lighting schedule based on elevation accommodates that variation throughout the year.

Solar elevation is predictable from location and date, which makes it useful for scheduling even though it measures only one of the factors that influence indoor illuminance. Cloud cover, shading and window orientation can produce substantially different conditions across rooms. Where those differences warrant a local measurement, a room can incorporate an illuminance sensor into its own lighting decision while retaining the same time-of-day model as the rest of the house.

![Solar elevation and mode boundaries over a local day, including the First Light dashboard forecast](images/solar.svg)

## Time-of-day modes

A single selector represents four mutually exclusive phases. Each boundary specifies both an elevation and a direction of travel, allowing the same angle to carry different meanings in the morning and evening.

| Mode | Entry condition | Interpretation in this installation |
| --- | --- | --- |
| Morning | Rising through −18° | Early waking period with low-level lighting |
| Day | Rising through +6° | Normal daylight operation |
| Sunset | Falling through +6° | Supplemental lighting during fading daylight |
| Night | Falling through −0.3° | Start of progressive dimming |

**Sleep, Guest and Home Theater are independent of the daylight phase.** Because the mode controller continues to track daylight during sleep, room scripts can use the current phase as soon as sleep ends. Restoring the phase that was active at bedtime would discard any transitions that occurred overnight.

The [dashboard](../custom_templates/dashboard_solar.jinja) uses the same astronomical data at a finer resolution. Its Golden Hour forecast coincides with the start of Sunset, whereas First Light (−0.3° rising) falls within Morning. Separating forecasts from mode transitions allows the schedule to include five crossings while the selector retains four modes.

## Predictive scheduling

A native elevation trigger is sufficient for an automation that only needs to act at a crossing. Publishing a dated schedule also makes that crossing available to consumers that need to reason about it before or after it occurs.

| Consumer | Information required |
| --- | --- |
| Dashboard | The next forecast time, including tomorrow's First Light after Golden Hour |
| Mode controller | The interval containing the current time, including after an outage |
| [Progressive dimming](lighting.md) | The time Night began, from which to calculate elapsed time |

The mode controller evaluates the current phase whenever a scheduled boundary arrives or the calculation service publishes a verified schedule. **Both triggers use the same verification criteria**, so the controller can recover from a missed boundary as soon as a valid schedule becomes available.

```mermaid
flowchart TD
    A[Location, local date and time zone] --> B[Astral via Pyscript]
    B --> C[Daily schedule]
    C --> D[Dashboard forecasts]
    C --> E[Native time triggers]
    C -->|Verified publication| F[Mode controller]
    E --> F
    F --> G[Time-of-day mode]
    G --> H[Room automations]
    G --> I[Dimming progress]
    C -->|Evening boundary| I
    J[Lighting deadline] --> I
```

### Calculation assumptions

The [Pyscript service](../pyscript/solar_schedule.py) uses the Astral library supplied with Home Assistant Core to calculate crossings for an explicit local date. It assumes a level horizon and uses Astral's default refraction correction. Differences in either assumption can shift the calculated time of a crossing, particularly near sunrise and sunset.

The calculation service rejects an incomplete schedule because the phase model assumes that all required crossings occur in order on the same local date. At latitudes where a threshold is seasonally unreachable, adopting the same model would require a policy for the missing interval.

## Schedule consistency and recovery

Home Assistant writes each date and time helper independently, so timestamps from two different dates can coexist during a refresh even when each individual value is valid. To establish that the schedule is consistent, the calculation service reads back all five timestamps before publishing the complete set with its effective date.

The [verification predicate](../custom_templates/solar_schedule.jinja) requires that date to match the current local date and every helper to agree with its published value. Tomorrow's First Light is an optional forecast, which allows today's controls to continue operating if the additional calculation fails.

Once the schedule passes verification, the [mode controller](../automations.yaml) selects the interval containing the current time. This makes evaluation idempotent and limits recovery to a single mode change even when an outage spans several transitions.

| Schedule and mode state | Controller behavior |
| --- | --- |
| Verified schedule, correct phase | Leave the selector unchanged. |
| Verified schedule, different phase | Select the current phase directly, skipping any missed intervals. |
| Missing, stale or inconsistent schedule | Retain the last selected phase while Home Assistant retries publication. |

Holding the last phase protects consumers from a partial update at the cost of a potentially stale mode during a prolonged failure. The refresh automation reports the failure and periodically retries publication.
