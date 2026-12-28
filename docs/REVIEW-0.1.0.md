# Independent review – v0.1.0 (28.12.2026)
This project was reviewed by a second AI model (OpenAI Codex) in a read-only sandbox. Findings were verified with tests before fixing.

## What it is
Observation-only Home Assistant package that recommends when to start DHW charging to meet target times.
Derived from a private, production-tested heat pump setup; rewritten from scratch, no private code or history.

## Verified (commands and results)
| Check | Result |
|---|---|
| `python3 -m unittest discover -s tests` | 19 test groups OK (parity on 600 random cases + 300 target lists, guards, closed-loop simulation) |
| Mutation check (7 deliberate bugs: defrost, idle cooling, start tick, run limit, window, age check, bool input) | all 7 detected |
| `tests/ha_live_test.py` on Home Assistant 2026.12.3 (fresh instance, 7 package variants incl. °F sensor) | 15/15 checks, no template errors, no recovery mode |
| `yamllint packages examples .github` | clean |
| `tools/privacy_scan.py` with a private word list | clean; counter-test with planted IP/mail/token/word → 4 hits |

## Please review
1. Physics/plan: `reference/planner.py` – is the latest-start equation right (idle minutes cool the tank, pauses from the charge at the later start, conservative one-interval-early start)? Cases where it starts too late?
2. Parity: can the Jinja macro (`custom_templates/dhw_planner.jinja`) diverge from the reference on inputs the random test does not cover?
3. Home Assistant: `packages/dhw_planner.yaml` – variables chaining in trigger-based templates, `last_reported` fallback, DST in target selection, minimum version 2024.10 claim.
4. Installability for strangers: is README enough? What will users get wrong first?
5. Tests: weak spots, missing failure modes (restart, sensor flapping, target list empty, all days excluded).

## Review round 1 (28.12.2026) – fixed
- Run limit: pauses now include heating minutes caused by idle cooling (iterated); regression test with the reviewer's counter-example.
- Start edges: `interval_s=0` starts; a start is never recommended before `window_min`; absurd values (≥ 1e12) rejected in both implementations.
- Example automation no longer delays the start; README: version claim, `last_reported` caveat, DST rule, privacy of recorder history.
- Live test: empty target list and all weekdays excluded.

## Review round 2 (28.12.2026, publication readiness) – fixed
- README example output is valid YAML; claims narrowed ("linear heating", "tested with 2026.12.3"); test variant count corrected.
- German README aligned (DST rule, recorder exclusion); CHANGELOG no longer contradicts the `max_age_min` caveat.
- CI pins Home Assistant 2026.12.3 and its frontend, prints the Python and HA versions.
- Repository settings at creation: private vulnerability reporting and Discussions enabled (both referenced in the docs).

## Review round 3 (28.12.2026, re-rating) – fixed
- Ratings after round 2: private upload 9/10, public after green CI 8/10, solution quality 9/10.
- Consecutive targets: a covered near target hid a later, higher one (45 °C at 06:00, 50 °C at 06:15). Now all
  targets of the next 24 h are planned and the most urgent wins; reference + macro + parity on 300 random lists,
  closed-loop test, live variant F.

## Own final pass (28.12.2026) – fixed
- Unknown settings keys and targets above `max_start_c` are reported instead of silently ignored.
- °F tank sensors are converted; README/example warn not to switch off with the recommendation (heat pump cycling).

## Review round 4 (28.12.2026, final) – all 6 findings confirmed and fixed
- Surplus above the target was clamped to zero (false `at_risk`, slightly early start) → signed charge, cooling uses the surplus first.
- `finish_margin_min` let the tank fall below the target by the target time → plan aims for target + loss during the margin.
- `max_start_c`, `ambient_c`, `defrost_below_c` were not type-checked → reported as invalid configuration.
- An invalid later target was hidden behind a valid first one → any unavailable plan is reported, never a start.
- Python/Jinja filtered malformed target entries in a different order → same filter-then-sort in both.
- 23-hour DST day could drop a target from the 24 h search → three calendar days.
- Ratings before these fixes: private 9/10, public 6/10, quality 7/10.

## Review round 5 (28.12.2026, internationalisation and plain language) – fixed
- Plain-language summary at the top; "add-on" replaced by "package" (add-ons are a different thing in Home Assistant).
- Units and time explained (°C/°F sensors, settings in °C, 24-hour time, weekday names); outdoor °F sensors are now
  converted as well – live test with °F sensors without device_class, counter-test without the conversion fails.
- Simpler wording, German README aligned (example output, YAML decimal point), shorter GitHub description and topics.

## Known limits / open points
- Settings are °C only; °F settings for US-customary installations are on the roadmap.
- Restart during an active recommendation and a slowly appearing charging entity are only covered by design
  (stateless re-plan every minute), not by a dedicated live test; to be watched in the field test.
- A green CI run on GitHub is only provable after the first push (private repository first).
- Linear model; no automatic learning of `heat_kh`/`loss_kh` yet (planned 0.2).
- No PV/forecast budget yet (planned 0.3), only the target-time core.
- Only Home Assistant 2026.12.3 was tested; older versions are documented as unsupported until someone reports results.
- Single instance per package file (one tank). Multiple tanks need a copy with other unique_ids.

## Release plan 0.1.0
1. Review findings fixed or documented. 2. Owner approval. 3. Private GitHub repo, CI green.
4. Run one week in observation mode on the owner's system next to the existing control, compare recommendations.
5. Make public, tag v0.1.0, announce in the Home Assistant community forum (Share your Projects).
