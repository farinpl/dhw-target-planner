# dhw-target-planner

**Hot water ready at the time you need it – not whenever there is surplus.**
A Home Assistant package that tells you *when* to start charging a domestic hot water (DHW) tank so it
reaches a target temperature at a target time (e.g. 46 °C at 06:00 on workdays). It models standby loss,
heat-up rate, start delay, defrost time in cold weather and heat pumps that pause between runs.

> v0.1 is **observation only**: it recommends a start and explains why. It never switches anything.
> You decide what to do with the recommendation (see [examples](examples/)).

[Deutsch](README.de.md)

## Why another hot water automation?
Most solar or heat pump automations switch on a threshold ("surplus > 2 kW", "tank < 40 °C").
That either heats too early (energy lost in standby) or too late (cold shower). This planner works
backwards from your deadline:

```
latest start = target − start delay − charge time − defrost reserve − pauses   (each minute of waiting or idling also cools the tank)
```
It re-plans every minute with the current tank temperature, so a shower in between simply moves the start.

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
| `dhw_tank_sensor` | – | tank temperature in °C (required; change only the entity id after `&dhw_tank_sensor`, the trigger reuses it) |
| `dhw_outdoor_sensor` | `""` | outdoor temperature for the defrost reserve (optional) |
| `dhw_charging_entity` | `""` | entity that is `on` while charging (optional) |
| `dhw_targets` | 06:00/07:30/18:00 | list of `{time, temp, days}`; `days` optional (`mon` … `sun`). Local time; on DST days a time that does not exist moves forward (02:30 → 03:30), a repeated time uses its first occurrence |
| `heat_kh` | 11 | tank gain while charging, K/h |
| `loss_kh` | 1.5 | standby loss, K/h |
| `start_delay_min` | 10 | minutes until the tank actually warms after a start |
| `defrost_reserve_min` / `defrost_below_c` | 0 / 7 | extra minutes below this outdoor temperature |
| `max_run_min` / `pause_min` | 0 / 0 | run limit and pause (0 = no limit) |
| `window_min` | 180 | never recommend a start earlier than this before a target |
| `finish_margin_min` | 0 | be ready this many minutes before the target |
| `max_start_c` | 55 | never recommend a start at or above this temperature |
| `ambient_c` | 20 | the tank never cools below this |
| `max_age_min` | 60 | ignore tank readings older than this. Uses `last_reported`, so a sensor that re-sends the same value counts as fresh; a sensor that only reports *changes* must change at least this often – otherwise raise the value or set 0 |

### Measuring your values
- **heat_kh**: from the history of one charge, `(end °C − start °C) / hours of active heating`.
- **loss_kh**: overnight drop without hot water use, `(evening °C − morning °C) / hours`.
- **start_delay_min**: minutes between the start command and the first rising reading.
- **defrost_reserve_min**: on a cold morning, how much longer a charge took than the same charge on a mild day.
Start conservative (lower `heat_kh`, higher `loss_kh`) and tighten after a week.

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
python3 tests/ha_live_test.py            # in a venv with homeassistant: real HA instance, three package variants
```
`reference/planner.py` is the readable specification; the Jinja macro must give the same results.
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## License
MIT, see [LICENSE](LICENSE).
