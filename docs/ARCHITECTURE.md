# Architecture
```
packages/dhw_planner.yaml            trigger-based template (every minute, on tank change, on start/reload)
  ├─ variables: CONFIGURATION       user settings, the only part to edit
  ├─ variables: dhw_next            all targets of the next 24 h (local time, weekdays, DST-safe)
  ├─ variables: dhw_plan            reads entities, calls the macro once per update
  └─ sensor / binary_sensor         expose the plan
custom_templates/dhw_planner.jinja  pure macros dhw_plan / dhw_plan_multi, no entity access → testable outside HA
reference/planner.py                readable specification, same results as the macro
tests/test_planner.py               parity, guards, closed-loop simulation (stdlib + jinja2)
tests/ha_live_test.py               real Home Assistant instance, three package variants
```
Design rules
- The macro gets plain numbers and returns JSON; all Home Assistant specifics (states, time zone) stay in the package.
- Conservative by default: a start is recommended one evaluation interval early rather than late; bad data never starts.
- The plan is recomputed every minute; there is no stored state, so restarts cannot leave it in a wrong mode.
