# Agent Guide for `cadbuildr-architecture`

Buildings as code for CADbuildr: storeys, rooms and floor plans, walls with openings, roofs, stairs, dwelling units, containers and sheds, permit-set drawings and code checks (IBC/IRC/UK/DE); framed construction elements (studs, doors, windows, rafters, grids, slabs, footings); structural timber and steel with screening checks

## Working in This Library

- Read [`SKILL.md`](SKILL.md) first for domain conventions, coordinate frames, mating interfaces, and usage recipes.
- **Package modules**: `cadbuildr/architecture/`.
- **Shared interfaces & reuse**: Expose vendor-neutral base classes, anchor coordinate frames (`+Z` outward face normal), and typed `Interface` / `@mate_rule` contracts so `vendor-*` catalogs and downstream CAD projects can subclass or mate parts without duplicating geometry. Reuse fasteners, bearings, bolt circles, and catalog primitives from `cadbuildr-stdlib`.
- **Part registration**: Register public parts with `@part(...)` so the CADbuildr Hub catalog indexes categories, parameters, and examples.
- **Documentation & hygiene**: Describe what the library provides and how to use it in the present tense. Never write changelog, migration, or genealogy notes or internal platform tooling references into descriptions, READMEs, skills, or docstrings.
- **Verification**: Run `uv run pytest` (or `python -m unittest`) and verify example `show()` views build cleanly without geometric interference before pushing or tagging a release.

## Package rules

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
