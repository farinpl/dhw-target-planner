# dhw-target-planner

**Warmwasser fertig zur gewünschten Uhrzeit – nicht irgendwann bei Überschuss.**
Ein Home-Assistant-Paket, das ausrechnet, *wann* die Warmwasserladung starten muss, damit der Speicher zu einer
Zielzeit eine Zieltemperatur hat (z. B. 46 °C um 06:00 an Arbeitstagen). Es berücksichtigt Abkühlung, Aufheizrate,
Anlaufzeit, Abtauen bei Kälte und Wärmepumpen, die zwischen Läufen pausieren.

> v0.1 **beobachtet nur**: Es empfiehlt einen Start und begründet ihn. Es schaltet nichts.

## Warum?
Übliche Automationen schalten nach Schwellwert („Überschuss > 2 kW“, „Speicher < 40 °C“) und heizen damit zu früh
(Verlust im Stillstand) oder zu spät (kalte Dusche). Der Planer rechnet von der Zielzeit rückwärts und plant jede
Minute neu.

## Installation
Home Assistant **ab 2024.10** (getestet mit 2026.12.3).
1. `custom_templates/dhw_planner.jinja` nach `<config>/custom_templates/` kopieren.
2. `packages/dhw_planner.yaml` nach `<config>/packages/` kopieren und Pakete aktivieren:
   `homeassistant: packages: !include_dir_named packages`
3. Nur den Block **CONFIGURATION** oben im Paket anpassen (Speicherfühler, Zielzeiten, Modellwerte).
4. Konfiguration prüfen und Home Assistant neu starten.

## Entitäten
- `sensor.dhw_planner`: `wait`, `start`, `charging`, `sufficient` oder `unavailable`, Begründung in `reason`
- `binary_sensor.dhw_planner_start_recommended`: `on`, wenn jetzt gestartet werden sollte
- `sensor.dhw_planner_planned_start`: geplanter Start (Zeitstempel)

## Eigene Werte messen
- **heat_kh**: aus einer Ladung `(Ende °C − Start °C) / Stunden aktives Heizen`
- **loss_kh**: nächtlicher Abfall ohne Zapfung `(Abend °C − Morgen °C) / Stunden`
- **start_delay_min**: Minuten vom Start bis zum ersten steigenden Messwert
- **defrost_reserve_min**: wie viel länger eine Ladung an einem kalten Morgen dauerte

Alle Einstellungen und Einzelheiten: [README.md](README.md) (Englisch). Lizenz MIT.
