# Contributing
Thanks for helping! Small, focused pull requests are easiest to review.

1. Open an issue first for new features, so we can agree on the behaviour.
2. Any change to the planning rules goes into **both** `reference/planner.py` and `custom_templates/dhw_planner.jinja`.
   The parity test compares them on 600 random cases.
3. Add a test that fails without your change (closed-loop simulation preferred for planning behaviour).
4. Run `python3 -m unittest discover -s tests -v` and, if you touched the package, `tests/ha_live_test.py`
   in a venv with `homeassistant`.
5. Never commit personal data: entity ids from your home, names, addresses, IPs, tokens.
   `python3 tools/privacy_scan.py` checks the tree (CI runs it too).
6. Update `CHANGELOG.md`.
