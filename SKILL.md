---
name: mipi-adapter-pcb-design
description: >-
  Enforces schematic, mechanical, PCB placement, high-speed MIPI differential routing,
  impedance calculation, and EasyEDA Pro V4 (嘉立创EDA专业版 V4) verification standards for
  display/MIPI adapter boards.
  Trigger on: "mipi转接板", "MIPI转接板", "屏幕转接板", "FPC转接板", "MIPI adapter",
  or whenever designing, reviewing, or modifying a MIPI/LCD/FPC adapter board schematic or PCB,
  or automating EasyEDA Pro V4 layout, routing, copper pours, and DRC checks.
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
3. **Noise Isolation (Boost Converter, Power Traces vs. High-Speed MIPI)**:
   - Keep switching boost inductors (`L1`), diodes (`D1`), `SW` nodes, and power/backlight lines (`VCC_3V3`, `VLED_A`, `LED_K`) physically separated from MIPI differential pairs; keep the `SW` loop short and wide (`>= 16~18 mil`).
   - Enforce **`>= 20~30 mil` (`0.5~0.75 mm`, or `>= 3W`)** clearance between MIPI traces and power/switching traces on the same layer, **never** route high-frequency switching nodes (`SW`) parallel to or directly under MIPI pairs, and place a **GND pour + stitching via fence** between the boost/power zone and MIPI corridor.
   - If a compact outline forces `L1` or power components near MIPI traces, **relocate non-locked power-rail components** (e.g., `U3`, `L1`, `D1`, `C1~C5`, `R1~R4`, without moving user-locked `U1`/`U2` or board outline) to achieve clean separation. If layout trade-offs are still unclear or space is insufficient, **stop and ask the user for the next step** (e.g., whether to expand the board outline, move a specific part, or accept a shielded inductor).
4. **Compact Outline with Fab Edge Clearance**:
   - Keep board size compact without large wasted areas, while preserving full fab edge clearance (JLCPCB default: `>= 0.30 mm / 11.8 mil` from board outline to pads, vias, and tracks).
5. **Silkscreen Keepout, Pin-1/Last-Pin Marking & Unified Orientation (丝印规范)**:
   - **Never place silkscreen text/designators over any pad or component body** (must stay cleanly outside solder pads, vias, and component outlines).
   - **Unified reading direction**: All silkscreen text on the same board side MUST face **one consistent direction** (e.g., all `0°` horizontal). **Never** mix opposite/perpendicular rotations (e.g., one designator at `90°` and another at `270°` is strictly forbidden).
   - **Connector Pin-1 & Last-Pin Marking**: Clearly label **Pin 1** (`1`) and the **last pin** (e.g., `30`, `31`, `N`) on the silkscreen next to every plug-in/FPC connector (keeping labels outside pads and aligned with the unified silkscreen direction) for quick orientation and soldering/debugging verification.
   - **Board-Level Display Spec Silkscreen Block (空白处标注屏幕参数)**: After routing is complete, find an open blank area on the silkscreen (non-overlapping with pads/components, aligned with the unified silkscreen direction) and add a concise parameter block listing:
     - **屏幕尺寸** (Size, e.g., `4.3"`)
     - **屏幕驱动 IC** (Driver IC, e.g., `ST7102 / TP:ST7123`)
     - **分辨率** (Resolution, e.g., `480x800`)
     - **座子 Pin 转换** (Pin mapping, e.g., `31P->30P`)
     - **是否需要外接信号** (External signal needed, e.g., `ExtSig: No` or `ExtSig: TP_I2C`)
     - **是否需要外接供电及电压** (External power & voltage, e.g., `ExtPWR: No` or `ExtPWR: 5V`)

## 4. Impedance Calculation & High-Speed MIPI Differential Routing Rules

1. **Pre-Routing Impedance Calculation & Auto Rule Configuration (先算阻抗再定线宽线距)**:
   - **Never guess** differential trace width/spacing blindly before checking stackup. Always run [scripts/calc_impedance.py](./scripts/calc_impedance.py) first:
     1. Read the board's live physical stackup via `await eda.pcb_Layer.getCurrentPhysicalStackingConfiguration()` (or pick the matching JLCPCB stackup preset: `jlc-2l-1.6`, `jlc-2l-1.0`, `jlc-2l-0.8`, `jlc-4l-7628`, `jlc-4l-3313`, `jlc-4l-2313`, `jlc-6l-3313`).
     2. Solve exact trace width `W`, intra-pair spacing `S`, and coplanar ground gap `G` for the target impedance (`100 Ω` MIPI, `90 Ω` USB, `50 Ω` single-ended):
        ```bash
        python scripts/calc_impedance.py --stackup jlc-4l-3313 --target 100 --emit-easyeda-js
        # Or for 2-layer 1.6mm CPWG:
        python scripts/calc_impedance.py --stackup jlc-2l-1.6 --target 100 --g-mil 6 --emit-easyeda-js
        # Or from dumped EasyEDA stackup JSON:
        python scripts/calc_impedance.py --stackup-json stackup.json --target 100 --emit-easyeda-js
        ```
     3. Execute the emitted EasyEDA Pro V4 Bridge JS to:
        - Register every differential pair via `eda.pcb_Drc.createDifferentialPair(name, netP, netN)`.
        - Write the solved `W`, `S`, and intra-pair skew limit (`<= 5 mil / 0.127 mm`) directly into `cfg.Physics['Differential Pair'].differentialPair.form` (`strokeWidthTables`, `diffPairSpacingTables`, `differentailPairLenTolerMax` — keep EasyEDA's exact key spelling) via `eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg)`.
     4. Route all differential pairs using the solved `W / S` (and keep Top GND pour clearance matched to `G` in 2-layer CPWG mode).
   - **2-Layer vs. 4-Layer Rule of Thumb**: On 2-layer `1.6 mm` boards, rely on CPWG (tight top-layer GND clearance `G ≈ 6~10 mil`) for short low/mid-rate 2-Lane MIPI (`<= 300 Mbps`); for high-speed or 4-Lane MIPI (`> 500 Mbps`), proactively recommend a JLCPCB 4-layer stackup (`JLC04161H-3313` or `7628`).
2. **Mandatory Paired Vias (严格成对过孔)**:
   - Within every MIPI differential pair (`MIPI_CLK`, `MIPI_D0`, `MIPI_D1`, etc.), **P and N MUST have the exact same number of vias** (e.g., 2 vias on P and 2 vias on N).
   - Transition layers symmetrically/side-by-side wherever possible so via parasitic L/C and Z-axis stub/barrel delay match identically.
   - **Never** route one side of a differential pair with vias while leaving its partner purely on one layer (`2 vs 0` is forbidden).
3. **Board-Wide 45° Routing & Intra-Pair Length Matching (全板导线禁止 90° 直角)**:
   - **ALL PCB traces on the entire board** (including power, backlight, low-speed control, touch, and MIPI differential pairs) **MUST NOT have 90° right-angle corners**, overlapping/crossing traces, or 90° rectangular meander loops.
   - Route every trace with **45° chamfered corners** (or smooth arcs), and use **45° beveled serpentine tuning** on MIPI differential pairs to match intra-pair lengths tightly (target `0.0 mil` skew; always within `<= 5 mil`).
4. **Keep Low-Speed Signals Out of the MIPI Corridor + Add GND Via Fence**:
   - Low-speed DC/control signals (such as `LCM_RST`, backlight `VLED_A`/`LED_K`, or `TP_*`) must **not** parallel MIPI pairs closely or cut through the MIPI via-transition corridor if an alternate path exists.
   - Route low-speed signals around the board perimeter or cleanly through unused connector interior space (e.g., routing `LCM_RST` from an FPC pin into the connector interior, down the edge, then via to Bottom along the board edge).
   - Populate the cleared space flanking MIPI pairs and near MIPI layer-transition vias with **GND stitching/shielding vias** (`12/24 mil` default) for a continuous low-inductance return path.

## 5. Teardrops, Copper Pours, DRC & EasyEDA Pro API Verification

1. **Apply Default Teardrops After Routing (画完后默认添加泪滴)**:
   - Once all routing (MIPI, power, backlight, control, touch) is finished and before final pour rebuild & DRC, **apply EasyEDA Pro V4's default Teardrop setting** (工具 → 添加泪滴 / *Tools → Teardrop* with default settings) to reinforce pad-to-track and via-to-track junctions (and avoid necking/acid traps).
   - If automating via EasyEDA Bridge where no direct `addTeardrop` API is exposed, prompt/trigger the user to run **工具 → 泪滴 → 添加全部（默认参数）** before final pour rebuild & DRC, or verify teardrops are present prior to Gerber export.
2. **Synchronize Pours with Board Outline**:
   - Whenever the board outline changes or routing is updated, update Top (`Layer 1`) and Bottom (`Layer 2`) GND pour outlines to match the exact current board outline and call `rebuildCopperRegion()`.
   - Verify no isolated copper islands and no unconnected GND pads (e.g., FPC mounting tabs or decoupling cap GND pads).
3. **EasyEDA Pro API Via Connectivity Gotcha**:
   - Vias created via `eda.pcb_PrimitiveVia.create(...)` can leave EasyEDA Pro's internal L1↔L2 connectivity graph stale, causing false `0`-length ratlines or unconnected DRC errors.
   - **Always** run a pass of `eda.pcb_PrimitiveVia.modify(id, { net, x, y, holeDiameter, diameter })` over all vias, rebuild pours, and `await eda.pcb_Document.save()` before running DRC.
4. **Mandatory 0-DRC + Visual Inspection Gate**:
   - A PCB task is **not complete** until all of the following pass:
     - `eda.pcb_Document.getRatlines().total === 0`
     - `eda.pcb_Drc.check(false, true, false)` returns `true` and verbose DRC reports **0 errors / 0 warnings**
     - Saved via `eda.pcb_Document.save()`
     - Full-board render captured (`eda.dmt_EditorControl.getCurrentRenderedAreaImage()`) and visually inspected via `read_file` to confirm zero DRC markers, clean paired vias, clean silkscreen, and intact GND pours.
