# How the house reacts to a change

The kitchen should start compensating for fading daylight while there is
still light outside. A hallway should stay dark until someone walks through.
Both rooms need the same answer to “Is the sun getting low?” They have
different answers to “Should I turn on?”

Home Assistant publishes the time of day once. Each room listens for the
changes it cares about and reads the current state when deciding what to do.

## Follow a sunset

1. **Predict the light.** The [solar calculation](../pyscript/solar_schedule.py)
   gives us the evening crossing of +6° solar elevation. The house calls that
   time `input_datetime.sunset_starts`. Here, Sunset is the lead-in to dusk.
   Waiting for the standard sunset event would leave the room growing dark
   for roughly half an hour.
2. **Publish the phase.** In [automations.yaml](../automations.yaml), find
   **Mode - Update Current Mode**. A time trigger on the helper wakes the
   automation. It selects Sunset on `input_select.time_of_day_mode`.
   One dropdown makes Morning, Day, Sunset and Night mutually exclusive.
   Sleep and theater have their own switches because either can overlap Sunset.
3. **Let each room decide.** **Lighting - Kitchen Brightness Update** calls
   `script.lighting_kitchen`. The [room scripts](../scripts.yaml) know about
   sleep, playback and brightness. The hallway motion path waits for movement
   and checks that the light is off. Its script reads the same phase when
   someone arrives.
4. **Start dimming.** At the evening −0.3° crossing, Night begins. The
   [brightness curve](../template/sensors.yaml) measures progress from that
   time to the preferred dimming deadline. A curve update can dim an already
   lit kitchen. It cannot turn the kitchen back on after someone turns it off.

The names describe the experience in these rooms. To adapt the timing, note
when you first reach for the light on a clear evening and check the sun's
elevation then. Try that angle across seasons. A west-facing room and a
shaded room may need different responses to the same phase.

See [Schedule a room's first light](solar-schedule.md) to preview a day,
follow recovery after a missed transition and recreate the dashboard
sensors from the same times.

## Share progress, keep brightness local

The curve ranges from 0 at the start of dimming to 1 when the lights reach
their floor. Each room supplies its own endpoints on a 0–255 scale.

```text
brightness = round(ceiling × (1 − progress) + floor × progress)
```

| Room in normal Night operation | Start | Halfway | Fully dimmed |
| --- | ---: | ---: | ---: |
| Kitchen | 145 | 90 | 35 |
| Living room | 190 | 120 | 50 |
| Hallway | 75 | 50 | 25 |

The kitchen and living room follow the curve while lit. A hallway samples
it on demand. One change to the schedule reaches all three without a master
script sending a list of brightness commands.

**After midnight.** The calendar can advance while the same evening
continues. During Night before local noon, the curve stays at 1 even if
the timestamps are missing or already describe the next evening. Morning
ends that hold. This rule assumes dimming ends before midnight and Morning
begins before noon. If you adapt the schedule, test a restart after midnight
and refresh the two timestamps in both orders.

## Pick the smallest useful component

| Question | Where it belongs here |
| --- | --- |
| What is true now? | An integration reports device state. A helper stores a choice. A template derives a shared value. |
| What changed enough to warrant a response? | An automation listens for that change, such as playback starting. An artwork refresh can be ignored. |
| What should this room do now? | A room script handles the priorities when several triggers need the same decision. A simple action can stay in its automation. |
| What if the next operation depends on a device actually responding? | The [Sonos grouping service](../pyscript/sonos_group.py) checks membership after each move before attempting the next one. |

Home Assistant already [delivers state changes to listeners](https://contributors.home-assistant.io/architecture/core/).
Adding a custom event to announce the same phase would give us two paths
to debug. A physical button press is different. Two taps can express two
commands even if the device reports the same state throughout.

## Try the pattern in one room

Start with one shared phase and one room. Open its automation trace and
compare the trigger, the script's chosen target and the light's report.

- Turn the light off halfway through the ramp. The next tick should leave it off.
- Change only a media attribute during playback. The room should stay put.
- Restart across a scheduled transition in a test instance. Recompute the
  current phase once inputs are ready. A missed trigger will not
  [replay itself](https://www.home-assistant.io/docs/automation/how-automations-react-to-changes/).

For the same distinction between a command and a report at a wall switch,
see [A wall dimmer that follows smart bulbs](smart-bulb-dimmer.md).

## Leave a decision another maintainer can check

Someone reading a trace can see that the kitchen automation skipped a
brightness update. What they cannot see is why that matters to the person
in the room. This is especially easy to lose when a new AI session takes
over a change.

Try writing down one interaction before editing the automation.

| Question | Example |
| --- | --- |
| What did the person ask for? | Leave the kitchen dark after a manual off during the evening ramp. |
| Which change can act? | A curve tick may adjust a lit kitchen. A new phase gets its own decision. |
| How could a plausible edit break it? | Moving the on-state check to the top of the automation would also block the first Sunset turn-on. |
| How would you catch that? | Exercise both triggers with the light off. Compare the trace and the device report for each. |

Record what you observed separately from what you inferred. An action
trace can show the requested level even when the bulb never reported it.
Leave the next maintainer the relevant configuration, the test result,
any untested cases and a way to undo the change.

Using AI to maintain a rule and asking a model to make a decision in a
room are separate choices. For a runtime model, decide which actions it
may request and what happens when its response is late, missing or wrong.
For instance, a model could suggest a color palette while Home Assistant
still checks whether the room should be lit. Try the suggestion with
device actions disconnected before giving it control.
