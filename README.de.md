# Archive release preflight

[English](README.md) · [简体中文](README.zh-CN.md) · Deutsch

Ich nutze diesen Offline-Checker, um das ZIP zu prüfen, das ich teilen will. Er prüft Dateinamen und deklarierte Freigabebereiche gegen eine Policy, durchsucht PDF-Metadaten und Seitentext nach aufgelisteten Phrasen und rendert jede Seite, damit ich sie lesen kann. Der Report enthält den SHA-256-Digest des geprüften ZIPs.

## Das Beispiel ausführen

Getestet habe ich diese Befehle unter macOS mit Python 3.9 und 3.14. Ich führe sie im Wurzelverzeichnis des Repositorys aus, mit Python 3 und den Poppler-Befehlen `pdfinfo`, `pdftotext` und `pdftoppm` im Suchpfad. Meine Version von `pdfinfo` unterstützt `-custom`. Der Checker nutzt nur die Python-Standardbibliothek und diese drei Befehle.

```sh
work=$(mktemp -d)
python3 -B tests/make_example.py "$work/example.zip"
rc=0
XDG_CACHE_HOME="$work/cache" python3 -B inspect_bundle.py "$work/example.zip" --renders "$work/pages" || rc=$?
printf 'Inspector exit %s. Page images are in %s/pages/pdf-1/\n' "$rc" "$work"
test "$rc" -eq 1
```

Ich erwarte vier Befunde und Exit-Code 1. Ein schwarzer Balken verdeckt auf Seite 1 die Wörter `INTERNAL SAMPLE`, aber ich kann sie aus der Seite extrahieren und im Author-Feld des PDFs lesen. Seite 2 hat keinen extrahierbaren Text. Ihr Bild zeigt einen Zettel mit der Aufschrift HOLD. Das ZIP deklariert öffentliche Freigabe, während die Beispiel-Policy nur eingeschränkte Freigabe erlaubt. Die Seitenprüfung habe ich in [visual-review.md](visual-review.md) festgehalten, den Digest und die Entscheidung in [release-record.md](release-record.md).

## Ein anderes Bundle prüfen

[field-policy.csv](field-policy.csv) halte ich außerhalb des ZIPs. Ich nutze eine `allowed_file`-Zeile pro benötigtem PDF, eine `blocked_term`-Zeile pro zu suchender Phrase und eine `allowed_scope`-Zeile pro erlaubtem Bereich. Von jeder Art nehme ich mindestens eine auf. Dateinamen müssen exakt ihren relativen Pfaden entsprechen. Beim Abgleich von Phrasen ignoriere ich Groß- und Kleinschreibung, fasse Leerraum zusammen und akzeptiere äquivalente Unicode-Schreibweisen. In den PDF-Dokumentinformationen durchsuche ich sowohl die Feldnamen als auch ihre Werte.

Jede CSV halte ich bei höchstens 64 KiB. Ins ZIP lege ich eine UTF-8-Datei `sharing.csv` mit dem Header `path,scope` und einer Zeile pro Payload-Datei. Ich führe den Inspector-Befehl aus dem Beispiel mit dem Pfad zu meinem ZIP aus, wähle mit `--policy` meine Policy und gebe `--renders` ein neues Verzeichnis in einem bereits existierenden Elternverzeichnis. Der Report sagt mir, welches PDF zu welchem nummerierten Verzeichnis mit Seitenbildern gehört.

Exit-Code 0 nutze ich für eine abgeschlossene Prüfung ohne Befunde, Exit-Code 1 für Befunde, die eine Prüfung brauchen, und Exit-Code 2 für eine unvollständige Prüfung. Eine fehlende benötigte Datei oder Deklaration behandle ich als Befund. Wenn eine übergebene CSV nicht gelesen werden kann oder eine PDF-Prüfung fehlschlägt, bekomme ich Exit-Code 2 und nutze für den nächsten Versuch ein neues Render-Verzeichnis. Ich verwende ZIP-Einträge im Format stored oder deflated und erlaube höchstens 64 Einträge, 16 MiB für das ZIP, insgesamt 16 MiB Daten in den Einträgen und 20 Seiten pro PDF. Die Freigabe-CSV belegt einen Eintrag, damit bleibt Platz für höchstens 63 PDFs.

## Tests ausführen

```sh
tests/run.sh
```

Mit `PYTHON` kann ich einen Interpreter wählen. Die Testsuite baut ihre eigenen Beispiele. Für die PDF-Prüfungen nutze ich Poppler mit Unterstützung für die Option `-tsv` in `pdftotext`. Ist Pillow installiert, nehmen die Tests Stichproben aus den gespeicherten PNGs. Sonst nehmen sie Stichproben aus einem separaten Graustufen-Rendering. Fehlt Poppler, meldet die Suite die übersprungenen PDF-Prüfungen.

## Grenzen

Ich lese trotzdem jedes Seitenbild, auch Bilder auf Seiten, die zusätzlich auswählbaren Text haben. Der Checker hat keinen OCR- oder Schwärzungsschritt. Personenbezogene Daten außerhalb meiner Phrasenliste, in Anhängen, Annotationen, früheren Revisionen oder kodierten Metadaten kann ich übersehen. Den tatsächlichen Zugriff prüfe ich separat, weil die Freigabe-CSV nur eine Deklaration festhält.
