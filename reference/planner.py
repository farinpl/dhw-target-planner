"""Reference model of the DHW target planner.

The Jinja macro in ``custom_templates/dhw_planner.jinja`` must return the same result
for the same inputs (``tests/test_planner.py`` checks this). This file is the readable
specification; Home Assistant never runs it.

Physics (deliberately simple and conservative):
    * Standby: the tank loses ``loss_kh`` kelvin per hour, never below ``min(temp, ambient_c)``.
    * Charging: after ``start_delay_min`` the tank gains ``heat_kh`` kelvin per hour.
    * Optional run limit: some heat pumps stop after ``max_run_min`` and pause ``pause_min``
      before the next run. During a pause the tank cools again.
    * Optional defrost reserve: below ``defrost_below_c`` outdoor temperature the plan adds
      ``defrost_reserve_min`` (air-source heat pumps lose time to defrosting in the cold).

The planner only recommends. It never switches anything.
"""
from __future__ import annotations

import math

VERSION = "0.1.0"

DEFAULTS = {
    "heat_kh": 11.0,             # tank gain while charging, K/h
    "loss_kh": 1.5,              # standby loss, K/h
    "start_delay_min": 10.0,     # minutes from request until the tank actually warms
    "defrost_reserve_min": 0.0,  # extra minutes when it is cold outside
    "defrost_below_c": 7.0,
    "max_run_min": 0.0,          # 0 = unlimited
    "pause_min": 0.0,
    "window_min": 180.0,         # never recommend a start earlier than this before the target
    "finish_margin_min": 0.0,    # aim to be done this many minutes before the target
    "max_start_c": 55.0,         # never recommend a start at or above this tank temperature
    "ambient_c": 20.0,           # the tank does not cool below this
    "max_age_min": 60.0,         # older tank readings are not trusted (0 = no check)
    "interval_s": 60.0,          # how often the planner is evaluated; start one interval early rather than late
}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and -1e12 < x < 1e12


def plan(now_ts, temp_c, temp_age_s, target_ts, target_c, outdoor_c=None, charging=False, **cfg):
    """Return the plan as a dict (same keys as the Jinja macro)."""
    c = dict(DEFAULTS)
    c.update(cfg)
    unknown = [k for k in cfg if k not in DEFAULTS]
    out = {
        "version": VERSION,
        "state": "unavailable",
        "start": False,
        "reason": "",
        "target_ts": target_ts,
        "target_c": target_c,
        "predicted_c": None,
        "need_min": None,
        "latest_start_ts": None,
        "planned_start_ts": None,
        "at_risk": False,
    }
    if unknown:
        out["reason"] = "invalid configuration: unknown key " + ", ".join(unknown)
        return out
    bad = [k for k in ("heat_kh",) if not (_num(c[k]) and c[k] > 0)]
    bad += [k for k in ("loss_kh", "start_delay_min", "defrost_reserve_min", "max_run_min", "pause_min",
                        "window_min", "finish_margin_min", "max_age_min", "interval_s") if not (_num(c[k]) and c[k] >= 0)]
    bad += [k for k in ("defrost_below_c", "max_start_c", "ambient_c") if not _num(c[k])]
    if bad:
        out["reason"] = "invalid configuration: " + ", ".join(bad)
        return out
    if not (_num(temp_c) and 0 < temp_c < 100):
        out["reason"] = "tank temperature unavailable"
        return out
    if c["max_age_min"] > 0 and not (_num(temp_age_s) and 0 <= temp_age_s <= c["max_age_min"] * 60):
        out["reason"] = "tank temperature too old"
        return out
    if not (_num(target_ts) and _num(target_c)) or target_ts <= now_ts:
        out["reason"] = "no upcoming target"
        return out
    if target_c > c["max_start_c"]:
        out["reason"] = "invalid configuration: target above max_start_c"
        return out

    heat, loss = float(c["heat_kh"]), float(c["loss_kh"])
    to_target = (target_ts - now_ts) / 60.0
    d = to_target - c["finish_margin_min"]
    floor = min(temp_c, c["ambient_c"])
    predicted = max(temp_c - loss * to_target / 60.0, floor)
    out["predicted_c"] = round(predicted, 2)

    if charging:
        out.update(state="charging", reason="tank is charging")
        return out
    if predicted >= target_c:
        out.update(state="sufficient", reason="tank stays above target")
        return out

    defrost = c["defrost_reserve_min"] if _num(outdoor_c) and outdoor_c < c["defrost_below_c"] else 0.0
    # Heating minutes needed if heating began now. With finish_margin_min the tank must be ready earlier and still
    # hold the target at the target time, so aim for the target plus the loss during the margin.
    # May be negative (tank above the aim): cooling during the wait then uses up that surplus first.
    aim = target_c + loss * c["finish_margin_min"] / 60.0
    charge_now = (aim - temp_c) / heat * 60.0

    def pauses(charge):
        runs = math.ceil(charge / c["max_run_min"] - 1e-9) if c["max_run_min"] > 0 and charge > 0 else 1   # charge ≤ 0: no pause
        return max(runs - 1, 0)

    def idle(n_pauses):   # minutes after the start without heating (delay, defrost, pauses)
        return c["start_delay_min"] + defrost + n_pauses * c["pause_min"]

    # Waiting x minutes and every idle minute cool the tank, which costs loss/heat extra heating minutes:
    #   d = x + idle + heating,  heating = charge_now + (x + idle) * loss/heat
    # The number of pauses depends on the heating minutes, which depend on the pauses: iterate (monotonic).
    r = loss / heat
    p = 0
    for _ in range(6):
        x = max((d - idle(p) * (1 + r) - charge_now) / (1 + r), 0.0)
        p = max(p, pauses(charge_now + (x + idle(p)) * r))
    x = max((d - idle(p) * (1 + r) - charge_now) / (1 + r), 0.0)
    total = idle(p) * (1 + r) + charge_now + x * r   # minutes from the latest start until done

    latest = now_ts + x * 60.0
    earliest = target_ts - c["window_min"] * 60.0
    planned = max(latest, earliest, now_ts)
    at_risk = x + total > d + 1e-6 or earliest > latest
    # One evaluation interval early rather than late, but never before the window opens.
    start = now_ts >= earliest and now_ts + c["interval_s"] >= latest and temp_c < c["max_start_c"]
    out.update(
        need_min=round(total, 1),
        latest_start_ts=int(latest),
        planned_start_ts=int(planned),
        at_risk=bool(at_risk),
        start=bool(start),
    )
    if start:
        out.update(state="start", reason="target at risk, start now" if at_risk else "start now to reach target")
    elif temp_c >= c["max_start_c"]:
        out.update(state="wait", reason="tank above max start temperature")
    else:
        out.update(state="wait", reason="start planned later")
    return out


def plan_multi(now_ts, temp_c, temp_age_s, targets, outdoor_c=None, charging=False, **cfg):
    """Plan for several targets ([[ts, °C], …]) and return the binding one.

    A near target that is already covered must not hide a later, higher target. Rules:
    1. bad input → that plan (unavailable); no future target → "no upcoming target";
    2. any target that recommends a start now → that one (earliest target first);
    3. otherwise the target that needs heating with the earliest planned start;
    4. otherwise the nearest target (sufficient or charging).
    """
    future = sorted((t for t in (targets or []) if isinstance(t, (list, tuple)) and len(t) == 2 and _num(t[0]) and t[0] > now_ts),
                    key=lambda t: t[0])
    if not future:
        return plan(now_ts, temp_c, temp_age_s, None, None, outdoor_c, charging, **cfg)
    plans = [plan(now_ts, temp_c, temp_age_s, ts, c, outdoor_c, charging, **cfg) for ts, c in future]
    broken = [p for p in plans if p["state"] == "unavailable"]
    if broken:   # bad sensor data, bad settings or an invalid target anywhere: report it, never start
        return broken[0]
    starting = [p for p in plans if p["start"]]
    if starting:
        return starting[0]
    needing = [p for p in plans if p["state"] == "wait"]
    if needing:
        return min(needing, key=lambda p: (p["planned_start_ts"], p["target_ts"]))
    return plans[0]
