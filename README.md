# dhw-target-planner

[![CI](https://github.com/farinpl/dhw-target-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/farinpl/dhw-target-planner/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Home Assistant](https://img.shields.io/badge/tested%20with%20Home%20Assistant-2026.12.3-41BDF5)

English · [Deutsch](README.de.md)

**Hot water ready when you need it – heated as late as possible, not hours too early.**

> Have a hot water tank with a temperature sensor? Tell Home Assistant when you need hot water and how warm it should
> be. This package estimates when to start heating. It works best with heat pumps and electric heating elements.
> It does not turn your heater on or off.

## The problem
If your hot water tank is heated by a heat pump or a heating element, you usually have two choices:
- **A fixed schedule or a simple rule** ("heat at 03:00", "heat when the tank is below 40 °C"). The tank is then often
  hot hours before anyone showers, and it slowly loses heat while it waits. On a cold morning the same schedule can be
  too late.
- **Starting the heater manually** every day.

What you actually want is: *"The water should be 46 °C at 6:00 on workdays – start heating just in time."*
That is what this project does.

## What it does
It is a small [Home Assistant](https://www.home-assistant.io/) *package* (one YAML file plus one template file, no extra
software, nothing to install from the add-on store). Every minute it looks at your tank temperature and your target times and tells you the
**latest moment to start heating** so the tank still reaches the target in time. It takes into account that:
- the tank cools down while it waits,
- heating takes a while to get going,
- heat pumps need extra time for defrosting when it is cold outside,
- some heat pumps stop and pause between runs,
- you may have several targets (e.g. morning shower and evening bath).

> **Version 0.1 only recommends.** It shows *when* to start and *why*, and it never switches anything by itself.
> You can watch it for a few days and then let a simple automation start the heating (see [examples](examples/)).

## Is this for me?
You need:
- Home Assistant with a **temperature sensor in the hot water tank** (°C or °F),
- a way to **start heating the water** from Home Assistant (a heat pump integration, a smart relay for a heating
  element, a script …) – only if you want to act on the recommendation automatically,
- fixed times when you want hot water.

It fits best: heat pumps (air or ground source) and electric heating elements with a storage tank.
It does **not** fit: tankless/instant water heaters, tanks without a temperature sensor, or setups where you only want
to use solar surplus whenever it happens (that is a different goal – a solar budget is on the [roadmap](#roadmap)).

*Words used below: **DHW** = domestic hot water (hot water for showers and taps/faucets). **K/h** = degrees per hour
(1 K is the same step as 1 °C). **Charge** = one heating cycle of the tank.*

*Units and time: the tank and outdoor sensors may be °C or °F (°F is converted). All settings are in °C; for rates in
°F per hour divide by 1.8. Times are local 24-hour format (`"18:00"` = 6 PM); weekdays are always written
`mon, tue, wed, thu, fri, sat, sun`.*

## Why not a simple threshold?
Threshold automations ("surplus > 2 kW", "tank < 40 °C") either heat too early (heat lost while waiting) or too late
(cold shower). This planner works backwards from your deadline:

```
latest start = target − start delay − charge time − defrost reserve − pauses   (each minute of waiting or idling also cools the tank)
```
It re-plans every minute with the current tank temperature, so a shower in between simply moves the start.
All targets of the next 24 hours are planned; the most urgent one wins, so a covered 06:00 target cannot hide a
higher one at 06:15.

## What you get
```yaml
# 22:00, tank 46 °C, target 46 °C at 06:00, default model values (computed with reference/planner.py)
entity_id: sensor.dhw_planner
state: wait
attributes:
  reason: start planned later
  target: "2026-12-29T06:00:00+01:00"
  target_c: 46
  predicted_c: 34.0        # tank temperature at the target without heating
  need_min: 67.6           # minutes from the latest start until ready
  latest_start: "2026-12-29T04:52:24+01:00"
  planned_start: "2026-12-29T04:52:24+01:00"
  at_risk: false
```
Usable for any tank with a temperature sensor whose charging you can start (heat pump, gas, electric), as long as
heating is roughly linear. You provide the model values; the defaults are only a starting point.

## Entities
| Entity | Meaning |
|---|---|
| `sensor.dhw_planner` | `wait`, `start`, `charging`, `sufficient` or `unavailable`; attributes `reason`, `target`, `target_c`, `predicted_c` (without heating), `need_min`, `latest_start`, `planned_start`, `at_risk`, `version` |
| `binary_sensor.dhw_planner_start_recommended` | `on` when charging should start now |
| `sensor.dhw_planner_planned_start` | timestamp for dashboards |

`at_risk` means the target cannot be reached in time (too cold, too late or the window is too short).
The planner then recommends starting as soon as allowed and says so in `reason`.

## Install
Tested with Home Assistant **2026.12.3**. It uses the `triggers:`/`trigger:` syntax (2024.10), `last_reported` (2024.3)
and `custom_templates` (2023.4); older versions are not supported. Please report results with other versions.
1. Copy `custom_templates/dhw_planner.jinja` to `<config>/custom_templates/`.
2. Copy `packages/dhw_planner.yaml` to `<config>/packages/` and enable packages in `configuration.yaml`
   (add the `packages:` line to your existing `homeassistant:` block if you have one):
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
3. Edit only the **CONFIGURATION** block at the top of the package (tank sensor, targets, model values).
4. Check the configuration (Developer tools → YAML → Check configuration) and restart Home Assistant.

## Configuration
| Key | Default | Meaning |
|---|---|---|
| `dhw_tank_sensor` | – | tank temperature in °C or °F (converted; all other values are °C) (required; change only the entity id after `&dhw_tank_sensor`, the trigger reuses it) |
| `dhw_outdoor_sensor` | `""` | outdoor temperature for the defrost reserve (optional) |
| `dhw_charging_entity` | `""` | entity that is `on` while charging (optional) |
| `dhw_targets` | 06:00/07:30/18:00 | list of `{time, temp, days}`; `days` optional (`mon` … `sun`). Local time; on DST days a time that does not exist moves forward (02:30 → 03:30), a repeated time uses its first occurrence |
| `heat_kh` | 11 | tank gain while charging, K/h |
| `loss_kh` | 1.5 | standby loss, K/h |
| `start_delay_min` | 10 | minutes until the tank actually warms after a start |
| `defrost_reserve_min` / `defrost_below_c` | 0 / 7 | extra minutes below this outdoor temperature |
| `max_run_min` / `pause_min` | 0 / 0 | run limit and pause (0 = no limit) |
| `window_min` | 180 | never recommend a start earlier than this before a target |
| `finish_margin_min` | 0 | be ready this many minutes before the target and still hold the target temperature at the target time (the plan aims for target + `loss_kh` × margin; your heat pump's setpoint must allow that) |
| `max_start_c` | 55 | never recommend a start at or above this temperature |
| `ambient_c` | 20 | the tank never cools below this |
| `max_age_min` | 60 | ignore tank readings older than this. Uses `last_reported`, so a sensor that re-sends the same value counts as fresh; a sensor that only reports *changes* must change at least this often – otherwise raise the value or set 0 |

### Measuring your values
- **heat_kh**: from the history of one charge, `(end °C − start °C) / hours of active heating`.
- **loss_kh**: overnight drop without hot water use, `(evening °C − morning °C) / hours`.
- **start_delay_min**: minutes between the start command and the first rising reading.
- **defrost_reserve_min**: on a cold morning, how much longer a charge took than the same charge on a mild day.
Start with conservative estimates (lower `heat_kh`, higher `loss_kh`) and adjust after a week.

## Dashboard card
```yaml
type: entities
title: Hot water
entities:
  - entity: sensor.dhw_planner
  - type: attribute
    entity: sensor.dhw_planner
    attribute: reason
  - entity: sensor.dhw_planner_planned_start
    format: time
  - type: attribute
    entity: sensor.dhw_planner
    attribute: predicted_c
    name: Without heating at target
    suffix: °C
```

## Acting on the recommendation
The package does not switch anything. Use the recommendation only to **start a one-time charge** and let the heat pump
finish it on its own setpoint. Do not switch off when the recommendation turns off: during a charge the plan can go
back to `wait` (the tank got warmer), and switching on/off with it would make the heat pump cycle.
To start a charge automatically, see
[examples/start_heat_pump.yaml](examples/start_heat_pump.yaml) and replace the action with what your heat pump offers.
Run it in observation mode for a few days first and compare the recommendations with what actually happens.

## FAQ
**Does it use solar forecasts?** Not yet. v0.1 only plans for target times; a PV budget is on the roadmap.
**My heat pump has its own DHW schedule.** Keep it as a fallback; use the planner to start earlier or later than the schedule would.
**The plan says `at_risk`.** The target cannot be reached in time with your model values – check `heat_kh` and the window.

## Roadmap
- 0.2 – learn `heat_kh` and `loss_kh` from history
- 0.3 – optional PV/forecast budget (start in surplus when it still meets the target)
- settings in °F for Home Assistant installations that use US customary units
- later – HACS distribution, multiple tanks

## Safety and limits
- No switching, no service calls, no network access, no stored state. Bad or old sensor data → `unavailable`, never `start`.
- The model is linear and does not know about hot water draws that happen *after* the plan. It re-plans every minute.
- Privacy: like any entity, the planner's states are stored in your recorder history and reveal when you usually use hot water.
  Exclude the three entities from the recorder if that matters to you.
- Learning the rates automatically and a PV budget from a forecast are planned for later versions.

## Development
```sh
python3 -m pip install jinja2            # only dependency of the unit tests
python3 -m unittest discover -s tests -v # model, Jinja parity (600 random cases), closed-loop tank simulation
python3 tests/ha_live_test.py            # Python >= 3.14.2 venv with homeassistant: real HA instance, seven package variants
```
`reference/planner.py` is the readable specification; the Jinja macro must give the same results.
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [CONTRIBUTING.md](CONTRIBUTING.md) and the
[independent review of v0.1.0](docs/REVIEW-0.1.0.md).

## License
MIT, see [LICENSE](LICENSE).
