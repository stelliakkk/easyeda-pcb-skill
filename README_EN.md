# EasyEDA PCB Skill

[简体中文](README.md) · [Download](https://github.com/stelliakkk/easyeda-pcb-skill/releases/latest) · [CI](https://github.com/stelliakkk/easyeda-pcb-skill/actions)

One Agent Skill for EasyEDA Pro schematic design, placement, routing, review and manufacturing checks. Core offline checks use the Python 3.10+ standard library. Optional teardrop generation needs Shapely 2.x. Live operations prefer the built-in desktop CLI. The gateway extension is optional. Most technical guides and diagnostic messages are in Chinese.

![LED indicator continuity example](showcase/indicator.svg)

## New in 2.2.0

[Review notes](skills/easyeda-pcb/references/review-updates.md) cover centered round holes in rectangular plated pads, orthogonal branches, capacitor roles, line ID reconciliation and CLI documentation probes. The [optional teardrop CLI](https://github.com/stelliakkk/easyeda-teardrops) writes a new pre-pour two-layer copy and checks exported copper contours. It is experimental and has been exercised on selected 4.1.126 layouts.

## Try it offline

```sh
git clone https://github.com/stelliakkk/easyeda-pcb-skill.git
cd easyeda-pcb-skill/skills/easyeda-pcb
python -B -X utf8 scripts/doctor.py
python -B -X utf8 scripts/check.py examples/indicator/board.json --netlist examples/indicator/netlist.json --json
python -B -X utf8 scripts/check.py examples/indicator/open.json --netlist examples/indicator/netlist.json --gate --json
```

The first check returns a local PASS. In the second snapshot, trace T3 stops 62 mil short of the LED anode. Expect CU-OPEN on LED_A, BLOCKED and exit 1. With the intact board and --gate, the missing external evidence yields INCOMPLETE and exit 2. No real customer or personal PCB data is required.

## Install and connect

Copy the complete skills/easyeda-pcb directory or the extracted [release ZIP](https://github.com/stelliakkk/easyeda-pcb-skill/releases/latest/download/easyeda-pcb.zip) into your project's .agents/skills directory. Check that .agents/skills/easyeda-pcb/SKILL.md exists. Start a new session with a local Agent Skills host. For other hosts, follow their installation path conventions.

> Use $easyeda-pcb to review the active board in read-only mode. Confirm the project and document first. List potential shorts, opens, return path issues and missing evidence. Do not edit, refill or save.

Open the target page in EasyEDA Pro. From the skill folder run `python scripts/probe.py`. Set EASYEDA_CLI_PATH to an absolute path if necessary. The default auto mode uses CLI only unless you explicitly enable --allow-plugin and the CLI executable is absent. Use --via plugin for an already configured [upstream gateway](https://github.com/easyeda/easyeda-api-skill), or --via both to compare document identities. A timeout, ambiguous session or identity mismatch does not authorize switching channels. Never expose a gateway to the internet.

## Scope

- schem.py and rules.py cover schematic presets, BOM, ERC and preliminary electrical calculations. plan.py proposes coordinates. journal.py compares routing changes.
- snap.py and check.py require [normalized data](skills/easyeda-pcb/design.md), including actual copper geometry. The scripts do not directly parse arbitrary project archives.
- Gate exit codes are 0 PASS, 1 BLOCKED, 2 INCOMPLETE and 3 REVIEW. A PASS covers the supplied checks only. Verify native ERC/DRC, product safety, CAM net extraction, assembly and physical performance independently.
- Windows desktop 4.1.126 was probed read-only. Cross-platform CI covers offline tools and simulated channels only. The plugin and live editing are not required by CI.

Run `python tools/validate.py` and `python -m unittest discover -s skills/easyeda-pcb/tests -v` at the repository root. Two editor simulations need Node.js and skip when absent.

Community project, unaffiliated with EasyEDA. [MIT](LICENSE) · [Attribution](THIRD_PARTY_NOTICES.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)
