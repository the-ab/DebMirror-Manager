# DebMirror Manager

DebMirror Manager ist eine Docker-basierte WebUI für lokale APT-Repository-Spiegel. Der Schwerpunkt liegt auf `debmirror`; zusätzlich können eigene Benutzerskripte wie `lftp`-, `rsync`- oder Hersteller-Sync-Skripte als Jobs ausgeführt, geplant und überwacht werden.

Aktuelle Version: **1.1.3**

- Die Jobübersicht und das Dashboard zeigen bei Zeitplan- und manuellen Jobs den tatsächlichen Start. Die Laufzeit beginnt mit der ersten Ausführung.
- Die Jobdetails zeigen Einreihungszeit und Wartezeit getrennt. Start und Dauer aktualisieren sich während des Laufs.
- Jobs, die vor dem Start gestoppt werden, haben keine Laufzeit. Wiederholungsversuche behalten den ersten Startzeitpunkt.

## Projektstatus, Unabhängigkeit und Lizenz

DebMirror Manager ist ein **unabhängiges Community- und Drittanbieterprojekt**. Es ist weder mit dem Debian-Projekt noch mit den Betreuern von `debmirror` verbunden, von ihnen unterstützt oder von ihnen gepflegt. Debian und weitere Produktnamen sind Marken ihrer jeweiligen Inhaber.

Der eigene Projektcode steht unter der **Apache License 2.0** (`Apache-2.0`). Maßgeblich ist die Datei `LICENSE`. Drittkomponenten behalten ihre jeweiligen Lizenzen; siehe `THIRD-PARTY-NOTICES.md`.

Teile dieses Projekts wurden mit Unterstützung von OpenAI ChatGPT entwickelt. Der Projektbetreuer hat den erzeugten Code geprüft, angepasst und getestet und übernimmt die Verantwortung für die veröffentlichte Software.

Sicherheits- und Beitragsrichtlinien stehen in `SECURITY.md` und `CONTRIBUTING.md`. Die WebUI erzeugt oder veröffentlicht kein lokales Quellcodearchiv und stellt keine Projekt- oder Laufzeitdateien über eine Quellcode-Downloadroute bereit.

## Grundprinzip

- Mirror-Profile erzeugen kontrollierte `debmirror`-Befehle.
- Benutzerskripte werden nur aus einem fest definierten Verzeichnis gestartet.
- Alle Mirror- und Script-Jobs laufen über Warteschlange, Logs und Historie.
- Konfigurationen liegen in SQLite und `settings.json`.
- Große Verzeichnisse werden nicht bei jedem Seitenaufruf berechnet, sondern über einen Größen-Cache gepflegt.
- GPG-Keys werden zentral im Master-Keyring verwaltet; pro Mirror-Profil werden bereinigte Profil-Keyrings erzeugt.

## Standardpfade

```text
updates/                                      Update-ZIPs im Projektordner
backup/                                       update.sh-Backups im Projektordner
docker-compose/                               eigenständige Image-Installationen mit und ohne nginx sowie ENV-Dokumentation
/docker_data/debmirror-manager/data           SQLite-Datenbank, settings.json und notification-secrets.key
/docker_data/debmirror-manager/logs           WebUI- und Job-Logs
/docker_data/debmirror-manager/keyrings       GPG-Keyrings, Master-Keyring, Archiv, Keyserver-Quellen und Profil-Keyrings
/docker_data/debmirror-manager/import-scripts Import alter debmirror-Skripte
/docker_data/debmirror-manager/user-scripts   eigene Benutzerskripte
/docker_data/debmirror-manager/backup         WebUI-Vollbackups
/srv/mirror oder /mnt/linux-mirror            lokale Repository-/Mirror-Daten
```

Im Container wird das lokale Mirror-Verzeichnis als `/mirror` eingebunden. Zielpfade in Profilen und Script-Größenzielen müssen deshalb innerhalb von `/mirror` liegen, z. B. `/mirror/debian` oder `/mirror/ubuntu`.

## Installation

DebMirror Manager kann entweder lokal aus dem Release-ZIP gebaut oder direkt als veröffentlichtes Container-Image gestartet werden.

### Variante A: Lokaler Build aus dem Release-ZIP

```bash
unzip debmirror-manager-v1.1.3.zip
cd debmirror-manager
chmod +x install.sh update.sh set-admin-password.sh
./install.sh
```

`install.sh` fragt die relevanten Werte ab, darunter persistenter Datenpfad, lokales Mirror-Verzeichnis, WebUI-Port, optionaler nginx-Mirror-HTTP-Container, Update-/Backup-Verzeichnisse, Job-Warteschlange, Aufbewahrung, Dashboard-Limits, Größenberechnung, Speicherplatz-Sperre, Zeitzone und Admin-Zugang. Bei erneutem Aufruf liest `install.sh` vorhandene `.env`-Werte und schlägt sie als Defaults vor.

### Variante B: Fertiges GHCR-Image ohne Projektdateien

Docker wählt automatisch das passende Image für Linux AMD64, ARM64 oder ARMv7 (armhf).

Das veröffentlichte Image steht unter folgenden Namen bereit:

```text
ghcr.io/the-ab/debmirror-manager:latest
ghcr.io/the-ab/debmirror-manager:v1.1.3
```

`latest` folgt dem jeweils zuletzt veröffentlichten Image. Für kontrollierte Installationen und reproduzierbare Updates sollte ein konkreter Versions-Tag wie `v1.1.3` verwendet werden.

Der Ordner `docker-compose/` enthält zwei eigenständige Varianten sowie eine vollständige Beschreibung aller ENV-Variablen:

Die vollständigen Pfade der Vorlagen sind `docker-compose/compose.yaml`, `docker-compose/.env.example`, `docker-compose/compose.no-nginx.yaml` und `docker-compose/.env.no-nginx.example`; die lokalen Erläuterungen liegen in `docker-compose/README.de.md` und `docker-compose/README.md`.

```text
docker-compose/
├── compose.yaml
├── .env.example
├── compose.no-nginx.yaml
├── .env.no-nginx.example
├── README.md
└── README.de.md
```

**Mit optionalem nginx-Mirrorserver:**

```bash
cd debmirror-manager/docker-compose
cp .env.example .env
chmod 600 .env
nano .env
docker compose --env-file .env -f compose.yaml pull
docker compose --env-file .env -f compose.yaml up -d
```

`COMPOSE_PROFILES=mirror-http` aktiviert nginx. Wird `COMPOSE_PROFILES=` leer gesetzt, startet dieselbe Compose-Datei nur die WebUI.

**Dedizierte Variante ohne nginx:**

```bash
cd debmirror-manager/docker-compose
cp .env.no-nginx.example .env.no-nginx
chmod 600 .env.no-nginx
nano .env.no-nginx
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml pull
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml up -d
```

Vor dem ersten Start müssen mindestens `DATA_PATH`, `MIRROR_PATH`, WebUI-Bind-Adresse/-Port, `DMM_IMAGE_TAG` und `APP_TIMEZONE` geprüft werden. Die Datei `docker-compose/README.de.md` beschreibt sämtliche Variablen, Standardwerte, Sicherheitsfolgen und Betriebsbefehle. Echte `.env`-Dateien erhalten Modus `0600` und dürfen nicht in Git aufgenommen werden.

Bei einer Neuinstallation bleibt `APP_SECRET_KEY` leer. Der Container erzeugt automatisch einen sicheren persistenten Schlüssel unter `DATA_PATH/data/app-secret.key`; anschließend wird der erste Administrator unter `http://SERVER-IP:8111/setup` eingerichtet. Bei einer Migration muss der bisherige `APP_SECRET_KEY` vor dem ersten Image-Start übernommen werden.

Beide Compose-Dateien verwenden denselben Projektnamen und Container. Sie dürfen nicht gleichzeitig betrieben werden. Ein Wechsel ist nach `docker compose ... down` möglich; bei identischen `DATA_PATH`- und `MIRROR_PATH`-Werten bleiben alle Daten erhalten.

### Container-Betriebssystem

Das Anwendungsimage verwendet das offizielle Docker-Image `python:3.13.18-slim-trixie` und damit Debian 13 (Trixie) als Betriebssystembasis. Das Image ist über einen Multi-Plattform-Digest festgelegt. Bei jedem Image-Build werden verfügbare Trixie-Paketaktualisierungen installiert, bevor `debmirror`, GnuPG, Rsync, OpenSSH, Ping und die weiteren Laufzeitpakete hinzukommen. Der optionale Mirror-Webserver bleibt ein separater nginx-Alpine-Container.

### Webserver und Container-Logs

Die WebUI läuft produktiv über **Gunicorn** und nicht über den Flask-/Werkzeug-Entwicklungsserver. Wegen des internen Schedulers, der Job-Warteschlange und der laufenden Prozessverwaltung verwendet DebMirror Manager genau **einen Gunicorn-Worker** mit mehreren Threads. Die Anzahl paralleler WebUI-/Live-Log-Verbindungen lässt sich mit `WSGI_THREADS` anpassen; mehrere Worker dürfen nicht konfiguriert werden.

HTTP-Zugriffszeilen sind standardmäßig deaktiviert, damit die regelmäßigen Live-Log-Verbindungen das Containerlog nicht füllen. Bei Bedarf kann das Zugriffslog aktiviert werden:

```text
WSGI_THREADS=8
WSGI_ACCESS_LOG=1
WSGI_LOG_LEVEL=info
```

Live-Logs verwenden Server-Sent Events. Heartbeats halten auch ausgabearme, lange Jobs offen; ein normales Verlassen oder Neuladen der Jobseite wird nicht als Anwendungsfehler protokolliert.

Das lokal gebaute WebUI-Image besitzt fest den eindeutigen Namen `debmirror-manager:latest`. Die veröffentlichte Image-Variante verwendet dagegen `ghcr.io/the-ab/debmirror-manager:latest` beziehungsweise einen Versions-Tag wie `ghcr.io/the-ab/debmirror-manager:v1.1.3`. Die frühere automatisch erzeugte Doppelbezeichnung `debmirror-manager-debmirror-manager:latest` wird vom Wartungsskript bei späteren Rebuilds oder Updates entfernt, sofern sie nicht mehr von einem alten Container verwendet wird. Beim erstmaligen Wechsel von einem älteren Updater kann das ungenutzte Alt-Image noch vorhanden bleiben; es kann dann einmalig mit `docker image rm debmirror-manager-debmirror-manager:latest` entfernt werden.

## Update

### Lokal gebaute Installation

Updates werden in `updates/` kopiert:

```bash
cd debmirror-manager
cp /pfad/zur/debmirror-manager-vNEU.zip updates/
cp /pfad/zur/debmirror-manager-vNEU.zip.sha256 updates/
./update.sh
```

`update.sh` prüft ZIP-Version und SHA-256, erstellt Sicherungen, ersetzt die Projektdateien und baut/startet die lokalen Container neu. Ab v1.0.3 werden im eigenständigen `docker-compose/`-Ordner sowohl eine vorhandene `.env` als auch `.env.no-nginx` gesichert und unverändert wiederhergestellt. Die Vorlagen, Compose-Dateien und lokalen README-Dateien werden dagegen auf den neuen Release-Stand aktualisiert.

**ZIP-Update von v1.1.2 auf v1.1.3:** ZIP und SHA-Datei nach `updates/` kopieren, die Prüfsumme prüfen und den vorhandenen Updater ausführen. Vorhandene Daten und alle drei ENV-Dateien bleiben erhalten.

```sh
(cd updates && sha256sum -c debmirror-manager-v1.1.3.zip.sha256)
bash ./update.sh --file updates/debmirror-manager-v1.1.3.zip
```

**Einmaliger ZIP-Übergang von v1.0.3 auf v1.0.4:** Der alte Updater kennt die neuen deutschen Richtliniendateien und `docs/` noch nicht. ZIP und SHA-Datei zunächst nach `updates/` kopieren, die Prüfsumme prüfen und dann den neuen Updater aus dem geprüften Paket verwenden. Die drei vorhandenen ENV-Dateien bleiben erhalten.

```bash
cd /pfad/zum/debmirror-manager
(cd updates && sha256sum -c debmirror-manager-v1.0.4.zip.sha256)
unzip -p updates/debmirror-manager-v1.0.4.zip debmirror-manager/update.sh > update-1.0.4.sh
chmod 700 update-1.0.4.sh
bash ./update-1.0.4.sh --file updates/debmirror-manager-v1.0.4.zip
rm update-1.0.4.sh
```

**Einmaliger Hinweis für den Übergang von v1.0.2 auf v1.0.3:** `.env.no-nginx` war noch kein offiziell verwalteter Dateiname und wird vom alten v1.0.2-Updater nicht bewahrt. Falls diese Datei bereits manuell existiert, vor dem Update sichern und danach zurückkopieren:

```bash
cd /pfad/zum/debmirror-manager
[ ! -f docker-compose/.env.no-nginx ] || cp -a docker-compose/.env.no-nginx /tmp/debmirror-manager.env.no-nginx
./update.sh
[ ! -f /tmp/debmirror-manager.env.no-nginx ] || mv /tmp/debmirror-manager.env.no-nginx docker-compose/.env.no-nginx
[ ! -f docker-compose/.env.no-nginx ] || chmod 600 docker-compose/.env.no-nginx
```

Wenn kein neues ZIP vorhanden ist, kann mit `./update.sh --rebuild` nur ein Backup und lokaler Rebuild ausgeführt werden.

### GHCR-Image-Installation

Die Image-Installation verwendet kein Release-ZIP und nicht `update.sh`.

Mit optionalem nginx:

```bash
cd /pfad/zum/docker-compose
docker compose --env-file .env -f compose.yaml pull
docker compose --env-file .env -f compose.yaml up -d
```

Ohne nginx:

```bash
cd /pfad/zum/docker-compose
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml pull
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml up -d
```

Bei einem festen Tag wird zuerst `DMM_IMAGE_TAG=v1.1.3` beziehungsweise die gewünschte neuere Version in der verwendeten ENV-Datei eingetragen. Persistente Daten unter `DATA_PATH` und Mirror-Inhalte unter `MIRROR_PATH` bleiben beim Containerupdate erhalten.

## Sprache und Darstellung

Die WebUI unterstützt **Deutsch** und **Englisch**. Sprache und Darstellung werden direkt am jeweiligen Benutzerkonto gespeichert. Eine Änderung wirkt daher nicht auf andere Benutzer.

Über den Benutzernamen in der Kopfzeile öffnet sich **Persönliche Einstellungen**. Dort können gewählt werden:

- Deutsch oder Englisch
- helle Darstellung
- dunkle Darstellung
- automatische Darstellung nach Browser beziehungsweise Betriebssystem

Der Theme-Umschalter in der Kopfzeile aktualisiert ebenfalls nur das aktuelle Benutzerkonto. Administratoren können Sprache und Darstellung zusätzlich beim Anlegen oder Bearbeiten eines Benutzers vorgeben.

Die Dokumentationsdateien sind sprachlich getrennt:

```text
README.md              englische Standardanleitung
README.de.md           deutsche Anleitung
RELEASE_NOTES.md       englische Standard-Release-Notes
RELEASE_NOTES.de.md    deutsche Release Notes
```

Die WebUI öffnet automatisch die zur Benutzersprache passende Datei. Fehlt eine lokalisierte Datei, wird die englische Standarddatei verwendet.

## Navigation

Die Hauptnavigation ist in Bereiche gegliedert:

- **Übersicht**: Dashboard, Speicher, Warteschlange, Status, letzte Jobs, Ereignisse und Healthchecks.
- **Mirror**: Profile, Profilgenerator, Benutzerskripte, Skript-Import und Keyrings.
- **Betrieb**: Jobs/Logs, Zeitpläne, Healthchecks und Benachrichtigungen.
- **System**: Einstellungen, Generator-Einstellungen, Backup/Wiederherstellen, Konfig Export/Import, Benutzerverwaltung und API.

## Dashboard

Das Dashboard zeigt Speicher, Warteschlange, fehlgeschlagene Läufe, Mirror-Profile, Benutzerskripte, letzte Jobs, Ereignisse und Healthchecks.
Die Standardbreiten der oberen Statuskacheln sind **25 % Speicher**, **25 % Warteschlange**, **12,5 % Profile / Benutzerskripte**, **12,5 % Healthchecks** und **25 % Fehlgeschlagene Läufe**.

Wichtige Bereiche:

- **Speicher**: Auslastung des Mirror-Basisverzeichnisses.
- **Warteschlange**: laufende/wartende Jobs sowie laufende, wartende oder vorgemerkte Größenberechnungen.
- **Fehlgeschlagene Läufe**: zeigt die Anzahl aller noch vorhandenen Jobs mit Status `error`. Ein Klick auf die Kachel öffnet **Jobs / Logs** direkt mit aktivem Filter **Fehlgeschlagen**; gestoppte Jobs zählen nicht als Fehler.
- **Profile / Benutzerskripte**: kompakte Schnellübersicht; Mirror-Profile und Benutzerskripte werden innerhalb der Kachel untereinander angezeigt und sind direkt anklickbar.
- **Mirror-Profile / Benutzerskripte**: gemeinsame Tabelle mit Art, Status, Größe, Zeitplan, letztem Job und Aktion. Der letzte Job ist vollständig anklickbar und öffnet direkt die zugehörige Job-/Logseite. Name, Status, Art und Größe können über die jeweilige Spaltenüberschrift auf- oder absteigend sortiert werden.
- **Letzte Jobs**: jüngste Jobs mit Status, Quelle, Dauer und Exit-Code.
- **Ereignisse**: aktuelle System- und WebUI-Meldungen.
- **Healthchecks**: zuletzt geprüfte Mirror-URLs.

Über **Dashboard bearbeiten** können Blöcke mit der Maus verschoben und über den Griff unten rechts in Breite und Höhe angepasst werden. Das Layout wird zentral in `settings.json` gespeichert und gilt dadurch browserübergreifend.

Neben jeder Mirror-Größe und jeder konfigurierten Benutzerskript-Zielgröße befindet sich für Admin-Benutzer ein Aktualisieren-Button. Das gilt im Dashboard, in der Profilübersicht, in der Mirror-Detailansicht und in der Benutzerskript-Übersicht. Über **↻ Alle** in der Dashboard-Spalte **Größe** werden alle vorhandenen konfigurierten Mirror- und Skript-Zielverzeichnisse gemeinsam aktualisiert. Doppelt konfigurierte Pfade werden nur einmal berechnet; nicht vorhandene Verzeichnisse werden übersprungen. Die Berechnungen laufen im Hintergrund beziehungsweise nacheinander über die Größenwarteschlange und blockieren keinen Seitenaufruf. Status und Zeitpunkt werden an allen Stellen einheitlich dargestellt:

```text
aktuell                      Seit der letzten Prüfung wurde kein echter Job für dieses Ziel beendet
veraltet                     Nach der letzten Prüfung wurde ein echter Job beendet
wird aktualisiert            Neuberechnung läuft; der Wert der letzten Prüfung bleibt sichtbar
wartet / vorgemerkt          Berechnung wartet auf Kapazität oder das Ruhefenster
noch nicht berechnet         für das Ziel existiert noch kein Prüfwert
Fehler / Zeitüberschreitung  letzte Berechnung ist fehlgeschlagen
letzte Prüfung               Zeitpunkt der zuletzt abgeschlossenen Größenberechnung
```

„Veraltet“ wird nicht mehr allein durch das Alter des Cache-Eintrags gesetzt. Der Status erscheint nur, wenn nach der letzten Größenprüfung ein nicht als Dry-Run ausgeführter Mirror- oder Benutzerskript-Job tatsächlich gestartet und beendet wurde. Ein Tooltip erklärt die jeweilige Bedeutung. Der interne Statuswert bleibt für API und Programmlogik unverändert.

Statuswerte in der gemeinsamen Tabelle **Mirror-Profile / Benutzerskripte**:

```text
idle       kein laufender oder wartender Job
aktiv #ID  Job läuft; die Job-ID ist anklickbar
queue #ID  Job wartet; die Job-ID ist anklickbar
no key     Mirror-Profil hat keinen erzeugten/zugeordneten Profil-Keyring
inaktiv    Profil oder Skript ist deaktiviert
error      Start nicht möglich, z. B. Pflichtwerte fehlen oder Skript ist nicht ausführbar
```

## Mirror-Profile

Die Profilübersicht bietet neben jedem Größenwert einen kompakten Refresh-Button. Die Spalten **Name**, **Status**, **Mirror-Größe** und **Repository** sind durch Anklicken der Überschrift sortierbar. Ein zweiter Klick kehrt die Sortierreihenfolge um. Bei der Größen-Spalte wird intern der Bytewert verwendet, damit zum Beispiel `900 MiB` korrekt vor `2 GiB` einsortiert wird.

Mirror-Profile enthalten alle Werte, die für einen `debmirror`-Lauf benötigt werden:

- Methode: `rsync`, `http`, `https` oder `ftp`
- Host und Repository-Wurzelpfad
- Distributionen/Suites
- Sektionen/Komponenten
- Architekturen
- Zielverzeichnis unter `/mirror`
- Quellpakete optional aktivierbar
- zusätzliche debmirror-Optionen über kontrollierte Auswahlfelder
- manuelle Zusatzoptionen im validierten Expertenfeld
- optionale Remote-Anmeldung mit verschlüsselt gespeichertem Passwort
- Rsync-Extras `doc`, `indices`, `tools`, `trace` oder `none`
- Include-/Exclude-Patterns mit RegEx-Beispielen
- GPG-/Keyring-Zuordnung
- Profilzeitplan
- Aktiv-Status

Deaktivierte Profile können nicht normal gestartet werden, weder manuell noch per Zeitplan oder API. Dry-Runs bleiben möglich. In Listen wird ein gesperrter Start als deaktivierter/durchgestrichener Start-Button dargestellt.

### debmirror-Optionen im Profil

Die wichtigsten Werte wie Transfermethode, Host, Root-Pfad, Suites, Komponenten, Architekturen, Quellpakete, Keyring, Cleanup, Diff-Modus, Timeout und Include-/Exclude-Patterns besitzen eigene Formularfelder. Weitere profilgeeignete debmirror-Optionen werden über eine kontrollierte Auswahlliste aktiviert. Optionen mit Parameter zeigen direkt daneben ein Eingabefeld, zum Beispiel:

```text
--proxy=http://proxy.example:3128/
--rsync-options=-aIL --partial --bwlimit=50000
--state-cache-days=7
--exclude-field=Package=^linux-image-debug
```

`Rsync Extra` ist getrennt davon und bietet ausschließlich die von debmirror unterstützten Werte `doc`, `indices`, `tools`, `trace` und `none`. `none` kann nicht mit weiteren Rsync-Extras kombiniert werden. Frühere Profile, bei denen ein Rsync-Parameter versehentlich in `Rsync Extra` gespeichert wurde, werden beim Bearbeiten als `--rsync-options` übernommen.

Include- und Exclude-Patterns sind kommagetrennte Perl-RegEx. Beispiele:

```text
Include: /Translation-(de|en).*
Exclude: /Translation-.*,/.*-dbg_.*
```

Sicherheitskritische Optionen wie `--no-check-gpg` und `--disable-ssl-verification` sind sichtbar gekennzeichnet. Für seltene oder neuere debmirror-Optionen gibt es zusätzlich **Manuelle Zusatzoptionen (Expertenmodus)**. Das Feld akzeptiert nur lange Optionen, führt sie ohne Shell als einzelne Prozessargumente aus und blockiert Basisoptionen, Zugangsdaten, `--config-file` sowie bereits in der Auswahlliste vorhandene Flags. Optionen mit Wert werden im Format `--option=wert` eingetragen.

Die Profilprüfung verhindert oder bereinigt widersprüchliche Kombinationen: `--passive` nur bei FTP, deaktivierte TLS-Prüfung nur bei HTTPS, Rsync-Paketoptionen nur bei Hauptmethode Rsync, `--gzip-options` nur bei aktivem Diff-Modus, `--slow-cpu` nur mit `diff=none`, genau ein Bereinigungsmodus sowie keine Keyring-/Fingerprint-Zuordnung bei `--no-check-gpg`. `Rsync Extra=none` sperrt Rsync-Optionen, wenn die Hauptmethode ebenfalls nicht Rsync ist. Für Rsync werden Host und Modulpfad zentral geprüft; Ports gehören entweder in die Rsync-Option `--port=...` oder bei SSH in das separate SSH-Port-Feld. Zeitplan-Uhrzeiten müssen als gültiges `HH:MM` angegeben werden. Diese Regeln werden im Formular, im Backend sowie beim Skript- und Konfigurationsimport angewendet.

Für geschützte HTTP/HTTPS- oder FTP-Quellen besitzt das Profil optionale Felder für Remote-Benutzer und Remote-Passwort. Das Passwort wird verschlüsselt in der SQLite-Datenbank gespeichert und im Formular nie zurückgegeben. Beim Jobstart erzeugt die Anwendung dafür eine temporäre debmirror-Konfigurationsdatei mit Dateimodus `0600`; Job-Datenbank, gespeicherter Befehl und Logs enthalten kein Klartextpasswort. Bei der Methode `rsync` sind Benutzer/Passwort-Felder gesperrt.

Für geschützte Rsync-Quellen steht stattdessen **Rsync-Modul über SSH-Schlüssel** bereit. debmirror verwendet Rsync-Ziele im Format `host::modul`; die Anwendung ergänzt dafür eine explizite SSH-Remote-Shell mit privatem Schlüssel, `BatchMode`, `IdentitiesOnly`, eigenem SSH-Port und persistenter `known_hosts`-Datei. Unterstützt wird damit ein Rsync-Modul über eine SSH-Remote-Shell. Ein allgemeiner Dateipfad wie `user@host:/srv/mirror` kann mit debmirror nicht als Mirror-Profil verwendet werden; dafür ist ein Benutzerskript geeigneter. Private Schlüssel müssen für unbeaufsichtigte Jobs ohne Passphrase vorliegen, werden geprüft und mit Modus `0600` gespeichert.

### HTTP/HTTPS-Zeitstempel und Mirror-Zeitabgleich

Ältere Profile können einen Root-Pfad wie `:deb/` enthalten. Der Zeitabgleich berücksichtigt den führenden Doppelpunkt wie `debmirror` und fragt `/deb/` ab. Beim automatischen und vollständigen Abgleich entfällt der gesamte Ordner `project/trace/` im Mirror-Stamm einschließlich der Dateien früherer Container. Das hat keinen Einfluss auf die Erzeugung oder Spiegelung der Trace-Dateien.

Bei erfolgreichen echten HTTP- und HTTPS-Mirrorläufen übernimmt DebMirror Manager für neu angelegte oder während des Laufs geänderte Dateien nach Möglichkeit den `Last-Modified`-Zeitstempel der Quelle. Die automatische Nachbearbeitung prüft nur Dateien, die seit Beginn des konkreten Jobs verändert wurden, und verursacht dadurch keinen vollständigen Zusatzdurchlauf über den gesamten Mirror. Dry-Runs werden nicht nachbearbeitet.

Für jede Datei wird zuerst eine HTTP-`HEAD`-Anfrage verwendet. Unterstützt der Quellserver `HEAD` nicht, blockiert er diese Methode oder fehlt der Header, wird einmalig eine minimale `GET`-Anfrage mit `Range: bytes=0-0` versucht. Ein gültiger `Last-Modified`-Wert setzt ausschließlich den lokalen Änderungszeitpunkt. Dateiinhalt, Signatur, Eigentümer und Rechte bleiben unverändert. Fehlende oder ungültige Header, HTTP-Fehler und einzelne Netzwerkprobleme werden protokolliert und übersprungen; sie ändern den Erfolg des eigentlichen Mirror-Jobs nicht.

Verzeichnisse werden ebenfalls berücksichtigt. Liefert die Verzeichnis-URL mit abschließendem `/` einen gültigen `Last-Modified`-Header, wird dieser direkt verwendet. Fehlt ein eigener Verzeichniszeitstempel, kann das Verzeichnis den neuesten Zeitstempel eines bereits erfolgreich synchronisierten direkten Kindes übernehmen. Gibt es weder einen Serverwert noch ein synchronisiertes Kind, bleibt der vorhandene Verzeichniszeitpunkt unverändert. Dadurch wird kein Zeitstempel erfunden und ein fehlender Header verursacht keinen Jobabbruch.

Unter **Profile → Aktionen → Mirror-Zeitabgleich** sowie in der Profil-Detailansicht kann ein vollständiger einmaliger Abgleich für bereits vorhandene Dateien und Verzeichnisse gestartet werden. Der Abgleich läuft als eigener Job über die globale Warteschlange, besitzt ein Live-Log und kann gestoppt werden. Er ist nur für HTTP- und HTTPS-Profile verfügbar. Bei großen Mirrors kann der vollständige Abgleich viele HTTP-Anfragen auslösen; die Parallelität und das Anfrage-Timeout lassen sich über `MIRROR_TIME_SYNC_WORKERS` und `MIRROR_TIME_SYNC_TIMEOUT_SECONDS` begrenzen.

### Abschlussprüfung der Metadaten

Standardmäßig benötigt jede Distribution ein gültiges `InRelease` oder ein signiertes `Release` mit `Release.gpg`. Der Manager prüft mit `gpgv` und dem Keyring des Profils. Sind beide Signaturformen vorhanden, müssen beide gültig sein und denselben Inhalt bestätigen.

Der Vergleich der signierten Inhalte berücksichtigt LF und CRLF, einen optionalen letzten Zeilenabschluss sowie Leerzeichen und Tabulatoren am Zeilenende. Leerzeilen und Einrückungen bleiben relevant. Wenn die Prüfsummenliste die übergeordnete Datei `Release` selbst enthält, überspringt der Manager nur diesen Eintrag. Der Manager ersetzt die übergeordnete `Release` nie über `by-hash`.

- **GPG-Prüfung deaktivieren** (`--no-check-gpg`) verwendet die Prüfsummen der Datei `Release` ohne Signaturprüfung. Der Manager toleriert für diesen Aufruf auch fehlende Signaturdateien in `debmirror`. Das gespeicherte Profil bleibt unverändert.
- **Fehlende Release-Signatur tolerieren** (`--ignore-release-gpg`) erlaubt ein unsigniertes `Release`. Eine vorhandene ungültige Signatur bleibt ein Fehler.
- **Fehlende Release-Datei tolerieren** (`--ignore-missing-release`) erlaubt eine beim Abruf fehlende Release-Datei. Der Manager protokolliert eine Warnung und überspringt die Indexprüfung sowie die Reparatur nur für diese Distribution. Diese Option allein erlaubt kein unsigniertes `Release`. Fehler von `debmirror` bleiben Fehler.

Ohne geprüfte Signatur können die Prüfsummen nur die Übereinstimmung mit der gelieferten Release-Datei bestätigen. Die Herkunft bleibt ungeprüft. Der Manager protokolliert das als Warnung. Auch unsignierte Release-Dateien müssen verwertbare SHA256- oder SHA512-Prüfsummen enthalten.

Die Prüfung läuft unabhängig von der Paketoption `--checksums`. Sie liest die vorhandenen, im Release aufgeführten Indizes unter `dists/` und berücksichtigt die tatsächlichen Abrufe des aktuellen Versuchs. Dazu gehören beispielsweise Pakete und Quellen, Übersetzungen, Contents und DEP-11. Für PDiff-Dateien prüft sie die Download-Prüfsummen im geprüften Diff-Index. Andere Architekturen oder Formate werden nicht zusätzlich gespiegelt. Auf großen Mirrors entsteht zusätzlicher Leseaufwand.

Bei Abweichungen versucht der Manager den Abruf im selben Verzeichnis über `by-hash/SHA512/…` oder `by-hash/SHA256/…`, sofern die Quelle dies nicht ausdrücklich ausschließt. Er prüft die Länge und alle angegebenen starken Prüfsummen vor dem atomaren Austausch jeder einzelnen Datei. Bricht `debmirror` schon während der Übertragung ab, kann der Manager betroffene Indizes im Arbeitsverzeichnis reparieren und den Lauf einmal wiederholen. Die Wiederholungen bei `BADSIG` bleiben davon getrennt.

Bei einem Fehler zeigt das Jobprotokoll den Grund. Der automatische Zeitabgleich entfällt. Ein Fehler macht bereits vorgenommene Änderungen am gesamten Mirror nicht rückgängig. Dry-Runs, Benutzerskripte und reine Zeitabgleiche lösen keine neue Metadatenprüfung oder Reparatur aus.

### Prüfsummen und erneute Downloads

Aktiviere im Profil **Checksummen prüfen** (`--checksums`), um auch gleich große lokale Pakete in die Inhaltsprüfung einzubeziehen. Auf großen Mirrors kann das zusätzliche Lesevorgänge verursachen. Die Option bleibt unverändert. Der Manager protokolliert das Prüfergebnis von `debmirror` für vorhandene Dateien unter `pool/`. Der Status-Cache von `debmirror` kann die Prüfung bereits bekannter Dateien überspringen.

- **Lokale Prüfsumme abweichend** oder **Lokale Dateigröße abweichend** nennt den betroffenen Pfad und den Grund für die erneute Auswahl. Ein Dry-Run meldet nur den Bedarf.
- Mit Fortschrittsanzeige oder ausführlicher Ausgabe kann der Manager `Getting` und `ok` für denselben Pfad zuordnen. `Retrying` kennzeichnet einen weiteren Übertragungsversuch. Die Zusammenfassung zählt die erkannten Meldungen pro Versuch des Jobs. Sie berücksichtigt bis zu 1024 gleichzeitig vorgemerkte Pfade und weist auf eine erreichte Grenze hin.
- **Nachprüfung bestanden** bestätigt Größe und Prüfsumme der Ersatzdatei. Bei HTTP und HTTPS prüft der Manager bis zu 1024 wegen lokaler Abweichungen vorgemerkte Ersatzdateien mit der Prüfroutine von `debmirror` gegen den Paketindex. Nur diese Dateien werden nach dem Download erneut gelesen. Bei einer Abweichung oder einem Lesefehler bleibt der Job fehlerhaft, auch wenn `debmirror` die Übertragung als abgeschlossen gemeldet hat.
- Eine abgeschlossene Übertragung allein bestätigt keinen erneuten Prüfsummenvergleich. Bei stiller Ausgabe und Sammelübertragungen mit rsync kann die Bestätigung im Log fehlen. `Cleanup mirror` betrifft die Bereinigung überflüssiger Dateien.
- `by-hash` dient der Reparatur von Metadaten. Für `pool/` gelten weiterhin die Downloadregeln von `debmirror`.

## Profilgenerator

Der Profilgenerator prüft allgemeine APT-Repository-Adressen und ist nicht auf Debian oder Ubuntu beschränkt.

Die Prüfung erkennt unter anderem:

- `dists/`
- `Release` und `InRelease`
- `Packages`, `Packages.gz`, `Packages.xz`
- Suites/Distributionen
- Komponenten/Sektionen
- Architekturen
- mögliche GPG-Key-Dateien wie `.gpg`, `.asc`, `Release.key`, `archive-keyring.gpg`
- flache APT-Repositories
- direkte Suite-Pfade wie `dists/stable/InRelease`

Die Verzeichnistiefe ist einstellbar; Standard ist `5`, maximal `10`. Während der Prüfung zeigt ein Live-Statusfenster die geprüften Verzeichnisse, `dists/`-Pfade, Release-Dateien, Packages-Dateien und GPG-Key-Kandidaten. Der Scan kann über **Prüfung stoppen** abgebrochen werden.

Wird eine Adresse ohne Protokoll eingegeben, prüft der Scanner zuerst HTTPS und ohne Zugangsdaten bei Bedarf zusätzlich HTTP. Sind HTTP/FTP-Zugangsdaten gesetzt, wird aus Sicherheitsgründen kein automatischer Wechsel von HTTPS auf unverschlüsseltes HTTP durchgeführt; HTTP muss dann ausdrücklich angegeben werden. Der Bereich für Benutzername und Passwort ist standardmäßig eingeklappt. HTTP/HTTPS-Scans unterstützen Basic Auth und FTP-Scans Benutzer/Passwort.

Eine ausdrücklich angegebene `rsync://`-Adresse wird nicht nur auf Erreichbarkeit geprüft: Der Generator liest gezielt `dists/` sowie die dortigen `InRelease`-/`Release`-Dateien und kann daraus Suites, Komponenten und Architekturen für ein neues Profil übernehmen. Ein abweichender Port für einen direkten Rsync-Daemon wird beim vorbereiteten Profil über `--rsync-options` übernommen.

Die separate Rsync-Prüfung kann ein Rsync-Modul zusätzlich über SSH-Schlüssel testen. Dafür werden SSH-Benutzer, privater Schlüssel, SSH-Port und Hostschlüsselverhalten angegeben. SSH-Passwörter und Rsync-Daemon-Passwörter werden nicht unterstützt. HTTP/FTP-Zugangsdaten und Rsync-SSH-Anmeldung sind gegenseitig ausgeschlossen und werden bei unpassendem Protokoll bereits im Formular deaktiviert sowie im Backend abgewiesen. Zugangsdaten in der Repository-URL sind ebenfalls nicht zulässig. SSH-Werte werden nur in ein vorbereitetes Rsync-Profil übernommen.

Wenn an der Hauptadresse kein Repository gefunden wird, werden die Suchpfad-Variablen aus **System -> Generator-Einstellungen** relativ zur eingegebenen Adresse geprüft, z. B. `deb`, `debian`, `repo`, `repository`, `apt`, `packages`, `mirror`, `download` oder `public`. Bleibt auch das ohne Treffer, wird je Suchvariable zusätzlich ein direkt angehängtes `dists/` geprüft. Werden mehrere Repository-Basen gefunden, kann die gewünschte Basis im Prüfergebnis ausgewählt werden; Suites, Komponenten und Architekturen werden danach passend zu dieser Basis gefiltert. Beim Scan verwendete Zugangsdaten können verschlüsselt an das vorbereitete Profil übergeben oder im Profil neu gesetzt werden.

## Benutzerskripte

Benutzerskripte werden aus `/docker_data/debmirror-manager/user-scripts` geladen. Die WebUI führt nur Dateien direkt in diesem Verzeichnis aus; freie Shell-Eingabe ist nicht vorgesehen.

Funktionen:

- Skripte hochladen oder vorhandene Dateien erkennen
- Aktiv-Schalter pro Skript
- Start nur, wenn Skript aktiv und ausführbar ist
- Zeitpläne für einzelne, mehrere oder alle aktiven Skripte
- Joblogs und Historie wie bei Mirror-Profilen
- Zielverzeichnis nur für Größenberechnung
- manuelle Größenberechnung nur für dieses eine Skriptziel

Beim Löschen eines Skripts wird der gespeicherte Aktiv-Status auf inaktiv gesetzt. Die Skriptübersicht wechselt auf kleinen Displays in eine Kartenansicht, damit Zielverzeichnis, Status und Aktionen ohne horizontales Verschieben bedienbar bleiben.

## Skript-Import

Der Skript-Import hilft beim Übernehmen bestehender debmirror-Skripte. Unterstützt werden direkte `debmirror`-Befehle sowie Variablenstrukturen wie:

```text
DEB_HOST
DEB_ROOT
DEB_DIST
DEB_SECT
DEB_ARCH
DEB_OPT
DEB_KEYRING
DEB_KEY_FINGERPRINT
```

Gefundene Werte werden in ein Mirror-Profil übernommen und können vor dem Speichern geprüft werden.

## Keyring-Verwaltung

Die Keyring-Verwaltung arbeitet mit drei Ebenen:

```text
Master-Keyring
├── zentrale Arbeitsdatei mit allen verwalteten Keys
Archiv / Keyserver-Quellen
├── importierte Originaldateien und Keyserver-Exports als Quelle/Backup
Profil-Keyrings
└── automatisch erzeugte Keyrings pro Mirror-Profil mit nur den zugeordneten Keys
```

### Master-Keyring

Der obere Master-Keyring-Block zeigt Status, Hauptkeys, Subkeys, Fingerprints, Quelldateien, Dateigröße und ausgeschlossene Keys in einer kompakten Kennzahlenübersicht. Pfad, vollständige Fingerprint-Liste und die Erläuterung der beiden Neuaufbau-Arten sind standardmäßig eingeklappt. Die Aktionen zum normalen Neuaufbau, vollständigen Neuaufbau und Neuerzeugen aller Profil-Keyrings bleiben direkt erreichbar.

Darunter zeigt die WebUI die einzelnen Master-Keys in einer kompakten, filterbaren Liste. Jeder Hauptkey kann für Details, Subkeys, Export und Profil-Zuordnung aufgeklappt werden.

Der Master-Keyring liegt unter:

```text
/app/keyrings/master/debmirror-manager-master.gpg
```

Die Oberfläche zeigt Hauptkeys, Subkeys, Gesamt-Fingerprints, Größe, Pfad und GPG-Hinweise. Einzelne Master-Keys können exportiert oder entfernt werden. Das Entfernen wird blockiert, solange der Key noch einem Mirror-Profil zugeordnet ist.

Es gibt zwei Neuaufbau-Arten:

- **Master-Keyring neu aufbauen**: baut aus allen Quelldateien neu auf, also aus `archive/` und `keyserver/`, lässt bewusst entfernte Keys aber weiter ausgeschlossen.
- **Vollständig neu aufbauen**: baut aus denselben Quelldateien neu auf und hebt zusätzlich vorherige Entfernsperren auf.

### Import

Keys können importiert werden über:

- Datei-Upload
- URL
- eingefügten ASCII-Key
- Keyserver

Vor dem Import wird eine Vorschau angezeigt mit UID, Key-ID, Fingerprint, Algorithmus, Schlüssellänge, Erstellungsdatum, Ablaufdatum, Status und Subkeys. Bereits vorhandene Fingerprints werden als Duplikate erkannt; ein Import ist dann nur bewusst mit **Duplikate erlauben** möglich.

Neue Datei-/URL-/Text-Importe werden im Archiv abgelegt und zusätzlich in den Master-Keyring übernommen. Keyserver-Importe werden zusätzlich als eigene Quelldateien unter `keyrings/keyserver/` gespeichert. Archiv- und Keyserver-Quelldateien können einzeln gelöscht werden; das Löschen einer Quelldatei entfernt nicht automatisch den aktuell vorhandenen Master-Key.

### Profil-Keyrings

Mirror-Profile bekommen keine komplette Importdatei und nicht den kompletten Master-Keyring zugewiesen. Stattdessen werden einzelne Fingerprints aus dem Master-Keyring ausgewählt. Daraus erzeugt die WebUI einen bereinigten Profil-Keyring unter:

```text
/app/keyrings/profiles/
```

Dieser Profil-Keyring enthält nur die zugeordneten Hauptkeys inklusive der benötigten Subkeys. Dadurch enthalten auch Client-Exports nur die Keys, die für dieses Profil nötig sind.

### GPG-Fehlerdiagnose und BADSIG-Retries

Echte Key-Probleme wie `NO_PUBKEY`, `ERRSIG`, `EXPKEYSIG` und `REVKEYSIG` bleiben Key-bezogene Fehler. Die Diagnose prüft dafür Hauptkey-Fingerprints, Signing-Subkeys sowie Treffer im Master- und Archiv-Keyring. Mehrere benötigte Fingerprints können gemeinsam ausgewählt und dem Profil zugeordnet werden.

`BADSIG` wird getrennt behandelt: Der öffentliche Schlüssel ist dabei bereits vorhanden, aber die heruntergeladenen Metadaten passen nicht zur Signatur. Das kann während einer temporären Synchronisation eines Upstream-Mirrors oder CDN auftreten. DebMirror Manager lässt die Signaturprüfung vollständig aktiv und wiederholt den Mirror-Job automatisch nach 60 Sekunden und bei Bedarf ein zweites Mal nach weiteren 180 Sekunden. Bleibt `BADSIG` bestehen, wird eine Upstream-/Metadaten-Signaturinkonsistenz angezeigt; ein erneuter Import desselben Keys wird nicht empfohlen.

## Client-Export

Auf der Mirror-Detailseite kann ein Client-Export erzeugt werden. Der Export enthält:

- bereinigten Profil-Keyring als `.gpg`
- Deb822-`.sources`-Datei
- klassische `.list`-Datei
- README mit Installationsbefehlen für den Client

Der Client-Export verwendet nur den Profil-Keyring des ausgewählten Mirror-Profils und enthält dadurch keine unnötigen Zusatzkeys. Vor dem Export können die Suites und Architekturen ausgewählt werden, die der Client wirklich verwenden soll. Dadurch muss ein Client nicht automatisch alle im Mirror-Profil gespiegelten Suites gleichzeitig als Paketquelle aktivieren.

## Jobs und Logs

Der Zeitplan kann mehrere Jobs gleichzeitig einreihen. Bei einem Parallelitätslimit von eins beginnt jeder weitere Job erst, wenn der vorherige beendet ist. Ein um 02:00 Uhr eingereihter Job, der von 02:10 bis 02:13 Uhr läuft, zeigt zehn Minuten Wartezeit und drei Minuten Laufzeit.

Die API liefert die Einreihungszeit in `queued_at`. Bis zum Start bleibt `started_at` leer. Das Update übernimmt noch wartende Jobs. Bereits abgeschlossene Jobs behalten ihre bisherigen Zeitangaben, da die ursprüngliche Startzeit in älteren Datenbanken nicht separat gespeichert wurde.

Alle Jobs laufen über dieselbe Warteschlange. Jobseiten zeigen Status, Quelle, Startzeit, Endzeit, Dauer, Exit-Code und Logausgabe. Laufende Jobs streamen Live-Logs. Nach Job-Ende wird die Fehlerauswertung oberhalb des Logs aktualisiert, ohne die komplette Seite neu zu laden.

Statusbeispiele:

```text
queued       wartet
running      läuft
success      erfolgreich beendet
error        Fehler
stopping     Stop angefordert
stopped      gestoppt
```

## Zeitpläne

Zeitpläne unterstützen:

- tägliche Uhrzeiten, auch mehrere pro Tag, z. B. `06:00,18:00`
- Wochentage
- Intervalle in Stunden
- globale Mirror-Zeitpläne für alle aktiven Profile
- Zeitpläne für einzelne oder ausgewählte Profile
- Benutzerskript-Zeitpläne für einzelne, mehrere oder alle aktiven Skripte
- Aktivieren/Deaktivieren einzelner gespeicherter Zeitpläne
- Bearbeiten und Löschen bestehender Zeitpläne
- Profilzeitpläne aus dem Mirror-Profilformular

Die Job-Zeitplanliste steht direkt unter **Aktuelle Regeln**, damit gespeicherte Jobs schnell erreichbar sind. Wird ein Profilzeitplan in der Zeitplanliste gelöscht, wird das zugehörige Mirror-Profil automatisch wieder auf **Manuell** gestellt.

## Größenberechnung

Die Größenberechnung nutzt einen Cache. Die automatische Berechnung nach Zeitplan-Jobs bleibt zielbezogen; zusätzlich kann ein Administrator im Dashboard alle vorhandenen konfigurierten Zielverzeichnisse bewusst gemeinsam aktualisieren.

Regeln:

- einzelner Refresh betrifft nur das ausgewählte Profil oder Skriptziel
- Beim Aktualisieren der Skript-Zielgröße bleibt die Rückmeldung auf der Ausgangsseite sichtbar. Das Skript selbst wird dabei nicht gestartet.
- Eine manuelle Berechnung entfernt die zugehörige Vormerkung, sobald das Ergebnis erfolgreich gespeichert ist. Wartende und fehlgeschlagene Versuche sowie neu hinzugekommene Vormerkungen bleiben berücksichtigt.
- **↻ Alle** im Dashboard fordert eine Berechnung aller vorhandenen, eindeutig aufgelösten Mirror- und Skript-Zielverzeichnisse an
- manuell gestartete Jobs lösen keine automatische Größenberechnung aus
- automatische Größenberechnung entsteht nur nach beendeten Zeitplan-Jobs
- pro beendetem Zeitplan-Job wird nur das betroffene Profil oder Skriptziel vorgemerkt
- Berechnung startet nur, wenn keine Jobs laufen oder warten
- eingestelltes Ruhefenster wird berücksichtigt
- laufende oder wartende Größenberechnungen werden in der Warteschlange sichtbar
- ein Größenwert wird nur dann als **veraltet** markiert, wenn nach seiner letzten Prüfung ein echter, nicht als Dry-Run ausgeführter Job für dasselbe Ziel beendet wurde
- die Cache-Gültigkeit steuert weiterhin automatische Aktualisierungen, markiert einen Wert aber nicht allein wegen seines Alters als veraltet

Wichtige Einstellungen:

```text
SIZE_CACHE_TTL_SECONDS=21600
SIZE_CALC_TIMEOUT_SECONDS=1800
SIZE_CALC_MAX_PARALLEL=2
AUTO_SIZE_RECALC_ENABLED=1
AUTO_SIZE_IDLE_MINUTES=120
```

## Speicherplatz-Sperre

Die Speicherplatz-Sperre blockiert echte Mirror-Jobs, wenn das Mirror-Basisverzeichnis einen Grenzwert überschreitet. Standard:

```text
STORAGE_GUARD_ENABLED=1
STORAGE_GUARD_THRESHOLD_PERCENT=95
```

Dry-Runs und Benutzerskripte bleiben erlaubt. Die Einstellungen befinden sich unter **System -> Einstellungen -> Mirror-Speicher**.

## Healthchecks

Automatische Prüfungen laufen unabhängig vom Zeitplan für Mirror-Jobs. Bis zu vier Prüfungen laufen gleichzeitig. Bei einer laufenden Prüfung für denselben Eintrag liefert ein zusätzlicher API-Start HTTP 409.

Unter **Healthchecks** stellst du je Ziel ein, wie viele aufeinanderfolgende Fehler einen Alarm und wie viele Erfolge eine Entwarnung auslösen. Beide Werte liegen zwischen 1 und 10. Standard und bisherige Installationen verwenden jeweils 1. Alle Versuche innerhalb einer Prüfung zählen zusammen als ein Ergebnis. Manuelle Prüfungen zählen mit. Bei einem Intervall von fünf Minuten und einem Grenzwert von zwei folgt der Alarm frühestens nach dem zweiten fehlgeschlagenen Prüflauf. Der Verlauf zeigt die letzten 20 Ergebnisse mit Zeitpunkt, Latenz, Versuchszahl und gegebenenfalls Fehlermeldung. Bei einem Ziel- oder Methodenwechsel oder einem anderen erwarteten Status beginnt der Verlauf neu.

Healthchecks unterstützen drei Prüfarten:

- **HTTP/HTTPS (GET oder HEAD):** prüft eine URL, den erwarteten HTTP-Status und die Antwortzeit.
- **FTP:** prüft ausschließlich, ob auf dem Ziel ein FTP-Dienst mit einer syntaktisch gültigen FTP-Antwort reagiert. Es erfolgt weder eine Anmeldung noch eine Verzeichnisprüfung. Bei Eingabe eines Hostnamens, einer IPv4-Adresse oder `Host:Port` ohne Protokoll wird `ftp://` automatisch ergänzt. Ein vorhandener Pfad bleibt in der gespeicherten URL erhalten, wird für den Erreichbarkeitstest aber bewusst nicht geprüft. FTP-Antwortcode und Latenz werden gespeichert; Zugangsdaten innerhalb der FTP-URL sind nicht zulässig.
- **Ping (ICMP):** prüft einen Hostnamen oder eine IP-Adresse mit einer einzelnen ICMP-Echo-Anfrage und erfasst die Latenz. Für Ping werden weder Protokoll, Port noch Pfad angegeben.

Private und lokale Ziele müssen pro Healthcheck ausdrücklich freigegeben werden. Ping verwendet das im Container installierte `iputils-ping`; der Container erhält dafür ausschließlich die Linux-Capability `NET_RAW`. Zeitplan, manuelle Ausführung, Benachrichtigung und API funktionieren bei allen Prüfarten identisch.

Beispiele:

```text
http://mirror.local/debian/dists/bookworm/Release
ftp://ftp.example.org/debian
```

Sie können regelmäßig laufen und bei Fehlern Benachrichtigungen auslösen. Nach einem Fehler kann zusätzlich genau einmal eine Recovery-Benachrichtigung gesendet werden, sobald das Ziel wieder erreichbar ist; dauerhaft erfolgreiche oder weiterhin fehlerhafte Prüfungen erzeugen dadurch keine wiederholten Meldungen. Fehler- und Recovery-Benachrichtigungen sind getrennt konfigurierbar. Auf dem Dashboard werden Status, letzte Prüfung, URL und die zuletzt gemessene Latenz angezeigt. Die Healthcheck-Liste und das Bearbeitungsformular sind für schmale Displays kompakt angeordnet.

Vorübergehende Netzwerkfehler (auch „Network is unreachable“), Zeitüberschreitungen, verlorene Ping-Pakete und HTTP 502/503/504 werden mit insgesamt höchstens drei Versuchen bestätigt. Zwischen den Versuchen liegen 1 und 2 Sekunden Pause; nach einem erfolgreichen Versuch endet die Prüfung sofort. Bis dahin werden weder Fehlerstatus noch Fehler-/Recovery-Nachrichten gespeichert oder gesendet. Der konfigurierte Timeout gilt je Versuch, sodass die vollständige Bestätigung länger dauern kann; Ping erhält zusätzlich bis zu zwei Sekunden Prozessreserve je Versuch. Dauerhafte Zertifikats-, Zielvalidierungs- oder HTTP-Statusfehler werden nicht als erfolgreich gewertet. Scheitert die Bestätigung, bleibt die bestehende einmalige Fehler-/Recovery-Meldung aktiv. Die API-Antwort enthält außerdem die tatsächlich ausgeführte Anzahl `attempts`. „Network is unreachable“ beschreibt einen nicht verfügbaren Netzwerkweg vom DebMirror-Prozess zum Ziel; es beweist keinen Ausfall des Zielservers.

## Benachrichtigungen

Unter **Betrieb -> Benachrichtigungen** können SMTP-Mail, Telegram und Discord konfiguriert werden. **Dry-Run-Jobs sind reine Testläufe und versenden grundsätzlich keine Job-Benachrichtigungen**, unabhängig davon, ob sie erfolgreich sind oder fehlschlagen. Für Healthchecks lassen sich Fehlerbenachrichtigungen und die einmalige Meldung bei erneuter Erreichbarkeit getrennt aktivieren. Geheimwerte wie SMTP-Passwort, Telegram-Bot-Token und Discord-Webhook werden nicht im Formular angezeigt. Neue Eingaben ersetzen den gespeicherten Wert; leere Felder behalten den vorhandenen Wert. Die Verschlüsselung verwendet einen separaten Datenschlüssel unter `/app/data/notification-secrets.key`. Derselbe persistente Schlüssel schützt auch gespeicherte Remote-Passwörter von Mirror-Profilen. Er liegt im Datenverzeichnis, wird in Vollbackups aufgenommen und beim Restore gemeinsam mit Datenbank und Einstellungen wiederhergestellt. Bestehende ältere `enc:v1`-Werte werden beim Start auf das neue Format migriert, sofern sie mit dem bisherigen `APP_SECRET_KEY` noch entschlüsselt werden können.

## Systembereiche

### Einstellungen

Zentrale Systemeinstellungen für Jobs, Warteschlange, Protokoll-Aufbewahrung, Dashboard-Limits, Größenberechnung, Zeitzone, Container-Prüfung und Mirror-Speicher. Unter **Jobs / Protokolle** können Admins abgeschlossene Protokolle gezielt auswählen und vollständig löschen oder die Aufbewahrungsfrist sofort anwenden. Dabei werden die Protokolldatei und der zugehörige Datenbankeintrag gemeinsam entfernt. Sprache und Darstellung werden benutzerbezogen unter **Persönliche Einstellungen** gespeichert.

### Generator-Einstellungen

Die Seite ist in zwei gleichwertige Bereiche geteilt: links **Suchpfad-Variablen**, rechts **Generator-Konfiguration**. Auf schmalen Displays werden beide Blöcke untereinander dargestellt.

- **Suchpfad-Variablen**: ein relativer Pfad pro Zeile; nur Pfade innerhalb der geprüften Basisadresse sind zulässig. Speichern und Zurücksetzen wirken ausschließlich auf diese Liste. Die eingebauten Standardwerte werden unter dem Eingabefeld dauerhaft als Text angezeigt und müssen nicht aufgeklappt werden.
- **Generator-Konfiguration**: JSON-Definition der vorbereiteten Distributionsgruppen mit `label`, `method`, `host`, `root_path`, `releases`, `components` und `archs`. Speichern und Zurücksetzen wirken ausschließlich auf die JSON-Konfiguration.

Beide Eingaben werden serverseitig validiert. Fehler in einem Block verändern den jeweils anderen Block nicht.

### Backup / Wiederherstellen

Erstellt und verwaltet WebUI-Vollbackups. Neue Backups werden als `.dmmbackup` mit AES-256-GCM verschlüsselt; das notwendige Backup-Passwort muss mindestens zwölf Zeichen lang sein, wird nicht gespeichert und ist beim Restore erneut erforderlich. Enthalten sind Datenbank, Einstellungen, der separate Verschlüsselungs-Schlüssel für Benachrichtigungs- und Mirror-Zugangsdaten, Keyrings, Import-Skripte, Benutzerskripte sowie die verwalteten SSH-Privatschlüssel und `known_hosts`. Beim Restore wird der Verschlüsselungs-Schlüssel gemeinsam mit Datenbank und `settings.json` eingespielt. SSH-Verzeichnisse werden mit Modus `0700`, private Schlüssel und `known_hosts` mit `0600` wiederhergestellt. Vor dem Backup werden gespeicherte Geheimwerte geprüft; bei nicht entschlüsselbaren Werten wird das Backup abgebrochen. Alte unverschlüsselte `.zip`-Backups bleiben lesbar, werden in der Oberfläche jedoch deutlich als Legacy-Backup markiert. Der Restore begrenzt Anzahl, Einzelgröße, Gesamtgröße und Kompressionsverhältnis der Einträge und weist symbolische Links sowie Sonderdateien ab. Große Mirror-Daten unter `/mirror` werden bewusst nicht gesichert.

### Konfig Export/Import

Exportiert und importiert Konfigurationsdaten wie Mirror-Profile, Healthchecks, Zeitpläne, Generator-Konfiguration und nicht-sensitive Einstellungen. Benachrichtigungs-Geheimwerte, Remote-Passwörter und der Inhalt privater SSH-Schlüssel werden nicht in den normalen Konfigurations-Export aufgenommen. SSH-Profilzuordnungen werden exportiert; nach einem reinen Konfigurationsimport muss der referenzierte Schlüssel vorhanden sein. Für einen vollständigen Serverwechsel ist das Vollbackup vorgesehen.

### Benutzerverwaltung

Rollen:

```text
admin  volle Verwaltung
user   rein betrachtender Zugriff
```

Normale Benutzer dürfen keine kritischen Änderungen durchführen und keine Jobs starten oder stoppen. Im Bereich **System -> Benutzerverwaltung** befinden sich zusätzlich der eigene Admin-Zugang, die Passwortänderung und der Hinweis zum Shell-Notfallskript. Sprache und Darstellung können beim Anlegen oder Bearbeiten jedes Benutzers individuell gesetzt werden.


Beim Zusammenführen eines Vollbackups mit einer vorhandenen Installation müssen die Verschlüsselungsschlüssel zusammenpassen, solange vorhandene verschlüsselte Zugangsdaten erhalten bleiben. Ein inkompatibles Zusammenführen wird ab v1.0.4 vor der Änderung abgelehnt. Vor der Wiederherstellung müssen laufende und wartende Jobs und Prüfungen abgeschlossen sein. Währenddessen antwortet die Anwendung auf neue Anfragen mit HTTP 503. Plane im Datenverzeichnis zusätzlichen Platz für eine geschützte Kopie der Einstellungen, Schlüssel und Skripte ein. Bei einem abgefangenen Fehler setzt die Anwendung die SQLite-Transaktion zurück und stellt geänderte Dateien aus dieser Kopie wieder her. Scheitert auch das Zurücksetzen, bleibt die Kopie unter `restore-recovery-*` zur manuellen Wiederherstellung erhalten. Ein Stromausfall oder ein Prozessabbruch kann diesen Ablauf unterbrechen. Halte ein separates Vollbackup bereit.

### API

API-Tokens werden nur einmal beim Erstellen angezeigt und danach gehasht gespeichert. Neue Tokens besitzen eine frei wählbare Ablaufzeit und getrennte Berechtigungen für Lesen, Mirror-Jobs starten, Benutzerskripte starten, Jobs stoppen und Healthchecks ausführen. Tokens können aktiviert, deaktiviert und gelöscht werden. Bestehende Tokens aus Versionen vor v0.1.78 werden aus Kompatibilitätsgründen als weitreichende Legacy-Tokens übernommen und sollten nach dem Update durch minimal berechtigte Tokens ersetzt werden. Die REST-Schnittstelle umfasst:

```text
GET  /api/v1/status
GET  /api/v1/mirrors
GET  /api/v1/mirrors/<id>
POST /api/v1/mirrors/<id>/run
GET  /api/v1/jobs
GET  /api/v1/jobs/<id>
POST /api/v1/jobs/<id>/stop
GET  /api/v1/user-scripts
POST /api/v1/user-scripts/<name>/run
GET  /api/v1/schedules
GET  /api/v1/healthchecks
POST /api/v1/healthchecks/<id>/run
```

Schreibende API-Aktionen prüfen dieselben Aktiv-, Rollen-, Speicher- und Konfliktsperren wie die WebUI. Verschlüsselte Passwörter und Inhalte privater SSH-Schlüssel werden nicht ausgegeben.

## Sicherheit

- keine freie Shell-Eingabe in der WebUI
- Benutzerskripte nur aus festem Verzeichnis
- Start-Sperren greifen im Backend, nicht nur in der Oberfläche
- Benutzerrollen trennen Admin- und Lesezugriff
- Benutzerpasswörter werden gehasht gespeichert
- Legacy-Adminwerte werden aus `settings.json` entfernt und in die SQLite-Benutzerverwaltung migriert
- Benachrichtigungs-Geheimwerte und Remote-Passwörter werden verschlüsselt gespeichert
- API-Tokens werden nur gehasht gespeichert
- Key-Fingerprints sollten gegen Hersteller-/Projekt-Dokumentation geprüft werden

Wichtig: Ab v0.1.67 verwendet die Anwendung für verschlüsselte Geheimwerte nicht mehr ausschließlich `APP_SECRET_KEY`, sondern den persistenten Schlüssel `/app/data/notification-secrets.key`. Ab v0.1.70 schützt dieser Schlüssel zusätzlich Remote-Passwörter von Mirror-Profilen. Er ist Bestandteil neu erstellter Vollbackups. Alte Backups ohne diesen Schlüssel können verschlüsselte Zugangsdaten nach einer Neuinstallation nur dann lesen, wenn der damalige `APP_SECRET_KEY` noch vorhanden ist; andernfalls müssen die betroffenen Geheimwerte einmal neu gesetzt und danach erneut gesichert werden.

### Sicherheitsmodell ab v0.1.78

- Die Ersteinrichtung unter `/setup` ist nach Anlage des ersten Benutzers endgültig geschlossen; URL-Parameter können sie nicht erneut öffnen.
- Jede Sitzung ist an Benutzer-ID, Benutzername, Aktivstatus und eine serverseitige Sitzungsversionsnummer gebunden. Löschen, Deaktivieren, Rollenänderung oder Passwortänderung widerrufen bestehende Sitzungen sofort.
- Der letzte aktive Administrator kann nicht gelöscht, deaktiviert oder herabgestuft werden.
- Alle schreibenden WebUI-Anfragen sind durch CSRF-Tokens geschützt. API-Aufrufe verwenden stattdessen Bearer-Tokens mit Scopes.
- Fehlgeschlagene Anmeldungen werden pro Benutzer und Quell-IP begrenzt und im Ereignisprotokoll erfasst.
- Sitzungen laufen standardmäßig nach zwölf Stunden ab. `APP_HTTPS_ONLY=1` setzt sichere Cookies und erzwingt den vorgesehenen HTTPS-Betrieb; bei einem Reverse-Proxy müssen `TRUST_PROXY_HEADERS` und `TRUSTED_HOSTS` korrekt gesetzt sein.
- Sicherheitsheader verhindern Framing, MIME-Sniffing und unnötige Browserberechtigungen. Dynamische Antworten werden nicht zwischengespeichert.
- URL-Importe und externe Webhooks blockieren standardmäßig private, lokale, Link-Local- und reservierte Zieladressen. Lokale Healthchecks müssen pro Eintrag ausdrücklich erlaubt werden; weitere interne Ziele können eng über `OUTBOUND_PRIVATE_HOST_ALLOWLIST` freigegeben werden.
- OpenPGP-Vertrauensbindungen verwenden ausschließlich vollständige 40-stellige Fingerprints. Eindeutig auflösbare ältere Kurz-IDs werden automatisch migriert, unklare Kurz-IDs entfernt und als Ereignis gemeldet.
- Die automatische Annahme neuer SSH-Hostschlüssel ist für neue Profile standardmäßig aus. Der erste Hostschlüssel sollte kontrolliert in `known_hosts` aufgenommen werden.
- Verwaltungs-, Datenbank-, Schlüssel-, Log- und Backup-Dateien werden mit restriktiver `umask` und Besitzerrechten angelegt. Der Container startet mit `no-new-privileges`, begrenzten Linux-Capabilities und PID-Limit.
- Mirror-Jobs und Benutzerskripte mit konfiguriertem Ziel innerhalb von `MIRROR_BASE` laufen mit `umask 022`. Dadurch sind Repository-Dateien für den optionalen nginx-Dienst lesbar (Dateien üblicherweise `0644`, Verzeichnisse `0755`). Andere Benutzerskripte behalten `umask 077`. Beim Update auf v0.1.82 wird der vollständige vorhandene `MIRROR_BASE`-Baum einmalig im Hintergrund repariert; Pfade außerhalb davon bleiben unverändert.
- Direkter HTTP-Betrieb bleibt für abgeschottete Verwaltungsnetze technisch möglich, überträgt Zugangsdaten jedoch unverschlüsselt. Für produktive Nutzung ist ein HTTPS-Reverse-Proxy und eine Firewall-Begrenzung des WebUI-Ports erforderlich.

## Notfall: Admin-Passwort zurücksetzen

```bash
cd debmirror-manager
./set-admin-password.sh
```

Das Skript schreibt den Admin-Zugang direkt in die SQLite-Benutzerverwaltung.

## Hilfe

Die WebUI enthält eine Anleitung und separate Release Notes. Die Anleitung beschreibt die Funktionen des Projekts; die Versionshistorie steht ausschließlich in den Release Notes.

## Öffentliches Repository und festgelegte Abhängigkeiten

`.gitignore` und `.dockerignore` schließen lokale Konfigurationen, Datenbanken, Logs, Backups, Updatearchive, virtuelle Python-Umgebungen und weitere erzeugte Daten aus. Ein öffentliches Repository sollte nicht direkt aus einem produktiven Installationsverzeichnis initialisiert werden.

Die produktiven Python-Abhängigkeiten sind in `requirements.lock` mit festen Versionen und Paket-Hashes aufgelöst. Der Docker-Build installiert diese Lockdatei mit `--require-hashes`. Docker-Basisimages sind auf Version und Digest festgelegt. Debian-Pakete im Image werden weiterhin aus den signierten Distributionsquellen bezogen; eine vollständige Bit-für-Bit-Reproduzierbarkeit wird daher nicht behauptet.

Tests, Repository-Prüfungen, Abhängigkeitsprüfungen, Shell-Prüfungen, Compose-Validierung und Docker-Builds werden manuell mit den in `CONTRIBUTING.md` dokumentierten lokalen Befehlen ausgeführt.


Die Fußzeile jeder WebUI-Seite zeigt die installierte Version, das Veröffentlichungsdatum und die Projektlizenz.


### GitHub-Release-Prüfung

Die WebUI kann das öffentliche Repository `the-ab/DebMirror-Manager` automatisch auf ein neueres GitHub-Release prüfen. Standardmäßig erfolgt die Prüfung alle 24 Stunden. Intervall und Aktivierung werden unter **System → Einstellungen** festgelegt. **Update verfügbar** öffnet den passenden Release in einem neuen Browser-Tab; ohne neues Release wird **Version Aktuell** angezeigt. Die Funktion installiert keine Updates automatisch. Mit **Jetzt prüfen** kann jederzeit zusätzlich eine sofortige manuelle Prüfung gestartet werden, auch wenn die automatische Prüfung deaktiviert ist.
