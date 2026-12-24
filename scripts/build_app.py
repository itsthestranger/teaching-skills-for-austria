#!/usr/bin/env python3
"""Build the version for the Claude app, in which every skill carries all files it needs.

    python3 scripts/build_app.py [--outdir dist]

In Claude chat only a skill's own folder is certain to be available, but the skills here share
programs, data and instructions. This script copies the shared files into every skill, so that nothing
is maintained twice. It writes:

    teaching-skills-austria-app.zip    the plugin with all skills ("Upload plugin")
    einzeln/at-....zip                 each skill alone ("Upload skill")

Inside a skill the shared files keep their usual paths under `plugin/`; a short section added to its
SKILL.md says how to reach them. Frontmatter stays as it is. The same input gives the same bytes.

Pure stdlib, offline.
"""
from __future__ import annotations

import argparse
import io
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
NAME = "teaching-skills-austria-app"
SKIP = {"__pycache__", "LICENSE", "SKILL.md", ".gitkeep"}
#: Formula images shipped as one ZIP file that the set-up unpacks: one skill alone has at most 200 files, a
#: precaution, since the limit for uploads is not documented.
GEPACKT = ("data/abbildungen/NOR40281732",)
#: An upload may hold one SKILL.md per skill, so instructions of another skill get a different name.
OTHER_SKILL = re.compile(r"(plugin/skills/at-[a-z]+(?:-[a-z]+)*/)SKILL\.md")
SETUP = """
## Zuerst: Dateien dieser Skill einrichten

Alle Programme, Daten und Anleitungen liegen im Ordner dieser Skill (dort, wo diese `SKILL.md` liegt) unter
`plugin/`. Alle Pfade mit `plugin/…` in dieser Anleitung meinen diesen Ordner. Einmal je Gespräch, vor
dem ersten Befehl, im Arbeitsordner einrichten, nicht im Ordner der Skill:

```bash
SKILL="<voller Pfad des Ordners dieser Skill>"
[ -e plugin ] || { cp -r "$SKILL/plugin" . && chmod -R u+w plugin; }
for z in plugin/data/abbildungen/*.zip; do python3 -m zipfile -e "$z" "${z%.zip}"; done
python3 -c "import docx" || pip install python-docx
```

- Danach alle Befehle im Arbeitsordner ausführen; Aufträge und Ergebnisse dort ablegen. Hat eine andere Skill
  `plugin` schon eingerichtet, bleibt es: Der Inhalt ist derselbe.
- Lässt sich `python-docx` nicht installieren, gibt es nur die HTML-Fassung: dem Renderer `--format html`
  angeben und der Lehrkraft sagen, dass für Word-Dateien der Netzwerkzugriff in den Einstellungen von Claude
  fehlt. Kein Word-Dokument auf anderem Weg nachbauen.
- Lässt sich gar kein Programm ausführen, das sagen und auf die Einstellung „Codeausführung und Dateierstellung“
  verweisen. Aufgaben, Lösungen oder amtlichen Wortlaut dann nicht aus dem Kopf ersetzen.
- Dateien, die die Lehrkraft hochgeladen hat, mit ihrem vollen Pfad verwenden. Sollen sie als eigenes Material in eine
  Planung einfließen, sie nach `docs/<fach>/<stufe>/` im Arbeitsordner kopieren.
- Fertige Word-Dateien der Lehrkraft zum Herunterladen geben.
"""
README = """# AI Skills Unterrichtsplanung & Differenzierung (Fassung für die Claude-App)

Skills für Lehrkräfte in Österreich, Volksschule und Sekundarstufe I, nach dem Lehrplan 2023: das Schuljahr
und den Unterricht planen, differenzieren, Übungsblätter, eigene Arbeitsblätter anpassen, Schularbeiten und Tests entwerfen, Elternbriefe.

## Einrichten

1. In Claude unter Einstellungen → Funktionen (Settings → Capabilities) die Codeausführung und Dateierstellung einschalten.
2. Unter Anpassen (Customize) → Hinzufügen (Add) → Plugin hochladen (Upload plugin) diese ZIP-Datei auswählen.
3. Einen neuen Chat beginnen und in eigenen Worten sagen, was gebraucht wird, z. B. „Übungsblatt Einmaleins,
   3er-Reihe, 3. Schulstufe“.

Die Bezeichnungen in den Menüs können abweichen. Bitte keine Namen, Noten oder andere Daten von Kindern eingeben.

Alles, was entsteht, ist ein Entwurf und vor dem Einsatz fachlich zu prüfen. Kein amtliches Angebot. Quellen, Lizenz und
Quelltext: https://github.com/itsthestranger/teaching-skills-for-austria
"""


def _files(folder: Path) -> list[Path]:
    return [p for p in sorted(folder.rglob("*"))
            if p.is_file() and not SKIP & set(p.relative_to(folder).parts) and p.suffix != ".pyc"]


def _shared() -> dict[str, bytes]:
    """The files every skill gets, identical in all of them."""
    out = {}
    for folder in (PLUGIN / "scripts", PLUGIN / "data", PLUGIN / "skills"):
        out.update({f"plugin/{p.relative_to(PLUGIN).as_posix()}": p.read_bytes() for p in _files(folder)})
    for ordner in GEPACKT:
        bilder = {name: out.pop(name) for name in list(out) if name.startswith(f"plugin/{ordner}/")}
        out[f"plugin/{ordner}.zip"] = _zip({name.rsplit("/", 1)[1]: data for name, data in bilder.items()})
    # the licence of the pictures travels with them; only the copies of our own licence are skipped
    for skill in sorted((PLUGIN / "skills").glob("at-*")):
        text = OTHER_SKILL.sub(r"\1ANLEITUNG.md", (skill / "SKILL.md").read_text(encoding="utf-8"))
        out[f"plugin/skills/{skill.name}/ANLEITUNG.md"] = text.encode("utf-8")
    return out


def app_skill_text(text: str) -> str:
    """SKILL.md for the app: same frontmatter, the set-up section right after the title."""
    _, front, body = text.split("---\n", 2)
    body = OTHER_SKILL.sub(r"\1ANLEITUNG.md", body)
    title = re.search(r"^# .+\n", body, re.M)
    if not title:
        raise ValueError("SKILL.md has no title to put the set-up section after")
    return f"---\n{front}---\n{body[:title.end()]}{SETUP}{body[title.end():]}"


def skills() -> dict[str, dict[str, bytes]]:
    """Every skill as {path inside its folder: content}."""
    shared, out = _shared(), {}
    for folder in sorted((PLUGIN / "skills").glob("at-*")):
        own = {f"references/{p.relative_to(folder / 'references').as_posix()}": p.read_bytes()
               for p in _files(folder / "references")}
        text = app_skill_text((folder / "SKILL.md").read_text(encoding="utf-8"))
        out[folder.name] = {"SKILL.md": text.encode("utf-8"), "NOTICE": (ROOT / "NOTICE").read_bytes(),
                            "LICENSE": (folder / "LICENSE").read_bytes(), **own, **shared}
    return out


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[name])
    return buffer.getvalue()


def _write(path: Path, files: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_zip(files))


def build(outdir: Path) -> list[Path]:
    everything = skills()
    plugin = {".claude-plugin/plugin.json": (PLUGIN / ".claude-plugin/plugin.json").read_bytes(),
              "README.md": README.encode("utf-8"), "LICENSE": (ROOT / "LICENSE").read_bytes(),
              "NOTICE": (ROOT / "NOTICE").read_bytes()}
    written = []
    for name, files in everything.items():
        plugin.update({f"skills/{name}/{p}": data for p, data in files.items()})
        path = outdir / "einzeln" / f"{name}.zip"
        _write(path, {f"{name}/{p}": data for p, data in files.items()})
        written.append(path)
    path = outdir / f"{NAME}.zip"
    _write(path, plugin)
    return [path, *written]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", type=Path, default=ROOT / "dist")
    for path in build(ap.parse_args().outdir):
        with zipfile.ZipFile(path) as z:
            print(f"{path}  {path.stat().st_size / 1e6:.1f} MB, {len(z.namelist())} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
