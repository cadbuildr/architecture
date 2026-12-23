# cadbuildr-architecture

## Summary

Buildings as code for CADbuildr. A `cadbuildr.libraries` library (id
`architecture`, import `cadbuildr.architecture`) for walls with door and
window openings, wall layer stacks snapped to their module, floor slabs,
stairs, gable / hip / mansard / skillion / butterfly / flat roofs with
covering minimum-pitch checks, joist / rafter sizing from span tables,
stacked storeys with a room program or NDSS dwelling units, and 1:100 SVG floor plans, all
built to a jurisdiction's code profile (`code="IBC" | "IRC" | "UK" | "DE"`,
`use="house" | "flats" | "public"`).

| Item | What it is |
|---|---|
| `Building(width, depth, storeys, roof, pitch, rooms, openings, stair, corridor, code, use)` | the configurable: slab + four exterior walls per storey, partitions from the room program, a stair core at the west end, roof on top. With a stair core, a landing passage beside the flight joins both stair landings to a corridor along the north wall, and every room (apartment unit) has its own door off the corridor |
| `units`: `UnitType("2b4p")`, `AccessibleBathroom(code)` | NDSS Table 1 dwelling types [S1]: `Building(units=["1b2p", "2b4p"])` expands each into living / kitchen, bedrooms (NDSS areas and widths), an accessible bath (ADA / ADM template), store and hall, and `check()` reports GIA, storage and room sizes |
| `Wall(length, height, thickness, openings)` | straight wall; `Opening.door(...)` / `Opening.window(...)` cut through it, `Window` + `Glazing` / `Door` seat in each opening |
| `Slab(width, depth, thickness, voids)` | floor slab with stair wells |
| `codes` | code profiles: `stair_steps(rise, code, use)` (risers, going, flights, landings, width, handrail), `door_size(code, use, role)` (catalogue leaf meeting the clear width), corridor and ceiling minimums, `check_stair`; `Building.check()` reports every rule with its source |
| `Stair(rise, code, use)`, `Handrail`, `Guard` | straight or dog-leg concrete stair from the profile (half landing when a flight cap is hit), rails on the pitch line, solid guards round the stair well |
| `GableRoof`, `SkillionRoof` (+ gable / wedge infill) | pitched roofs bearing on the top storey, rafters on a `ROOF_HEEL` over the wall plate (the infill closes the heel) |
| `HipRoof`, `MansardRoof`, `ButterflyRoof`, `FlatRoof(fall, parapet)` | `Building(roof="hip" / "mansard" / "butterfly" / "flat")`; `covering=` (`roofs.COVERINGS`: IRC R905, NHBC, BS 6229, Baunetz rows) is checked against the pitch or the flat-roof fall, a parapet against the roof-edge guard height |
| `walls`: `WALL_STACKS`, `pick_member` | `Building(wall_stack="uk_cavity")` takes the wall thickness from the layer stack and rounds the footprint up to its module; `framing="wood"` sizes floor joists and rafters from IRC R502 / R802 and TRADA tables, cross-checked with `timber.span_check` (extra `[analysis]`) |
| `containers`: `ContainerShell(size, openings)`, `build_shell`, `stack_origin`, `line_shell`, `fill_openings`, `furnish`, `pier_foundation`, `grade_pad`, `mono_roof` | ISO 668 boxes (1D / 1CC / 1AA / 1AAA / 1EEE) with ISO 1161 castings at S x P, corrugated walls, end doors with locking bars; openings framed in EN 10219 hollow sections that replace the steel removed and capped at 50 % per wall (IBC 3115 simplified); blocks to stack boxes casting on casting and finish them: lining, glazing, fit-out placement, pier footings, a grade pad and a monopitch sheet roof |
| `container_cluster`: `ContainerCluster(size, boxes, levels, openings, rooms, furnishings, ...)`, `RoomFrame` | A whole container building in one call (a row of boxes, stacked levels, lined, glazed, furnished, founded, roofed), room frames for fit-out, `check()` with ceiling height, glazing and openable area per room, entrance width and envelope U-values, and `floor_plan_svg` / `permit_set` drawings. Used by [cadbuildr/container-home](https://github.com/cadbuildr/container-home) and the container-office project |
| `thermal`: `Layer`, `Buildup`, `Envelope`, `container_envelope` | Clear-field U-values (BS EN ISO 6946 surface resistances, ISO 10456 conductivities) checked against the UK Approved Document L limiting values |
| `fitout`: `GlazedWindow`, `EntranceDoor`, `KitchenRun`, `WC`, `BasinSet`, `Shower`, `Bed`, `Sofa`, `DiningTable`, `ExteriorStair`, `PierFooting` | catalogue fit-out parts at published sizes (IKEA METOD / MALM / KLIPPAN / MELLTORP, Roca, Ideal Standard, Monza, Lionweld treads), a code-checked straight steel stair with landing and guards |
| `cladding`: `TrapezoidalSheet`, `RidgeCap`, `HalfRoundGutter`, `Downpipe` | Falk 1000/32, Lysaght Spandek and Lindab LTP45 profiles, ridge flashing, Lindab Rainline gutters and downpipes |
| `sheds`: `PortalGeometry`, `place_portal_frame`, `place_purlins`, `place_side_rails`, `place_frame_connections`, `place_flybraces`, `place_roof_bracing`, `place_wall_bracing`, `SlabAndPads`, `AnchorBolts`, `clad_wall`, `clad_gable`, `clad_roof_slope`, `place_rooflight`, `place_ridge_cap`, `place_gutter`, `place_roller_shutter`, `place_personnel_door`, `portal_rules_of_thumb`, `grid_plan_svg` | building blocks for steel portal-frame sheds (extra `[analysis]`): `steel` pitched portal frames on a grid line with base plates, purlins, side and gable rails, haunches and bolted end plates, flybraces, X-bracing, slab and pads with holding-down bolts, trapezoidal cladding, rooflights, ridge cap, gutters and downpipes, a roller shutter and a personnel door; SteelConstruction.info rules of thumb and a 1:100 grid plan. The project composes the shed (see [cadbuildr/steel-portal-shed](https://github.com/cadbuildr/steel-portal-shed)) |
| `elevators`: `ElevatorSpec`, `Elevator`, `BankLayout`, `Bank`, `car`, `counterweight`, `machine`, `entrance` | traction elevators over a list of landing heights: ISO 7465 rails with brackets and fishplates, sling, cab and doors, counterweight filled to its mass, hoist / compensating / governor ropes, gearless machine, landing entrances, pit buffers; single or double deck; `check()` screens rope safety factor, sheave ratio, bracket pitch and clearances against ASME A17.1 and California Title 8; proportions without a published source are listed in `ESTIMATED` |
| `suspension`: `cable_profile`, `ParallelWireCable`, `cable_band`, `suspender`, `TowerSaddle`, `BoxChord`, `truss_runs`, `built_up`, `tubes` | suspension bridges: a cable in three spans solved from span, sag and tower height, suspender lengths, band slopes and saddle angles read from it; parallel-wire cables with strand, wire and wrapping quantities, a cable end drawn wire by wire; bands with their bolts, saddles on rollers, box chords and truss panel runs. Proportions without a published source are listed in `ESTIMATED` |
| `joints`: `Joint` with `plate`, `angle`, `section`, `fasten`, `bore`, `check`, `count`, `grips`, `tree`; `staggered`, `pierced` | connections ply by ply: finds the plates each rivet or bolt holds, drills them, sizes the grip, checks spacing and edge distance, and gives the drawing and the count from the same data; parts can be pulled off to show the inside |
| `kit`: `Piece`, `Tree` | large assemblies: a `Piece` draws many equal members and says how many, a `Tree` places pieces many times, counts fasteners it does not draw with the rule behind each number, and rolls both up into a bill of materials |
| `drawings`: `elevation_svg`, `section_svg`, `permit_set(jurisdiction)` | elevations and section A-A from the storey data, ISO 128 pens, dimension chains, level marks, north point, ISO 7200 title block, A-size sheets auto-scaled from the extent, and a sheet index per jurisdiction (NCS / Cerfa PCMI / Bauantrag / UK) |
| `floor_plan_svg(building, storey)` | cut walls, window / door symbols with swings, stair with UP arrow, rooms with m², overall dimensions, 1:100 |
| `construction`: `StudFrame`, `Door`, `Window`, `Roof`, `Rafter`, `Grid`, `Levels`, `Slab`, `PadFooting`, `Column`, `Beam`, `PostAndBeamBay`, `FloorDeck`, `Guard`, `FloorPlan`, `DemoHouse` | element level, the whole 0.1.0 API: layered walls with an IRC R602 stud frame (king / jack studs, R602.7 headers), pre-hung US and DIN 18101 doors, casement / awning / hopper / sliding windows, rafters, grids and levels, footings, AISC / EN sections on a grid, R312 guards, rooms with R304 / R305 / R310 checks. Most names are also re-exported from `cadbuildr.architecture` |
| `timber` | structural timber: dimensional lumber, glulam, sheathing, stud / shear walls, floor diaphragms, decks, `span_check` and `stud_check` screening with NDS / EN factors; needs the `[analysis]` extra |
| `steel` | structural steel: IPE / HEA / HEB, AISC W, SHS / RHS sections, plates and base plates, portal and moment frames, connections, screening reports; needs the `[analysis]` extra |
| `riveted`: `StructuralRivet`, `AngleBar`, `FlatBar`, `LatticeGirder`, `BoxColumn`, `PlateGirder`, `GussetPlate`, `lattice_girder` / `box_column` / `plate_girder` / `gusset` / `angle_between` member data, `Tally`, `detail_assembly`, `place` | riveted iron and steel: DIN 124 rivets, rivet patterns, built-up members of angles, bars and plates. One part per member for whole structures, or piece by piece with drilled holes and every rivet for a joint; piece lists, masses and rivet counts without meshing. Needs no extra |

## Install

`cadbuildr-architecture` 0.2.0 needs `cadbuildr-foundation` 0.4.1, and its
`[analysis]` extra needs `cadbuildr-analysis` 0.1.0. Both are tagged on their
open repos but not yet on PyPI. Until they are, install from a clone with
[uv](https://docs.astral.sh/uv/), which builds them from their tags (needs a
Rust toolchain):

```bash
git clone https://github.com/cadbuildr/cadbuildr-architecture
cd cadbuildr-architecture
uv sync --all-extras
```

Once they are on PyPI, `pip` works too:

```bash
pip install cadbuildr-architecture               # buildings, drawings, code checks
pip install "cadbuildr-architecture[analysis]"   # + timber, steel, sheds (cadbuildr-analysis)
```

## Usage

```python
from cadbuildr.foundation import show
from cadbuildr.architecture import Building, Opening

house = Building(width=12000, depth=8000, roof="skillion", pitch=8, code="IRC",
                 rooms=[("Living", 40), ("Bedroom", 16), ("Bath", 6)])
print(*house.check(), sep="\n")
open("house_plan.svg", "w").write(house.floor_plan_svg(0))
show(house)
```

Placement is anchors + `connect` only: walls land on `wall_<facade>` faces
of their slab, each storey's slab bears on the south wall below, windows and
doors seat in `opening_<i>`, the roof bears on the top storey. Every default
dimension is a named constant in `standards.py` or a row in `codes.py` with
its source key in [`SOURCES.md`](SOURCES.md); figures with no published source
raise `UnknownCodeValue` or are reported `n/a` by `check()`.

Examples (run with `python <file>` or Play in the CADbuildr Prototype):
[`examples/gable_house.py`](examples/gable_house.py),
[`examples/container_cabin_20ft.py`](examples/container_cabin_20ft.py),
[`examples/skillion_house.py`](examples/skillion_house.py),
[`examples/elevator_bank.py`](examples/elevator_bank.py),
[`examples/apartment_block_3_storey.py`](examples/apartment_block_3_storey.py);
timber and steel analysis runs in [`examples/timber/`](examples/timber/) and
[`examples/steel/`](examples/steel/).

See [`CHANGELOG.md`](CHANGELOG.md) for what changed in 0.2.0.

## Guidelines

- Millimetres, Z up, +Y north; facades run counter-clockwise so a wall's +Y
  is the inside. Frames are documented at the top of each module.
- Place with anchors + `connect` only; no transforms. The 2D plan reads the
  same storey data the 3D model is built from.
- No bare numbers: building dimensions are named constants in
  `standards.py`, each with its source.
- Build to a code profile: `CodeError` when `check()` finds a failure
  (`strict=False` to build anyway), `UnknownCodeValue` for an unsourced rule.
- Fail loudly with `ArchitectureError` (opening outside its wall,
  overlapping openings, a stair that does not fit, pitch out of range, a
  partition ending in a facade window, an eave soffit less than
  `EAVE_HEAD_CLEARANCE` above the top-storey window heads).
- The building stands on z = 0 (underside of the ground slab). In the
  Prototype viewer a model this large (metres in mm) is drawn above its
  ground shadow with no grid; that is the viewer's framing, not an offset.

## Dependencies

### Upstream

- `cadbuildr-foundation` (library configurables, interfaces, anchors)
- `numpy` (construction geometry)
- `cadbuildr-analysis` (optional `[analysis]` extra: `timber` and `steel` analysis models, so also container-opening frames, the `sheds` blocks and the `framing="wood"` cross-check)

### Downstream

- [cadbuildr/container-home](https://github.com/cadbuildr/container-home), [cadbuildr/steel-portal-shed](https://github.com/cadbuildr/steel-portal-shed)
