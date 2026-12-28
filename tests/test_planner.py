"""Planner tests: reference model, Jinja macro parity and a closed-loop tank simulation.

Run: python3 -m unittest discover -s tests -v   (needs jinja2)
"""
import json
import math
import pathlib
import random
import sys
import unittest

import jinja2

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference"))
import planner  # noqa: E402

ENV = jinja2.Environment(loader=jinja2.FileSystemLoader(str(ROOT / "custom_templates")))
ENV.filters["to_json"] = json.dumps
ENV.filters["from_json"] = json.loads
MACRO = ENV.from_string("{% from 'dhw_planner.jinja' import dhw_plan %}"
                        "{{ dhw_plan(now_ts, temp_c, temp_age_s, target_ts, target_c, outdoor_c, charging, cfg) }}")

T0 = 1_800_000_000  # fixed epoch, minute aligned


MULTI = ENV.from_string("{% from 'dhw_planner.jinja' import dhw_plan_multi %}"
                        "{{ dhw_plan_multi(now_ts, temp_c, temp_age_s, targets, outdoor_c, charging, cfg) }}")


def jplan_multi(now_ts, temp_c, temp_age_s, targets, outdoor_c=None, charging=False, **cfg):
    return json.loads(MULTI.render(now_ts=now_ts, temp_c=temp_c, temp_age_s=temp_age_s, targets=targets,
                                   outdoor_c=outdoor_c, charging=charging, cfg=cfg))


BOTH_MULTI = (("reference", planner.plan_multi), ("jinja", jplan_multi))


def jplan(now_ts, temp_c, temp_age_s, target_ts, target_c, outdoor_c=None, charging=False, **cfg):
    return json.loads(MACRO.render(now_ts=now_ts, temp_c=temp_c, temp_age_s=temp_age_s, target_ts=target_ts,
                                   target_c=target_c, outdoor_c=outdoor_c, charging=charging, cfg=cfg))


BOTH = (("reference", planner.plan), ("jinja", jplan))


TRACE = []


def simulate(planfn, temp, target_min, target_c, outdoor_c=None, real_defrost_min=0, real_max_run=0,
             real_pause=0, real_delay=None, real_heat=None, real_loss=None, start_offset_min=0, real_setpoint=None, **cfg):
    """Minute-by-minute closed loop. The tank follows the 'real' parameters; the planner sees the configured ones.

    The heat pump heats until target_c is reached (like a setpoint), then stops. Returns (temp at target,
    minute charging started or None, minute charging finished or None)."""
    c = dict(planner.DEFAULTS, **cfg)
    heat = real_heat if real_heat is not None else c["heat_kh"]
    loss = real_loss if real_loss is not None else c["loss_kh"]
    delay = real_delay if real_delay is not None else c["start_delay_min"]
    target_ts = T0 + target_min * 60
    setpoint = real_setpoint if real_setpoint is not None else target_c
    started = finished = None
    TRACE.clear()
    run = pause = defrost_left = 0
    for m in range(target_min):
        now = T0 + m * 60
        if started is None:
            p = planfn(now, temp, 0, target_ts, target_c, outdoor_c, False, **cfg)
            if p["start"] and m >= start_offset_min:
                started, defrost_left = m, real_defrost_min
        if started is not None and finished is None and m - started >= delay:
            if pause > 0:
                pause -= 1
                temp -= loss / 60
            elif defrost_left > 0 and run >= 20:      # defrost interrupts after 20 min of running
                defrost_left -= 1
                temp -= loss / 60
            else:
                temp += heat / 60
                run += 1
                if real_max_run and run % real_max_run == 0:
                    pause = real_pause
            if temp >= setpoint:
                finished = m
        else:
            temp = max(temp - loss / 60, min(temp, c["ambient_c"]))
        TRACE.append(temp)   # TRACE[m] = temperature at the end of minute m
    return temp, started, finished


class Parity(unittest.TestCase):
    def test_reference_and_jinja_agree_on_random_cases(self):
        rnd = random.Random(33)
        keys = ("state", "start", "reason", "at_risk")
        for i in range(600):
            temp = rnd.choice([None, True, float("nan"), -1, 0.5, 99.9, 150]) if i % 40 == 0 else rnd.uniform(20, 60)
            cfg = dict(heat_kh=rnd.choice([4, 8, 11, 20]), loss_kh=rnd.choice([0, 0.8, 1.5, 4]),
                       start_delay_min=rnd.choice([0, 5, 10]), defrost_reserve_min=rnd.choice([0, 25]),
                       max_run_min=rnd.choice([0, 60, 90]), pause_min=rnd.choice([0, 35]),
                       window_min=rnd.choice([60, 180, 600]), finish_margin_min=rnd.choice([0, 15]),
                       max_start_c=rnd.choice([48, 55]))
            args = (T0, temp, rnd.choice([0, 30, 3599, 3601, None]), T0 + rnd.randint(-60, 900) * 60,
                    rnd.choice([42, 46, 48, 50]), rnd.choice([None, -5, 3, 12]), rnd.random() < 0.1)
            a, b = planner.plan(*args, **cfg), jplan(*args, **cfg)
            for k in keys:
                self.assertEqual(a[k], b[k], f"case {i} key {k}: {args} {cfg}\nref={a}\njinja={b}")
            for k in ("predicted_c", "need_min"):
                if a[k] is None:
                    self.assertIsNone(b[k], f"case {i} {k}")
                else:
                    self.assertAlmostEqual(a[k], b[k], delta=0.06, msg=f"case {i} {k}")
            for k in ("latest_start_ts", "planned_start_ts"):
                self.assertTrue(a[k] == b[k] or abs(a[k] - b[k]) <= 1, f"case {i} {k}: {a[k]} {b[k]}")


class MultiTarget(unittest.TestCase):
    """Codex review 28.12.: a covered near target must not hide a later, higher one."""

    def test_later_higher_target_drives_the_start(self):
        targets = [[T0 + 30 * 60, 45], [T0 + 45 * 60, 50]]   # now 05:30, 46 °C; 45 °C at 06:00, 50 °C at 06:15
        for name, f in BOTH_MULTI:
            with self.subTest(name):
                p = f(T0, 46, 0, targets)
                self.assertEqual(p["target_c"], 50, "the 06:15 target is the binding one")
                self.assertIn(p["state"], ("wait", "start"))
                later = f(T0 + 12 * 60, 46 - 1.5 * 12 / 60, 0, targets)
                self.assertTrue(later["start"], "by 05:42 the start is due for 50 °C at 06:15")

    def test_closed_loop_two_targets(self):
        for name, f in BOTH_MULTI:
            with self.subTest(name):
                temp, started = 46.0, None
                targets = [[T0 + 30 * 60, 45], [T0 + 45 * 60, 50]]
                for m in range(45):
                    now = T0 + m * 60
                    live = [t for t in targets if t[0] > now]
                    if started is None and f(now, temp, 0, live)["start"]:
                        started = m
                    heating = started is not None and m - started >= 10 and temp < 50
                    temp += 11 / 60 if heating else -1.5 / 60
                    if m == 29:
                        self.assertGreaterEqual(temp, 45 - 0.1, "first target still met")
                self.assertGreaterEqual(temp, 50 - 0.1, "second target met")

    def test_parity_random_target_lists(self):
        rnd = random.Random(6)
        for i in range(300):
            targets = [[T0 + rnd.randint(-30, 900) * 60, rnd.choice([42, 45, 46, 48, 50])] for _ in range(rnd.randint(0, 4))]
            args = (T0, rnd.uniform(30, 55), 0, targets, rnd.choice([None, -3]), rnd.random() < 0.1)
            cfg = dict(window_min=rnd.choice([60, 180, 600]), max_run_min=rnd.choice([0, 45]), pause_min=20)
            a, b = planner.plan_multi(*args, **cfg), jplan_multi(*args, **cfg)
            for k in ("state", "start", "reason", "target_ts", "target_c", "at_risk", "planned_start_ts"):
                self.assertEqual(a[k], b[k], f"case {i} {k}: {args} {cfg}")

    def test_invalid_later_target_is_reported(self):
        for name, f in BOTH_MULTI:
            with self.subTest(name):
                q = f(T0, 30, 0, [[T0 + 600, 45], [T0 + 1200, 60]])
                self.assertEqual(q["reason"], "invalid configuration: target above max_start_c")
                self.assertFalse(q["start"])
                r = f(T0, 30, 0, [[T0 + 600, 45], [None, 46], ["x", 46]])
                self.assertEqual(r["target_ts"], T0 + 600, "malformed entries are skipped, same in both")

    def test_selection_rules(self):
        for name, f in BOTH_MULTI:
            with self.subTest(name):
                self.assertEqual(f(T0, 46, 0, [])["reason"], "no upcoming target")
                self.assertEqual(f(T0, None, 0, [[T0 + 3600, 46]])["state"], "unavailable")
                ok = f(T0, 55, 0, [[T0 + 3600, 46], [T0 + 7200, 48]])
                self.assertEqual((ok["state"], ok["target_c"]), ("sufficient", 46), "nothing to do → report the next target")
                ch = f(T0, 30, 0, [[T0 + 3600, 46]], charging=True)
                self.assertEqual(ch["state"], "charging")
                past = f(T0, 30, 0, [[T0 - 60, 46], [T0 + 600 * 60, 46]])
                self.assertEqual(past["target_ts"], T0 + 600 * 60, "past targets are ignored")


class Guards(unittest.TestCase):
    def test_never_start_on_bad_input(self):
        for name, f in BOTH:
            with self.subTest(name):
                for temp in (None, True, float("nan"), float("inf"), 0, 100, "45"):
                    p = f(T0, temp, 0, T0 + 3600, 46)
                    self.assertEqual((p["state"], p["start"]), ("unavailable", False), temp)
                self.assertEqual(f(T0, 30, 3601, T0 + 3600, 46)["reason"], "tank temperature too old")
                self.assertEqual(f(T0, 30, None, T0 + 3600, 46)["reason"], "tank temperature too old")
                self.assertTrue(f(T0, 30, None, T0 + 3600, 46, max_age_min=0)["start"], "age check off")
                self.assertEqual(f(T0, 30, 0, T0 + 3600, 46, interval_s=-1)["state"], "unavailable")
                self.assertEqual(f(T0, 30, 0, T0, 46)["reason"], "no upcoming target")
                self.assertEqual(f(T0, 30, 0, T0 + 3600, 46, heat_kh=0)["reason"], "invalid configuration: heat_kh")
                self.assertEqual(f(T0, 30, 0, T0 + 3600, 46, loss_kh=-1)["state"], "unavailable")

    def test_config_mistakes_are_reported(self):
        for name, f in BOTH:
            with self.subTest(name):
                p = f(T0, 30, 0, T0 + 3600, 46, heat_kH=8)
                self.assertEqual((p["state"], p["reason"]), ("unavailable", "invalid configuration: unknown key heat_kH"))
                q = f(T0, 30, 0, T0 + 3600, 60, max_start_c=55)
                self.assertEqual((q["state"], q["reason"]), ("unavailable", "invalid configuration: target above max_start_c"))
                self.assertFalse(q["start"])

    def test_surplus_above_target_is_used(self):
        # Codex final review: 46.2 °C, 46 °C in 11 min – cooling eats the surplus first, no false at_risk.
        for name, f in BOTH:
            with self.subTest(name):
                p = f(T0, 46.2, 0, T0 + 11 * 60, 46)
                self.assertFalse(p["at_risk"])
                self.assertLess(p["need_min"], 11.5)

    def test_all_settings_type_checked(self):
        for name, f in BOTH:
            with self.subTest(name):
                for k in ("max_start_c", "ambient_c", "defrost_below_c"):
                    p = f(T0, 30, 0, T0 + 3600, 46, **{k: "55"})
                    self.assertEqual((p["state"], p["reason"]), ("unavailable", f"invalid configuration: {k}"))

    def test_states(self):
        for name, f in BOTH:
            with self.subTest(name):
                self.assertEqual(f(T0, 30, 0, T0 + 7200, 46, charging=True)["state"], "charging")
                self.assertFalse(f(T0, 30, 0, T0 + 7200, 46, charging=True)["start"])
                self.assertEqual(f(T0, 50, 0, T0 + 3600, 46)["state"], "sufficient")
                late = f(T0, 30, 0, T0 + 600 * 60, 46)
                self.assertEqual((late["state"], late["reason"]), ("wait", "start planned later"))
                self.assertEqual(f(T0, 30, 0, T0 + 1800, 46)["state"], "start")
                self.assertTrue(f(T0, 30, 0, T0 + 1800, 46)["at_risk"], "30 min cannot lift 16 K at 11 K/h")
                hot = f(T0, 47, 0, T0 + 60 * 60 * 9, 47, max_start_c=47)
                self.assertEqual((hot["start"], hot["reason"]), (False, "tank above max start temperature"))

    def test_start_tick_edges(self):
        for name, f in BOTH:
            with self.subTest(name):
                self.assertTrue(f(T0, 30, 0, T0 + 1800, 46, interval_s=0)["start"], "interval 0 must still start")
                early = f(T0 + 3 * 3600 - 30, 25, 0, T0 + 5 * 3600, 60, heat_kh=4, window_min=120, max_start_c=65)
                self.assertFalse(early["start"], "never earlier than window_min, not even by one interval")
                self.assertTrue(f(T0 + 3 * 3600, 25, 0, T0 + 5 * 3600, 60, heat_kh=4, window_min=120, max_start_c=65)["start"])
                self.assertEqual(f(T0, 30, 0, T0 + 3600, 46, heat_kh=1e300)["state"], "unavailable", "absurd values rejected")

    def test_window_never_starts_too_early(self):
        for name, f in BOTH:
            with self.subTest(name):
                p = f(T0, 25, 0, T0 + 5 * 3600, 60, heat_kh=4, window_min=120, max_start_c=65)   # would need > 8 h
                self.assertFalse(p["start"])
                self.assertTrue(p["at_risk"])
                self.assertEqual(p["planned_start_ts"], T0 + 3 * 3600)

    def test_latest_start_formula(self):
        # 30 °C -> 46 °C at 11 K/h, 1.5 K/h loss, 10 min delay (the tank cools during the delay too), target in 4 h:
        # x = (240 - 10*(1 + 1.5/11) - 16/11*60) / (1 + 1.5/11) = 124.4 min
        for name, f in BOTH:
            with self.subTest(name):
                p = f(T0, 30, 0, T0 + 240 * 60, 46)
                self.assertAlmostEqual((p["latest_start_ts"] - T0) / 60, 124.4, delta=0.2)
                self.assertFalse(p["at_risk"])


class ClosedLoop(unittest.TestCase):
    """The plan must reach the target in a simulated tank, without starting much earlier than needed."""

    def test_reaches_target_across_cases(self):
        for name, f in BOTH:
            for temp, target_min, target_c, cfg in [
                (30, 240, 46, {}),
                (28, 120, 46, {}),
                (40, 600, 48, {"loss_kh": 2.5}),
                (35, 300, 50, {"heat_kh": 6, "start_delay_min": 5, "window_min": 300}),
                (25, 480, 55, {"heat_kh": 8, "finish_margin_min": 15, "window_min": 480, "real_setpoint": 58}),
                (30, 240, 46, {"finish_margin_min": 30, "real_setpoint": 50}),
                (45.5, 30, 46, {}),
            ]:
                with self.subTest(name=name, temp=temp, target_c=target_c, cfg=cfg):
                    end, started, finished = simulate(f, temp, target_min, target_c, **cfg)
                    margin = cfg.get("finish_margin_min", 0)
                    self.assertGreaterEqual(end, target_c - 0.1, "target temperature at the target time")
                    if margin:
                        self.assertGreaterEqual(TRACE[target_min - margin - 1], target_c - 0.1, "already ready at target - margin")
                    else:
                        self.assertIsNotNone(finished)
                        self.assertLessEqual(target_min - finished, 5, "finished far too early (wasted standby)")

    def test_defrost_reserve_is_needed_in_the_cold(self):
        # Morning target, -2 °C outside, the real heat pump loses 20 min to defrosting.
        for name, f in BOTH:
            with self.subTest(name):
                without, _, _ = simulate(f, 28, 180, 46, outdoor_c=-2, real_defrost_min=20)
                with_reserve, _, _ = simulate(f, 28, 180, 46, outdoor_c=-2, real_defrost_min=20, defrost_reserve_min=25)
                mild, s_mild, _ = simulate(f, 28, 180, 46, outdoor_c=12, defrost_reserve_min=25)
                self.assertLess(without, 46 - 1, "without reserve the target is missed (shows the reserve matters)")
                self.assertGreaterEqual(with_reserve, 46 - 0.1)
                _, s_cold, _ = simulate(f, 28, 180, 46, outdoor_c=-2, defrost_reserve_min=25)
                self.assertEqual(s_cold, s_mild - 25, "reserve moves the start by exactly 25 min, only below defrost_below_c")
                self.assertGreaterEqual(mild, 46 - 0.1)

    def test_run_limit_and_pause(self):
        # Heat pump stops after 60 min and pauses 35 min (common for DHW one-shot runs).
        for name, f in BOTH:
            with self.subTest(name):
                naive, _, _ = simulate(f, 25, 400, 50, heat_kh=8, real_max_run=60, real_pause=35, window_min=400)
                aware, _, _ = simulate(f, 25, 400, 50, heat_kh=8, real_max_run=60, real_pause=35,
                                       max_run_min=60, pause_min=35, window_min=400)
                self.assertLess(naive, 50 - 1, "ignoring the run limit misses the target")
                self.assertGreaterEqual(aware, 50 - 0.1)

    def test_pause_needed_because_of_idle_cooling(self):
        # Codex review 28.12.: the charge alone fits one run (28.8 min < 30), but the tank cools during the
        # 10 min start delay, so 30.8 heating minutes are needed and the run limit forces a pause.
        cfg = dict(heat_kh=10, loss_kh=2, start_delay_min=10, max_run_min=30, pause_min=15)
        for name, f in BOTH:
            with self.subTest(name):
                p = f(T0, 40, 0, T0 + 41 * 60, 44.8, **cfg)
                self.assertTrue(p["at_risk"], "a pause is unavoidable, 41 min are not enough")
                end, _, _ = simulate(f, 40, 70, 44.8, real_max_run=30, real_pause=15, **cfg)
                self.assertGreaterEqual(end, 44.8 - 0.1, "with enough time the pause is planned in")

    def test_late_start_misses(self):
        # Tightness: the same plan started 20 minutes late misses the target, so the plan is not padded.
        for name, f in BOTH:
            with self.subTest(name):
                _, started, _ = simulate(f, 30, 240, 46)
                late, _, _ = simulate(f, 30, 240, 46, start_offset_min=started + 20)
                self.assertLess(late, 46 - 0.5)


if __name__ == "__main__":
    unittest.main()
