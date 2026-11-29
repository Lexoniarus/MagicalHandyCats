# MagicalHandyCats

MagicalHandyCats ist ein eigenständiges Katzenprojekt auf Grundlage ausgewählter
Teile von Aikos Shared Room PWA. Das vollständige Zimmer bleibt hochkant auf dem
Handy sichtbar. Raum, Bedienung und Menüs benötigen weder horizontales noch
vertikales Scrollen.

Die Katze soll frech und süß wirken. Dialoge, Gegenstandsnutzung und konkrete
Verhaltensweisen werden für die verfügbaren Assets neu ausgearbeitet.

## Projektstatus

Stand: 29. November 2026. Dieses Repository enthält die Projektplanung.
Anwendungscode, Laufzeitassets und Build-Konfigurationen sind noch nicht
übernommen. Die eigentliche Umsetzung wartet auf einen weiteren Auftrag.

## Planung

- [Projektplan](docs/PROJECT_PLAN.md): Entscheidungen, Ordnerstruktur,
  Umsetzungsschritte und Abnahmekriterien.
- [Asset-Bestand](docs/ASSET_INVENTORY.md): gesichtete Pakete, Animationen,
  Hintergründe, Grenzen und Quellenprüfsummen.
- [Technische Übernahme](docs/REUSE_PLAN.md): verwendbare Teile der 2D-PWA und
  erforderliche Anpassungen.
- [Arbeitsregeln](AGENTS.md): Umfang, Coding Standards und Umgang mit Quellen.

## Arbeitsverzeichnis

```text
E:\MagicalHandyCats\
├── MagicalHandyCats\    Dieses Git-Repository
├── lokale-daten\        Private Quellen, Sichtungen und Prüfmaterial
└── builds\              Erzeugte Testpakete außerhalb von Git
```

Die vorhandenen Originalpakete bleiben unter `D:\Dropbox\Cat Assets`.

## Ausgangsstand

Geplante Quelle ist
[Lexoniarus/aiko-desktop-pet, feature/shared-room-pwa](https://github.com/Lexoniarus/aiko-desktop-pet/tree/172309c77f2d71f99970aade8c47f2c345a8bb1e)
bei Commit `172309c77f2d71f99970aade8c47f2c345a8bb1e`.
Die spätere Übernahme wird gezielt dokumentiert. MagicalHandyCats erhält eigene
Spielstände und Releases; sein Core darf sich unabhängig von Aiko entwickeln.
