# Terminal demo

`shadowdesk-demo.svg` is a recording of [`demo.sh`](demo.sh): the install,
`shadowdesk setup`, `shadowdesk doctor`, then, offline, a sim of the stack
desk, journal verification, the knowledge base and the MCP tools. The text is
exactly what the commands printed, with the home folder written as `~`. Long
steps (building sigc takes minutes the first time) are shortened to a pause.

| File | What |
|---|---|
| `demo.sh` | The session. Run it yourself with `bash demo/demo.sh`; it installs shadowdesk and runs setup, like the README's install |
| `record.sh` | Runs `demo.sh` in a fresh, empty HOME and renders the SVG (`make demo`) |
| `render_svg.py` | Turns the recorded transcript into the animated SVG (standard library only) |
| `shadowdesk-demo.svg` | The recording shown in the README |

To record it again you need uv, Python 3.12, `cargo` and Go on `PATH`, and
network access for the install and setup steps. Everything after setup runs
offline. `record.sh` keeps your uv, cargo and Go caches, so a second recording
takes under a minute.

`record.sh` installs the checkout in front of you (`SHADOWDESK_SRC`, default
this repository's folder), so the recording shows that code; the install line
on screen is the README's, which installs the same code from GitHub.

Prices in the demo are synthetic. Not investment advice.
