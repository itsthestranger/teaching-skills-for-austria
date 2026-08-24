# Using your own material

The skills can read your own teaching material and draw on it — but never as if it were official.

Put your documents in the `docs/` folder **of your working directory**, organised by subject and
stage:

```
docs/mathematik/K2/bruchrechnen.md
docs/sachunterricht/SCH4/oekosysteme.md
```

## How your material is treated

It stays **visibly separated from the curriculum content**. In a generated document, anything drawn
from your folder is labelled as *Lehrkraft-Material (nicht amtlich)* — teacher material, not
official — and carries the file it came from. It is never bundled, never shipped and never passed
on. Rights and authorship stay with you.

## Where `docs/` is resolved

`docs/` is resolved **relative to your working directory**, not inside the installed plugin. So work
in your own directory and create `docs/` there. You do not need to download this repository to
install the plugin; if you clone it for development, do not start Claude inside the clone — it has
its own `docs/` folder containing only the instructions.

Folder conventions, supported formats and the limits (2 MiB per file, 20 files, 4000 tokens) are
documented in [`docs/README.md`](../docs/README.md) — that page is in German, because it is the one
teachers see in their own working folder.

The engineering notes on how the dataset was built live separately in `data-pipeline/notes/` and are
never read by the skills.
