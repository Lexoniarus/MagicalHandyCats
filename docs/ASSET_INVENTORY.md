# MagicalHandyCats Asset Bestand

Stand: 29. November 2026. Quelle: `D:\Dropbox\Cat Assets`.
Die Originalpakete und entpackten Dateien wurden gelesen und unverändert belassen.

## Pakete und Umfang

Die Zählung schließt ZIP-Dateien, `__MACOSX`, `._*` und `.DS_Store` aus.

| Paket | Nutzdateien | PNG | GIF | Aseprite |
|---|---:|---:|---:|---:|
| CatPackPaid | 81 | 74 | 5 | 2 |
| CatUIPaid | 1 | 1 | 0 | 0 |
| PetMobileGameAsset | 407 | 407 | 0 | 0 |
| RetroCatsPaid | 94 | 86 | 5 | 3 |
| Gesamt | 583 | 568 | 10 | 5 |

475 Dateiinhalte sind anhand SHA-256 unterschiedlich. Die übrigen 108 Dateien
sind zusätzliche bytegleiche Kopien innerhalb oder zwischen Paketen.
`PetMobileGameAsset` enthält auch Hunde, Vögel und Kaninchen; seine 407 Dateien
sind daher kein reiner Katzenumfang.

Alle 583 entpackten Nutzdateien stimmen mit den entsprechenden Archiv-Einträgen
überein. Die geöffneten PNG- und GIF-Dateien ließen sich lesen. Diese Prüfung
bestätigt Dateikonsistenz, keine Laufzeit- oder Animationsabnahme.

## Hintergründe und Ausstattung

`PetMobileGameAsset/PetMobileGameAsset/Backgrounds` enthält:

- 20 klassische Hintergründe mit je 180 × 320 Pixeln.
- 5 weihnachtliche Hintergründe mit je 180 × 320 Pixeln.

Die Hintergründe zeigen ein festes Zimmer mit Wand und Boden. Sie bilden die
vorgesehene Grundlage für die vollständige Hochkantansicht.

Möbel, Kratzbäume, Betten, Näpfe, Pflanzen, Bälle, Mäuse und weiteres Zubehör
liegen in Einzeldateien oder Sammelbögen vor.
`Furnitures,Playgrounds,Toys.png` ist beispielsweise ein 1024 × 1184 Pixel großer
Sammelbogen. Dessen Bildausschnitte, Bodenanker und Interaktionspunkte müssen
für eine spätere Verwendung beschrieben werden.

Die ebenfalls enthaltenen schräg von oben dargestellten Beispielzimmer mit
512 × 512 Pixeln dienen als Quellenbeispiele. Sie legen nicht die neue
Raumdarstellung fest.

## Katzenfamilien

### Classical

Die einzelnen Grundanimationen verwenden überwiegend 32 × 32 Pixel große Zellen.
Beispiele aus `CatPackPaid/CatPackPaid/Sprites/Classical/Individual`:

| Datei | Bildgröße | Geometrisch mögliche Zellen |
|---|---|---:|
| Idle.png | 320 × 32 | 10 Zellen mit 32 × 32 |
| Eating.png | 480 × 32 | 15 Zellen mit 32 × 32 |
| Sleep.png | 128 × 32 | 4 Zellen mit 32 × 32 |
| Sleepy.png | 256 × 32 | 8 Zellen mit 32 × 32 |
| Box2.png | 384 × 32 | 12 Zellen mit 32 × 32 |

Die Zellenzahl ersetzt keine geprüfte Clipdefinition. Namen, Dauer, Wiederholung,
Bodenanker und fachliche Ereignisse müssen explizit zugeordnet werden.

Weitere Bögen enthalten Farbvarianten, Schleifen und Ergänzungen.
Die Farbvarianten Grey, OrangeCat und WhiteCat haben jeweils 512 × 640 Pixel.
Zusätzliche Update-Bögen haben andere Belegungen. Insbesondere ist
`3Aug2025Update.png` kein vollständig gefüllter Ersatz aller bisherigen Clips.
Eine Farbvariante garantiert daher noch keinen identischen vollständigen
Aktionsumfang.

### Retro

Die Einzelanimationen unter `RetroCatsPaid/RetroCatsPaid/Cats/Sprites`
verwenden überwiegend 64 × 64 Pixel große Zellen.

| Datei | Bildgröße | Geometrisch mögliche Zellen |
|---|---|---:|
| Running.png | 384 × 64 | 6 Zellen mit 64 × 64 |
| Jump.png | 768 × 64 | 12 Zellen mit 64 × 64 |
| Sleeping.png | 256 × 64 | 4 Zellen mit 64 × 64 |
| Idle.png | 384 × 64 | 6 Zellen mit 64 × 64 |

Zusätzlich vorhanden sind Reaktionen und Kartonaktionen. Die GIFT-Untergruppe
enthält weitere anders aufgebaute Figuren; sie wird nicht automatisch mit
der Retro-Hauptfigur kombiniert.

Vor der Integration wird eine Figurenfamilie festgelegt. Ihre vorhandenen
Richtungen und Bewegungen bestimmen die Darstellung. Ein vollständiger
Aiko-Blickatlas oder beliebige Raumrichtungen sind nicht nachgewiesen.

## UI und Animationserfassung

`CatUIPaid/CatUIPaid/catUI.png` ist ein einzelner Atlas mit 512 × 944 Pixeln.
Er enthält Rahmen, Buttons, Balken, Symbole, Katzenmotive und Schriftzeichen.
Es gibt keine fertige Layout- oder Bedienlogik.

Einige Grafiken enthalten englische Beschriftungen. Für deutsche Dialoge und
flexible Beschriftungen werden Text und Buttonhintergrund getrennt geplant.
Eine vollständige deutsche Schriftabdeckung des Atlasses ist nicht nachgewiesen.

Die PNG-Sheets enthalten keine mitgelieferten JSON-Clipdefinitionen. Es sind
keine Text-/JSON-Begleitdateien in den vier Archiven enthalten. Bildausschnitte,
Timing, Schleifen und Ereignisse werden in einem späteren Animationskatalog
beschrieben. Animierte Spielzeug-GIFs können zusätzliche Timinghinweise liefern.

Es sind keine Audiodateien enthalten. Ein Münzsymbol, eine Badewannenanimation
oder eine Todespose begründet keine entsprechende Spielmechanik.

## Herkunft und spätere Ablage

Die Originale bleiben im Dropbox-Ordner. Private Arbeitsdateien liegen später
unter `E:\MagicalHandyCats\lokale-daten`.
Nur benötigte, zugeordnete Laufzeitassets werden bei einer später beauftragten
Integration übernommen. Bildquellen und Bearbeitungen werden dabei dokumentiert.

Den Archiven liegen keine Lizenz- oder Kaufbelege als Begleitdokumente bei.
Die zugehörigen Belege und Nutzungsbedingungen werden bei der späteren
Asset-Übernahme zugeordnet.

## Archiv Prüfsummen

SHA-256 der am 29. November 2026 geprüften Originalarchive:

```text
CatPackPaid.zip
7f0d3cc7127b40b578ab92a7bfcafc6813262853395e7ccc2e55d29367896706

CatUIPaid.zip
9a0d9a735066a722de654b086aa25da32aa78f9379b4fc3d4fa91ab8abd979c5

PetMobileGameAsset.zip
93bd3ce5f3ff073aaad422698d984c6f255e26e3a045e4c519fbf909c6989aea

RetroCatsPaid.zip
9ef5063af23c0c84075a30eb1180dd648304f31b06eea45bb2231801acad5209
```
