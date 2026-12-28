"""Acceptance test on a real, fresh Home Assistant instance (no network, no HTTP server).

Usage: <python of a venv with homeassistant installed> tests/ha_live_test.py
It builds a throw-away config with three copies of the package (normal, cold tank close to the
target, missing sensor), starts Home Assistant, stops it after the planner has run and reads the
entity states from Home Assistant's own restore file. Exit code 0 = all checks passed.
"""
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference"))
import planner  # noqa: E402

PKG = (ROOT / "packages" / "dhw_planner.yaml").read_text()


def variant(suffix, tank, targets, extra=""):
    s = PKG.replace("sensor.dhw_tank_temperature", tank)
    s = re.sub(r"      dhw_targets:\n(        - .*\n)+", (lambda m: "      dhw_targets:" + (" []\n" if targets == "[]" else "\n" + targets)), s)
    s = s.replace("&dhw_tank_sensor", f"&dhw_tank_sensor_{suffix}").replace("*dhw_tank_sensor", f"*dhw_tank_sensor_{suffix}")
    s = s.replace("unique_id: dhw_target_planner", f"unique_id: dhw_target_planner_{suffix}")
    s = re.sub(r"- name: DHW planner(.*)", rf"- name: DHW planner{{}}\1 {suffix}".replace("{}", ""), s)
    return s + extra


def main():
    tz = "Europe/Berlin"
    work = pathlib.Path(tempfile.mkdtemp(prefix="dhw-ha-"))   # honours TMPDIR
    try:
        (work / "packages").mkdir()
        shutil.copytree(ROOT / "custom_templates", work / "custom_templates")
        now = dt.datetime.now(dt.timezone.utc).astimezone(__import__("zoneinfo").ZoneInfo(tz))
        far = (now + dt.timedelta(hours=4)).replace(second=0, microsecond=0)
        near = (now + dt.timedelta(minutes=40)).replace(second=0, microsecond=0)
        (work / "configuration.yaml").write_text(f"""
homeassistant:
  name: dhw test
  time_zone: {tz}
  latitude: 52.0
  longitude: 10.0
  elevation: 0
  unit_system: metric
  country: DE
  packages: !include_dir_named packages
http:
  server_host: 127.0.0.1
  server_port: 18123
logger:
  default: warning
  logs:
    homeassistant.bootstrap: info
input_number:
  test_tank_a: {{min: 0, max: 99, step: 0.1, initial: 30}}
  test_tank_b: {{min: 0, max: 99, step: 0.1, initial: 30}}
  test_tank_c: {{min: 0, max: 99, step: 0.1, initial: 47}}
  test_tank_f: {{min: 0, max: 200, step: 0.1, initial: 104}}
  test_out_f: {{min: -40, max: 120, step: 0.1, initial: 23}}
template:
  - sensor:
      - name: test tank a
        unit_of_measurement: "°C"
        state: "{{{{ states('input_number.test_tank_a') }}}}"
      - name: test tank b
        unit_of_measurement: "°C"
        state: "{{{{ states('input_number.test_tank_b') }}}}"
      - name: test tank c
        unit_of_measurement: "°C"
        state: "{{{{ states('input_number.test_tank_c') }}}}"
      - name: test tank f
        unit_of_measurement: "°F"
        state: "{{{{ states('input_number.test_tank_f') }}}}"
      - name: test out f
        unit_of_measurement: "°F"
        state: "{{{{ states('input_number.test_out_f') }}}}"
""")
        (work / "packages" / "dhw_a.yaml").write_text(variant("a", "sensor.test_tank_a", f'        - {{ time: "{far:%H:%M}", temp: 46 }}\n'))
        (work / "packages" / "dhw_b.yaml").write_text(variant("b", "sensor.test_tank_b", f'        - {{ time: "{near:%H:%M}", temp: 46 }}\n'))
        (work / "packages" / "dhw_c.yaml").write_text(variant("c", "sensor.does_not_exist", f'        - {{ time: "{far:%H:%M}", temp: 46 }}\n'))
        t1 = (now + dt.timedelta(minutes=50)).replace(second=0, microsecond=0)
        t2 = (now + dt.timedelta(minutes=70)).replace(second=0, microsecond=0)
        (work / "packages" / "dhw_f.yaml").write_text(variant("f", "sensor.test_tank_c",
            f'        - {{ time: "{t1:%H:%M}", temp: 45 }}\n        - {{ time: "{t2:%H:%M}", temp: 52 }}\n'))
        vg = variant("g", "sensor.test_tank_f", f'        - {{ time: "{far:%H:%M}", temp: 46 }}\n')
        vg = vg.replace('dhw_outdoor_sensor: ""', "dhw_outdoor_sensor: sensor.test_out_f").replace("defrost_reserve_min: 0 ", "defrost_reserve_min: 25 ")
        (work / "packages" / "dhw_g.yaml").write_text(vg)
        (work / "packages" / "dhw_d.yaml").write_text(variant("d", "sensor.test_tank_a", "[]"))
        (work / "packages" / "dhw_e.yaml").write_text(variant("e", "sensor.test_tank_a", f'        - {{ time: "{far:%H:%M}", temp: 46, days: [] }}\n'))

        hass = [sys.executable, "-m", "homeassistant", "-c", str(work), "--skip-pip"]
        chk = subprocess.run([sys.executable, "-m", "homeassistant", "--script", "check_config", "-c", str(work)],
                             capture_output=True, text=True, timeout=300)
        print("check_config rc", chk.returncode)
        if chk.returncode != 0:
            print(chk.stdout[-3000:], chk.stderr[-2000:])
            return 1
        p = subprocess.Popen(hass, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log = work / "home-assistant.log"
        deadline = time.time() + 240
        while time.time() < deadline:
            time.sleep(3)
            if log.exists() and "Home Assistant initialized" in log.read_text(errors="replace"):
                break
            if p.poll() is not None:
                break
        time.sleep(75)   # at least one minute trigger after start
        p.send_signal(signal.SIGTERM)
        p.wait(timeout=120)
        text = log.read_text(errors="replace") if log.exists() else ""
        restore = work / ".storage" / "core.restore_state"
        if not restore.exists():
            print("no restore_state; log tail:\n", text[-4000:])
            return 1
        st = {d["state"]["entity_id"]: d["state"] for d in json.loads(restore.read_text())["data"]}
        fails = []

        def check(ok, msg):
            print(("ok   " if ok else "FAIL ") + msg)
            ok or fails.append(msg)

        a, b, c = (st.get(f"sensor.dhw_planner_{x}") for x in "abc")
        check(a is not None and a["state"] == "wait", f"A: tank 30 °C, 46 °C in 4 h → wait ({a and a['state']})")
        if a:
            ref = planner.plan(time.time(), 30.0, 0, far.timestamp(), 46)
            got = dt.datetime.fromisoformat(a["attributes"]["planned_start"]).timestamp()
            check(abs(got - ref["planned_start_ts"]) <= 120, f"A: planned start matches reference ({a['attributes']['planned_start']})")
            check(a["attributes"]["version"] == planner.VERSION, "A: version attribute")
        check(b is not None and b["state"] == "start", f"B: 46 °C in 40 min from 30 °C → start ({b and b['state']})")
        check(b is not None and str(b["attributes"].get("at_risk")) in ("True", "true"), "B: flagged at_risk")
        check(st.get("binary_sensor.dhw_planner_start_recommended_b", {}).get("state") == "on", "B: binary sensor on")
        check(st.get("binary_sensor.dhw_planner_start_recommended_a", {}).get("state") == "off", "A: binary sensor off")
        check(c is not None and c["state"] == "unavailable" and c["attributes"]["reason"] == "tank temperature unavailable",
              f"C: missing sensor → unavailable ({c and c['state']})")
        check(st.get("binary_sensor.dhw_planner_start_recommended_c", {}).get("state") == "off", "C: never recommends a start")
        fp = st.get("sensor.dhw_planner_f")
        check(fp is not None and fp["state"] in ("wait", "start") and str(fp["attributes"].get("target_c")) in ("52", "52.0"),
              f"F: 47 °C, 45 °C soon and 52 °C 20 min later → plans for 52 °C ({fp and fp['state']}, {fp and fp['attributes'].get('target_c')})")
        g = st.get("sensor.dhw_planner_g")
        pg = float(g["attributes"]["predicted_c"]) if g and g["attributes"].get("predicted_c") not in (None, "None") else None
        # No device_class on the °F test sensors, so Home Assistant does not convert them: the package must.
        ref_g = planner.plan(time.time(), 40.0, 0, far.timestamp(), 46, outdoor_c=-5.0, defrost_reserve_min=25)
        check(g is not None and g["state"] == "wait" and pg is not None and abs(pg - ref_g["predicted_c"]) < 0.3,
              f"G: 104 °F tank is read as 40 °C (predicted {pg}, reference {ref_g['predicted_c']})")
        if g:
            got_g = dt.datetime.fromisoformat(g["attributes"]["planned_start"]).timestamp()
            check(abs(got_g - ref_g["planned_start_ts"]) <= 120,
                  "G: 23 °F outdoor is read as -5 °C, so the 25 min defrost reserve applies")
        for x, what in (("d", "empty target list"), ("e", "all weekdays excluded")):
            e = st.get(f"sensor.dhw_planner_{x}")
            check(e is not None and e["state"] == "unavailable" and e["attributes"]["reason"] == "no upcoming target",
                  f"{x.upper()}: {what} → unavailable, no upcoming target ({e and e['state']})")
        errs = [z for z in text.splitlines() if (" ERROR " in z or "TemplateError" in z) and ("template" in z.lower() or "dhw" in z.lower())]
        check("recovery mode" not in text.lower(), "Home Assistant did not start in recovery mode")
        check(not errs, "no template errors in the log" + ("" if not errs else ":\n  " + "\n  ".join(errs[:5])))
        print(f"\n{len(fails)} failed")
        return 1 if fails else 0
    finally:
        if os.environ.get("DHW_KEEP") != "1":
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
