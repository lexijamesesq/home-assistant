# Home Assistant

The kitchen lights come on while there's still daylight outside. The
hallway waits for someone to walk through. Both rooms know how far the
evening has progressed. Neither needs to know what the other is doing.

This is the configuration of a home built around **state-driven,
event-based automation**. Home Assistant publishes shared state, room
scripts decide how to respond, and device feedback stays separate from
commands.

## Architecture

The Home Assistant editors collect hundreds of decisions in
[automations.yaml](automations.yaml) and [scripts.yaml](scripts.yaml).
These essays follow individual decisions across those files. Links to
specific lines pin the example to the revision discussed.

| Design | Engineering question |
| --- | --- |
| [State-driven, event-based home automation](docs/architecture.md) | How do independent systems coordinate without a central script directing every device? |
| [Solar time and house modes](docs/solar-schedule.md) | What does Sunset mean indoors, and how does the house recover if it misses the transition? |
| [Context-aware lighting and progressive dimming](docs/lighting.md) | When a movie pauses, how bright should the room be now? |
| [Smart bulb dimmers and the direction of control](docs/smart-bulb-dimmer.md) | How can a switch display the state of the lights without a delayed report undoing a fade? |

## Design principles

- **Publish a fact once.** A single time-of-day mode gives every room
  the same definition of Sunset. Room-specific choices stay local.
- **Give each trigger a purpose.** A dimming update can adjust a lit
  kitchen. Only some events have authority to turn it on.
- **Design for interruption.** Current state lets the house recover
  after a restart. A missed button press can safely stay in the past.

## Development and deployment

The running Raspberry Pi's `/config` directory is a Git working tree.
Home Assistant itself writes to it. A change made in the UI can be live
and verified before its pull request exists. A tool developed in a
separate checkout travels in the opposite direction.

[Developing a live Home Assistant configuration](docs/development.md)
covers both paths, the limits of review after activation, and how we
reconcile a merge with a home that kept running during review.

## Platform

Home Assistant OS on a Raspberry Pi 5, with UniFi Network and Protect,
Z-Wave through Z-Wave JS UI, and Wi-Fi lighting from LIFX and Nanoleaf.

This public repository records the configuration. A full restore also
depends on private settings and runtime data kept outside Git.
