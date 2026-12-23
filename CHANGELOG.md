# Changelog

All notable changes to `cadbuildr-architecture` are listed here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `elevators`: traction elevators from guide rails to machine: `ElevatorSpec`
  with screening checks (ASME A17.1, California Title 8), `car`,
  `counterweight`, `machine`, `entrance`, `Elevator` over a list of stops,
  `BankLayout` / `Bank` for groups round a lobby, single and double deck.
- `kit`: `Piece` and `Tree` for very large assemblies: many equal members per
  part, counted lines with the rule they follow from, indented bill of
  materials.
- `suspension`: suspension bridges from their cable geometry: `cable_profile`
  (three spans in balance), `ParallelWireCable` with wire counts and a
  wire-by-wire section, `cable_band`, `suspender`, `TowerSaddle`, `BoxChord`,
  `truss_runs`, and `built_up` / `tubes` meshes for many members at once.
- `cadbuildr.architecture.riveted`: DIN 124 structural rivets, rivet groups,
  lattice girders, box columns, plate girders and gussets as member data
  (pieces, rivet positions, mass) and as parts; `detail_assembly` builds a
  member piece by piece with every rivet; `Tally` counts pieces and rivets.
  `member_part(light=True)` draws `Member.light`, a reduced drawing for
  structures of thousands of members.

## [0.3.0] - 2026-12-19

### Added

- `container_cluster.ContainerCluster`: a container building (row of boxes,
  levels) built, lined, glazed, furnished, founded and roofed in one call;
  `room()` / `wall_start()` frames for fit-out; `check()` with ceiling
  height, glazing and openable area per room (IRC R303.1, UK ADF purge,
  DE MBO), entrance width and envelope U-values; `floor_plan_svg` and
  `permit_set` drawings.
- `thermal`: `Layer`, `Buildup`, `Envelope`, `container_envelope`, U-values
  to BS EN ISO 6946 against the UK Approved Document L limiting values.
- `line_shell(..., insulation=)`; `ContainerOpening.openable`.

## [0.2.0] - 2026-12-10

0.2.0 adds the building level (whole buildings to a code profile, drawings,
containers, sheds) and structural timber and steel on top of the 0.1.0
elements, which move to `cadbuildr.architecture.construction`. Needs
`cadbuildr-foundation>=0.4.1`; the `[analysis]` extra needs
`cadbuildr-analysis>=0.1.0`.

### Added

- Building level: `Building` (storeys, room programme or NDSS dwelling units,
  stair core, corridor, code profiles IBC / IRC / UK / DE), `codes`
  (`stair_steps`, `door_size`, `check_stair`), hip / mansard / butterfly /
  flat roofs with covering checks, wall layer stacks and span tables, ISO
  container shells and the blocks that compose them into homes (stacking,
  lining, glazing, fit-out, piers, monopitch roof), steel portal-frame shed blocks, SVG
  floor plans, elevations,
  sections and permit-set sheets.
- `cadbuildr.architecture.timber` (structural timber) and
  `cadbuildr.architecture.steel` (structural steel), behind the new
  `[analysis]` extra (`cadbuildr-analysis`).

### Changed

- Everything in 0.1.0 now lives in `cadbuildr.architecture.construction`.
  Most names are still re-exported from `cadbuildr.architecture`. At the top
  level these names now mean the building-level classes, so import them from
  `construction` for the 0.1.0 behaviour: `Door`, `Window`, `Wall`, `Slab`,
  `Stair`, `Handrail`, `Guard`, `Opening`, `Room`, `GableInfill`, `door_size`.
- One `ArchitectureError` base for the whole library; the 0.1.0 errors
  (`InvalidDimension`, `UnknownSize`, ...) subclass it.

### Removed

- The 0.1.0 module paths `cadbuildr.architecture.framing`, `.floors`, `.grid`,
  `.guards`, `.interfaces`, `.openings`, `.rooms`, `.structure` and `.errors`:
  import the same names from `cadbuildr.architecture.construction`.

## [0.1.0] - 2026-11-28

### Added

- Grids, levels and `GridDatum` (a `GridNode` interface on every intersection).
- Layered walls (`Wall`, `WALL_TYPES`, `WallLayer`): openings cut through every
  layer, hosted doors and windows, L-corner and T-junction joins.
- IRC R602 stud framing (`StudFrame`): stud layout at 16" / 24" or 400 / 600 mm,
  plates, king / jack studs, R602.7 headers, sills, cripples, and the
  R602.3(5) spacing check.
- Doors (US pre-hung and DIN 18101) and windows (US and metric sizes; fixed,
  casement, awning, hopper, single-hung, sliding) with an R310 egress check.
- Stairs (straight / L / U) sized by 2R + G, with checks per IRC R311.7,
  DIN 18065 or UK ADK.
- Slabs and footings (IRC R506 / R403.1), columns and beams (AISC, EN 10365
  sections), and a post-and-beam bay on a grid.
- Floor decks, gable / hip / shed roofs (R802 / R905 checks), guards (IRC R312
  / UK ADK), rooms and floor plans (R304 / R305 / R310), and a demo house.
