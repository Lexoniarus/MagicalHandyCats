# MagicalHandyCats Technische Übernahme

Geplante Quelle:
[Lexoniarus/aiko-desktop-pet bei 172309c7](https://github.com/Lexoniarus/aiko-desktop-pet/tree/172309c77f2d71f99970aade8c47f2c345a8bb1e),
Branch `feature/shared-room-pwa`.
Die unten genannten Pfade gehören zu diesem Ausgangsstand und existieren noch
nicht als Anwendungscode in MagicalHandyCats.

## Vorhandene Trennung

Die 2D-PWA ist bereits vom nativen Desktop getrennt.
`pet/`, `application/`, `world/` und `games/` enthalten die Regeln.
Portable Spielsequenzen, Wiedergabe und Datenprojektionen liegen in
`aiko_pet/frontend/`. Der Browser-Aufbau liegt in `aiko_pet/browser/`.
Die sichtbare TypeScript-Oberfläche liegt in `web/src/`.

Der Extraktionscommit `f3ea2add` hat portable Frontend-Bestandteile und
Kommunikationsschnittstellen geordnet. Die grundlegende Trennung muss daher
nicht neu entwickelt werden. Das Python-Paket `frontend/` ist dennoch mehr als
die sichtbare Oberfläche: Es koordiniert auch Regeln, Raum und Wiedergabe.

Der Browser lädt die Python-Sitzung über Pyodide in einem Worker.
`BrowserEndpoint` validiert Befehle und liefert abgelöste Zustandsabbilder.
Die Oberfläche berechnet keine zweite Pflege- oder Spielsimulation.

## Übernahme nach Verantwortlichkeit

| Bereich und bisherige Besitzer | Geplante Nutzung | Anpassung |
|---|---|---|
| PetState, needs, progression in pet/ | Zustands- und Pflegegrundlagen übernehmen | Parameter und katzenbezogene Bedeutung abstimmen |
| Beziehung, Moodlets, Wünsche und Gedächtnis | Regelmechanik weiterverwenden | Inhalte, Auslöser und Gegenstandsbezüge neu festlegen |
| application/ Zeit- und Sitzungskordination | Gemeinsame Zeit- und Transaktionsgrenzen erhalten | Nicht benötigte Aiko-Funktionen entfernen oder entkoppeln |
| games/ | Gewünschte Spielregeln wiederverwenden | Auswahl und passende Katzenpräsentation entscheiden |
| infrastructure/sqlite und Browser-Persistenz | Konsistente Speicherung und Wiederherstellung übernehmen | Eigene App-Daten und gezielte Schemaentwicklung |
| browser/bootstrap.py und endpoint.py | Aufbau und Transport als Grundlage übernehmen | Neue Kataloge und produktbezogene Sitzung zusammensetzen |
| frontend/playback.py und gemeinsame Spielsequenzen | Zeitsteuerung und Ereignisverarbeitung nutzen | Konkrete Aktionsnamen, Bilder und Abschlussbedingungen anpassen |
| frontend/room_session.py | Sitzung als Ausgangspunkt nutzen | Aiko-Kataloge, Routine, Inhalte und Aktionsauswahl umbauen |
| frontend/room_runtime.py und room_environment.py | Objektkoordination und Wahrnehmung prüfen | Neue Größen, Reichweiten, Anker und Gegenstandsnutzung |
| world/room_navigation.py | Algorithmen und Verträge prüfen | Radiale Routen passen nicht zum festen Handyzimmer; Raumwege ersetzen |
| web/src/bridge und platforms/browser | Worker, Installation, Offline-Pakete und Updates übernehmen | Eigene Identität, Speicherkennungen, Texte und Paketangebote |
| web/src/room und ui | Hilfreiche Komponenten einzeln prüfen | Feste Raumdarstellung, Katze und Bedienoberfläche neu aufbauen |
| scripts/build_room_package.py | Geprüftes Paketprinzip weiterverwenden | Aiko-Bildlisten und Katalogexport durch Katzenassets ersetzen |
| tests/ und web/tests/ | Relevante fachliche und technische Tests übernehmen | Geänderte Verträge prüfen; alte Raum- und Aiko-Annahmen ersetzen |

## Konkrete Anpassungsstellen

### Raum und Eingabe

`RoomCamera.ts` verarbeitet Schwenken, Nachführen und Spielausschnitte.
Diese Logik entfällt im festen Hochkantzimmer.
Die radiale Panorama-Projektion und die an ihr ausgerichteten Laufwege werden
durch eine passende Bodenfläche und Raumabbildung ersetzt.

`RoomUI.ts` und `ObjectDragController.ts` hängen im 2D-Stand direkt an
`RoomView`. Für die neue Darstellung werden die tatsächlich benötigten
Eingabe- und Ansichtsverträge festgelegt.

`load_room_layout()` erwartet vier benannte Wände und vorhandene
Kameraeigenschaften. Das spätere Raumformat beschreibt nur benötigte Geometrie,
Möbel, Anker und Interaktionsflächen. Es muss nicht die alte Rundumsicht
nachbilden.

### Charakter und Wiedergabe

`browser/bootstrap.py` lädt den Charakterkatalog und `make_aiko_mind()`.
Die Dialogquelle ist damit bereits von `PetMind` getrennt; sie wird durch
die neue Katzenquelle ersetzt.

`RoomLocomotion` enthält Aikos Schrittmaß, Schrittzeit und Blick-/Drehposen.
`RoomPlayback` und das Sitzungssnapshot erwarten vorhandene Ausdrucksclips,
Halteposen und teilweise konkrete Frames.
Diese Stellen werden über den abgestimmten Katzenkatalog verbunden.

Die Regelmechanik darf nicht von einer zufälligen Sprite-Zellnummer abhängen.
Animationen melden passende semantische Ereignisse. Eine fachliche Wirkung
bekommt einen verantwortlichen Besitzer und erfolgt genau einmal.

### Gegenstände und Routine

`RoomRuntime` enthält Übergabehöhen und Abläufe für Halten, Inspektion und
persönliche Übergaben. Katzenfütterung und Spielzeugbenutzung brauchen eigene
Abläufe. Objektidentität, Besitz und bestätigter Verbrauch bleiben fachliche
Zustände der Simulation.

`RoomRoutine` setzt im Ausgangsstand ein Schlafprofil von 23 bis 8 Uhr.
Dieses Profil wird nicht ungeprüft als Katzenroutine übernommen.
Nickerchen, Spielphasen und Pflegeentscheidungen werden später festgelegt.

### Eigene PWA und Spielstände

Die Mechanik für Paketprüfung, ausstehende Updates, sicheren Wechsel und
Offline-Start kann erhalten bleiben. Erforderlich sind eigene:

- Manifest-Identität, Name, Icons, Scope und Startadresse.
- Speicher-, Cache- und Writer-Lock-Kennungen.
- Speicherziele und Produktzuordnung gespeicherter Daten.
- Paketkennungen, Installationsmetadaten und Update-Adressen.
- Build- und Veröffentlichungsdefinitionen.

Eine neue Git-Branch oder ein neues Repository ist keine PWA-Veröffentlichung.
MagicalHandyCats wird nicht an Aikos vorhandenen Updatekanal angeschlossen.
Ein Import persönlicher Aiko-Spielstände ist nicht vorgesehen.

## Gezieltes Refactoring

Vorhandene neutrale Namen wie `PetState` und `CareController` können erhalten
bleiben. Produktnamen, Imports und falsch gewordene Begriffe werden anhand ihrer
Verantwortung angepasst. Eine bloße globale Textersetzung reicht nicht aus.

Die spätere Quellübernahme erfasst ihre Abhängigkeiten und zugehörigen Tests.
Attribution und anwendbare Lizenzhinweise werden erhalten.
Paketumbenennungen folgen in getrennten Schritten mit Import- und Typprüfung.
Neue Verhaltensregeln werden anschließend separat eingeführt.

## Prüfstrategie

- Fachliche Tests: Zeit, Bedürfnisse, Beziehung, Wünsche und Handlungseffekte.
- Speicherprüfungen: identischer Zustand nach Wiederöffnen, kein doppelter
  Verbrauch oder mehrfacher Abschluss.
- Schnittstellenprüfungen: gültige Befehle, abgelöste Snapshots und verlässliche
  Rückmeldung nach erfolgreicher Speicherung.
- Animationsprüfungen: Clips, Bodenanker, Ereignisse, Abbruch und Rückkehr in Ruhe.
- Layoutprüfungen: ganzes Zimmer, erreichbare Aktionen, Dialog- und Menüseiten,
  kein Scrollen in beiden Richtungen.
- PWA-Prüfungen: eigener Speicher, Offline-Start und sichere Update-Aktivierung.
- Tatsächliche Handy-, visuelle und gegebenenfalls Audio-Abnahme.

Ruff, striktes Mypy, Pyright und TypeScript-Prüfung werden beim Aufbau der
jeweiligen Codebereiche eingerichtet. Im aktuellen Planungsstand gibt es keine
Anwendung und keine ausführbare Testsuite.
