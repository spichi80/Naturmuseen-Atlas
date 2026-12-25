# Naturmuseen Atlas 2.1

[Öffentliche Website](https://spichi80.github.io/Naturmuseen-Atlas/)

## Aktualisierung
Der Workflow ruft täglich um 04:17 UTC (05:17 Schweizer Winterzeit, 06:17 Sommerzeit) die registrierten offiziellen Museumsquellen ab. Er kann unter Actions manuell gestartet werden. Bei relevanten Änderungen an Software oder Register laufen Tests, ein Pages-Build und eine neue Abfrage. GitHub kann geplante Läufe verzögern oder nach längerer Inaktivität deaktivieren.

Die Website liest den zentral veröffentlichten `data/snapshot.json` direkt aus dem öffentlichen GitHub-Repository. Zusätzlich fordert der Workflow nach der Speicherung über die offizielle Pages-API einen erneuten Branch-Build an (Berechtigung pages: write). Ist der direkte Zugriff auf das öffentliche Repository nicht möglich, nutzt die Seite die GitHub-Inhalts-API oder den veröffentlichten Pages-Datenstand und zeigt dessen Herkunft an. Der Snapshot enthält keine privaten Daten.

## Datenqualität
`data/museums.json` ist ein **erweitertes, nicht nachweislich vollständiges Register**. Pro Museum sind Website und optionale offizielle Agenda-URLs hinterlegt. Der Scanner respektiert robots.txt, prüft nur HTTPS-HTML derselben offiziellen Domain, begrenzt die Zahl der Seiten und übernimmt JSON-LD-Events sowie klar strukturierte Datumsangaben der spezialisierten Parser (St. Gallen, Frauenfeld). Die HTML-Parser sind layoutabhängig und mit synthetischen Beispielen getestet; PDF-Programme und dynamisch geladene Kalender sind nicht abgedeckt. Der Status zeigt Erfolg, nicht auslesbare Quellen und Abruffehler. Eine erreichbare Website ist kein Beweis vollständiger Abdeckung. Abgelaufene und nicht mehr gefundene Termine werden nicht gelöscht; letzte bestätigte Angaben bleiben historisch erhalten. Ein unbekanntes Ende wird nicht erfunden und erscheint ausdrücklich als unbestätigt.

Die Startdaten von Version 1.0 bleiben gekennzeichnet; am 25.12.2026 recherchierte Einträge aus St. Gallen und Frauenfeld sind mit Quellen ergänzt. Mit der alten Version selbst erstellte Browserdaten werden aus dem ursprünglichen localStorage separat angezeigt und können exportiert werden. Sie werden nicht automatisch veröffentlicht.

## Tests und Pflege
`python -m unittest discover -s tests -v` prüft Datumsextraktion, Quellen-Domain und Änderungserkennung.
`python scripts/update.py` startet den Scan (Internetzugriff erforderlich).
- `data/status.json`: letzte Prüfungen pro Museum und Quelle
- `data/events.json`: Ereignisse inkl. Quelle und Prüfdatum
- `data/changes.json`: neue und geänderte Einträge
- `data/snapshot.json`: konsistenter öffentlicher Datenstand
- `backup/v1-2026-12-25`: bisherige Version vor dem Upgrade

Die 200-km-Auswahl ist noch nicht geodätisch validiert. Weitere Museen, museumspezifische Parser und redaktionelle Qualitätssicherung müssen ergänzt werden.

## 2.1 – Erweitertes Naturregister (25.12.2026)
Das Register umfasst 158 Einrichtungen, davon 147 in allen 26 Schweizer Kantonen und 11 bisherige Einträge im Ausland. Kategorien sind mehrfach zuordenbar. Neben Naturmuseen sind botanische Gärten, thematische botanische Ausstellungen, Zoos, Tier- und Wildparks, Tierfreigehege, Aquarien, Jagd/Fischerei sowie Geologie und Naturzentren enthalten. Die Kategorien ordnen Einrichtungen ein; bei gemischten Museen sind nicht alle Termine zwingend naturkundlich.

`data/coverage.json` dokumentiert die Verzeichnisquellen und die Grenzen der Abdeckung. Ein Verzeichnislink ist nicht automatisch eine offizielle Terminquelle. 13 Einrichtungen verfügen zum Zeitpunkt des Upgrades noch über keine eindeutig zugeordnete Betreiber-Terminquelle; sie werden transparent als Verzeichnis-Einträge gekennzeichnet. Die tägliche Abfrage prüft diese Verzeichnisse, prüft Betreiber-Webseiten mit mehreren begrenzten Arbeitern pro Domain-Gruppe und protokolliert Änderungen an Verzeichnislinks separat. Änderungen sind ein Hinweis zur redaktionellen Prüfung, keine automatische Aussage über eine neu eröffnete oder geschlossene Institution. Nicht erkannte Termine werden nicht als fehlende Veranstaltungen interpretiert.

Zusätzlich wurden belegte botanische und jagdbezogene Sonderausstellungen sowie Führungen ergänzt. Die Parser für den Botanischen Garten Zürich und Urnäsch ergänzen die bestehenden Parser; JSON-LD NewsArticle wird bei geeigneten Betreiberquellen als Aktualität mit Publikationsdatum erkannt. Der Datumsfilter ist kein Öffnungszeiten- oder Buchbarkeitsfilter.

Bei einem Push mit Register- oder Scanneränderungen wird zuerst die aktualisierte Seite veröffentlicht, danach die Prüfung ausgeführt und ein neuer Snapshot gespeichert. Beim nächsten planmässigen Lauf wird der erweiterte Bestand erneut abgefragt.
