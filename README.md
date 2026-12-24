# KlickBild fuer Windows

KlickBild kann als eigenstaendige Windows-Anwendung gebaut werden. Auf dem Laptop,
auf dem die fertige EXE gestartet wird, muss Python nicht installiert sein.

## Windows-Installation

`dist\KlickBild-Setup.msi` installiert KlickBild unter Programme und legt
eine Startmenüverknüpfung an. Bei der Windows-Anmeldung startet die App
für das installierende Benutzerkonto im Infobereich. Im Tray-Menü lässt
sich der Autostart ausschalten. Die Deinstallation erfolgt über
Windows-Einstellungen → Apps → Installierte Apps.

Für ein Update zuerst offene Bearbeitungen speichern, Aufnahmen beenden und
KlickBild im Infobereich schließen. Dann die neue `KlickBild-Setup.msi`
ausführen. Sie ersetzt die bisherige MSI-Installation ab Version 1.0.0.
Ein erneuter Aufruf derselben Datei repariert die Installation.
Separate portable Kopien bleiben bestehen. Falls Windows bei einer alten
Taskleistenverknüpfung noch das frühere Symbol zeigt, diese lösen und
KlickBild aus dem Startmenü neu anheften.

## EXE und MSI erstellen

1. Python 3.11 oder 3.12 (x64) auf dem Build-PC installieren (wegen msilib).
2. `build.bat` doppelklicken und warten, bis der Build abgeschlossen ist.
   Beim ersten Build werden die benoetigten Pakete aus dem Internet geladen.
3. Die fertige Anwendung liegt unter `dist\KlickBild.exe`.
4. Diese EXE auf einen Windows-Laptop kopieren und dort starten. Im Tray-Menue
   kann eine Desktop-Verknuepfung erstellt oder der Windows-Autostart aktiviert
   werden.

Die EXE enthaelt Python, Qt und FFmpeg. Sie ist fuer Windows gebaut und laeuft
ohne separate Python-Installation. Die Datei ist wegen der eingebetteten
Abhaengigkeiten groesser als ein normales kleines Programm.

## Funktionen

- **Nummer** setzt per Klick einen nummerierten Kreis. Für einen Pfeil am Ziel
  drücken, zum gewünschten Kreis ziehen und loslassen. Die nächste Nummer
  folgt auf die höchste vorhandene Nummer im Bild.
- **Zoom** mit Strg + Mausrad oder den Tasten + und − in der Werkzeugleiste.
  Strg + 0 stellt 100 % wieder her. Export und Kopie behalten die Bildgröße.

- `DRUCK`: Screenshot; `Umschalt+DRUCK`: Bildschirmvideo.
- Im Hauptfenster den Formatknopf anklicken, um zwischen PNG, JPG und BMP zu
  wechseln. Das ausgewaehlte Format gilt fuer neu gespeicherte Screenshots und
  fuer Bilder, die in die Zwischenablage kopiert werden.
- Bilder koennen in der Galerie geoeffnet und bearbeitet werden.

## Direkt aus dem Python-Quellcode starten

`start.bat` richtet die lokale Python-Umgebung ein und startet die Anwendung.
Das ist nur fuer den Entwicklungs-PC gedacht; zum Ausfuehren der gebauten EXE
ist kein Python erforderlich.
