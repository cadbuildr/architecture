---
name: cadbuildr-architecture
description: Buildings with the `cadbuildr.architecture` library, built to a jurisdiction's code profile — Building(width, depth, storeys, roof=gable|hip|mansard|skillion|butterfly|flat with covering= checked against its minimum pitch (flat: fall + parapet), wall_stack= layer stacks snapped to the brick / block / stud module, framing="wood" joists and rafters from the span tables, rooms=[(name, m2)] or units=["1b2p","2b4p"] (NDSS dwelling types expanded into living/kitchen, bedrooms, accessible bath, store, hall), openings=[Opening.door/window(...)], code="IBC"|"IRC"|"UK"|"DE", use="house"|"flats"|"public") stacks slab + walls per storey, lays out partitions, adds a code-compliant stair core (straight or dog-leg with landings, handrails, stair-well guards, headroom check), sizes door leaves from the code's clear width, and building.check() reports every rule with its source; codes.stair_steps / door_size give the numbers alone; floor_plan_svg writes a 1:100 SVG plan. ContainerShell("1CC"|"1AAA"|..., openings=[ContainerOpening.door/window]) is a real ISO 668 container (castings, corrugated walls, doors) with openings capped at 50 % per wall and framed in steel; blocks compose them into a home in the project (stack_origin casting on casting, build_shell, line_shell, fill_openings, furnish with kitchen / bathroom / furniture at catalogue sizes, pier_foundation, grade_pad, mono_roof with gutter and downpipes, fitout.ExteriorStair); steel portal-frame blocks (sheds.PortalGeometry, place_portal_frame, place_purlins / place_side_rails, place_frame_connections, place_flybraces, place_roof_bracing / place_wall_bracing, SlabAndPads + AnchorBolts, clad_wall / clad_gable / clad_roof_slope, place_rooflight, place_ridge_cap, place_gutter, place_roller_shutter, place_personnel_door, portal_rules_of_thumb, grid_plan_svg) compose a portal-frame shed in the project. building.elevation_svg(facade) / section_svg() / permit_set("UK"|"IBC"|"FR"|"DE") draw elevations, section A-A and auto-scaled A-size sheets with ISO 128 pens, dimension chains, north point and an ISO 7200 title block. Element level (cadbuildr.architecture.construction): IRC stud frames with headers, pre-hung doors and windows, rafters, grids and levels, slabs, footings, columns and beams, floor decks, guards, rooms. Structural timber (cadbuildr.architecture.timber: lumber, glulam, stud walls, span_check) and steel (cadbuildr.architecture.steel: IPE/HEA/W/SHS sections, plates, portal frames, screening reports) with the [analysis] extra.
---

# cadbuildr-architecture (`cadbuildr.architecture`)

**Never hand-model buildings from boxes: build a `Building`, read its
`check()`, then draw its plans.** Millimetres, Z up, +Y north. Library id
`architecture`. Every number comes from a published source
(`SOURCES.md`, keys `[Sn]` in the docstrings).

```python
from cadbuildr.foundation import show
from cadbuildr.architecture import Building

block = Building(
    width=20000, depth=10000, storeys=3, roof="flat",
    units=["1b2p", "2b4p"],          # NDSS types, each flat off the north corridor
    code="UK", use="flats",          # ADK general access, ADM M4(2)
)
print(*block.check(), sep="\n")     # [ok ] / [FAIL] / [n/a ] per rule, with source
svg = block.floor_plan_svg(1)       # 1:100, mm; write it next to your script
show(block)
```

## 1. Decide three things before modelling

1. **Jurisdiction** from the prompt's language or place, passed as `code=`:
   EN-US -> `"IBC"` (a one-family house may use `"IRC"`), EN-GB -> `"UK"`,
   German -> `"DE"`. French stairs and doors are not sourced yet (`"FR"`
   raises `UnknownCodeValue`): say so and pick `"DE"` / `"UK"` only if the
   user agrees. No hint at all -> the named default `DEFAULT_CODE = "IBC"`.
2. **Use**: `"house"` (inside one dwelling), `"flats"` (common stair and
   corridor of a block), `"public"`. `use=None` infers `flats` when the
   building has a stair core and a corridor with rooms, else `house`.
3. **Storeys and storey height** (2700 default).

State the defaults you chose by name in your answer ("UK general-access
stair, 16 risers in a dog-leg").

## 2. Numbers you must not guess (quote the profile instead)

| Rule (2.7 m storey) | IRC house | IBC flats | UK house | UK flats | DE flats |
|---|---|---|---|---|---|
| riser / going | 192.9 / 254 | 168.75 / 279 | 207.7 / 231 (42 deg cap) | 168.75 / 250 | 180 / 260 |
| flights | 1 x 14 | 1 x 16 | 1 x 13 | dog-leg 8 + 8 (<= 12 per flight) | 1 x 15 (<= 18) |
| width | 914 | 914 (< 50 occupants) / 1118 | design 1000 (no sourced min) | 1200 | 1000 |
| landing | >= max(w, 914) | >= min(w, 1219) | >= w | >= 1200 | >= w |
| handrail / guard | 864..965 / 914 | 864..965 / 1067 | 900..1000 / 900 | both sides, 900..1000 / 1100 | unknown (not modelled) |
| door (street) | 36 x 80 in leaf | 813 clear -> 36 in leaf | 850 clear (sized 901 leaf) | 850 clear | DIN 985 x 1985 |

`codes.stair_steps(rise, code, use, width=)` and `codes.door_size(code, use,
role)` return these; `codes.STAIRS`, `codes.DOORS`, `codes.CORRIDORS`,
`codes.CEILINGS` hold the rows with sources.

### Dwelling units (NDSS Table 1 [S1], the cited floor for every code)

| Type | GIA m2 (1 / 2 / 3 storeys) | Storage m2 | Bedrooms |
|---|---|---|---|
| 1b1p | 39 (37 shower room) | 1.0 | 1 single |
| 1b2p | 50 / 58 | 1.5 | 1 double |
| 2b3p | 61 / 70 | 2.0 | 1 double + 1 single |
| 2b4p | 70 / 79 | 2.0 | 2 doubles |
| 3b4p | 74 / 84 / 90 | 2.5 | 1 double + 2 singles |
| 3b5p | 86 / 93 / 99 | 2.5 | 2 doubles + 1 single |
| 3b6p | 95 / 102 / 108 | 2.5 | 3 doubles |

Double bedroom >= 11.5 m2, the first >= 2.75 m wide, others >= 2.55 m;
single >= 7.5 m2 and >= 2.15 m (4b-6b rows are in `units.NDSS_GIA`).
Accessible bath (`bathroom_template(code)`): US ADA 60 in turning circle +
60 x 56 in WC clearance -> 3048 x 1524; UK ADM 1500 circle + 2 x 400 WC
zone -> 2300 x 1500 (the ADM Diagram 18 transfer space is unknown, `n/a`).
DE / FR accessible baths are not sourced: pass
`UnitType("2b4p", bathroom=(w, d))`.

### Roof coverings (minimum pitch, `roofs.COVERINGS`)

| covering | US (IRC R905 [S110]) | UK | DE |
|---|---|---|---|
| asphalt_shingles | 4:12 (18.4 deg) | US row | US row |
| plain_tile | 2.5:12 | 35 deg (NHBC [S112]) | US row |
| interlocking_tile | 2.5:12 | 12.5 deg (lowest BMI product [S114]) | US row |
| slate | 4:12 | 20 deg (unverified [S115]) | 12 deg [S119] |
| wood_shakes / wood_shingles | 4:12 / 3:12 | US row | US row |
| metal_shingles / lapped_metal | 3:12 | US row | US row |
| standing_seam | 1/4:12 | 1 deg [S122] | 1 deg |
| trapezoidal_sheeting | none (`CodeError`) | 4 deg [S122] | 4 deg |
| membrane (flat) | 1/4:12 | fall 1:80 finished (BS 6229 [S116]) | US row |

Defaults: gable / hip plain_tile, mansard slate, skillion / butterfly
standing_seam, flat membrane. "US row" findings say the US rule was used.
Flat roofs fall `fall=1/40` (BS 6229 design fall, so the finished fall
stays >= 1:80); `fall=0` raises. A `parapet=` drops the overhang and is
checked as a roof-edge guard: 1100 UK (ADK [S2]), 42 in IBC [S5], unknown
IRC / DE (`n/a`). Mansard lower slope 70 deg (60..70 [S120]); the upper
slope has no source, so `upper_pitch=` is required.

### Wall stacks (`walls.WALL_STACKS`) and span tables

| stack | layers (mm) | module |
|---|---|---|
| uk_cavity | 102.5 brick + 100 cavity + 100 block = 302.5 [S90][S91] | 225 brick + joint [S87][S88] |
| de_masonry_240 | 240 NF brick | 125 (DIN 4172 [S89]) |
| us_cmu_8 | 193.7 (7-5/8 in) CMU | 8 in [S93][S94] |
| uk_timber_frame | 89 stud | 600 centres [S82][S83] |
| de_holzrahmen | 120 stud | 625 grid [S85] |
| us_stud_2x4 / 2x6 | 89 / 140 | none sourced (no snap) |

`framing="wood"` picks the smallest member whose table span covers the
clear span: IRC R502.3.1(2) floor joists 2x6..2x12 = 9'9" / 12'9" / 15'7"
/ 18'1", IRC R802.4.1(2) rafters 14'1" / 18'5" / 22'6" / 26'0" (DF-L No.2,
16 in o.c. [S123]); UK floor joists C16 at 400: 47x145..47x220 = 3040 /
3550 / 4070 / 4580 (TRADA [S124]). Past the table -> `CodeError` (add a
beam or wall); UK rafters and DE / FR -> `n/a`. US picks are cross-checked
with `cadbuildr.architecture.timber.span_check` (install `cadbuildr-architecture[analysis]`);
a disagreement shows as `n/a`, the code table governs.

### Containers and steel portal frames

| Item | Value |
|---|---|
| ISO 668 sizes (L x W x H) | 1D 2991 x 2438 x 2438; 1CC 6058 x 2438 x 2591; 1AA 12192 x 2438 x 2591; 1AAA 12192 x 2438 x 2896; 1EEE 13716 x 2438 x 2896 [S20] |
| Casting centres S x P | 2787 / 5853 / 11985 / 11985 / 13509 x 2259 [S20] |
| ISO minimums | internal width 2330, internal height H - 241, door opening 2286 wide, 2566 (HC) / 2261 / 2134 high [S20] |
| Corner casting | 178 x 162 x 118, top aperture 124 x 63.5 [S27][S28] |
| Corrugation (default) | 2.0 mm, 209 pitch, 20 deep [S136]; pass `Corrugation(...)` for another maker |
| Openings | <= 50 % of a wall; framed, steel >= steel removed; never cut posts, rails, castings; segments < 1219 do not count as shear wall [S35] |
| Pier footing (container) | pier Ø305 on a 965 square footing >= max(965 / 3, 152) thick, 914 below grade (worked example) [S149]; pier 300 above grade is an estimate |
| Lining | 51 closed-cell foam + 12.5 board inside the corrugation [S151] |
| Locking bars | Ø27 (makers quote 22..36), cam keeper 127 x 76 x 26 [S150] |
| Fit-out catalogue | METOD base 600 x 600 x 800 on 80 legs + EKBACKEN 28 = 908 worktop [S143]; Roca The Gap WC 650 x 365 x 790 [S144]; i.life A 55 basin, rim 850 [S145]; Monza 900 quadrant, 1900 glass [S146]; MALM 2090 x 1560, KLIPPAN 1800 x 880 x 660, MELLTORP 1250 x 750 x 740 [S147] |
| Exterior stair | IRC risers <= 196, goings >= 254, guards 34..38 in on flights (top rail = handrail), 36 in at landings [S6]; 274 deep grating treads [S148] |
| Trapezoidal sheet | Falk 1000/32 (cover 1000, 32 high, 166.7 pitch) [S138], Spandek 700 / 24 / 175 [S139], LTP45 900 / 43 / 180 [S140]; min pitch 4 deg [S122] |
| Rainwater | Lindab half-round R125 / R150 gutters, Ø75 / 87 / 100 downpipes [S142]; ridge flashing 200 + 200 legs [S141] |
| Portal shed | span 15..50 m, pitch 5..10 deg (6 typical), bays 6..8 m, purlins <= 1.8 m, span / eaves 2..5 [S126] |
| Shed connections | haunch 10 % of the span, rafter-deep; M24 8.8 end plates >= bolt diameter thick (25); holding-down bolts >= M20; bracing in both end bays; flybraces >= 40 x 40 angles [S152]. Bolt gauge 120 / pitch 90, apex plate depth, SHS 60 bracing size and pads 1500 x 1500 x 600 are estimates |
| Shed slab and doors | ground-bearing slab 150 min, 200 drawn [S153]; roller shutter 75 slats, 75 x 37 guides, >= 230 side room, hood 590 x 520 (read off a drawing, estimate) [S154]; personnel door set 990 x 2095 frame for 1000 x 2100 [S155] |

## 3. How the pieces follow the code

- **Stairs**: n = ceil(rise / R_max), the shortest going that meets G_min,
  the 2R + G band and the pitch cap; a half landing (dog-leg: flights side
  by side, the second climbing back) when the risers-per-flight or 12 ft
  flight-rise cap is hit. Handrails at the middle of the code band (both
  sides where the code asks), solid guards round the stair well on the open
  sides, headroom checked under the flight / landing / slab above.
- **Doors**: `Opening.door(offset, wall)` with `width=None` is sized from
  the code: the smallest catalogue leaf (US 18..36 in x 80 in, DIN 18101
  610..1110 x 1985, UK 762 / 826 x 1981) whose clear width (leaf - 51 mm)
  meets the minimum, else a leaf sized from it. The wall hole is the leaf +
  frame + gaps (`door_opening`). A door you size yourself is checked.
- **Ceilings / corridors**: clear storey height vs 2134 (IRC) / 2286 (IBC
  egress) / 2300 (UK) / 2400 (DE) / 2200 (FR); corridor 1200 vs IBC 1118 /
  ADM 1200.
- **Units**: `units=[...]` (names or `UnitType`) replaces `rooms=`. Each
  unit is a strip from the south facade to the north corridor: living /
  kitchen at full depth on the west (front door off the corridor, window on
  the facade), bedrooms along the facade east of it at their NDSS widths, a
  hall (>= 1050, ADM's corridor for 775 mm clear doors) joining them to the
  bath and store by the corridor. Spare width goes to the living rooms;
  too little raises `ArchitectureError` with the width needed (shallower
  buildings need wider units for the same GIA). `building.units` lists
  `UnitPlan`s (label, type, `gia`, rooms); `check()` reports GIA, storage,
  bedroom area and width, the bath turning circle and every door inside a
  unit. The plan draws `Flat A · 1b2p · 53.2 m² GIA` tags and the dashed
  turning circle. `AccessibleBathroom(code)` is the 3D template alone.
- **Roofs**: `roof="gable" | "hip" | "mansard" | "skillion" | "butterfly"
  | "flat"`. Gable and hip default to 35 deg (UK plain-tile minimum),
  skillion and butterfly to 10 deg, mansard 70 deg lower + your
  `upper_pitch`. A hip needs `width >= depth`. `check()` compares the pitch
  (both mansard slopes, the flat fall) with the `covering=` minimum for the
  code's region: a 20 deg plain-tile roof fails in the UK, pick `slate` or
  raise the pitch. `building.roof.high_side` is the roof height above the
  wall plate.
- **Walls**: `wall_stack="uk_cavity"` sets the wall thickness and colour,
  rounds `width` / `depth` up to the module (`check()` prints asked vs
  snapped, `building.snapped`) and draws the layer joints in the plan.
- **Containers**: `ContainerShell(size, openings)`; south = the -Y long
  side, the doors on the east end (an east opening needs `doors=False`).
  `ContainerOpening.window(offset, wall, width, height, sill)` /
  `.door(offset, wall)`: `offset` is the centre from the wall's left end
  seen from outside, `sill` above the floor. Each opening gets the lightest
  `cadbuildr.architecture.steel` hollow section (jambs + head, + sill for windows) whose
  two jambs replace the sheet removed; over 50 % of a wall, or a cut into a
  post or rail, raises `ContainerError`. `check()` lists internal width,
  door opening, every frame, the opening share and the shortest solid
  segment. A whole container building is one
  `ContainerCluster(size, boxes, levels, openings={(box, level): [...]},
  rooms={(box, level): name}, furnishings={(box, level): items or
  fn(xi, yi)}, plinth, roof, ceiling, insulation, envelope, code,
  before_grade=fn(cluster) -> pad extension)`: it builds, lines, glazes,
  furnishes, founds and roofs every box; `cluster.room(box, level)` is a
  room frame (origin on the finished floor, half sizes `xi` / `yi`,
  `height`), `cluster.wall_start(box, level, "N", s)` the `ground`
  arguments for a woodworking `FittedRun` / straight `Kitchen` backed on a
  lined wall; `cluster.check()` adds per named room the ceiling height,
  glazed and openable area against the floor area (IRC R303.1 8 % / 4 %,
  UK ADF purge 1/20, DE 1/8), the entrance door width and the envelope
  U-values (`thermal.container_envelope`, UK ADL limits); `floor_plan_svg`
  and `permit_set(code)` draw it. Insulating the roof outside
  (`ceiling=False`) keeps a 20 ft box at its full 2350 mm inside, over the
  UK 2300 minimum; a lined ceiling is not. The blocks below stay available
  for other arrangements: `stack_origin(size, box, level, boxes, plinth)` gives a box's
  origin side by side along Y and casting on casting;
  `build_shell(asm, size, origin, openings, tag=, roof_sheet=)` adds one
  box and returns its `ShellPlan` (frames, findings, `floor_top`); the
  walls between boxes stay (join boxes with
  `ContainerOpening.passage(offset, wall)`, a framed doorway). Then
  `line_shell(asm, plan, ceiling, insulation=)` (insulation + board on
  every wall and the ceiling; returns the room edge), `fill_openings(asm, plan)` (a
  `GlazedWindow` / `EntranceDoor` in every window / door),
  `furnish(asm, plan, items, inner)` (items backed on a wall
  `"N"|"S"|"W"|"E"`, a `"table"` at (x, y), or a `"partition"` with a
  door gap), `pier_foundation(asm, size, boxes, plinth)` (a `PierFooting`
  per casting line), `grade_pad(asm, size, boxes, south_extra)` and
  `mono_roof(asm, size, boxes, z_top)` (`ROOF_PITCH` 5 deg, falling north,
  with flashings, gutter, downpipes; check it with
  `roofs.check_covering`). Fit-out parts work alone
  too (`fitout.KitchenRun`, `WC`, `BasinSet`, `Shower`, `Bed`, `Sofa`,
  `DiningTable`, `ExteriorStair`, `PierFooting`; `cladding.TrapezoidalSheet`,
  `RidgeCap`, `HalfRoundGutter`, `Downpipe`): place them with
  `asm.ground(item, at=..., z_axis=(0, 0, 1), x_axis=...)`, their +Y
  then faces into the room.
- **Steel portal-frame blocks** (`sheds`): there is no whole shed in the
  library; a project composes its own (bay layout, braced bays, door
  positions, cut-away bays). `PortalGeometry(span, eaves, pitch, column,
  rafter)` carries the centre-line geometry (`rise`, `slope`,
  `rafter_underside(x)`, `sheet_bed(x, purlin_depth)`, `frame()` = a
  `steel.PitchedPortalFrame` for the ULS / SLS `report()`). Each
  `place_*(asm, g, ...)` adds named parts and returns what it placed:
  `place_portal_frame` (columns, base plates, rafters on one grid line),
  `place_purlins` / `place_side_rails` (`PurlinLayout` / `RailLayout`),
  `place_gable_rails` (split round a door), `place_frame_connections`
  (haunches, eaves / apex end plates, M24 bolts), `place_flybraces`,
  `place_roof_bracing` / `place_wall_bracing` (X-bracing in one bay, SHS
  60 since P397 gives no size), `place_roller_shutter` (framed, returns
  the `ShutterOpening`), `place_personnel_door`, `clad_wall`,
  `clad_gable`, `roof_eaves` + `clad_roof_slope`, `place_rooflight`,
  `place_ridge_cap`, `place_gutter` (R150 + Ø100 downpipes). Parts:
  `SlabAndPads`, `AnchorBolts`, `FrameConnections`, `Bolts`, `Angle`,
  `RollerShutterCurtain`, `RollerShutterFrame`.
  `portal_rules_of_thumb(span, eaves, pitch, bay, purlin_spacing)` screens
  the rules of thumb; `grid_plan_svg(span, bays, bay, pitch,
  purlin_spacing)` draws grid lines 1.. / A B, columns, purlins and bay /
  span dimensions. Worked project: `cadbuildr/steel-portal-shed`.
- **Framing**: `framing="wood"` fills `building.framing_schedule` (member,
  size, spacing, span, allowable, grade, source); floor joists span the
  short clear width when `storeys >= 2`, rafters the run (depth / 2, the
  whole depth for a skillion). The members are sized, not drawn.

## 4. Drawings (`drawings.py`)

- `building.elevation_svg("south" | "east" | "north" | "west")`: walls,
  floor lines, openings, the roof silhouette (gable, hip, skillion, flat;
  mansard / butterfly raise), a height chain, an opening chain and level
  marks. `building.section_svg()`: section A-A across the depth at x = 0,
  cut slabs and walls filled. Both are SVG in model mm with pens set for
  the scale (`scale=100`).
- Pens: ISO 128 series 0.13 .. 2.0 [S40][S41]; line group 0.5 up to A2,
  0.7 on A1 / A0 (`drawings.PENS`); wide = cut / outline, narrow =
  dimensions (the 1:2 ratio is unverified).
- `drawings.fit(extent)` picks the largest scale (1:50, 1:100, 1:200,
  1:500 [S44]) that fits A4 .. A1 (ISO 216 [S43]) inside the margins and
  above the title block; never fix the scale yourself (a 50 m shed on A4
  is 1:200).
- `building.permit_set(jurisdiction, created_by=, approved_by=,
  legal_owner=, date_of_issue=)`: the sheets the model can draw, with the
  eight ISO 7200 fields [S40] and a sheet index: US NCS `A-101` plans /
  `A-201` elevations / `A-301` section [S45]; FR `PCMI3` coupe / `PCMI5`
  façades [S46]; DE Grundrisse / Schnitt / Ansichten capped at 1:100 [S49];
  UK plans / elevations / section with a north point [S50]. `missing` lists
  what needs site data or text (location plan, plan de masse, Lageplan,
  notices): say so, never invent them. `Sheet.svg()` is one A-size page.

## 4b. Checks: read them, fix inputs

`Building(...)` raises `CodeError` listing every failed rule; fix it by
changing inputs (width, storey height, `code`, `use`, door widths), never by
moving parts. `strict=False` builds anyway so you can show the failure.
`[n/a ]` lines are rules with no published source: report them as
unverified, do not invent a number.

## 5. Layout notes

- `Opening.offset` runs along the facade from its left end seen from
  outside; `storeys=(0,)` restricts an opening (`None` = all).
- `stair=True` (default) puts the core at the west end when `storeys >= 2`;
  too little depth raises `ArchitectureError`. A straight core needs
  `2 x landing + run`, a dog-leg `landing + run + half landing` and twice
  the width.
- With a core, `corridor` defaults on: a landing passage beside the stair
  and a corridor along the north wall, each room (unit) with its own door.
  `corridor=False` lines the rooms up; the stair-hall door then sits on the
  bottom landing downstairs and the top landing upstairs.
- Default openings put the street door where it fits (landing, stair hall,
  else the widest room) and a window in every room; your own openings must
  keep clear of the partitions (an interior wall ending in one raises).
- Roofs sit on a `ROOF_HEEL`; the eave soffit must clear the top window
  heads by `EAVE_HEAD_CLEARANCE`.
- Elements alone: `Wall`, `Slab`, `Stair(rise, code, use)`, `Handrail`,
  `Guard`, `Door`, `GableRoof`, `SkillionRoof`, `HipRoof`, `MansardRoof`,
  `ButterflyRoof`, `FlatRoof(fall, parapet)`, `Parapet`. Examples:
  `examples/gable_house.py` (UK), `skillion_house.py` (IRC),
  `apartment_block_3_storey.py` (UK flats, 1b2p + 2b4p units),
  `hip_house_cavity_wall.py` (UK cavity, snapped), `flat_roof_parapet_box.py`
  (1:40 fall, 1100 parapet), `container_cabin_20ft.py` (ISO 1CC shell, framed door + windows),
  `permit_set_gable_house.py` (UK permit sheets).

## 6. Framed construction elements (`cadbuildr.architecture.construction`)

The element-level API (the whole of cadbuildr-architecture 0.1.0): stud
frames, real door and window units, rafters, grids and levels, slabs,
footings, columns and beams, floor decks, guards, rooms. Use it when the
user wants the **members** (studs, rafters, door leaves), not just the
massing a `Building` gives. Import from `cadbuildr.architecture.construction`:
`Door`, `Window`, `Wall`, `Slab`, `Stair`, `Handrail`, `Guard`, `Opening`,
`Room` and `door_size` exist at both levels with different meanings, and the
top-level names are the `Building` ones.

Use it for anything **building-scale**: walls, framing, doors, windows,
stairs, slabs, roofs, railings, rooms. Never draw a wall as a box, never
place studs or rafters by coordinates, and never guess a riser height. The
library lays out the members, sizes them from cited tables, and connects
them. `check()` lists every code issue. 

```python
from cadbuildr.foundation import show
from cadbuildr.architecture.construction import DemoHouse

house = DemoHouse()                       # slab, 6 walls, door, windows, loft, stair, roof
print(house.report()["rooms"])            # area / volume schedule
print([i for i in house.check() if i["severity"] == "error"])   # [] = code clean
show(house)
```

Lengths are mm **or strings with units** in Python calls: `"12'"`, `'6\'8"'`,
`'92-5/8"'`, `"2.4 m"`. Library configurations and `evaluate` inputs are mm
numbers (`preset(length="12'")` converts them).

### Walls: layers, framing, openings

```python
from cadbuildr.architecture.construction import Wall, Opening, WallLayer, WALL_TYPES

w = Wall(length="16'", wall_type="Exterior 2x6", openings="door:2':3'0\" x 6'8\";window:9':4040@3'")
w.thickness            # 182.8 = siding 19 + OSB 11.1 + 2x6 140 + gypsum 12.7
w.stud_frame.counts()  # {'stud':.., 'king':.., 'jack':.., 'header':.., 'sill':.., 'cripple':..}
w.stud_frame.openings[0].header_size   # e.g. '2-2x10' from IRC R602.7(1)
w.units                # the hosted Door / Window (already connected to their openings)
w.layer_report()       # per-layer thickness, material, volume (holes deducted)

Wall(3000, 2400, opening_list=[Opening("window", 1000, "3050", sill=600, operation="casement", egress=True)])
Wall(3000, 2400, layers=[WallLayer("render", 20, "plaster", "cladding"), WallLayer("CMU", 194, "concrete", "structure")])
```

Wall types: `Exterior 2x4`, `Exterior 2x6`, `Interior 2x4`, `Masonry cavity (EN)`,
`CMU 8in`. Framing options are `spacing='16" o.c.' | '24" o.c.' | '400 mm' | '600 mm'`,
`supports="roof" | "1 floor" | "2 floors" | "nonbearing"` (the IRC R602.3(5)
check) and `header_style="fill" | "lightest"`. A window too tall for its
header raises `OpeningError`, and so does an opening that overlaps another or
runs past the end studs.

**Joins**: create junctions **before** placing a wall (they are anchors of the
sub-assembly):

```python
from cadbuildr.foundation import Assembly
a, b = Wall(6000), Wall(4000)
j = a.junction(6000 - b.thickness / 2)        # L corner on A's interior face ("exterior" side too)
asm = Assembly(); asm.ground(a)
asm.connect(b.interface("start"), j)          # B runs +Y from A's end, flush outside
```

Walls also expose `base` (onto `Slab.wall_seat`), `start` / `end` (`WallEnd`), `top`
(`WallTop`, for roofs / decks) and `opening_<k>`. Walk the exterior walls
counter-clockwise: interior is +Y of each wall.

### Doors and windows

```python
from cadbuildr.architecture.construction import Door, Window
Door("3'0\" x 6'8\"", wall_thickness=182.8, exterior=True, handing="LH", open_angle=60, egress=True)
Door("DIN 885x2010", 175)                      # rebated leaf, Zargenfalzmaß 841
Window("3050", "casement", egress=True).net_clear_opening()   # (w, h, mm²) per IRC R310
Window("1010x1260", "casement", swing="in", wall_thickness=365)   # tilt-turn
Window("3050", "single-hung", open=0.5); Window("4040", "sliding", open=1); Window("2030", "awning", open=30)
```

Handing follows BHMA, seen from outside: LH / RH swing away from you,
LHR / RHR swing toward you. Egress checks fire only with `egress=True`.

### Stairs

```python
from cadbuildr.architecture.construction import Stair, StairFlight, stair_layout
stair_layout(2720)                       # 14 risers x 194.3, going 254 (IRC)
stair_layout(2750, "DIN 18065")          # 2R+G in 590..650
Stair(3000, "L", turn="left"); Stair(4000, "U", turn="right", code="UK ADK")
f = StairFlight(2720, floor_thickness=254)   # opening_length defaults to what headroom needs
f.required_opening_length(); f.headroom()
```

`foot` (StairFoot) goes onto `Slab.floor_seat(...)` / a landing. `head`
(StairHead) goes onto an upper floor's `floor_edge(...)`: the connect closes a
loop, so a stair that misses its floor raises.

### Structure, floors, roofs, guards

```python
from cadbuildr.architecture.construction import Slab, PadFooting, Column, Beam, PostAndBeamBay, FloorDeck, Roof, Guard
Slab(8000, 6000, thickness=102, edge_width=305, edge_depth=457)   # seats: wall_seat(), floor_seat()
PostAndBeamBay("6000,6000", "5000", column="W8x31", beam="W12x26")  # pads + columns + beams on a grid
Column("HSS4x4x1/4", 2700); Beam("3-2x10", span="12'", bearing=140)
FloorDeck(3514, 5200, "2x10")            # bearing(), floor_seat(), floor_edge() before placing
Roof("gable", 8000, 5940, "12:12", "2x8", '16" o.c.', seat=60)   # front / back onto wall tops
Roof("hip", 12000, 8000, "5:12"); Roof("shed", 6000, 4000, "3:12", covering="metal panels")
Guard("12'", '36"')                       # 4x4 posts, 2x2 balusters, gaps < 102 mm sphere
```

### Rooms

```python
from cadbuildr.architecture.construction import Room, FloorPlan, gable_ceiling
r = Room.rect("Bedroom", 0, 0, "12'", "10'", use="bedroom", ceiling="8'", windows=[...])
r.area, r.volume, r.counted_area, r.issues()     # R304 / R305 / R310
```

### Gotchas

- Add junctions, slab seats, deck bearings and edges **before** placing the
  wall, slab or deck. An anchor added to a placed sub-assembly does not chain.
- Members are drawn in their assembly frame: inspect positions with
  `tf_in_component(anchor.frame, assembly)`.
- `ArchPart.volume` / `.box` / `.mass` / `__bom__()` are exact for the solids built.
- Code issues are checks, not errors: a non-compliant design builds and `check()` explains.

## 7. Structural timber (`cadbuildr.architecture.timber`)

Needs the analysis extra: `pip install "cadbuildr-architecture[analysis]"`.

Structural timber framing on `cadbuildr.foundation` + `cadbuildr.analysis`.
Parts are millimetres; the analysis model is SI. **Do not re-draw framing for
analysis or place members with `translate` / `rotate`**: ground member parts
with `ground_member`, then idealize the assembly. For joinery (mortise and
tenon, dovetails, laps, fasteners through boards) use `cadbuildr.architecture.timber`working`.

```python
from cadbuildr.foundation import show
from cadbuildr.architecture.timber import (
    DimensionalLumber, GlulamBeam, SheathingSheet, StudWall, span_check,
    LUMBER_SIZES, TIMBER_GRADES,
)
from cadbuildr.analysis import solve_static, check_equilibrium

# A 12 ft wall, 2x4 @ 16 in, OSB on the outside face.
wall = StudWall(length=3658, height=2438, stud="2x4", spacing=406,
                grade="SPF No.2", sheathing=True)
show(wall)
ideal = wall.analysis_model(axial_kn_m=5.0, wind_kpa=0.8)
m = ideal.model
r = solve_static(m, "ULS-W")          # 1.35 G + 1.5 W + 1.05 Q
check_equilibrium(m, r)

# Will a 2x10 deck joist span 12 ft at 16 in centres? (40 psf live, 10 dead)
joist = DimensionalLumber(size="2x10", length=3658, grade="SPF No.2")
print(span_check(joist, spacing=406, dead_kpa=0.5, live_kpa=1.9).to_text())

# Glulam ridge beam, EN grade -> 1.35 G + 1.5 Q
ridge = GlulamBeam(width=140, depth=400, length=6000, grade="GL24h")
print(span_check(ridge, spacing=2500, dead_kpa=1.0, live_kpa=2.0).to_text())
```

### Catalog

| Configurable | Inputs | Notes |
|---|---|---|
| `DimensionalLumber` | `size` (`1x4`…`6x8`, `45x95mm`…`95x95mm`), `length`, `grade` (C16/C24/C30, DF-L No.2, SPF No.2) | on edge: depth along +Y |
| `GlulamBeam` | `width`, `depth`, `length`, `grade` (GL24h/GL28h/GL32h) | depth >= width |
| `SheathingSheet` | `sheet` (1220x2440…), `thickness`, `product` (OSB/3, Plywood), `trim_width`, `trim_height` | anchors `start` (corner), `back`, `front` |
| `StudWall` | `length`, `height`, `stud`, `spacing` (300/400/406/600/610), `grade`, `sheathing`, `sheet` | parts `sill`, `top_plate`, `stud_<i>`, `sheet_<i>` |

Member anchors: `start` (identity at the origin), `end_a` / `end_b` (end
faces, PlaneFace), `top` / `bottom` (edges), `face_px` / `face_nx` (wide faces).

### Rules

- **Member contract**: along local +Z from `start`, depth +Y.
  `ground_member(asm, part, start, end, depth=)` — plates lying flat in a
  wall use `depth=(0, 1, 0)` (the wide face across the wall).
- Studs between plates: `stud.with_system_line(t/2, t/2)` so the analysis
  line reaches the plate centre lines; `connect()` (inside
  `idealize_members`) then splits the plates at each stud.
- Wall supports in `analysis_model`: sill held, rotations about X/Y free;
  top plate held out of plane by the diaphragm above. Sheathing is **not**
  in the beam model (no shells): in-plane racking is not analysed.
- `span_check` is a **screening** report: simply supported, uniform load,
  bending vs design `fb` and deflection vs `span/360` (live) and `span/240`
  (total). NDS grades use reference values with the Table 4A size factor CF (Table 4D for 6x6 / 6x8 DF-L) and `D + L`;
  EN grades use `kmod 0.8 · fm,k / γM` and `1.35 G + 1.5 Q`, with creep (kdef) in the EN total deflection. Shear is checked; no
  bearing, lateral stability, vibration or connection checks — say so.
- Unknown sizes / grades raise `KeyError` with suggestions.
- Legacy analysis dataclasses (`Stud`, `Joist`, `WoodBeam`, `ShearWall`,
  `SimpleStudWall`, `StickFramedHouse`) still work and now connect their
  members before solving.

### Decks and stud checks (wave 3)

```python
from cadbuildr.architecture.timber import Deck, StudWall, DimensionalLumber, stud_check
deck = Deck(length=3658, projection=3048, height=900, joist="2x8", spacing=406)
print(deck.report().to_text())       # joist + beam span checks, post check
print(StudWall(height=2743).report(wind_kpa=0.8).to_text())   # every stud: N + M with buckling
print(stud_check(DimensionalLumber(size="45x145mm", length=2600, grade="C24"), 10e3, 500.0).to_text())
```

- `span_check` now also checks shear. `stud_check` uses EC5 6.3.2 (`kc`) for EN grades and
  NDS 3.7.1 / 3.9.2 (`CP`) for NDS grades.
- `StudWall.report()` uses ASD combinations (`ASD-Q`, `ASD-W`) for NDS grades and
  `ULS-Q` / `ULS-W` for EN grades.
- The deck is checked member by member (simply supported joists ledger → beam);
  it is not one FE model.

## 8. Structural steel (`cadbuildr.architecture.steel`)

Needs the analysis extra: `pip install "cadbuildr-architecture[analysis]"`.

Structural steel on `cadbuildr.foundation` + `cadbuildr.analysis`. Parts
are millimetres; the analysis model is SI. **Never re-draw the structure for
analysis and never place members with `translate` / `rotate`**: place member
parts with `ground_member`, then idealize the same assembly.

```python
from cadbuildr.foundation import Assembly, show
from cadbuildr.architecture.steel import (
    RolledBeam, HollowSection, SteelPlate, BasePlate, PortalFrame,
    I_SECTIONS, HOLLOW_SECTIONS, STEEL_GRADES, steel_section, steel_material,
)
from cadbuildr.analysis import (
    ground_member, idealize_members, nodes_at, SupportCondition,
    add_line_load, solve_static, check_equilibrium, elements_of,
)

# 1. Ready-made: a portal frame and its screening report.
frame = PortalFrame(span=6000, height=4000, column="HEA 200", rafter="IPE 300",
                    grade="S355", base="fixed")
show(frame)
print(frame.report(dead_kn_m=2.0, imposed_kn_m=5.0, wind_kn=10.0).to_text())

# 2. Your own structure: members along +Z, depth +Y, grounded start -> end.
from cadbuildr.foundation import StringParameter
a = Assembly()
post = RolledBeam(section="HEB 160", length=3000)
post.name = StringParameter(value="post")            # member id in the model
ground_member(a, post, (0, 0, 0), (0, 0, 3000), depth=(1, 0, 0))
arm = RolledBeam(section="IPE 240", length=2000)
arm.name = StringParameter(value="arm")
ground_member(a, arm, (0, 0, 3000), (2000, 0, 3000))  # depth defaults to +Z
ideal = idealize_members(a)          # beams on system lines, nodes merged
m = ideal.model
for nid in nodes_at(m, z=0.0):
    m.supports.append(SupportCondition.fixed(nid))
add_line_load(m, "Q", elements_of(m, "arm"), (0, 0, -2000.0))   # N/m, exact
r = solve_static(m, "Q")
check_equilibrium(m, r)
print(r.max_displacement(), r.max_abs_moment("arm"))   # m, N·m
```

### Catalog

| Configurable | Inputs | Anchors / interfaces |
|---|---|---|
| `RolledBeam` | `section` (`IPE 100..400`, `HEA/HEB 100..300`, `W6x15..W24x76`), `length`, `grade` | `start`, `end_a`/`end_b` (PlaneFace), `top`, `bottom` |
| `HollowSection` | `section` (`SHS 40x40x3..200x200x10`, `RHS 80x40x4..250x150x10`, depth first), `length`, `grade` | same as RolledBeam |
| `SteelPlate` | `thickness` (5..50), `width`, `length`, `grade` | `top`, `bottom` (PlaneFace) |
| `BasePlate` | `size`, `thickness`, `bolt` (M12..M30), `edge`, `grade` | `column` (PlaneFace, top), `ground`, `bolt_0..3` (ScrewHole, group `anchor_bolts`) |
| `PortalFrame` | `span`, `height`, `column`, `rafter`, `grade`, `base` (`fixed`/`pinned`), `base_plates` | parts named `col_left`, `col_right`, `rafter`, `base_left`, `base_right` |

Grades: `S235`, `S275`, `S355` (E = 210 GPa), `A36`, `A992`, `A500C` (E = 200 GPa).

### Rules

- **Member contract**: a member runs along local +Z from its `start` anchor,
  section depth along +Y. `ground_member(assembly, part, start, end, depth=)`
  orients it; `depth` is the direction the section's depth points
  (columns in an XZ frame: `depth=(1, 0, 0)`; beams: default +Z).
- **System lines**: a beam framing between column flanges is cut shorter
  than the centre-line span; call `beam.with_system_line(hc/2, hc/2)` so the
  analysis line reaches the column centre lines (PortalFrame does this).
- Base plates and other accessories mate with `assembly.connect(plate.interface("column"), column.interface("end_a"))`.
- Properties: `steel_section("IPE 300")` → `SectionProperties` (mm; `.wy`,
  `.mass_per_m(7850)`, `.to_section_model()`). EN rows include root fillets
  (within 1 % of tables), W shapes use r = k_des - tf (within 1 % of AISC); hollow
  sections carry the EN 10219-2 corner radii (within 0.5 % of tables).
- Reports are **screening**: elastic cross-section interaction
  (EN 1993-1-1 6.2.1(7)), no buckling / LTB / shear / connections. Say so
  when you present results.
- Unknown sections / grades raise `KeyError` with suggestions; bad geometry
  raises `ValueError` naming the input.
- `SimpleHBeam` is legacy (metres, no anchors) — use `RolledBeam`.
- Legacy analysis dataclasses (`SteelBeam`, `SteelColumn`, `WBeam`, `HSS`,
  `Plate`, `SteelFrame`) write straight into an `AnalysisModel`;
  `SteelBeam.from_section("HEA 200", id=..., start_node=..., end_node=..., grade="S275")`
  gives them real properties.

### Welded frames

For welded tube frames (miters, copes, gussets, cut lists) build the
geometry with `cadbuildr.frames` and analyse it with
`cadbuildr.analysis.idealize_frame(frame, steel_material("S235"))`.

### Connections and pitched portals (wave 3)

```python
from cadbuildr.architecture.steel import (
    BoltGroup, bolt_group_check, WeldLine, fillet_weld_check, PitchedPortalFrame,
)
g = BoltGroup(bolt="M20", bolt_class="8.8", rows=3, cols=2, pitch=70, gauge=70, e1=40, e2=40)
print(bolt_group_check(g, 150e3, moment=4e6, plate_t=10).to_text())   # N, N·mm, mm
welds = [WeldLine((-50, -100), (-50, 100)), WeldLine((50, -100), (50, 100))]
print(fillet_weld_check(welds, throat=4, v=200e3, grade="S355").to_text())

pf = PitchedPortalFrame(span=12000, height=5000, pitch=10, column="HEA 240", rafter="IPE 300")
print(pf.report().to_text())   # same analysis + screening report as PortalFrame
```

- Bolt / weld checks are EN 1993-1-8 screening (shear, bearing, simplified weld method);
  no block tearing, prying, slip or bolt tension. Spacing limits (Table 3.3) raise `ValueError`.

## 9. Riveted iron and steel (`cadbuildr.architecture.riveted`)

No extra needed. For built-up members of the riveted era: towers, bridges,
statue frames, early skyscraper columns. Members run along +Z, depth Y,
width X, as in `steel`.

```python
from cadbuildr.architecture.riveted import (
    Tally, box_column, detail_assembly, lattice_girder, member_part, place_between,
)
from cadbuildr.foundation import Assembly, show

girder = lattice_girder(5000, width=500, depth=500, angle=80, angle_t=10, rivet=20)
tally = Tally()                      # pieces, rivets and mass of the structure
tower = Assembly()
drawn = member_part(girder, "strut")
for y in (0, 3000):
    place_between(tower, drawn, (0, y, 0), (5000, y, 2000), x_axis=(0, 1, 0))
    tally.add(girder)
show(tower)                          # one part per member
show(detail_assembly(box_column(1200)))  # every plate, hole and rivet
```

| Need | Use |
| --- | --- |
| Lattice strut, diagonal, truss chord | `lattice_girder` (`faces=` to lace some sides, `crossed=True` for X lacing) |
| Box chord or column | `box_column` (`plies=` stacked plates, `laced=` for laced sides) |
| Floor beam, riveted I girder | `plate_girder` |
| Joint plate of any outline | `gusset` (refuses rivets under 1.2 d0 from an edge [S231]) |
| Rivet | `StructuralRivet`, 10 to 36 mm, DIN 124 heads [S230]; under 10 mm use stdlib `SolidRivet` |

- A large structure: `member_part` + `place`, and count rivets with `Tally`.
  Do not draw rivets for it. A joint: `detail_assembly`. From about a
  thousand members on, pass `light=True` to `member_part`: one mesh with
  the corner angles and a lacing band per face instead of every bar, same
  counts and mass, no CAD faces.
- `place` puts down a copy each time. Adding one part object several times
  with `add_component` keeps only its last position.
- Say in the project which rivets are drawn and which are counted.
- Not included: rivet or member strength checks, lacing design rules.

## 10. Not yet (say so instead of inventing)

Units on more than one storey (maisonettes), unit kitchens / fittings,
DE / FR accessible bathrooms, bedroom egress-window sizing, a sourced
mansard upper pitch, UK rafter / DE / FR span tables, US stud-wall spacing
(no module), joists and rafters drawn as members, whether a flat roof is
accessible (the parapet guard rule assumes it), FR roof coverings, container post / rail sections, beams where walls between boxes are
removed, room presets for boxes other than 20 ft (furniture is placed but
not checked against openings), a stair landing east of its flight,
pier height above grade (estimated), Z purlins (drawn as RHS), designed
shed connections (bolt layout and pad sizes are estimates, not checked),
mansard / butterfly elevations, PDF output, site / location plans, quarter-landing / spiral stairs, handrail
extensions, French stair and door rules, DIN handrail and guard heights,
the IRC egress-door width.


## Fastened joints

`cadbuildr.architecture.joints` builds one connection from its plies. Give
plates and rolled sections, then the fastener points; each point lies anywhere
inside the stack it holds.

```python
from cadbuildr.architecture.joints import Joint, rect

j = Joint("Lap")
j.plate("Plate A", rect(0, 0, 300, 200), 16, (0, 0, 0))
j.plate("Plate B", rect(100, 0, 300, 200), 16, (0, 0, 16))
j.fasten("Field rivet", [(50, 50, 16), (50, -50, 16)], (0, 0, 1), 25.4)
assert not j.check()   # EN 1993-1-8 spacing and edge distance
j.count(), j.grips()   # for the bill of materials
j.tree().assembly()    # j.tree(pull={"Plate B": (0, 0, 200)}) opens it
```

A fastener that holds fewer than two plies, or plies that overlap, raise an
error naming the point. Use `riveted` for whole members, `joints` where several
members meet. Large models should count joints and draw one of each.

## Suspension bridges

`cadbuildr.architecture.suspension` starts from the cable, not from the
drawing. Solve the profile first, then read every other number from it.

```python
from cadbuildr.architecture.suspension import ParallelWireCable, TowerSaddle, cable_profile, suspender_length

p = cable_profile(main_span=600_000, sag=60_000, z_tower=95_000, sides=[(200_000, 32_000)] * 2)
cable = ParallelWireCable(wires=5_000, wire_d=5.0, strands=37)
p.z(x), p.slope(x)                        # cable level and band slope at x
suspender_length(p.z(x), seat, sheave_r, half_spread)
TowerSaddle(cable.outside_d, *p.tower_slopes(), length=4_000, width=1_800, height=1_600)
cable.section(400).assembly()             # a cable end with every wire
```

- x = 0 at mid-span, z up, the cable planes at ±Y. Side spans carry the same
  horizontal tension as the main span, so their sag is an output.
- The profile is a parabola: load uniform along the span. That fits a bridge
  with a deck; it is not a catenary for a bare cable.
- Never place wires one by one along a span. Draw the cable with
  `cable.draw(path)`, count wires and wrapping, show them in `section`.
- `built_up(piece, outlines, runs, up)` puts one section along many members;
  `truss_runs` gives the chord, diagonal and vertical runs of a truss.

## Elevators and very large assemblies

`cadbuildr.architecture.elevators` builds a traction elevator from its landing
heights; never draw a car as a box in a shaft.

```python
from cadbuildr.architecture.elevators import Bank, BankLayout, ElevatorSpec

spec = ElevatorSpec(duty=1588, speed=5.0)          # kg, m/s; sizes in mm
bank = Bank(BankLayout(cars=8, spec=spec), stops=[0, 4200, 7700, 11200])
assert all(r["ok"] for r in bank.elevator.check())  # rope safety, sheave, rails, clearances
show(bank.assembly())
```

- Origin of an elevator: car centre in plan, z = 0 at the lowest landing, doors
  to +Y, counterweight behind at -Y. A bank is centred on its lobby.
- `decks=2, deck_pitch=` stacks two cabs in one sling.
- Numbers in `ESTIMATED` have no published source: say so when you use them.

`cadbuildr.architecture.kit` is for assemblies with thousands of members:
`Piece.prisms` draws equal members of one floor as one extrusion,
`Piece.members` draws bracing with any direction as one mesh, `Piece.posts`
and `Piece.stacks` draw upright prisms with different outlines as one mesh, and
`Tree.count(pn, description, qty, basis)` adds rivets and bolts to the bill of
materials without drawing them. `Tree.bom()` gives the indented rows.
