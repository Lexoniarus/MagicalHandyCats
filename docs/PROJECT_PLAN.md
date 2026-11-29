# MagicalHandyCats Projektplan

Stand: 29. November 2026. Verbindlich sind die getroffenen Produktentscheidungen;
die Umsetzungsschritte beschreiben geplante Arbeit. Bisher ist nur die
Einrichtung der Ordner, des Repositorys und dieser Dokumentation beauftragt.

## Produkt und Eigenständigkeit

MagicalHandyCats wird ein eigenständiges Produkt mit eigenen Releases und
Spielständen. Ausgewählte Regeln und Infrastruktur von Aiko werden übernommen;
eine spätere fachliche Abweichung des Cores ist ausdrücklich möglich.
Eine gemeinsam gepflegte Core-Bibliothek ist für den Start nicht vorgesehen.

Die Katze soll frech und süß wirken. Die Dialoge werden vollständig überarbeitet.
Gegenstände und Verhalten richten sich nach dem Katzenkonzept und den tatsächlich
verfügbaren Animationen. Weitere Persönlichkeitsmerkmale und konkrete
Verhaltensregeln sind noch offen. Die Entscheidung über gesprochene Sprache,
Tierlaute oder ausschließlich visuelle Rückmeldungen bleibt ebenfalls offen.

## Festes Hochkantzimmer

Der komplette Raum bleibt auf dem Handy sichtbar. Es gibt kein Links-rechts-
oder Hoch-runter-Scrollen und keine schwenkbare oder der Katze folgende Kamera.
Die Katze bewegt sich innerhalb des festen Raumausschnitts.

Die vorhandenen Hintergründe mit 180 × 320 Pixeln bilden eine geeignete Grundlage.
Der Raum wird proportional vollständig eingepasst. Unterschiedliche
Bildschirmformate dürfen den Raum weder abschneiden noch verzerren. Zusätzliche
Fläche kann Bedienung oder Randgestaltung aufnehmen. Sichere Bildschirmränder
und wechselnde Browserleisten gehören zur späteren Layoutprüfung.

Bedienelemente, Textanzeigen und Menüs müssen in die sichtbare Fläche passen.
Größere Auswahlen erhalten Seiten oder Kategorien statt Scrollflächen.
Lange Dialoge benötigen passende Textseiten und lesbare Schrift.

Die begehbare Bodenfläche wird getrennt von der Hintergrundgrafik beschrieben.
Möbel und nutzbare Gegenstände erhalten Positionen, Bodenanker, Hindernisse und
Interaktionspunkte. Spritegröße und Berührungsfläche werden unabhängig geplant.
Ein großer Kratzbaum im Bild bedeutet noch keine freigegebene Klettermechanik.

## Technische Ausgangsbasis

Quelle ist Aikos 2D-PWA auf `feature/shared-room-pwa`, festgehalten bei
`172309c77f2d71f99970aade8c47f2c345a8bb1e`.

Diese Branch enthält bereits portable Python-Abläufe und eine Browser-Anbindung.
Die Grundlagen für Zustand, Pflege, Zeit, Beziehung, Objektgedächtnis,
Speicherung und PWA-Pakete sollen weiterverwendet werden.
Die [technische Übernahmeplanung](REUSE_PLAN.md) grenzt verbleibende
Aiko- und Raumannahmen ab.

Die spätere Übernahme hält Quelle, übernommene Pfade und Änderungen fest.
Quellübernahme, Paketumbenennung und fachliche Änderungen bekommen getrennte,
nachvollziehbare Commits. Neuere Änderungen aus dem 3D-Zweig werden nur einzeln
nach fachlicher Prüfung übernommen.

## Arbeitsverzeichnis

```text
E:\MagicalHandyCats\
├── MagicalHandyCats\
│   ├── .git\
│   ├── AGENTS.md
│   ├── README.md
│   └── docs\
│       ├── PROJECT_PLAN.md
│       ├── ASSET_INVENTORY.md
│       └── REUSE_PLAN.md
├── lokale-daten\
└── builds\
```

Das innere Verzeichnis ist das Git-Repository. `lokale-daten` dient privaten
Quellen, Sichtungen und Prüfmaterial; `builds` dient späteren Testpaketen.
Die gekauften Originale bleiben unter `D:\Dropbox\Cat Assets`.
Zusätzliche Worktrees können bei Bedarf neben dem inneren Repository liegen.

## Geplante Umsetzung

### Phase 1 Figuren und Handlungen abstimmen

- Eine Katzenfamilie auswählen und ihre benötigten Farbvarianten prüfen.
- Gewünschte Handlungen mit vorhandenen Clips abgleichen.
- Aktionen, Rückmeldungen, Gegenstände und erste Dialogrichtung festlegen.
- Pro Aktion vorhandene Grafik, erforderlichen Ablauf und Lücken benennen.
- Für das erste Zimmer eine geeignete Hintergrund- und Möbelauswahl treffen.

Ergebnis ist ein abgestimmter Funktionsumfang. Vorhandene Assets allein
entscheiden nicht über neue Bedürfnisse, Währungen oder Spielmechaniken.

### Phase 2 Geeignete Grundlage übernehmen

- Benötigte Python-Regeln, Browser-Anbindung und relevante Tests übernehmen.
- Die Quellherkunft und anwendbare Hinweise erhalten.
- Aiko-spezifische Inhalte und optionale Zusatzfunktionen von gemeinsam
  nutzbaren Regeln trennen.
- Modulnamen, Imports, Paket- und App-Kennungen gezielt umstellen.
- Eigene Speicher-, Cache-, Worker-Lock- und Update-Kennungen festlegen.
- Übernommene Regeln und gespeicherte Zustände mit isolierten Tests prüfen.

Ergebnis ist eine eigenständige technische Grundlage ohne Zugriff auf Aikos
persönliche Spielstände und ohne Verbindung zum Aiko-Updatekanal.

### Phase 3 Einen vollständigen Ablauf integrieren

- Das komplette feste Hochkantzimmer darstellen.
- Eine Katze und ihre abgestimmten Basisanimationen integrieren.
- Einen geeigneten Gegenstand und eine Pflegeaktion anbinden.
- Eingabe, Zustandsänderung, Aktionsereignis und sichtbare Rückmeldung verbinden.
- Speichern, Schließen und Wiederöffnen mit demselben Zustand prüfen.

Die Auswahl des ersten Gegenstands und der Pflegeaktion erfolgt in Phase 1.
Die Beschreibung legt noch keine konkrete Fütterungs- oder Sprachregel fest.

### Phase 4 Verhalten und Inhalte erweitern

- Katzenbezogene Bedürfnisse, Reaktionen und Tagesabläufe abstimmen.
- Dialoge neu schreiben und an echte Zustände und Ereignisse binden.
- Gegenstandsnutzung, Wünsche und Erinnerungen passend ausbauen.
- Weitere Möbel und Animationen integrieren.
- Gewünschte Spiele und Audiofunktionen einzeln entscheiden und ergänzen.

### Phase 5 Handy und PWA prüfen

- Verschiedene Hochkantformate, sichere Ränder und sichtbare Browserleisten prüfen.
- Vollständige Sichtbarkeit ohne horizontales oder vertikales Scrollen prüfen.
- Berührungsflächen, Dialogseiten und Menüseiten prüfen.
- Wiederöffnen, Offline-Betrieb und konsistente Spielstände prüfen.
- Eigenständige Paketprüfung und Update-Aktivierung prüfen.
- Tatsächliche Handy-, visuelle und gegebenenfalls Audio-Abnahme durchführen.

## Fachliche Grenzen für die Übernahme

Darstellung darf Bedürfnisse, Zeitfortschritt, Verbrauch oder Belohnungen nicht
ein zweites Mal berechnen. Die Simulation besitzt den fachlichen Zustand.
Die Oberfläche sendet Aktionen und stellt bestätigte Zustände dar.

Ein sichtbarer Clip ist nicht automatisch eine abgeschlossene Pflegehandlung.
Fachliche Ereignisse müssen zur Handlung passen. Insbesondere darf Aikos
Handübergabe nicht unverändert als Katzenfütterung weiterlaufen.

Katzen bekommen keine pauschale menschliche Nachtruhe aus dem bisherigen
Room-Profil. Schlaf, Nickerchen und Routine werden später fachlich festgelegt.

## Offene Entscheidungen

| Thema | Aktueller Stand |
|---|---|
| Katzenfamilie | Classical mit überwiegend 32-Pixel-Zellen oder Retro mit überwiegend 64-Pixel-Zellen |
| Farbvarianten | Auswahl und gleicher Aktionsumfang noch zu prüfen |
| Grundverhalten | Frech und süß; konkrete Reaktionen werden später definiert |
| Dialoge | Vollständige Überarbeitung; Textumfang und Ausdrucksform offen |
| Audio | Keine Audiodateien in den vorhandenen Paketen; Einsatz offen |
| Pflege und Routine | Vorhandene Regelmechanik nutzen, katzenbezogene Details abstimmen |
| Gegenstände | Auswahl und Nutzung an vorhandene Grafiken und Handlungen anpassen |
| Spiele | Regeln teilweise nutzbar; Produktauswahl offen |
| Einrichtung | Erste Ausstattung und spätere Veränderbarkeit offen |
| Veröffentlichung | Eigene App und Releases; Hosting und Zieladresse später festlegen |

## Abnahmekriterien

- Das gesamte Zimmer und die Hauptaktionen bleiben ohne Scrollen erreichbar.
- Größenverhältnisse, Bodenanker, Berührungspunkte und Zeichenreihenfolge stimmen.
- Nur abgestimmte, tatsächlich unterstützte Handlungen werden angeboten.
- Fachliche Wirkungen erfolgen genau einmal und bleiben nach Wiederöffnen erhalten.
- Dialoge entsprechen dem neuen Charakter und dem tatsächlichen Zustand.
- App, Speicher und Updates sind unabhängig von Aiko.
- Automatisierte Prüfungen und tatsächliche Geräteabnahme werden getrennt erfasst.

Die Asset-Sichtung ist eine statische Bild- und Dateiprüfung. Eine Abnahme
abgespielter Animationen oder einer laufenden Katzenanwendung steht noch aus.
