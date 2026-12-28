# dhw-target-planner

[![CI](https://github.com/farinpl/dhw-target-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/farinpl/dhw-target-planner/actions/workflows/ci.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-blue.svg)](LICENSE)

[English](README.md) · Deutsch

**Warmwasser fertig, wenn ihr es braucht – so spät wie möglich geheizt, nicht Stunden zu früh.**

> Ihr habt einen Warmwasserspeicher mit Temperaturfühler? Sagt Home Assistant, wann ihr wie warmes Wasser braucht.
> Dieses Paket schätzt, wann das Heizen starten sollte. Am besten passt es zu Wärmepumpen und Heizstäben.
> Es schaltet die Heizung nicht selbst ein oder aus.

## Das Problem
Wird euer Warmwasserspeicher von einer Wärmepumpe oder einem Heizstab geheizt, gibt es meist nur zwei Wege:
- **Fester Zeitplan oder einfache Regel** („um 03:00 heizen“, „heizen unter 40 °C“). Dann ist der Speicher oft Stunden
  vor dem Duschen heiß und verliert in der Wartezeit Wärme. An einem kalten Morgen ist derselbe Zeitplan zu spät.
- **Jeden Tag von Hand starten.**

Eigentlich wollt ihr: *„Um 6:00 an Werktagen sollen 46 °C da sein – heize gerade rechtzeitig.“* Genau das macht dieses Projekt.

## Was es macht
Ein kleines [Home-Assistant](https://www.home-assistant.io/)-*Package* (eine YAML-Datei und eine Template-Datei, keine
zusätzliche Software, nichts aus dem Add-on-Store). Jede Minute schaut es auf Speichertemperatur und Zielzeiten und nennt den
**spätesten Zeitpunkt zum Losheizen**, damit das Ziel noch erreicht wird. Es berücksichtigt, dass
- der Speicher beim Warten abkühlt,
- das Heizen eine Anlaufzeit braucht,
- Wärmepumpen bei Kälte Zeit zum Abtauen brauchen,
- manche Wärmepumpen zwischen Läufen pausieren,
- es mehrere Ziele geben kann (Dusche morgens, Bad abends).

> **Version 0.1 empfiehlt nur.** Sie zeigt *wann* und *warum*, schaltet aber nie selbst. Erst ein paar Tage zuschauen,
> dann kann eine einfache Automation das Heizen starten (siehe [Beispiele](examples/)).

## Passt das zu mir?
Ihr braucht:
- Home Assistant mit **Temperaturfühler im Warmwasserspeicher** (°C oder °F),
- eine Möglichkeit, **das Heizen des Wassers zu starten** (Wärmepumpen-Integration, Relais für den Heizstab, Skript …) –
  nur, wenn die Empfehlung automatisch umgesetzt werden soll,
- feste Zeiten, zu denen ihr Warmwasser wollt.

Am besten passt es zu Wärmepumpen (Luft oder Sole) und Heizstäben mit Speicher. **Nicht** passend: Durchlauferhitzer,
Speicher ohne Fühler oder wenn nur PV-Überschuss genutzt werden soll, wann immer er anfällt (ein PV-Budget ist geplant).

*Begriffe: **DHW** = Warmwasser (Trinkwarmwasser). **K/h** = Grad pro Stunde. **Ladung** = ein Heizvorgang des Speichers.*

*Einheiten und Zeit: Speicher- und Außenfühler dürfen °C oder °F liefern (°F wird umgerechnet). Alle Einstellungen in °C,
Dezimalpunkt wie in YAML (`1.5`). Zeiten in Ortszeit, 24 Stunden (`"18:00"`); Wochentage immer `mon, tue, wed, thu, fri, sat, sun`.*

## Warum kein einfacher Schwellwert?
Schwellwert-Automationen („Überschuss > 2 kW“, „Speicher < 40 °C“) heizen zu früh (Wärmeverlust beim Warten) oder zu
spät (kalte Dusche). Der Planer rechnet von der Zielzeit rückwärts:
```
spätester Start = Ziel − Anlaufzeit − Ladezeit − Abtau-Reserve − Pausen   (jede Minute Warten oder Stillstand kühlt mit ab)
```
Er plant jede Minute mit der aktuellen Speichertemperatur neu; eine Dusche dazwischen verschiebt einfach den Start.
Geplant werden alle Ziele der nächsten 24 Stunden, das dringendste gewinnt – ein gedecktes Ziel um 06:00 verdeckt kein
höheres um 06:15.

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
| `loss_kh` | 1.5 | Abkühlung im Stillstand, K/h |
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

## Was ihr seht
Um 22:00, Speicher 46 °C, Ziel 46 °C um 06:00, Standardwerte (mit `reference/planner.py` gerechnet):
```yaml
entity_id: sensor.dhw_planner
state: wait
attributes:
  reason: start planned later
  predicted_c: 34.0        # Speichertemperatur zur Zielzeit ohne Heizen
  need_min: 67.6           # Minuten vom spätesten Start bis fertig
  planned_start: "2026-12-29T04:52:24+01:00"
  at_risk: false
```
Die Aktion im Beispiel (`script.my_dhw_one_time_charge`) durch das ersetzen, was eure Wärmepumpe anbietet.

Dashboard-Karte, FAQ, Roadmap und Entwicklung: siehe [README.md](README.md). Lizenz MIT.
