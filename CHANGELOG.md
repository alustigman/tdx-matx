# Changelog

All notable changes to tdx-matx are listed here, newest first. Each release on GitHub carries the
baked library, `MATX-v<version>.tox`, and the notes of its section below.

## [0.2.0] - 2027-01-01

### Added

- Evaluate Shaders are materials for the Path Tracer COMP of td-pathtracing: name them in the `matx` column of its
  material table. The nodes describe the surface a ray hit, and the path tracer lights it. Every node works in
  both renderers. `core/td_trace.py` is the interface, for that path tracer or another one in a GLSL POP.
  The Path Tracer COMP is not public yet; it is planned for a later release.
- Evaluate Shader has a **Mode**. **Edit** makes every value set on the nodes a uniform, so changing one no
  longer recompiles the shader. **Baked** compiles the values in, except those of nodes with As Uniform on
  and Time, for the fastest shader. New Evaluate Shaders start in Edit, existing ones are set to Baked.
- **Bake** renders any node's output (a colour, a float, a vector, a normal as a normal map, a lit shader) into an
  image laid out by a geometry's texture coordinates, and saves it as PNG or EXR.
- **Instance Info** and **Instance Attribute**: a random value, index, location, colour and custom attributes per
  copy of an instanced geometry.
- **RGB Curves**, **Texture Array** (one image out of many, from a Texture 3D TOP), **Ambient Occlusion** (from a
  depth image in a GLSL MAT, traced in a path tracer) and **Custom GLSL** (a node with its own code, whose
  sockets follow it).

### Fixed

- Materials keep their TOPs and uniforms (Sampler, Color Ramp, Triplanar, Normal Map, Time, As Uniform)
  when a project is opened and when a material is duplicated or loaded from a `.tox`. They read black
  and 0 before, so a Bump whose Strength came from a Value with As Uniform on looked flat.
- Noise reads the mesh UV when nothing is wired into its Vector, like the other textures. A parameter left over
  from an early version made it a flat colour.
- Bump, and Geometry's Normal, no longer shade back faces black.
- Bump in High quality with a Filter Width of 0 is flat instead of noise.
- Matcap UV is no longer mirrored on back faces.
- Color Ramp no longer blends its first and last colours together at 0 and 1, and reads the TOP at
  full resolution instead of from a mipmap.
- Normal Map's preview shows the normal map: the preview plane has tangents.
- Vector Math's Reflect and Refract ignore a Vector B of 0 instead of returning NaN, and Math's Power
  returns 0 instead of infinity for 0 to a negative power.

### Changed

- Geometry's Normal points to the geometry's outer side on back faces, where it used to face the
  camera. Backfacing tells which side is seen.

## [0.1.0] - 2026-11-15

First release: node-based material shaders for TouchDesigner. Build a GLSL MAT by wiring nodes
in the network editor, the way you would in Blender's shader editor.

### How it works

- Each node is a COMP. Nodes pass a JSON description of the shader graph to each other instead of
  pixels or samples, and **Evaluate Shader** turns it into the vertex and pixel shaders of a GLSL
  MAT, binding the TOPs, uniforms and geometry attributes the graph uses on the MAT's pages.
- Evaluate Shader is also the material output: its Surface input takes a shader, or any value,
  which is shown as emission.

### Nodes

60 nodes, most of them ports of Blender's shader nodes (same inputs, same maths), in the MATX
family of the TAB menu:

- **Input:** Tex Coord, Attribute, Vertex Color, Geometry, Camera Data, Fresnel, Layer Weight,
  Time, Value, RGB, XYZ.
- **Texture:** Noise, Voronoi, White Noise, Wave, Checker, Brick, Gradient, Magic, Shape, Sampler,
  Triplanar, Normal Map.
- **Color:** Mix Color, Invert Color, Hue Saturation, Brightness Contrast, Gamma, Posterize.
- **Converter:** Math, Vector Math, Map Range, Clamp, Mix Float, Mix Vector, Separate / Combine
  XYZ, Separate / Combine Color, RGB To BW, Blackbody, Color Ramp, Shader To RGB.
- **Vector:** Mapping, Vector Rotate, Vector Transform, Bump, Polar Coordinates, Twirl, Flipbook,
  Matcap UV.
- **Shader:** PBR, Diffuse BSDF, Glossy BSDF, Toon BSDF, Emission Shader, Transparent BSDF, Mix
  Shader, Add Shader, Evaluate Shader.

### Highlights

- **PBR through TouchDesigner's own lighting**: the PBR node matches the PBR MAT and works with the
  render's Light COMPs and Environment Light COMPs; shaders mix and add like Blender's.
- **Geometry attributes by name**: Tex Coord, Attribute, Vertex Color and Geometry read POP or SOP
  attributes (`Tex`, `Color`, `PartAge`, any custom one), so a POP network can drive a material.
- **TOPs in materials**: Sampler and Color Ramp read TOPs; Normal Map samples a normal map with the
  geometry's tangents, like the PBR MAT.
- **Animate without recompiling**: Value and RGB can be uniforms (As Uniform), and Time is one.
  Menus (a Noise type, a Math operation) are compiled in.
- **Bump quality**: Low measures the slope per 2x2 pixel block; High re-evaluates the height at
  neighbouring pixels for a smooth result on any procedural texture.
- **Blender-like editing**: sockets coloured by type, a connected input greys out its parameter
  (as does a menu that leaves it unused), a Preview toggle shows a node's output on a plane, and
  Edit Shader opens a node's GLSL snippet in your editor.
- **One self-contained `.tox`**: drop `MATX.tox` into a project and the MATX family installs in the
  TAB menu. It carries the license and TDFam's notice.

### Requirements and limits

- Tested with TouchDesigner 2025.33230. Generates GLSL MAT shaders only (no GLSL TOP or POP).
- A project holds either the development `/matx` or a released `MATX`, not both (they share the
  `Matx` shortcut and the family name).
- No node groups yet.
