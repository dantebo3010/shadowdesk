---
description: Install every shadowdesk stack component at its pinned version, then check each one
allowed-tools: Bash(shadowdesk setup:*), Bash(shadowdesk doctor:*)
---

Set up the full shadowdesk stack and report the result:

1. Run `shadowdesk setup --print` and show the user what will be fetched and how each piece is pinned. Ask before going on: setup installs Python packages into shadowdesk's environment and binaries into `~/.shadowdesk/bin`, and building sigc takes several minutes.
2. Run `shadowdesk setup`. It never asks for a key; do not ask the user for one either.
3. Run `shadowdesk doctor` and report each component as working or not, with its one-line fix.
4. Say what the stack desk is (`~/.shadowdesk/desk/stack.yaml`, synthetic data, offline) and that `shadowdesk sim ~/.shadowdesk/desk/stack.yaml --out runs` runs it.

If the `shadowdesk` command is missing, suggest `uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk` first. Remind the user: not investment advice; shadowdesk is software they run themselves.
