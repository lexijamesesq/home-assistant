# Home Assistant

Configuration and architectural documentation for my [Home Assistant](https://www.home-assistant.io/) installation, running Home Assistant OS on a Raspberry Pi 5.

The system uses a state-driven, event-based architecture to coordinate lighting, multiroom audio, occupancy and other residential automation.

## Architecture

- [State-Driven, Event-Based Home Automation](docs/architecture.md)
- [Solar Architecture and House Modes](docs/solar-schedule.md)
- [Lighting Architecture and Progressive Dimming](docs/lighting.md)
- [Development, Validation and Deployment](docs/development.md)

## Platform

| Component | Implementation |
| --- | --- |
| Host | Raspberry Pi 5 running Home Assistant OS |
| Network and cameras | UniFi Network and Protect |
| Device connectivity | Z-Wave via Z-Wave JS UI, Wi-Fi |
| User interfaces | Home Assistant dashboard, Apple Home |

## Selected integrations

| Domain | Technologies |
| --- | --- |
| Lighting and wall controls | LIFX, Nanoleaf, Inovelli |
| Audio and media | Sonos, Apple TV |
| Energy monitoring | Energy dashboard, Utility Meter, InfluxDB |
| Automation | Pyscript with Astral for solar calculations |

## License

[MIT](LICENSE)
