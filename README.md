# tdx-matx — Node-based Material Shaders for TouchDesigner

`tdx-matx` lets you build **GLSL MAT** shaders in TouchDesigner by wiring nodes in the network editor, the way you would in Blender's shader editor. Each node (Noise Texture, Mix Color, Color Ramp, PBR, ...) is a COMP. Instead of pixels or CHOP samples, the nodes pass a **JSON description of the shader graph** to one another, and a final **Evaluate Shader** node turns it into the vertex and pixel shaders of a GLSL MAT.

```
[Tex Coord] -> [Noise Texture] -> [Color Ramp] -> [PBR] -> [Evaluate Shader] -> GLSL MAT
```

Requires TouchDesigner 2025 (tested with 2025.33230). Released under the [MIT License](LICENSE).

## Getting started

1. Download `MATX-v<version>.tox` from the [Releases page](https://github.com/alustigman/tdx-matx/releases) and drop it into your project. The MATX family installs itself in the OP Create dialog (TAB menu).
2. Place nodes from the MATX tab and wire them like Blender's nodes: a texture into a PBR's Base Color, a Math node into its Roughness, and so on.
3. Wire the last node into an **Evaluate Shader**. Its **Surface** input is the material output: it takes a shader (PBR, Mix Shader, ...) or any value, which is shown as emission.
4. Evaluate Shader's output connector is the generated material. Wire it to a Null MAT and use that as the Material of a Geometry COMP. The PBR and BSDF nodes are lit by the Render TOP's Light COMPs and Environment Light COMPs.

Each node has a **Preview** toggle that shows its output on a small plane, and an **Edit Shader** pulse that opens its GLSL in your external editor.

## Nodes

67 nodes, most of them ports of Blender's shader nodes (same inputs, same maths), plus a few from other shader graphs (Shape, Triplanar, Twirl, Flipbook, Matcap UV, Posterize, Toon BSDF) and some that only make sense in TouchDesigner (Sampler and Color Ramp read a TOP, Time is a uniform driven by `absTime.seconds`, Instance Info tells the copies of a geometry apart). They are grouped in the TAB menu like Blender's Add menu:

| Group | Nodes |
|---|---|
| Input | Tex Coord, Attribute, Vertex Color, Geometry, Camera Data, Instance Info, Instance Attribute, Ambient Occlusion, Fresnel, Layer Weight, Time, Value, RGB, XYZ |
| Texture | Noise, Voronoi, White Noise, Wave, Checker, Brick, Gradient, Magic, Shape, Sampler, Texture Array, Triplanar, Normal Map |
| Color | Mix Color, RGB Curves, Invert Color, Hue Saturation, Brightness Contrast, Gamma, Posterize |
| Converter | Math, Vector Math, Map Range, Clamp, Mix Float, Mix Vector, Separate / Combine XYZ, Separate / Combine Color, RGB To BW, Blackbody, Color Ramp, Shader To RGB, Custom GLSL |
| Vector | Mapping, Vector Rotate, Vector Transform, Bump, Polar Coordinates, Twirl, Flipbook, Matcap UV |
| Shader | PBR, Diffuse BSDF, Glossy BSDF, Toon BSDF, Emission Shader, Transparent BSDF, Mix Shader, Add Shader, Evaluate Shader, Bake |

- **PBR is TouchDesigner's PBR MAT as a node**, the way Principled BSDF is in Blender. It uses TouchDesigner's own lighting functions, so it matches the PBR MAT. Shaders mix and add like Blender's (Mix Shader, Add Shader).
- **Textures default to the mesh UV.** A texture node's unconnected Vector reads the geometry's texture coordinates; connect a Tex Coord, Mapping, Geometry or any vector to change that.
- **Sockets are coloured like Blender's**: grey for a float, blue-violet for a vector, yellow for a colour, green for a shader.
- **A connected input greys out its parameter**, the way Blender hides a socket's value field, and so does a menu that leaves it unused (Noise's W outside 1D and 4D, Math's C outside Multiply Add, ...).
- **Evaluate Shader has two modes.** In **Edit**, every value set on the nodes is a uniform, so a change shows on the next frame, without recompiling. In **Baked**, the values are compiled into the shader as constants, which saves the uniforms' small overhead: switch to it when the material is finished. Changing a value then recompiles, and a shader TouchDesigner has not compiled before can take a second to appear. A new Evaluate Shader starts in Edit; one made before the modes existed is set to Baked, which is how it worked.
- **Some values stay uniforms in Baked**: those of Value, RGB and XYZ nodes with **As Uniform** on, and Time. Use them for what must still move in production.
- **Menus are always compiled in** (the Noise type, a Math operation): changing one recompiles the shader in both modes, and so does rewiring.
- **TOPs in materials**: Sampler, Triplanar and Color Ramp read a TOP. Texture Array reads one image out of many, from a Texture 3D TOP with Type at 2D Texture Array: a movie's frames, or a picture per instance. Normal Map samples a tangent-space normal map with the geometry's tangents (`T`), like the PBR MAT.
- **Bump has two qualities.** Low (the default) measures the height's slope across each 2x2 block of pixels, which looks blocky up close. High evaluates the graph feeding Height twice more, at the neighbouring pixels, as Blender does: smooth everywhere, for three times the cost of that part of the graph.
- **Normals between nodes point to the geometry's outer side**, on back faces too: the shading nodes turn them to the camera themselves. Feed a shader's Normal one that isn't flipped yet (Geometry's, a Bump's or a Normal Map's).

### Instances

One material can vary over every copy of an instanced geometry:

- **Instance Info** gives a random value per copy (change Seed for another one), its index, where it is and its instance colour.
- **Instance Attribute** reads the Geometry COMP's custom instance attributes (its **Instance 3** page): up to four sets of four values of your own.

### Your own GLSL

**Custom GLSL** is a node whose code belongs to it. **Edit Shader** opens the code, which starts as a small working example. The `// @in`, `// @out`, `// @menu` and `// @sampler` lines at the top declare the sockets and parameters: save, and the node follows. A mistake in these lines shows as an error on the node, which keeps its sockets. Helper functions can have any name, even one another node uses. For a node to use everywhere, add a snippet to the library instead (see Development).

### Ambient occlusion

**Ambient Occlusion** darkens corners and contacts. A GLSL MAT can't trace rays, so there it looks in a depth image of the scene:

1. Add a second Render TOP with the same camera, geometry and resolution, and any other material (a Constant MAT) as its **Override Material**.
2. Add a Depth TOP reading that Render TOP, and set it as the node's **Depth**.

What the camera doesn't see doesn't darken. A path tracer traces real rays instead.

### Baking to textures

**Bake** turns any node's output into an image laid out by a geometry's texture coordinates. Wire in a colour, a float or a vector, straight from the node that makes it, and set the **Geometry**: no shader or Evaluate Shader is needed. For the maps of a PBR MAT, use one Bake for each: what feeds Base Color into one, what feeds Roughness into another.

It renders with the Render TOP's UV Unwrap mode, updates live, and costs nothing while nothing changes.

- The output is a TOP. **Save** writes it to a file, .png or .exr. The values are written as they are: in another program, load the image as raw (non-color) data.
- **As Normal Map** turns a normal (from a Bump or a Normal Map) into a tangent-space normal map. The geometry then needs tangents (Normal POP with Tangents on, or Attribute Create SOP), as for any normal map in a PBR MAT.
- The geometry needs texture coordinates that don't overlap. The copies of an instanced geometry land on top of one another.
- A shader can be baked too, as its lit colour: set **Lights** for it, and for a Shader To RGB.
- What depends on the point of view (Fresnel, Layer Weight, Camera Data) is baked as seen from straight above the surface. Ambient Occlusion gives 1.

### Geometry attributes (POPs)

Shaders read geometry attributes by name, so anything a POP network computes can drive a material:

- **Tex Coord** has an Attribute parameter, `Tex` by default: the POP texture attribute, and texture layer 0 of a SOP.
- **Attribute** reads any attribute (`Color`, `PartAge`, a custom one). Set its type to the attribute's size (Float, Vec2, Vec3, Vec4): TouchDesigner needs the exact size.
- **Vertex Color** is the point colour (`Color`), **Geometry** gives position and normal.

Evaluate Shader declares every attribute the graph reads on its GLSL MAT's Attributes page. A missing attribute reads as 0.

### Limits

- The nodes build GLSL MATs, and materials for one path tracer (below).
- No GLSL TOP target, no vertex-stage nodes (displacement), no node groups yet.
- Transparency (Transparent BSDF, a Mix Shader towards nothing) needs **Blending** turned on by hand on the Evaluate Shader's `glsl_mat` (Common page).
- A Sampler, Triplanar, Normal Map or Color Ramp without a TOP renders flat magenta until a TOP is set.
- GLSL compile errors are not reported on Evaluate Shader yet: look at its `glsl_mat_info` DAT.
- Vector Transform's object space is the Geometry COMP's transform; it does not include instancing.
- A project holds either the development `/matx` or a released `MATX`, not both: they share the `Matx` op shortcut and the MATX family name.

## How it works

Each node COMP has an In DAT per input socket and a Script DAT plus Out DAT per output socket. The Script DAT merges the JSON of everything wired into it, adds its own entry and passes the result on. Script DATs track what they read, so changing a menu or a wire re-cooks only the chain below it.

The JSON is modelled on ComfyUI's API format: a flat dictionary of nodes keyed by an id (`n<op id>`), each with a `type` and `inputs`. An input is a literal or a link `[source_node_id, output_name]`, and `output` names the node plugged into Evaluate Shader (`examples/noise_pbr.json`):

```json
{
  "version": 1,
  "nodes": {
    "n_uv":    {"type": "TexCoord", "inputs": {}},
    "n_noise": {"type": "NoiseTexture", "inputs": {"vector": ["n_uv", "uv"], "scale": 4.0}},
    "n_bsdf":  {"type": "PBR", "inputs": {"base_color": ["n_noise", "color"], "roughness": 0.35}}
  },
  "output": ["n_bsdf", "bsdf"]
}
```

What the node COMPs send holds no values. An unconnected input is under `pars` instead, as the place of its parameter: `"pars": {"scale": ["/project1/Noise1", "Scale"]}`. Evaluate Shader's mode decides what becomes of it (`edit_graph()` or `baked_graph()` in `core/matx.py`), so changing a value in Edit doesn't touch the graph at all.

Nodes also carry `menus`, `samplers` (TOP paths), `uniforms` and `attribs` when they use them. A failing node writes an `error` into the graph instead of raising, and it propagates down to Evaluate Shader.

**Evaluate Shader** walks the graph back from its Surface input, sorts it topologically (and rejects cycles), renumbers the nodes (operator ids change every time a project is opened, and the generated shader and its uniform names must not), and concatenates one GLSL function per node type plus the helpers they need. The vertex shader passes on only the attributes the graph reads. Links between types convert as in Blender (a float splats to a vector, a colour to a float by luminance). Evaluate Shader then binds the TOPs, uniforms and attributes on the GLSL MAT's Samplers, Colors, Vectors and Attributes pages. Generated shaders follow the structure of TouchDesigner's own PBR MAT export, and an error produces a flat magenta shader rather than an empty one (TouchDesigner crashes on a rendered GLSL MAT with empty shaders).

A shading node returns a **closure**: its lit radiance and alpha. Each shading node runs its own lighting loop, so Mix Shader and Add Shader are exact, at the cost of lighting once per shading node.

### Materials for a path tracer

The same Evaluate Shaders are materials for the Path Tracer COMP of td-pathtracing, a realtime path tracer for TouchDesigner:

1. Have MATX (or the development `/matx`) and `PathTracer.tox` in one project.
2. Give the path tracer's material table a `matx` column. In the row of a material, put the path of its Evaluate Shader, relative to the network the table is in. Rows without one keep their constants.
3. Look at **MATX Status** on the path tracer's Inputs page: it names the rows that could not be used, and the attributes the scene lacks.

Values changed in Edit mode show at once. Changing the graph recompiles the path tracer's shader, which takes a few seconds with several materials in use. What the scene's POPs need to have, and the limits, are in that project's README.

**How it works, and other path tracers.** `core/td_trace.py` collects the graphs and binds their TOPs and uniforms on the path tracer's GLSL POP; `generate_library()` in `core/codegen.py` writes the GLSL. A path tracer lights the surface itself, so there a closure describes the surface (colour, metallic, roughness, specular, normal, emission, weight, alpha) instead of its lit colour. The result is one GLSL library holding every material, numbered in the order the graphs were given. Any GLSL POP that traces rays can use it:

```python
trace = op.Matx.op('core/td_trace').module
library = trace.library_for([op('evaluate_gold'), op('evaluate_wood')])   # library['numbers']: their numbers by path
trace.bind(library, op('glsl_path'))                                      # first the TOPs and uniforms ...
op('matx_library').text = library['library']                              # ... then the GLSL that reads them
```

The path tracer traces the rays, tells the library what a ray hit, and shades what it gets back:

```glsl
#include "matx_library"      // a Text DAT next to the GLSL POP

float matxRandom() { ... }   // yours: a new random number in [0, 1) at every call

// yours too, if a material uses Toon BSDF or Shader To RGB: the light `s` reflects from your lights
vec3 matxDirectLight(MatxClosure s) { ... }

MatxVertex corner(uint prim, uint k)      // the scene's triangles are on input 1
{
	uint p = TDInputPointIndex(1, prim * 3 + k);
	MatxVertex v = matxVertex(TDIn_P(1, p), TDIn_N(1, p));   // white, no uv, object space = world space
	v.uv = TDIn_Tex(1, p);                                   // then whatever else the POP has
	return v;
}

// after a ray query hit triangle `prim`
matxSetTriangle(corner(prim, 0), corner(prim, 1), corner(prim, 2),
                rayQueryGetIntersectionBarycentricsEXT(q, true), rayDirection, pixelSizeAtTheHit);
MatxClosure s = matxEval(material);                          // e.g. from an attribute of the primitives

light += throughput * s.emission;
if (matxRandom() >= s.alpha) { /* go straight on */ }
else { /* scatter: throughput *= s.weight * BSDF * cosine / pdf */ }
```

- Every node works in both renderers. Texture, colour, math and input nodes give the same values as in the GLSL MAT.
- Instance Info and Instance Attribute read `matxInstance`, which holds the index, colour, location and custom attributes of the copy that was hit: set it before `matxEval()` if a material uses them.
- Ambient Occlusion calls `float matxOcclusion(vec3 position, vec3 normal, float radius)`, which is yours to write: the share of rays around the normal that hit nothing within the radius.
- `matxSeeThrough(material)` tells whether rays can go through a material at all, `matxAlpha(material)` is its alpha alone and `matxEmission(material)` its emission alone. Use these for shadow rays and for sampling emitters: a compiler copies `matxEval()`, with every node of every material, to each place that calls it.
- After `matxEval()`, `matxAverage` holds the average albedo, reflectance and roughness of mixed shaders: guides for a denoiser. Where `matxNoisy(material)` is true the emission comes from random rays, so a denoiser should smooth it.
- Edit and Baked exist here too: `library_for()` follows each Evaluate Shader's Mode.
- Toon BSDF and Shader To RGB work on the lit colour, which a path tracer doesn't have yet when it evaluates a material. They ask for it with `matxDirectLight()`, so they see direct light only, no bounces, and give their result as emission.
- Mix Shader and Add Shader pick one of their shaders at random for each hit, so the path tracer always has a single surface to shade.
- Bump always works as in High quality. `pixelSizeAtTheHit` (hit distance times the angle of a pixel) is the detail it resolves.
- Attributes read by name are members of `MatxVertex` (`v.attr_Heat`), with a `#define MATX_HAS_attr_Heat` to test for.
- Camera Data, Matcap UV and Vector Transform read `matxTransforms`, and Texture Coordinate's Window reads `matxWindow`: set them if a material uses these nodes.
- Ray queries take triangles only: turn quads into triangles with a Convert POP.

## Development

### Setup

Clone the repo and open `matx-testingGround.toe` in TouchDesigner. The project uses [Embody](https://github.com/dylanroscover/Embody) to keep its COMPs and DATs in text files, and its Envoy MCP server lets Claude Code work in the live project (see `CLAUDE.md`).

- `/matx` (op shortcut `Matx`) is the library. It holds `core/` (Text DATs synced to `core/*.py`), `snippets/` (synced to `glsl/`), `nodes/` (the generated node COMPs and `EvaluateShader`), `fam` (TDFam, the MATX TAB menu) and `scratch/` (the shader test bench).
- `/matx_demo` is a test scene.
- The repo files are the source of truth: edit them in your editor and TouchDesigner reloads them.

### Adding or changing a node

Each node is one file, `glsl/nodes/<Type>.glsl`: a header of `// @...` lines declaring its sockets, menus, samplers and attributes, then a GLSL function `matx_<Type>(...)`. The comment above the function documents the node. For example:

```glsl
// @type Sampler
// @category Texture
// @sampler sampler2D image     (a TOP parameter on the node)
// @in vec3 vector = uv         (unconnected: reads the mesh UV)
// @out vec3 color
// @out float alpha
void matx_Sampler(sampler2D image, vec3 vector, out vec3 color, out float alpha) { ... }
```

The header is the only declaration: codegen, the node's Script DATs and the builder all read it. The full list of header lines (`@menu`, `@uniform`, `@attrib`, `@enable`, `@differentiate`, `@requires`, `@alpha`, `@emission`, ...) is in the docstring of `core/codegen.py`. Shared helpers live in `glsl/lib/` (`view`, `lighting`, `hash`, `fbm`) and are pulled in with `// @requires <name>`.

One file serves the GLSL MAT and the path tracer. Where they have to differ, put the path tracer's version in an `#ifdef MATX_TRACE ... #else ... #endif`; codegen keeps only the target's branch. Shading nodes need one, and so does anything using screen derivatives. A shading node also lists the inputs its alpha comes from (`@alpha`, unless it is an input called alpha) and those its emission comes from (`@emission`), so that shadow and light rays run only that part of a graph.

Press **Build** on `/matx` (Matx page) after adding a file. Build generates `snippets/` and `nodes/`, upgrades every copy of a node in the project, and writes each node's menu label and group into the TDFam family. It only adds or updates DATs and parameters, so it never overwrites values you set. Editing an existing snippet needs no Build: every node of that type re-cooks.

### Tests

- `python -m unittest discover -s tests` runs the pure-Python tests (no TouchDesigner needed), including one that generates every snippet through every output.
- `python core/codegen.py examples/noise_pbr.json out` writes the shaders for a graph to `out.vert` and `out.frag`.
- Inside TouchDesigner, `tests/td_bench.py` drives the test bench at `/matx/scratch/rig`. `op.Matx.op('scratch/rig/harness').module.compile_all()` compiles every node type on a real GLSL MAT and returns `{}` when all of them compile, and `check_values()` compares rendered values with known answers (both sides of a surface, ramp ends, NaN). `compare_targets()` compares what every node renders in Edit mode with Baked. Given the path of td-pathtracing's `release/PathTracer.tox`, it also compares both modes with what that path tracer shows at the same pixels, and `check_tracer(path)` compares its transparency, mixes, reflections and emitters with known answers. These two need a GPU with hardware ray tracing. `all_menus=True` covers every menu item; TouchDesigner does not respond while the tests run (minutes).

### Release

Press **Release** on `/matx` to get one self-contained `.tox` to use in other projects. It runs Build, then a few frames later saves a Base COMP named `MATX` to **Release File** (`release/MATX.tox` by default, git-ignored).

`MATX` holds copies of `core`, `snippets`, `nodes` and the TDFam `fam`, with every file baked in. It also carries:

- the `Matx` op shortcut;
- this repo's `LICENSE` and TDFam's `NOTICE`;
- an About page showing the **Version** (the newest entry of [CHANGELOG.md](CHANGELOG.md)) and **Built** (the git branch, commit and time it was baked from).

The scratch rig and the Build and Release pulses stay behind. From Python: `op.Matx.op('core/td_release').module.release(op.Matx)`, or `bake(op.Matx, path)` to save the library as it is without building.

To publish a release on GitHub (this needs the [GitHub CLI](https://cli.github.com), signed in with `gh auth login`):

1. Add a `## [x.y.z] - YYYY-MM-DD` section at the top of `CHANGELOG.md`, then commit and push it on `main`.
2. Press **Release** on `/matx`.
3. Run `python tools/release.py --dry-run` to check everything without changing anything. Then run `python tools/release.py`: it tags `vX.Y.Z`, pushes the tag, and creates the release with `MATX-vX.Y.Z.tox` and the changelog section as its notes.

The script stops if the tree is dirty, `main` isn't pushed, the version is already released, or the tox is older than the last commit.

## Repository layout

```
tdx-matx/
  matx-testingGround.toe   the project: the /matx library, the /matx_demo scene, the test bench
  glsl/nodes/              one snippet per node type
  glsl/lib/                helpers shared through @requires (view, lighting, hash, fbm)
  core/                    shared Python: matx.py (graph JSON, node builder), codegen.py (graph -> GLSL),
                           td_builder.py (Build), td_bake.py (Bake), td_release.py (Release), td_*_callbacks.py (DAT callbacks)
  tests/                   unit tests, and td_bench.py for the test bench inside TouchDesigner
  tools/release.py         publishes a GitHub release
  examples/                an example graph and its generated shaders
  third_party/TDFam/       vendored TDFam (Apache-2.0, with its LICENSE and NOTICE)
  release/                 (git-ignored) the baked MATX.tox
  CHANGELOG.md             release notes, newest first
```

## Credits

The MATX TAB menu is built on [TDFam](https://github.com/dotsimulate/TDFam), the open-source operator-family framework by Lyell Hintz / dotsimulate and Dan Molnar / function.str, vendored under the Apache License 2.0. Most nodes are ports of [Blender](https://www.blender.org)'s shader nodes.
