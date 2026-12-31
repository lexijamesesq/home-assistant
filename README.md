# Home Assistant

As daylight fades, the kitchen lights come on while the sun is still above
the horizon. The downstairs hallway can stay dark until someone walks through.
Both rooms use the same definition of Sunset.

Home Assistant publishes shared state, room scripts decide how to respond,
and device feedback stays separate from commands.

## Architecture

### [State-driven, event-based home automation](docs/architecture.md)

What does the house need to know, and which decisions belong to the room?
A change in the time of day, a movie starting and a press on a wall switch
each give Home Assistant a different reason to act.

### [Solar time and house modes](docs/solar-schedule.md)

Why Sunset begins at +6° of solar elevation, how four phases of daylight
coexist with Sleep and Home Theater, and how the house finds the right
phase after a restart.

### [Context-aware lighting and progressive dimming](docs/lighting.md)

The kitchen, living room and hallway share a measure of how far the evening
has progressed. Each chooses its own brightness and when to apply it.

### [Smart bulbs and physical controls](docs/smart-bulb-dimmer.md)

A wall dimmer is both an input and a display. Keeping those roles separate
lets the indicator follow the bulbs without a late report reversing a fade.

## Development and deployment

The Git working tree on the Raspberry Pi is Home Assistant's live
`/config`. Home Assistant itself edits many of the files under version
control. A pull request can record behavior already running in the house
or introduce a change that still needs to reach the Pi.

[Developing a live Home Assistant installation](docs/development.md)
covers both paths, the evidence a configuration check leaves out, and how
the Pi takes in reviewed changes while preserving local work.

## Platform

[Home Assistant OS](https://www.home-assistant.io/) runs on a Raspberry Pi 5
with UniFi Network and Protect, Z-Wave JS UI, and Wi-Fi lighting from LIFX
and Nanoleaf.
