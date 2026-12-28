# Changelog
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions: [SemVer](https://semver.org/).

## [Unreleased]

## [0.1.0] – not yet released
### Added
- Target-time planner for DHW charging (observation only): standby loss, heat-up rate, start delay,
  defrost reserve, run limit with pauses, start window, finish margin, max start temperature.
- Several targets with optional weekdays (local time, DST-safe via `today_at`); all targets of the next 24 h are
  planned and the most urgent one drives the recommendation.
- Sensor age from `last_reported`, so sensors that re-send an unchanged value count as fresh
  (sensors that report only changes must change within `max_age_min`).
- Pauses account for idle cooling; never starts before the window; example automation without start delay (review round 1).
- Configuration mistakes are reported (unknown keys, target above `max_start_c`); °F tank sensors are converted.
- Reference model in Python, Jinja parity tests, closed-loop tank simulation, acceptance test on a real Home Assistant.
