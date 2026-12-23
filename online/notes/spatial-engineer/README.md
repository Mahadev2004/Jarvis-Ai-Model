# Mark Spatial Engineer v1

A command-driven spatial hardware design workspace for Mark-LVI. It does **not** replace the old fixed-demo Virtual Lab; it installs a separate `spatial_engineer` plugin so the two can be tested side by side.

## v1 capabilities

- Create named engineering projects in the configured Workspace folder.
- Add parametric **box** and **cylinder** parts using millimetres by convention.
- Modify exact dimensions, position and rotation from Mark commands.
- Select, measure, delete, undo, redo and save project versions.
- Open a loopback-only live 3D workbench. The browser polls the same project state, so Mark edits appear while the page is open.
- Click a part to select it; use the numeric editor for precise browser-side changes.
- Mouse rotate/zoom and optional local webcam hand controls for view rotation/zoom.
- Export project scene JSON.
- Detect `FreeCADCmd` and optionally generate an FCStd file from the supported primitive parts.

## Important boundaries

This version is a parametric project foundation, not a full CAD replacement. It supports boxes and cylinders only. It does not yet provide sketches, constraints, assemblies, holes/booleans, STEP/STL export, structural analysis, KiCad integration or manufacturing validation.

The current hand controls manipulate the **view**, not precise part geometry. Precise geometry changes should be made through Mark or the numeric editor.

FreeCAD integration is optional. The plugin works without FreeCAD; `export_freecad` requires a separate FreeCAD installation. FreeCAD is an open-source parametric modeler with extensive Python scripting and file-format support; its own license and installation are separate from this pack.

## Suggested first commands

1. `Use spatial_engineer doctor.`
2. `Create a new spatial engineering project called Camera Mount.`
3. `Add a box named Base Plate, 120 mm long, 80 mm wide and 4 mm high.`
4. `Add a cylinder named Pivot, radius 10 mm and height 35 mm at X=0, Y=20, Z=0.`
5. `Open the Camera Mount workbench.`
6. `Increase Base Plate height to 6 mm.`
7. `Save a version called reinforced-base.`

## Storage

Projects are stored under the configured Workspace folder:

`spatial_engineer_projects/<project-slug>/`

Each project contains `project.json`, history, versions and exports.
