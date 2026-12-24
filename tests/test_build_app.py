"""The version for the Claude app: each skill must work with nothing but its own folder."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_app  # noqa: E402

NAMES = sorted(p.name for p in (ROOT / "plugin/skills").glob("at-*"))
RENDER = "plugin/skills/at-unterrichtsplanung/scripts/render_documents.py"


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("app")
    build_app.build(out)
    return out


@pytest.fixture
def desk(built, tmp_path):
    """An otherwise empty machine with one skill, set up by the commands its SKILL.md gives."""
    def open_skill(name: str):
        with zipfile.ZipFile(built / "einzeln" / f"{name}.zip") as z:
            z.extractall(tmp_path / "installed")
        folder, work = tmp_path / "installed" / name, tmp_path / "work"
        work.mkdir()
        text = (folder / "SKILL.md").read_text(encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "CLAUDE_PLUGIN_ROOT")}

        def run(command: str) -> str:
            r = subprocess.run(["bash", "-c", command], cwd=work, env=env, capture_output=True, text=True)
            assert r.returncode == 0, f"{command}\n{r.stdout}\n{r.stderr}"
            return r.stdout

        setup = re.search(r"```bash\n(SKILL=.+?)```", text, re.S).group(1)
        run(setup.replace("<voller Pfad des Ordners dieser Skill>", str(folder)))
        return work, text, run
    return open_skill


def test_plugin_zip_has_one_manifest_and_one_skill_file_per_skill(built):
    with zipfile.ZipFile(built / f"{build_app.NAME}.zip") as z:
        names = z.namelist()
    assert [n for n in names if n.endswith("plugin.json")] == [".claude-plugin/plugin.json"]
    assert sorted(n for n in names if n.endswith("SKILL.md")) == [f"skills/{n}/SKILL.md" for n in NAMES]
    assert len(names) < 5000 and not [n for n in names if "__pycache__" in n or n.startswith("bin/")]


@pytest.mark.parametrize("name", NAMES)
def test_skill_zip_is_complete(built, name):
    with zipfile.ZipFile(built / "einzeln" / f"{name}.zip") as z:
        names, text = set(z.namelist()), z.read(f"{name}/SKILL.md").decode("utf-8")
        everything = {n: z.read(n).decode("utf-8") for n in names if n.endswith(".md")}
    source = (ROOT / f"plugin/skills/{name}/SKILL.md").read_text(encoding="utf-8")
    assert text.split("---\n")[1] == source.split("---\n")[1]
    assert all(n.startswith(f"{name}/") for n in names)
    for doc in everything.values():
        for path in re.findall(r"plugin/[\w/.-]+\.(?:py|md|json)", doc):
            assert f"{name}/{path}" in names, path
    for path in re.findall(r"(?<![\w/])references/\w+\.md", text):
        assert f"{name}/{path}" in names, path
    assert f"{name}/plugin/data/bilder/LICENSE.md" in names


def test_same_input_gives_same_bytes(built, tmp_path):
    build_app.build(tmp_path)
    for path in built.rglob("*.zip"):
        assert path.read_bytes() == (tmp_path / path.relative_to(built)).read_bytes()


@pytest.mark.parametrize("name, program", [("at-uebungsmaterial", "uebungen"), ("at-elternbrief", "elternbrief"),
                                           ("at-leistungsfeststellung", "leistungsfeststellung"),
                                           ("at-jahresplanung", "jahresplan")])
def test_generators_work_alone(desk, name, program):
    work, text, run = desk(name)
    (work / "auftrag.json").write_text(re.search(r"```json\n(.+?)```", text, re.S).group(1), encoding="utf-8")
    run(f"python3 plugin/scripts/{program}.py auftrag.json -o out.json")
    run(f"python3 {RENDER} out.json --format docx --outdir fertig")
    assert len(list((work / "fertig").glob("*.docx"))) >= (1 if name == "at-jahresplanung" else 2)


@pytest.mark.parametrize("name", ["at-unterrichtsplanung", "at-differenzierung"])
def test_planning_works_alone(desk, name):
    work, _, run = desk(name)
    example = f"plugin/skills/{name}/references/example_lesson.json"
    run(f"python3 plugin/scripts/pruefe_verankerung.py {example}")
    run(f"python3 plugin/skills/{name}/scripts/render_documents.py {example} --format docx --outdir fertig")
    assert len(list((work / "fertig").glob("*.docx"))) >= 2


def test_adapting_a_word_file_works_alone(desk):
    from docx import Document
    work, _, run = desk("at-arbeitsblatt-anpassen")
    d = Document()
    d.add_paragraph("1. Rechne: 3 + 4 = ____")
    d.save(work / "blatt.docx")
    order = {"texte": {"a1": "1. Rechne: 5 + 4 = ____"},
             "einfuegen": [{"nach": "a1", "baustein": {"type": "bilder", "bilder": ["apfel"]}}]}
    (work / "neu.json").write_text(json.dumps(order), encoding="utf-8")
    run("python3 plugin/scripts/arbeitsblatt.py aendern blatt.docx neu.json -o neu.docx")
    assert "5 + 4" in run("python3 plugin/scripts/arbeitsblatt.py lesen neu.docx")


def test_figures_of_the_curriculum_and_own_material_are_found(desk):
    work, _, run = desk("at-unterrichtsplanung")
    (work / "docs/mathematik/K2").mkdir(parents=True)
    (work / "docs/mathematik/K2/brueche.md").write_text("Pizza teilen", encoding="utf-8")
    out = run("""python3 -c "
import sys, os
sys.path[:0] = ['plugin/scripts', 'plugin/skills/at-unterrichtsplanung/scripts']
import kompetenz as k, lesson_common as lc
paths = [a['pfad'] for f in ('SEK1.M', 'PRIM.M') for s in ('K1','K2','K3','K4','SCH1','SCH2','SCH3','SCH4')
         if s.startswith('K') == f.startswith('SEK')
         for x in k.finde_kompetenz(f, s) for a in x.get('abbildungen', [])]
os.environ['CLAUDE_PLUGIN_ROOT'] = '/nowhere'
print(all(lc.resolve_abbildung_path(p).is_file() for p in paths), len(paths))
print(lc.resolve_abbildung_path('data/bilder/woerter.json').is_file())
print([m['text'] for m in k.finde_lernaufgaben('SEK1.M', 'K2')])
" """)
    assert out.splitlines()[0].startswith("True") and out.splitlines()[1] == "True" and "Pizza teilen" in out


def test_single_skills_stay_within_200_files(built):
    for path in (built / "einzeln").glob("*.zip"):
        with zipfile.ZipFile(path) as z:
            assert len(z.namelist()) <= 200, path.name


def test_ahs_plan_works_alone_with_its_own_formulas(desk):
    """The images of the AHS curriculum are packed for the upload; the set-up must bring every one back."""
    from docx import Document
    work, _, run = desk("at-jahresplanung")
    folder = work / "plugin/data/abbildungen/NOR40281732"
    source = ROOT / "plugin/data/abbildungen/NOR40281732"
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == {p.name: p.read_bytes() for p in source.iterdir()}
    order = {"schulart": "ahs", "klasse": 3, "fach": "M", "land": "Wien", "schuljahr": "2027/28", "ahs_form": "gymnasium",
             "themen": [{"titel": "Formeln", "wochen": 3, "kompetenzen": ["K2"]}, {"art": "reserve"}]}
    (work / "auftrag.json").write_text(json.dumps(order), encoding="utf-8")
    run("python3 plugin/scripts/jahresplan.py auftrag.json -o plan.json")
    run(f"python3 {RENDER} plan.json --format docx --outdir fertig")
    plan = json.loads((work / "plan.json").read_text(encoding="utf-8"))
    used = {b["pfad"].rsplit("/", 1)[1] for s in plan["documents"][0]["sections"] for x in s["blocks"] for b in x.get("abbildungen", [])}
    document = Document(next((work / "fertig").glob("*.docx")))
    embedded = {r.target_part.blob for r in document.part.rels.values() if "image" in r.reltype}
    assert len(used) > 20 and embedded == {(source / name).read_bytes() for name in used}
    html = next((work / "fertig").glob("*.html")).read_text(encoding="utf-8")
    assert "Abbildung fehlt" not in html and "NOR40281732" in html and "NOR40271471" not in html
