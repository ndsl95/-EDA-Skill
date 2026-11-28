---
name: mipi-adapter-pcb-design
description: >-
  Enforces schematic, mechanical, PCB placement, high-speed MIPI differential routing,
  and EasyEDA Pro V4 (嘉立创EDA专业版 V4) verification standards for display/MIPI adapter boards.
  Use this skill whenever designing, reviewing, or modifying a MIPI/LCD/FPC adapter board
  schematic or PCB, or automating EasyEDA Pro V4 layout, routing, copper pours, and DRC checks.
---

# MIPI Adapter Board Design & EasyEDA Pro V4 Standards

Follow these mandatory rules whenever drawing or modifying a MIPI/display adapter board (schematic or PCB) in EasyEDA Pro V4 (嘉立创EDA专业版 V4) with Antigravity.

## 1. Pre-Design Mechanical & Pinout Verification

Before creating or editing a schematic or PCB:

1. **Verify physical mounting orientation from drawings/datasheets**:
   - Confirm how the display panel mates with the adapter board (e.g., back-to-back 180° fold, side-exit FPC, external cable to host board).
   - Verify FPC cable contact side (same-side / opposite-side, 同面/异面) and connector contact orientation (top-contact / bottom-contact, 上接/下接) to confirm whether pin order is mirrored.
2. **Respect user-locked mechanical constraints**:
   - Once the user manually sets the board outline (`Layer 11`) or locks core connector positions/rotations (e.g., `U1`, `U2`), **never** move, rotate, or resize them by even `0.1 mil` during subsequent placement, routing, or pour updates.

## 2. Schematic Standards

1. **Strict Power vs. Signal Labeling Separation (No Mixing)**:
   - **Power nets** (`VCC_3V3`, `1V8`, `5V`, `GND`, etc.): MUST use **power symbols only** — **never** use Net Labels.
   - **Signal nets** (`MIPI_*`, `LCM_RST`, `TP_*`, `VLED_A`, `LED_K`, etc.): MUST use **Net Labels only** — **never** use power symbols.
   - Never mix symbols and net labels on the same net or connector pin bank.
2. **Clean Readability & Symbol Orientation**:
   - Never overlap components, pins, or text labels.
   - Pull a short wire segment out of pins before attaching `VCC` / `GND` power symbols and orient symbols cleanly so every connection is immediately readable.

## 3. PCB Placement & Mechanical Rules

1. **FPC Accessibility & Keepout**:
   - Orient every FPC connector according to the actual cable insertion/exit direction so the cable can be inserted and latched freely without hitting components or board edges.
   - **Never place any passive components (resistors, capacitors, etc.) inside an FPC connector's body or pad footprint area.**
2. **Hand-Soldering Friendly Single-Side Assembly**:
   - Default to single-side (Top layer) SMD assembly with adequate pad-to-pad clearance for hand soldering.
   - Place decoupling capacitors tightly next to the corresponding IC/FPC power pins.
   - For debug/touch headers (`3V3 / SCL / SDA / RST / INT / GND`), prefer **Top-layer circular exposed-copper SMD test pads** (`~1.27 mm / 50 mil` diameter, `>= 85 mil` pitch) with crisp Top-layer silkscreen labels instead of bulky pin headers.
3. **Noise Isolation (Boost Converter vs. High-Speed MIPI)**:
   - Keep switching boost inductors (`L1`), diodes (`D1`), and `SW` nodes as far away from MIPI differential pairs as board area allows, and keep the `SW` loop short and wide (`>= 16~18 mil`).
   - If a compact outline forces `L1` near MIPI traces, proactively flag it to the user to confirm either expanding the board outline or using a **shielded inductor (屏蔽电感)**.
4. **Compact Outline with Fab Edge Clearance**:
   - Keep board size compact without large wasted areas, while preserving full fab edge clearance (JLCPCB default: `>= 0.30 mm / 11.8 mil` from board outline to pads, vias, and tracks).

## 4. High-Speed MIPI Differential Routing Rules

1. **Mandatory Paired Vias (严格成对过孔)**:
   - Within every MIPI differential pair (`MIPI_CLK`, `MIPI_D0`, `MIPI_D1`, etc.), **P and N MUST have the exact same number of vias** (e.g., 2 vias on P and 2 vias on N).
   - Transition layers symmetrically/side-by-side wherever possible so via parasitic L/C and Z-axis stub/barrel delay match identically.
   - **Never** route one side of a differential pair with vias while leaving its partner purely on one layer (`2 vs 0` is forbidden).
2. **Impedance, Corner Style & Intra-Pair Length Matching**:
   - Route MIPI pairs at target `100 Ω` differential geometry for the stackup (e.g., `8 mil` trace width / `8 mil` intra-pair spacing on 2-layer `1.6 mm` FR4 when space allows).
   - **No 90° corners, no overlapping/crossing traces, and no 90° rectangular meander loops.**
   - Use **45° chamfered corners** and **45° beveled serpentine tuning** to match intra-pair lengths tightly (target `0.0 mil` skew; always within `<= 5 mil`).
3. **Keep Low-Speed Signals Out of the MIPI Corridor + Add GND Via Fence**:
   - Low-speed DC/control signals (such as `LCM_RST`, backlight `VLED_A`/`LED_K`, or `TP_*`) must **not** parallel MIPI pairs closely or cut through the MIPI via-transition corridor if an alternate path exists.
   - Route low-speed signals around the board perimeter or cleanly through unused connector interior space (e.g., routing `LCM_RST` from an FPC pin into the connector interior, down the edge, then via to Bottom along the board edge).
   - Populate the cleared space flanking MIPI pairs and near MIPI layer-transition vias with **GND stitching/shielding vias** (`12/24 mil` default) for a continuous low-inductance return path.

## 5. Copper Pours, DRC & EasyEDA Pro API Verification

1. **Synchronize Pours with Board Outline**:
   - Whenever the board outline changes or routing is updated, update Top (`Layer 1`) and Bottom (`Layer 2`) GND pour outlines to match the exact current board outline and call `rebuildCopperRegion()`.
   - Verify no isolated copper islands and no unconnected GND pads (e.g., FPC mounting tabs or decoupling cap GND pads).
2. **EasyEDA Pro API Via Connectivity Gotcha**:
   - Vias created via `eda.pcb_PrimitiveVia.create(...)` can leave EasyEDA Pro's internal L1↔L2 connectivity graph stale, causing false `0`-length ratlines or unconnected DRC errors.
   - **Always** run a pass of `eda.pcb_PrimitiveVia.modify(id, { net, x, y, holeDiameter, diameter })` over all vias, rebuild pours, and `await eda.pcb_Document.save()` before running DRC.
3. **Mandatory 0-DRC + Visual Inspection Gate**:
   - A PCB task is **not complete** until all of the following pass:
     - `eda.pcb_Document.getRatlines().total === 0`
     - `eda.pcb_Drc.check(false, true, false)` returns `true` and verbose DRC reports **0 errors / 0 warnings**
     - Saved via `eda.pcb_Document.save()`
     - Full-board render captured (`eda.dmt_EditorControl.getCurrentRenderedAreaImage()`) and visually inspected via `read_file` to confirm zero DRC markers, clean paired vias, clean silkscreen, and intact GND pours.
