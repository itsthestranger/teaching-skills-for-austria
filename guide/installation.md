# Installation

You need two things: a **paid Claude subscription** (Pro, Max, Team or Enterprise — the free tier
has no plugins) and **Claude Code**. Claude Code is also built into the Claude desktop app under the
**Code** tab, so a terminal is not required. The plugin does not run in ordinary Claude chat.

## Where it runs

| Environment | |
|---|---|
| Claude Code in the terminal | ✓ |
| Claude desktop app, **Code** tab | ✓ |
| Claude Code over SSH | ✓ |
| Claude Code in the browser (cloud session) | only if the plugin is registered in the project repository — not described here |
| **Cowork** (`Customize → Plugins`) | ✓ per Anthropic's documentation; not tested for this plugin |
| Claude chat (**Chat** tab, `claude.ai`) | — chat does not use plugins |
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
