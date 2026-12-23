# Installation

There are two ways: in **Claude Code** (routes A and B; needs a paid subscription, and is also built into the Claude
desktop app under the **Code** tab, so a terminal is not required), or in the ordinary **Claude chat** with a
separate ZIP file (route C).

## Where it runs

| Environment | |
|---|---|
| Claude Code in the terminal | ✓ |
| Claude desktop app, **Code** tab | ✓ |
| Claude Code over SSH | ✓ |
| Claude Code in the browser (cloud session) | only if the plugin is registered in the project repository — not described here |
| **Cowork** (`Customize → Plugins`) | ✓ per Anthropic's documentation; not tested for this plugin |
| Claude chat (web, desktop, mobile) | with the app version, route C; tried in the Android app on 23 December 2026 (practice sheet, letter to parents, lesson plan); on all plans per Anthropic's documentation |
| WSL sessions on Windows | — plugins are not available there |

## A) Claude desktop app, no terminal

1. Open the Claude app and switch to the **Code** tab (the app has **Chat**, **Cowork**, **Code**).
2. Choose a folder to work in. Your generated documents will end up there.
3. Next to the input field, click **+** → **Plugins** → **Add plugin**.
4. Add the marketplace address: `itsthestranger/teaching-skills-for-austria`
5. Install the plugin **AI Skills Unterrichtsplanung & Differenzierung**.

If the plugin browser offers no field for a marketplace address, run the first command from route B
once. The desktop app and the CLI share one configuration, so the marketplace then appears in the
browser. Under **+** → **Plugins** → **Manage plugins** you can disable or remove the plugin later.

## B) Claude Code in the terminal

Two commands, without cloning this repository:

```bash
claude plugin marketplace add itsthestranger/teaching-skills-for-austria
claude plugin install teaching-skills-austria@teaching-skills-austria
```

The same works inside a running session with `/plugin marketplace add …` and `/plugin install …`.
If the installation reports *"Run /reload-plugins to activate"*, run `/reload-plugins`.

## C) Claude chat, with the app version

Chat is only certain to see a skill's own folder, and the skills in this repository share files. The app version
is the same plugin with those files copied into every skill. Download `teaching-skills-austria-app.zip` from the
[latest release](https://github.com/itsthestranger/teaching-skills-for-austria/releases/latest); a one-page guide in German
for teachers is in [`anleitung-claude-app.md`](anleitung-claude-app.md). To build the ZIP yourself instead (Python, nothing else needed):

```bash
python3 scripts/build_app.py
```

1. In Claude, open **Settings → Capabilities** and switch on code execution and file creation.
2. Open **Customize → Add → Upload plugin** and choose `teaching-skills-austria-app.zip`.
   If only single skills can be uploaded, build them as above and use the files in `dist/einzeln/`.
3. Start a new chat and ask, for example: „Übungsblatt Einmaleins, 3er-Reihe, 3. Schulstufe".

**On a phone:** install once in the browser at claude.ai (Chrome: **⋮ → Desktop site**), signed in with the same account.
Afterwards the skills work in new chats in the Android app.

Do not install both versions in the same place, or every skill appears twice. Menu names may differ. Word files need
network access in Claude's settings if `python-docx` is not already there; otherwise you get HTML.

## Afterwards

A request in plain language is enough — the matching skill loads automatically. Ask in German; the
skills and every generated document are in German.

For **DOCX** output, `python-docx` is installed on the first render. If that fails (no network
access, for instance), the skills still produce HTML. You lose the Word file, not the content.

## Do not work inside a clone of this repository

You do not need to download this repository in order to install the plugin. If you do clone it for
development, do not start Claude inside the clone: the skills resolve
[`docs/`](your-material.md) relative to your working directory, and this repository has its
own `docs/` folder that contains only the instructions.
