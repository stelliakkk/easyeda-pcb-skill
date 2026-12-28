# EasyEDA PCB Skill

[简体中文](README.md) · [Download](https://github.com/stelliakkk/easyeda-pcb-skill/releases/latest) · [CI](https://github.com/stelliakkk/easyeda-pcb-skill/actions)

One Agent Skill for EasyEDA Pro schematic design, placement, routing, review and manufacturing checks. Core offline checks use the Python 3.10+ standard library. Optional teardrop generation needs Shapely 2.x. Live operations prefer the built-in desktop CLI. The gateway extension is optional. Most technical guides and diagnostic messages are in Chinese.

![LED indicator continuity example](showcase/indicator.svg)

## High-speed design and focused checks in v2.3.0

| Stage | Guidance and automated checks | What needs independent review |
|---|---|---|
| Schematic and power | Verify device variants, pin maps, footprints, rails, protection and decoupling. Generate BOM and netlist data, run script ERC and estimate trace width and losses. | Datasheet limits, native ERC, thermal performance and physical measurements |
| Floorplan | Compare rectangular [board options](skills/easyeda-pcb/references/layout-plan.md), fixed anchors, keepouts, density and weighted distances. Invalid plans stop before generating coordinates. | Mechanical cutouts, cable access, 3D clearance and actual routability |
| Routing and copper | Reconcile edits by primitive ID. Screen supported copper geometry for opens, shorts, clearance and redundant segments. | Current loops, isolation, copper necks and complex copper shapes |
| High-speed paths | [Declare endpoints](skills/easyeda-pcb/references/high-speed.md), stack depths, reference layers and project limits. Measure layer and via lengths, series links, off-path copper, length spread, minimum pair gap, return-via proximity and plane coverage. | Actual impedance, delay, uncoupled regions, multi-domain returns and signal integrity |
| Appearance | Check component alignment and pitch by side and functional group. | Silkscreen readability, polarity, pin 1, mask openings and logo placement |
| Manufacturing | Check file inventory and evidence hashes. | Native DRC, fab DFM, independent CAM net extraction, DNP, stencil and assembly |

The geometry checker supports straight-segment trees with vias and surface-mount endpoints. Plane checks need actual filled polygons with voids. Use separate paths for each USB-C orientation. When upgrading snapshots with `diff_pairs` or `requires_high_speed`, supply `high_speed` constraints. Include `checks.high_speed` evidence for final review.

### Safe editing and optional tools

Reviews are read-only by default. Confirm document identity and recovery before writing. Use one writer and read back each batch. After a timeout, reconcile actual changes before resuming.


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

### Try the synthetic differential pair

```sh
python -B -X utf8 scripts/check.py examples/pair.json --hs-only --group D --json
```

Inspect `high_speed.D`. Both paths are 2.54 mm long, with zero geometric spread and a minimum edge gap of 6 mil. In a copy, increase `min_gap_mil` to 7 to reproduce `HS-GAP`. These are teaching values only.

For offline iterations, use `--brief --report stage.json --reuse` with a trusted report outside the skill directory. The console groups duplicate findings and the report retains every result. A matching fingerprint reuses failed and incomplete results too. Refresh the snapshot after live edits. Use `--hs-only --group D` to scope a change. The final `--gate` rejects partial groups and reuse.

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
