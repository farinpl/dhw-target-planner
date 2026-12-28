# Review handover (v0.1.0, 28.12.2026)

## What it is
Observation-only Home Assistant package that recommends when to start DHW charging to meet target times.
Derived from a private, production-tested heat pump setup; rewritten from scratch, no private code or history.

## Verified (commands and results)
| Check | Result |
|---|---|
| `python3 -m unittest discover -s tests` | 9 test groups OK (parity on 600 random cases, guards, closed-loop simulation) |
| Mutation check (7 deliberate bugs: defrost, idle cooling, start tick, run limit, window, age check, bool input) | all 7 detected |
| `tests/ha_live_test.py` on Home Assistant 2026.12.3 (fresh instance, 3 package variants) | 11/11 checks, no template errors, no recovery mode |
| `yamllint packages examples .github` | clean |
| `tools/privacy_scan.py` with a private word list | clean; counter-test with planted IP/mail/token/word → 4 hits |

## Please review
1. Physics/plan: `reference/planner.py` – is the latest-start equation right (idle minutes cool the tank, pauses from the charge at the later start, conservative one-interval-early start)? Cases where it starts too late?
2. Parity: can the Jinja macro (`custom_templates/dhw_planner.jinja`) diverge from the reference on inputs the random test does not cover?
3. Home Assistant: `packages/dhw_planner.yaml` – variables chaining in trigger-based templates, `last_reported` fallback, DST in target selection, minimum version 2024.10 claim.
4. Installability for strangers: is README enough? What will users get wrong first?
5. Tests: weak spots, missing failure modes (restart, sensor flapping, target list empty, all days excluded).

## Known limits / open points
- Linear model; no automatic learning of `heat_kh`/`loss_kh` yet (planned 0.2).
- No PV/forecast budget yet (planned 0.3), only the target-time core.
- The minimum version 2024.10 is from the `triggers:`/`trigger:` syntax; only 2026.12.3 was tested.
- Single instance per package file (one tank). Multiple tanks need a copy with other unique_ids.

## Release plan 0.1.0
1. Review findings fixed or documented. 2. Owner approval. 3. Private GitHub repo, CI green.
4. Run one week in observation mode on the owner's system next to the existing control, compare recommendations.
5. Make public, tag v0.1.0, announce in the Home Assistant community forum (Share your Projects).
