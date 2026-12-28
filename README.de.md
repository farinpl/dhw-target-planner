# dhw-target-planner

[![CI](https://github.com/farinpl/dhw-target-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/farinpl/dhw-target-planner/actions/workflows/ci.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-blue.svg)](LICENSE)

**Warmwasser fertig zur gewünschten Uhrzeit – nicht irgendwann bei Überschuss.**
Ein Home-Assistant-Paket, das ausrechnet, *wann* die Warmwasserladung starten muss, damit der Speicher zu einer
Zielzeit eine Zieltemperatur hat (z. B. 46 °C um 06:00 an Arbeitstagen). Es berücksichtigt Abkühlung, Aufheizrate,
Anlaufzeit, Abtauen bei Kälte und Wärmepumpen, die zwischen Läufen pausieren.

> v0.1 **beobachtet nur**: Es empfiehlt einen Start und begründet ihn. Es schaltet nichts.

[English](README.md)

## Warum?
Übliche Automationen schalten nach Schwellwert („Überschuss > 2 kW“, „Speicher < 40 °C“) und heizen damit zu früh
(Verlust im Stillstand) oder zu spät (kalte Dusche). Der Planer rechnet von der Zielzeit rückwärts:
```
spätester Start = Ziel − Anlaufzeit − Ladezeit − Abtau-Reserve − Pausen   (jede Minute Warten oder Stillstand kühlt mit ab)
```
Er plant jede Minute mit der aktuellen Speichertemperatur neu; eine Dusche dazwischen verschiebt einfach den Start.
Geplant werden alle Ziele der nächsten 24 Stunden, das dringendste gewinnt – ein gedecktes Ziel um 06:00 verdeckt kein
höheres um 06:15.
Nutzbar für jeden Speicher mit Temperaturfühler, dessen Ladung sich starten lässt (Wärmepumpe, Gas, Heizstab), solange
das Aufheizen annähernd linear verläuft. Die Modellwerte stellt ihr ein; die Standardwerte sind nur ein Startpunkt.

## Entitäten
| Entität | Bedeutung |
|---|---|
| `sensor.dhw_planner` | `wait`, `start`, `charging`, `sufficient` oder `unavailable`; Attribute `reason`, `target`, `target_c`, `predicted_c` (ohne Heizen), `need_min`, `latest_start`, `planned_start`, `at_risk`, `version` |
| `binary_sensor.dhw_planner_start_recommended` | `on`, wenn jetzt gestartet werden sollte |
| `sensor.dhw_planner_planned_start` | geplanter Start als Zeitstempel |

`at_risk` heißt: Das Ziel ist rechtzeitig nicht erreichbar. Der Planer empfiehlt dann den frühestmöglichen Start.

## Installation
Getestet mit Home Assistant **2026.12.3** (nutzt `triggers:`-Syntax ab 2024.10, `last_reported` ab 2024.3).
1. `custom_templates/dhw_planner.jinja` nach `<config>/custom_templates/` kopieren.
2. `packages/dhw_planner.yaml` nach `<config>/packages/` kopieren und Pakete aktivieren (Zeile im vorhandenen
   `homeassistant:`-Block ergänzen): `packages: !include_dir_named packages`
3. Nur den Block **CONFIGURATION** oben im Paket anpassen.
4. Konfiguration prüfen und Home Assistant neu starten.

## Einstellungen
| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `dhw_tank_sensor` | – | Speichertemperatur in °C oder °F (wird umgerechnet; alle anderen Werte °C) (Pflicht; nur die Entität hinter `&dhw_tank_sensor` ändern) |
| `dhw_outdoor_sensor` | `""` | Außentemperatur für die Abtau-Reserve (optional) |
| `dhw_charging_entity` | `""` | Entität, die beim Laden `on` ist (optional) |
| `dhw_targets` | 06:00/07:30/18:00 | Liste `{time, temp, days}`, `days` optional (`mon` … `sun`); Ortszeit. Zeitumstellung: eine fehlende Uhrzeit rückt vor (02:30 → 03:30), eine doppelte gilt beim ersten Mal |
| `heat_kh` | 11 | Aufheizrate beim Laden, K/h |
| `loss_kh` | 1,5 | Abkühlung im Stillstand, K/h |
| `start_delay_min` | 10 | Minuten bis der Speicher nach dem Start warm wird |
| `defrost_reserve_min` / `defrost_below_c` | 0 / 7 | Zusatzminuten unter dieser Außentemperatur |
| `max_run_min` / `pause_min` | 0 / 0 | Laufzeitgrenze und Pause (0 = keine) |
| `window_min` | 180 | nie früher als so viele Minuten vor dem Ziel starten |
| `finish_margin_min` | 0 | so viele Minuten vor dem Ziel fertig sein und zur Zielzeit trotzdem die Zieltemperatur haben (Plan zielt auf Ziel + `loss_kh` × Puffer; der Sollwert der Wärmepumpe muss das zulassen) |
| `max_start_c` | 55 | ab dieser Temperatur nie einen Start empfehlen |
| `ambient_c` | 20 | darunter kühlt der Speicher nicht ab |
| `max_age_min` | 60 | ältere Messwerte nicht verwenden (nutzt `last_reported`; Fühler, die nur Änderungen senden, müssen sich so oft ändern – sonst erhöhen oder 0) |

## Eigene Werte messen
- **heat_kh**: aus einer Ladung `(Ende °C − Start °C) / Stunden aktives Heizen`
- **loss_kh**: nächtlicher Abfall ohne Zapfung `(Abend °C − Morgen °C) / Stunden`
- **start_delay_min**: Minuten vom Start bis zum ersten steigenden Messwert
- **defrost_reserve_min**: wie viel länger eine Ladung an einem kalten Morgen dauerte
Vorsichtig beginnen (niedrigere `heat_kh`, höhere `loss_kh`) und nach einer Woche nachschärfen.

## Empfehlung nutzen
Das Paket schaltet nichts. Die Empfehlung nur zum **Starten einer Einmalladung** verwenden und die Wärmepumpe auf ihren
eigenen Sollwert fertig laden lassen. Nicht ausschalten, wenn die Empfehlung erlischt: Während der Ladung kann der Plan
auf `wait` zurückgehen (der Speicher ist wärmer), Ein/Aus danach würde die Wärmepumpe takten lassen.
Beispiel: [examples/start_heat_pump.yaml](examples/start_heat_pump.yaml).

## Sicherheit und Grenzen
- Kein Schalten, keine Dienstaufrufe, kein Netz, kein gespeicherter Zustand. Fehlende oder alte Messwerte → `unavailable`, nie `start`.
- Lineares Modell; Zapfungen nach der Planung kennt es nicht, es plant aber jede Minute neu.
- Datenschutz: Die Zustände landen wie alle Entitäten im Verlauf (Recorder) und zeigen, wann ihr Warmwasser nutzt.
  Wer das nicht möchte, schließt die drei Entitäten im Recorder aus.

Beispiel-Automation, Dashboard-Karte, FAQ und Entwicklung: siehe [README.md](README.md). Lizenz MIT.
