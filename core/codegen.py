"""
Graph -> GLSL MAT shader generation.

Pure Python (no TouchDesigner imports) so it can be unit tested outside TD.

Snippet files (glsl/nodes/*.glsl) start with a header of `// @key value` lines:

    // @type  NoiseTexture
    // @category Texture         (the node's group in the MATX family's OP Create menu)
    // @in    vec3 vector = 0.0
    // @in    float scale = 5.0
    // @in    float angle = 0.0 [-180 180]   (optional slider range of the node's parameter)
    // @in    vec3 coord = uv    (a default naming an ATTRIBUTE reads it when unconnected)
    // @out   float fac
    // @out   vec3 result vector  (vector|color: what a vec3/vec4 carries when its name does not
                                   tell, see socket_kind; it only picks the socket's colour)
    // @attr  uv                 (vertex attribute the snippet reads, see ATTRIBUTES)
    // @requires hash            (helper file glsl/lib/hash.glsl, included once)
    // @sampler sampler2D image  (a texture per node instance, see SAMPLER_TYPES)
    // @sampler sampler2D depth raster   (one only the GLSL MAT has, see the targets below)
    // @uniform value            (an @in the node may keep as a uniform in a baked shader)
    // @uniform time = absTime.seconds   (an @in that is always a uniform, driven by an expression)
    // @menu  operation add subtract   (a constant chosen from a menu, the first item by default)
    // @attrib vec3 attribute = Tex texcoord   (a geometry attribute chosen by name, see below)
    // @enable c if operation multiply_add wrap   (when a parameter is in use, see below)
    // @differentiate height by filter_width if quality high   (see below)
    // @alpha color              (path tracer: the inputs a shading node's alpha comes from, see below)
    // @emission emission emission_strength   (the same for the light it emits)

The graph's `output` ([node_id, socket]) is the surface the shader renders. A closure output
supplies radiance and alpha; any other value is shaded as emission, converted to vec4 like any
link except that a float is opaque grey (float x -> vec4(vec3(x), 1.0), vec3 c -> vec4(c, 1.0)).

The body must define `void matx_<type>(<samplers...>, <menus...>, <attribs...>, <ins...>,
out <outs...>)` with parameters in the order the @sampler, @menu, @attrib, @in, then @out lines
appear (a menu is an `int`).

A menu is not a socket: the node carries `"menus": {name: item}` in the graph and the call passes
the item as a compile-time constant. Each menu item gets `const int MATX_<TYPE>_<MENU>_<ITEM>`
(upper case, numbered in header order) ahead of the snippet body, so the snippet can `switch` on
the parameter by name and the compiler folds the switch away.

A node with samplers carries `"samplers": {name: TOP path}` in the graph. Each one becomes a
`uniform sampler2D sMatx_<node>_<name>` in the pixel shader, and generate() returns the
(uniform, TOP path) pairs for the host to bind on the GLSL MAT's Samplers page.

A node can carry `"uniforms": {input: [op path, par name]}` for inputs its snippet declares with
@uniform. Each one becomes a `uniform <type> uMatx_<node>_<input>` in the pixel shader instead of
a literal, and generate() returns [uniform, op path, par name, page] rows for the host to bind
on the GLSL MAT, so the value can change without recompiling the shader. A colour input (see
is_color) goes on the MAT's Colors page, which feeds a vec4 uniform (a vec3 input reads its .rgb);
any other input goes on the Vectors page. `// @uniform <input> = <expression>` makes the input
always a uniform: the node's parameter runs the TouchDesigner expression (Time: absTime.seconds).

`// @attrib <type> <name> = <Default> [texcoord | typed]` reads a geometry attribute (a POP or SOP
attribute such as Tex, Color or a custom one) whose NAME is chosen on the node: the node carries
`"attribs": {name: [attribute name, type]}`. The vertex shader reads it with TDAttrib_<Name>()
and passes it to the pixel shader in the Vertex block (`attr_<Name>`), and generate() returns
[attribute name, MAT type] rows for the host to declare on the GLSL MAT's Attributes page, which
is what makes TDAttrib_<Name>() exist. The declared size must match the geometry's attribute, so
a `typed` attrib lets the node choose it (float..vec4; the value is converted to the snippet's
parameter type). A `texcoord` attrib (vec3) is read with TDTexAttrib_<Name>(0u), which is the POP
attribute for POPs and uv[0] for SOPs; `Tex` read that way is the built-in `uv` attribute.

`// @enable <name>... if|unless <menu> <item>...` tells the node which parameters a menu leaves
unused, the way Blender hides them: the parameters of the named @in, @menu or @attrib entries are
greyed out unless (`if`) or while (`unless`) the menu holds one of the items. Several @enable
lines on one parameter must all hold. It only drives the node's UI; the shader does not change.

`// @differentiate <input> [by <float input>] [if <menu> <item>...]` gives the snippet the input
as it is at the neighbouring pixels too, the way Blender's Bump gets its height: the function takes
two more parameters right after the input, `<input>_dx` and `<input>_dy`, holding the input as at
the pixel `by` pixels to the right and the one `by` pixels above (1.0 without `by`). The graph that
feeds the input is not differentiated: the nodes of it that read the geometry (the Vertex block,
directly, through an attribute default or an @attrib, or gl_FragCoord) are emitted twice more, with
every such read moved to the neighbouring pixel (iVert.x + by * dFdx(iVert.x)). So any texture
fed by any coordinate works, and nodes that do not depend on the pixel are not repeated. With
`if`, this happens only while the node's menu holds one of the items; otherwise, or when the input
does not depend on the pixel, `<input>_dx` and `<input>_dy` are the input itself. Within such a
repetition, a nested differentiated input keeps its values at this pixel.

A node can bring its own snippet as `"code": <text>` in the graph (the Custom GLSL node). Its type
and everything it defines get a suffix made from the text (see custom_snippet), so two such nodes
never clash.

There are three targets. generate() writes the vertex and pixel shaders of a GLSL MAT.
generate_library() writes the materials of a path tracer (td-pathtracing's Path Tracer COMP, through
core/td_trace.py): GLSL functions that tell what the surface is like where a ray hit, for a compute
shader (a GLSL POP) that traces the rays and lights the surface itself. generate_bake() puts that same
library in a GLSL MAT that draws a graph's output as an image, laid out by the geometry's texture
coordinates. Snippets and helpers are shared. Where they have to differ they say so with

    #ifdef MATX_TRACE       (or #ifndef MATX_TRACE)
    ...
    #else
    ...
    #endif

which is resolved here, so neither target's source contains the other's branch. In a path tracer:

- MatxClosure describes the surface instead of its lit colour (see TRACE_CLOSURE), so every snippet
  with a closure socket needs a MATX_TRACE branch; one without cannot be used and says so. One that
  needs the lit colour asks the path tracer for it with matxDirectLight().
- The Vertex block is still read as `iVert.<member>` and TDFrontFacing() and uTDMats still work:
  they are pointed at what the path tracer told about the hit (see TRACE_READS).
- There are no screen derivatives: @differentiate always applies, whatever its `if`.
- A @sampler marked `raster` does not exist: the function's parameter goes in an #ifndef MATX_TRACE.
- What an instance is comes from matxInstance.
- Most rays only need a surface's alpha, or its emission: matxAlpha() and matxEmission() run just the
  part of the graph these come from. A shading node says which of its inputs that is with @alpha (an
  input called alpha counts without it) and @emission; its other inputs are left out. One with shader
  inputs mixes those, so all of its inputs count. A shading node without any is opaque, or emits nothing.
"""
import hashlib
import re

CLOSURE = 'closure'
TYPES = ('float', 'vec2', 'vec3', 'vec4', CLOSURE)
GLSL_TYPE = {'float': 'float', 'vec2': 'vec2', 'vec3': 'vec3', 'vec4': 'vec4',
             CLOSURE: 'MatxClosure'}
COMPONENTS = {'float': 1, 'vec2': 2, 'vec3': 3, 'vec4': 4}
SAMPLER_TYPES = ('sampler2D', 'sampler2DArray')
# abstract type -> type menu value on the GLSL MAT's Attributes page
MAT_ATTRIB_TYPE = {'float': 'float', 'vec2': 'float2', 'vec3': 'float3', 'vec4': 'float4'}
ATTRIB_FLAVORS = ('texcoord', 'typed')
# a vec3/vec4 socket whose name contains one of these is a vector, otherwise a colour
SPATIAL_WORDS = ('vector', 'normal', 'pos', 'uv', 'coord', 'offset', 'dir', 'tangent', 'scale',
                 'location', 'rotation', 'axis', 'center')


class MatxError(Exception):
	pass


# name -> (glsl type, member of the Vertex interface block, vertex shader expression).
# Snippets read an attribute in the pixel shader as `iVert.<member>`. Members are emitted in
# this order and only for attributes the graph uses (SURFACE_ATTRS are always emitted: fog
# needs them). `worldSpacePos` and `normal` are locals of the vertex main().
# TDCameraIndex() only exists in the vertex stage, hence camera_index is a flat member.
ATTRIBUTES = {
	'color':        ('vec4',     'color',          'TDInstanceColor(TDColor())'),
	'world_pos':    ('vec3',     'worldSpacePos',  'worldSpacePos.xyz'),
	'world_normal': ('vec3',     'worldSpaceNorm', 'normalize(TDDeformNorm(normal))'),
	'object_pos':   ('vec3',     'objectPos',      'pos'),
	'object_normal': ('vec3',    'objectNorm',     'normal'),
	'uv':           ('vec3',     'uv',             'TDInstanceTexCoord(TDTexAttrib_Tex(0u))'),
	'world_tangent': ('vec4',    'worldSpaceTangent', 'vec4(TDDeformNorm(TDAttrib_T().xyz), TDAttrib_T().w)'),
	'camera_index': ('flat int', 'cameraIndex',    'TDCameraIndex()'),
	'instance_index': ('flat int', 'instanceIndex', 'TDInstanceID()'),
	# where the geometry's origin ends up for this instance, whatever the instancing order
	'instance_location': ('flat vec3', 'instanceLocation', 'TDDeform(vec3(0.0)).xyz'),
}

# Built-in attributes that read a geometry attribute, which must then be declared on the GLSL
# MAT's Attributes page: name -> (geometry attribute, abstract type). TDTexCoord(0u) is empty
# for POPs; TDTexAttrib_Tex(0u) is Tex for POPs and uv[0] for SOPs.
# world_tangent is the T attribute (tangent, w the handedness) in world space, not normalized
# here so a missing T stays zero instead of NaN.
ATTRIBUTE_GEO = {'uv': ('Tex', 'vec3'), 'world_tangent': ('T', 'vec4')}

# The shader output (fog) reads these whatever the graph contains.
SURFACE_ATTRS = ('world_pos', 'camera_index')

# A snippet or helper that matches this depends on the pixel (see @differentiate).
PIXEL_READ = re.compile(r'\biVert\.|\bgl_FragCoord\b')

# What an unconnected closure input is: no light and no coverage, so adding it changes nothing
# and mixing towards it fades the surface out.
EMPTY_CLOSURE = 'MatxClosure(vec3(0.0), 0.0)'
EMPTY_TRACE_CLOSURE = 'MatxClosure(vec3(0.0), 0.0, 1.0, 0.0, vec3(0.0, 0.0, 1.0), vec3(0.0), 0.0, 0.0)'

PIXEL_PREAMBLE = '''\
struct MatxClosure {
	vec3 radiance;
	float alpha;
};
'''


# --------------------------------------------------------------------------
# Snippets
# --------------------------------------------------------------------------

def _parse_default(type_, text):
	if re.match(r'[A-Za-z_]\w*$', text):
		if text not in ATTRIBUTES:
			raise MatxError('default %r is neither a number nor an attribute' % text)
		if ATTRIBUTES[text][0] not in COMPONENTS:
			raise MatxError('attribute %r cannot be an input default' % text)
		return text   # attribute name: read iVert.<member> when the input is unconnected
	nums = [float(t) for t in text.split()]
	n = COMPONENTS[type_]
	if len(nums) == 1:
		nums = nums * n
	if len(nums) != n:
		raise MatxError('default %r does not fit type %s' % (text, type_))
	return nums[0] if n == 1 else nums


def parse_snippet(text):
	"""Returns dict(type, samplers=[(type,name)], raster_samplers=[names marked `raster`], menus=[(name,[items])], ins=[(type,name,default)],
	outs=[(type,name)], attrs, requires, uniforms, driven={uniform: expression},
	attribs=[(type,name,default attribute,flavor)], ranges={input: (low, high)},
	enables={parameter: [(menu, [items], True for `if` / False for `unless`)]},
	kinds={output: 'vector' | 'color'} (from `@out vec3 result vector`),
	differentiate={input: (by input or None, menu or None, [items])}, alpha=[inputs], emission=[inputs],
	category, body).
	A default is a float, a list of floats, an attribute name or None. @enable only drives the
	node's UI: the shader is the same whatever is greyed out."""
	snip = {'type': None, 'samplers': [], 'ins': [], 'outs': [], 'attrs': [], 'requires': [],
	        'uniforms': [], 'driven': {}, 'menus': [], 'attribs': [], 'ranges': {}, 'enables': {},
	        'kinds': {}, 'differentiate': {}, 'category': None, 'raster_samplers': [], 'alpha': [], 'emission': []}
	body = []
	for line in text.splitlines():
		m = re.match(r'\s*//\s*@(\w+)\s*(.*?)\s*$', line)
		if not m:
			body.append(line)
			continue
		key, rest = m.groups()
		if key == 'type':
			snip['type'] = rest
		elif key == 'category':
			snip['category'] = rest or None
		elif key in ('alpha', 'emission'):
			snip[key] = rest.split()
		elif key == 'in':
			m2 = re.match(r'(\w+)\s+(\w+)(?:\s*=\s*([^\[]+?))?(?:\s*\[\s*(\S+)\s+(\S+)\s*\])?$', rest)
			if not m2 or m2.group(1) not in TYPES:
				raise MatxError('bad @in line: %r' % line)
			t, name, d, low, high = m2.groups()
			snip['ins'].append((t, name, _parse_default(t, d) if d else None))
			if low is not None:
				try:
					snip['ranges'][name] = (float(low), float(high))
				except ValueError:
					raise MatxError('bad @in range: %r' % line)
		elif key == 'out':
			m2 = re.match(r'(\w+)\s+(\w+)(?:\s+(vector|color))?$', rest)
			if not m2 or m2.group(1) not in TYPES or (m2.group(3) and m2.group(1) not in ('vec3', 'vec4')):
				raise MatxError('bad @out line (want: type name [vector|color], vector/color on vec3/vec4): %r'
				                % line)
			snip['outs'].append((m2.group(1), m2.group(2)))
			if m2.group(3):
				snip['kinds'][m2.group(2)] = m2.group(3)
		elif key == 'attr':
			for a in rest.split():
				if a not in ATTRIBUTES:
					raise MatxError('unknown attribute %r' % a)
				snip['attrs'].append(a)
		elif key == 'requires':
			snip['requires'].extend(rest.split())
		elif key == 'uniform':
			if '=' in rest:   # `name = expression`: always a uniform, the parameter runs the expression
				name, expr = (x.strip() for x in rest.split('=', 1))
				if not re.match(r'\w+$', name) or not expr:
					raise MatxError('bad @uniform line: %r' % line)
				snip['uniforms'].append(name)
				snip['driven'][name] = expr
			else:
				snip['uniforms'].extend(rest.split())
		elif key == 'attrib':
			m2 = re.match(r'(\w+)\s+(\w+)\s*=\s*([A-Za-z_]\w*)(?:\s+(\w+))?$', rest)
			if not m2 or m2.group(1) not in COMPONENTS or (m2.group(4) or 'typed') not in ATTRIB_FLAVORS \
			        or (m2.group(4) == 'texcoord' and m2.group(1) != 'vec3'):
				raise MatxError('bad @attrib line (want: type name = Attribute [texcoord|typed], '
				                'texcoord being vec3): %r' % line)
			snip['attribs'].append(m2.groups())
		elif key == 'sampler':
			m2 = re.match(r'(\w+)\s+(\w+)(?:\s+(raster))?$', rest)
			if not m2 or m2.group(1) not in SAMPLER_TYPES:
				raise MatxError('bad @sampler line: %r' % line)
			snip['samplers'].append((m2.group(1), m2.group(2)))
			if m2.group(3):
				snip['raster_samplers'].append(m2.group(2))
		elif key == 'menu':
			words = rest.split()
			if len(words) < 2 or not re.match(r'[a-z]', words[0]) \
			        or not all(re.match(r'[a-z0-9][a-z0-9_]*$', w) for w in words) \
			        or len(set(words[1:])) != len(words) - 1:
				raise MatxError('bad @menu line (want: name item item..., lower case, unique): %r' % line)
			snip['menus'].append((words[0], words[1:]))
		elif key == 'enable':
			m2 = re.match(r'(\w+(?:\s+\w+)*?)\s+(if|unless)\s+(\w+)((?:\s+\w+)+)$', rest)
			if not m2:
				raise MatxError('bad @enable line (want: name... if|unless menu item...): %r' % line)
			names, word, menu, items = m2.groups()
			for name in names.split():
				snip['enables'].setdefault(name, []).append((menu, items.split(), word == 'if'))
		elif key == 'differentiate':
			m2 = re.match(r'(\w+)(?:\s+by\s+(\w+))?(?:\s+if\s+(\w+)((?:\s+\w+)+))?$', rest)
			if not m2 or m2.group(1) in snip['differentiate']:
				raise MatxError('bad @differentiate line (want: input [by input] [if menu item...], once '
				                'per input): %r' % line)
			name, by, menu, items = m2.groups()
			snip['differentiate'][name] = (by, menu, items.split() if items else [])
		else:
			raise MatxError('unknown snippet key @%s' % key)
	if not snip['type']:
		raise MatxError('snippet has no @type')
	ins = {name: (t, d) for (t, name, d) in snip['ins']}
	taken = list(ins) + [n for (_, n) in snip['samplers']]
	for (name, _) in snip['menus']:
		if name in taken:
			raise MatxError('@menu %s clashes with an @in or @sampler of the same name' % name)
		taken.append(name)
	for (_, name, _, _) in snip['attribs']:
		if name in taken:
			raise MatxError('@attrib %s clashes with an @in, @sampler or @menu of the same name' % name)
		taken.append(name)
	for name in snip['uniforms']:
		if name not in ins or ins[name][0] == CLOSURE or isinstance(ins[name][1], str):
			raise MatxError('@uniform %s must name a non-closure @in without an attribute default' % name)
	menus = dict(snip['menus'])
	with_par = [n for n, (t, d) in ins.items() if t != CLOSURE and not isinstance(d, str)]
	with_par += list(menus) + [n for (_, n, _, _) in snip['attribs']]
	for name, conditions in snip['enables'].items():
		if name not in with_par:
			raise MatxError('@enable %s must name an @in with a parameter, a @menu or an @attrib' % name)
		for (menu, items, _) in conditions:
			if menu not in menus or menu == name:
				raise MatxError('@enable %s: %r is not another @menu of the snippet' % (name, menu))
			unknown = [i for i in items if i not in menus[menu]]
			if unknown:
				raise MatxError('@enable %s: @menu %s has no item %s' % (name, menu, ', '.join(unknown)))
	for name, (by, menu, items) in snip['differentiate'].items():
		if name not in ins or ins[name][0] == CLOSURE:
			raise MatxError('@differentiate %s must name a non-closure @in' % name)
		if by is not None and (by not in ins or ins[by][0] != 'float'):
			raise MatxError('@differentiate %s: %r is not a float @in' % (name, by))
		if menu is not None and (menu not in menus or any(i not in menus[menu] for i in items)):
			raise MatxError('@differentiate %s: %r is not a @menu holding %s' % (name, menu, ', '.join(items)))
	snip['body'] = '\n'.join(body).strip() + '\n'
	if not re.search(r'\bvoid\s+matx_%s\s*\(' % snip['type'], snip['body']):
		raise MatxError('snippet %s must define void matx_%s(...)' % (snip['type'], snip['type']))
	return snip


_PARSED = {}   # snippet text -> parse_snippet result


def parse_snippet_cached(text):
	"""parse_snippet, remembered per text: the hosts parse every snippet on each cook. The result
	is shared, so callers must not modify it."""
	snip = _PARSED.get(text)
	if snip is None:
		if len(_PARSED) > 1024:   # edited snippets leave their old texts behind
			_PARSED.clear()
		snip = _PARSED[text] = parse_snippet(text)
	return snip


# What GLSL at the top level of a snippet defines: a function, a constant, a struct or a #define.
DEFINITION = re.compile(r'^(?:const\s+)?\w+\s+(\w+)\s*(?:\([^;{]*\)\s*\{|=)|^struct\s+(\w+)|^\s*#\s*define\s+(\w+)', re.M)
_CUSTOM = {}   # code -> custom_snippet result


def custom_snippet(code):
	"""parse_snippet of a node's own code, with its type and every top-level name it defines suffixed
	by a hash of the code, so that it cannot clash with the library or with another such node. Remembered
	per text and shared, like parse_snippet_cached."""
	snip = _CUSTOM.get(code)
	if snip is not None:
		return snip
	snip = dict(parse_snippet(code))
	old, tag = snip['type'], hashlib.sha1(code.encode('utf-8')).hexdigest()[:8]
	new = '%s_%s' % (old, tag)
	body = re.sub(r'\bmatx_%s\b' % old, 'matx_' + new, snip['body'])
	body = re.sub(r'\bMATX_%s_(?=\w)' % old.upper(), 'MATX_%s_' % new.upper(), body)
	flat, depth = [], 0   # the code without what is inside braces or in comments
	for ch in re.sub(r'//[^\n]*|/\*.*?\*/', '', body, flags=re.S):
		if ch == '{':
			depth += 1
			flat.append('{' if depth == 1 else '')
		elif ch == '}':
			depth -= 1
			flat.append('}\n' if depth == 0 else '')
		elif depth == 0 or ch == '\n':
			flat.append(ch)
	for m in DEFINITION.finditer(''.join(flat)):
		name = m.group(1) or m.group(2) or m.group(3)
		if name != 'matx_' + new:
			body = re.sub(r'(?<!\.)\b%s\b' % name, '%s_%s' % (name, tag), body)
	snip.update(type=new, body=body)
	if len(_CUSTOM) > 256:
		_CUSTOM.clear()
	_CUSTOM[code] = snip
	return snip


def load_snippets(nodes_dir, lib_dir):
	"""Reads glsl/nodes/*.glsl and glsl/lib/*.glsl from disk."""
	import os
	snippets = {}
	for f in sorted(os.listdir(nodes_dir)):
		if f.endswith('.glsl'):
			with open(os.path.join(nodes_dir, f), encoding='utf-8') as fh:
				s = parse_snippet(fh.read())
			snippets[s['type']] = s
	lib = {}
	for f in sorted(os.listdir(lib_dir)):
		if f.endswith('.glsl'):
			with open(os.path.join(lib_dir, f), encoding='utf-8') as fh:
				lib[f[:-5]] = fh.read()
	return snippets, lib


# --------------------------------------------------------------------------
# Value / type helpers
# --------------------------------------------------------------------------

def _f(x):
	s = repr(float(x))
	return s if any(c in s for c in '.en') else s + '.0'


def literal(type_, value):
	if type_ == CLOSURE:
		raise MatxError('closure inputs cannot be literals')
	n = COMPONENTS[type_]
	if isinstance(value, (int, float)):
		value = [value] * n
	if len(value) != n:
		raise MatxError('literal %r does not fit %s' % (value, type_))
	if n == 1:
		return _f(value[0])
	return '%s(%s)' % (type_, ', '.join(_f(v) for v in value))


def convert(expr, src, dst):
	if src == dst:
		return expr
	if CLOSURE in (src, dst):
		raise MatxError('cannot convert %s to %s' % (src, dst))
	if src == 'float':
		return '%s(%s)' % (dst, expr)
	if dst == 'float':
		xyz = expr if src == 'vec3' else '(%s).xyz' % expr
		if src == 'vec2':
			return '(%s).x' % expr
		return 'dot(%s, vec3(0.2126, 0.7152, 0.0722))' % xyz
	table = {
		('vec2', 'vec3'): 'vec3(%s, 0.0)',
		('vec2', 'vec4'): 'vec4(%s, 0.0, 1.0)',
		('vec3', 'vec2'): '(%s).xy',
		('vec3', 'vec4'): 'vec4(%s, 1.0)',
		('vec4', 'vec2'): '(%s).xy',
		('vec4', 'vec3'): '(%s).xyz',
	}
	return table[(src, dst)] % expr


def is_color(type_, name):
	"""vec3/vec4 sockets are colours unless the name looks spatial (vector, normal, uv, ...)."""
	return type_ in ('vec3', 'vec4') and not any(w in name.lower() for w in SPATIAL_WORDS)


def socket_kind(snip, type_, name):
	"""What a socket carries, as Blender colours it: 'float', 'vector', 'color' or 'shader'. A
	vec3/vec4 is a colour unless its name looks spatial (is_color) or its @out line says which."""
	if type_ == CLOSURE:
		return 'shader'
	if type_ == 'float':
		return 'float'
	if name in snip.get('kinds', {}):
		return snip['kinds'][name]
	return 'color' if is_color(type_, name) else 'vector'


def for_target(text, trace):
	"""text with its `#ifdef MATX_TRACE` and `#ifndef MATX_TRACE` blocks resolved: only the lines of
	the target's branch are left. Every other preprocessor line is kept."""
	if 'MATX_TRACE' not in text:
		return text
	out = []
	stack = []   # per open #if: None for one that is not ours, else whether its lines are kept
	for line in text.splitlines(True):
		m = re.match(r'\s*#\s*(ifdef|ifndef|if|else|elif|endif)\b\s*(\w*)', line)
		word = m.group(1) if m else None
		if word in ('ifdef', 'ifndef', 'if'):
			ours = word != 'if' and m.group(2) == 'MATX_TRACE'
			stack.append((trace == (word == 'ifdef')) if ours else None)
			if ours:
				continue
		elif word:
			if not stack:
				raise MatxError('#%s without #if' % word)
			if stack[-1] is not None:
				if word == 'elif':
					raise MatxError('#elif cannot follow #ifdef MATX_TRACE')
				if word == 'else':
					stack[-1] = not stack[-1]
				else:
					stack.pop()
				continue
			if word == 'endif':
				stack.pop()
		if False not in stack:
			out.append(line)
	if stack:
		raise MatxError('#if without #endif')
	return ''.join(out)


def _ident(node_id):
	return re.sub(r'\W', '_', str(node_id))


def _var(node_id, socket):
	return '%s_%s' % (_ident(node_id), socket)


# --------------------------------------------------------------------------
# Graph analysis
# --------------------------------------------------------------------------

def is_link(v):
	return isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)


def sort_graph(graph, root_id):
	"""Post-order DFS from root_id over links. Returns node ids, dependencies first."""
	nodes = graph['nodes']
	order, state = [], {}

	def visit(nid, path):
		if nid not in nodes:
			raise MatxError('link to missing node %r' % nid)
		if state.get(nid) == 2:
			return
		if state.get(nid) == 1:
			raise MatxError('cycle in graph: ' + ' -> '.join(path + [nid]))
		state[nid] = 1
		for v in nodes[nid].get('inputs', {}).values():
			if is_link(v):
				visit(v[0], path + [nid])
		state[nid] = 2
		order.append(nid)

	visit(root_id, [])
	return order


def _collect_lib(names, lib, seen, out, trace=False):
	"""Appends (name, source for the target) of the helper libraries to out, dependencies first."""
	for n in names:
		if n in seen:
			continue
		if n not in lib:
			raise MatxError('missing helper library %r' % n)
		seen.add(n)
		text = lib[n]
		deps = []
		for line in text.splitlines():
			m = re.match(r'\s*//\s*@requires\s+(.*)$', line)
			if m:
				deps.extend(m.group(1).split())
		_collect_lib(deps, lib, seen, out, trace)
		out.append((n, for_target(text, trace).strip() + '\n'))


# --------------------------------------------------------------------------
# Generation
# --------------------------------------------------------------------------

def generate(graph, snippets, lib=None):
	"""Shades graph['output'] (see surface_color). Returns dict(vertex=str, pixel=str,
	attributes=[...], order=[...], samplers=[[uniform, TOP path], ...],
	uniforms=[[uniform, op path, par name, 'color' | 'vector'], ...],
	attribs=[[geometry attribute, MAT attribute type], ...])."""
	b = _build(graph, snippets, lib or {})
	decls = [(ty, u) for (ty, u, _) in b['samplers']] + [(ty, u) for (ty, u, _, _, _) in b['uniforms']]
	members = [ATTRIBUTES[a] for a in ATTRIBUTES if a in b['attrs']] + b['named']
	pixel = _pixel(b['functions'], b['body'], members, surface_color(b['surface'], b['surface_type']), decls,
	               b['repeats'])
	return {'vertex': _vertex(members), 'pixel': pixel, 'attributes': b['attrs'], 'order': b['order'],
	        'samplers': [[u, path] for (_, u, path) in b['samplers']],
	        'uniforms': [[u, path, par, page] for (_, u, path, par, page) in b['uniforms']],
	        'attribs': [[name, MAT_ATTRIB_TYPE[ty]] for name, ty in b['geo'].items()]}


def _build(graph, snippets, lib, trace=False):
	"""What both targets need of a graph. Returns dict(body=[lines calling the nodes], functions=[(key,
	source)] of the helpers and node functions the body calls in the order to emit them, surface=the
	output's variable, surface_type, order, attrs, named=[(glsl type, Vertex member, vertex expression)],
	geo={geometry attribute: abstract type}, samplers=[(glsl type, uniform, TOP path)],
	uniforms=[(glsl type, uniform, op path, par name, MAT page)], repeats=whether an input is
	differentiated)."""
	if graph.get('error'):
		raise MatxError('upstream node failed: ' + graph['error'])
	nodes = graph['nodes']
	out = graph.get('output')
	if not out or out[0] not in nodes:
		raise MatxError('graph has no output node')
	root, socket = out
	if socket is None:
		raise MatxError('output node %s (%s) has no output socket' % (root, nodes[root]['type']))

	order = sort_graph(graph, root)
	custom = {nid: custom_snippet(nodes[nid]['code']) for nid in order if nodes[nid].get('code')}
	snippets = dict(snippets, **{sn['type']: sn for sn in custom.values()})
	used_types = []
	attrs = [] if trace else list(SURFACE_ATTRS)
	libs = []        # (name, source) of the helper libraries, dependencies first
	seen_lib = set()
	source = {}      # node type -> its function's source for the target
	body = []
	out_types = {}   # var name -> glsl abstract type
	samplers = []    # (glsl type, uniform name, TOP path)
	uniforms = []    # (glsl type, uniform name, op path, par name, MAT page)
	named = []       # (glsl type, Vertex member, vertex expression) of @attrib attributes
	geo = {}         # geometry attribute -> abstract type, for the MAT's Attributes page

	def use_attr(a):
		if a not in attrs:
			attrs.append(a)
		if a in ATTRIBUTE_GEO:
			use_geo(*ATTRIBUTE_GEO[a])

	def use_geo(name, ty):
		if geo.setdefault(name, ty) != ty:
			raise MatxError('attribute %s is read as %s and as %s' % (name, geo[name], ty))

	# Every node's call, its arguments as (text, link) with link = (source node, source variable,
	# source type, input type) for a wired input, and whether it depends on the pixel (`varying`).
	calls = {}
	varying = {}
	reads_pixel = {}   # node type -> its snippet or helpers read the Vertex block or gl_FragCoord
	for nid in order:
		node = nodes[nid]
		t = custom[nid]['type'] if nid in custom else node['type']
		if t not in snippets:
			raise MatxError('no snippet for node type %r (node %s)' % (t, nid))
		sn = snippets[t]
		if t not in used_types:
			used_types.append(t)
			for a in sn['attrs']:
				use_attr(a)
			_collect_lib(sn['requires'], lib, seen_lib, libs, trace)
			own = []
			_collect_lib(sn['requires'], lib, set(), own, trace)
			source[t] = for_target(sn['body'], trace)
			if trace and source[t] == sn['body'] and CLOSURE in [i[0] for i in sn['ins'] + sn['outs']]:
				raise MatxError('node %s: %s has no path tracer version, it needs the lit colour' % (nid, t))
			reads_pixel[t] = any(PIXEL_READ.search(s) for s in [source[t]] + [s for (_, s) in own])
		if node.get('pars'):
			raise MatxError('node %s (%s): the value of %s is in a parameter, use matx.edit_graph() or '
			                'matx.baked_graph() first' % (nid, t, ', '.join(sorted(node['pars']))))
		vary = reads_pixel[t] or bool(sn['attribs'])

		args = []
		for (ty, name) in sn['samplers']:
			if trace and name in sn['raster_samplers']:
				continue
			path = node.get('samplers', {}).get(name)
			if not path:
				raise MatxError('node %s (%s): no TOP for sampler %r' % (nid, t, name))
			uniform = 'sMatx_' + _var(nid, name)
			samplers.append((ty, uniform, path))
			args.append(uniform)
		for (name, items) in sn['menus']:
			item = node.get('menus', {}).get(name, items[0])
			if item not in items:
				raise MatxError('node %s (%s): %r is not a %s option' % (nid, t, item, name))
			args.append(menu_constant(t, name, item))
		for (ty, name, default, flavor) in sn['attribs']:
			a_name, a_type = node.get('attribs', {}).get(name) or (default, ty)
			if not re.match(r'[A-Za-z_]\w*$', str(a_name)):
				raise MatxError('node %s (%s): %r is not an attribute name' % (nid, t, a_name))
			if a_type not in COMPONENTS or (flavor != 'typed' and a_type != ty):
				raise MatxError('node %s (%s): attribute %s cannot be read as %s' % (nid, t, a_name, a_type))
			use_geo(a_name, a_type)
			if flavor == 'texcoord' and (a_name, a_type) == ATTRIBUTE_GEO['uv']:
				use_attr('uv')
				member = ATTRIBUTES['uv'][1]
			else:
				if flavor == 'texcoord':
					member, expr = 'tex_' + a_name, 'TDInstanceTexCoord(TDTexAttrib_%s(0u))' % a_name
				else:
					member, expr = 'attr_' + a_name, 'TDAttrib_%s()' % a_name
				if member not in [m for (_, m, _) in named]:
					named.append((GLSL_TYPE[a_type], member, expr))
			args.append(convert('iVert.' + member, a_type, ty))
		links = {}   # argument index -> (source node, source variable, source type, input type)
		at = {}      # input name -> argument index
		for (ty, name, default) in sn['ins']:
			at[name] = len(args)
			v = node.get('inputs', {}).get(name, default)
			ref = node.get('uniforms', {}).get(name)
			if ref is not None and not is_link(v):
				if ty == CLOSURE:
					raise MatxError('node %s (%s): input %r cannot be a uniform' % (nid, t, name))
				uniform = 'uMatx_' + _var(nid, name)
				if is_color(ty, name):   # the Colors page always feeds a vec4
					uniforms.append(('vec4', uniform, ref[0], ref[1], 'color'))
					args.append(uniform + '.rgb' if ty == 'vec3' else uniform)
				else:
					uniforms.append((GLSL_TYPE[ty], uniform, ref[0], ref[1], 'vector'))
					args.append(uniform)
				continue
			if v is None and ty == CLOSURE:
				args.append(EMPTY_TRACE_CLOSURE if trace else EMPTY_CLOSURE)   # an unconnected shader input
				continue
			if v is None:
				raise MatxError('node %s (%s): input %r has no value' % (nid, t, name))
			if isinstance(v, str):
				if v not in ATTRIBUTES:
					raise MatxError('node %s (%s): unknown attribute %r' % (nid, t, v))
				use_attr(v)
				a_type, member, _ = ATTRIBUTES[v]
				args.append(convert('iVert.' + member, a_type, ty))
				vary = vary or a_type in COMPONENTS
			elif is_link(v):
				src_id, src_sock = v
				key = _var(src_id, src_sock)
				if key not in out_types:
					raise MatxError('node %s: link to unknown output %s.%s' % (nid, src_id, src_sock))
				links[len(args)] = (src_id, key, out_types[key], ty)
				args.append(convert(key, out_types[key], ty))
				vary = vary or varying[src_id]
			else:
				args.append(literal(ty, v))
		diffs = {}   # argument index -> (argument index of `by` or None, whether it applies now)
		for name, (by, menu, items) in sn['differentiate'].items():
			chosen = node.get('menus', {}).get(menu, dict(sn['menus'])[menu][0]) if menu else None
			diffs[at[name]] = (at[by] if by else None, trace or menu is None or chosen in items)
		outs = []
		for (ty, name) in sn['outs']:
			var = _var(nid, name)
			out_types[var] = ty
			outs.append((GLSL_TYPE[ty], var))
		calls[nid] = (t, args, links, diffs, outs)
		varying[nid] = vary

	repeats = []      # one entry per differentiated input whose graph is emitted again
	at_pixel = {}     # (node, argument index) -> [_dx, _dy] arguments of its call at this pixel

	def emit(nid, suffix=''):
		"""Appends the call of node nid to body. suffix '' is the call at this pixel; '_dx<k>' or
		'_dy<k>' a repetition at a neighbouring pixel, reading the repeated sources' variables."""
		t, args, links, diffs, outs = calls[nid]
		args = list(args)
		for i, (src, key, src_ty, ty) in links.items():
			if suffix and varying[src]:
				args[i] = convert(key + suffix, src_ty, ty)
		extra = {}
		for i, (by, applies) in diffs.items():
			if suffix:   # nested in a repetition: keep the values at this pixel
				args[i] = calls[nid][1][i]
				extra[i] = at_pixel[(nid, i)]
			elif applies and i in links and varying[links[i][0]]:
				extra[i] = at_pixel[(nid, i)] = repeat(links[i], args[by] if by is not None else '1.0')
			else:
				extra[i] = at_pixel[(nid, i)] = [args[i], args[i]]
		full = []
		for i, a in enumerate(args):
			full.append(a)
			full += extra.get(i, [])
		for (glsl_ty, var) in outs:
			body.append('\t%s %s;' % (glsl_ty, var + suffix))
		body.append('\tmatx_%s(%s);' % (t, ', '.join(full + [var + suffix for (_, var) in outs])))

	def repeat(link, by):
		"""Emits the pixel-dependent part of the graph feeding link twice more, as at the pixel by
		pixels to the right and the one above; returns the input's [_dx, _dy] expressions."""
		src, key, src_ty, ty = link
		k = len(repeats)
		repeats.append(src)
		part = [n for n in sort_graph(graph, src) if varying[n]]
		res = []
		body.append('\t// %s again, as at the neighbouring pixels (@differentiate)' % key)
		for axis, offset in (('dx', 'vec2(%s, 0.0)'), ('dy', 'vec2(0.0, %s)')):
			suffix = '_%s%d' % (axis, k)
			body.append('\tmatxAtPixel(%s);' % (offset % by))
			for n in part:
				emit(n, suffix)
			res.append(convert(key + suffix, src_ty, ty))
		body.append('\tmatxAtPixel(vec2(0.0));')
		return res

	for nid in order:
		emit(nid)

	key = _var(root, socket)
	if key not in out_types:
		raise MatxError('node %s (%s) has no output %r' % (root, nodes[root]['type'], socket))
	functions = [('lib ' + name, text) for (name, text) in libs]
	for t in used_types:
		consts = ['const int %s = %d;' % (menu_constant(t, name, item), i)
		          for (name, items) in snippets[t]['menus'] for i, item in enumerate(items)]
		functions.append((t, '\n'.join(consts + [''] * bool(consts) + [source[t]])))
	return {'body': body, 'functions': functions, 'surface': key, 'surface_type': out_types[key], 'order': order,
	        'attrs': attrs, 'named': named, 'geo': geo, 'samplers': samplers, 'uniforms': uniforms,
	        'repeats': bool(repeats)}


VERTEX_HEAD = '''\
	gl_PointSize = 2.0;
	vec3 pos = TDPos();
	vec3 normal = TDNormal();
	// TDDeform always returns values in world space
	vec4 worldSpacePos = TDDeform(pos);
	vec3 uvUnwrapCoord = TDInstanceTexCoord(TDUVUnwrapCoord());
	gl_Position = TDWorldToProj(worldSpacePos, uvUnwrapCoord);

#ifndef TD_PICKING_ACTIVE
'''

VERTEX_TAIL = '''\
#else // TD_PICKING_ACTIVE

	TDWritePickingValues();

#endif // TD_PICKING_ACTIVE
'''

PIXEL_HEAD = '''\
	// This allows things such as order independent transparency
	// and Dual-Paraboloid rendering to work properly
	TDCheckDiscard();
'''

PIXEL_TAIL = '''\
	vec4 finalColor = {surface};

	// Apply fog, this does nothing if fog is disabled
	finalColor = TDFog(finalColor, iVert.worldSpacePos.xyz, iVert.cameraIndex);

	// Dithering, does nothing if dithering is disabled
	finalColor = TDDither(finalColor);

	// Vulkan removed the implicit alpha test, so it is applied manually here.
	// This function does nothing if alpha test is disabled.
	TDAlphaTest(finalColor.a);

	{{
		vec4 outVal = finalColor;
		// When outputting directly to a window (such as node viewers)
		// convert to the window's color space.
		outVal = TDConvertColorSpace(outVal);
		oFragColor[0] = TDOutputSwizzle(outVal);
	}}

	// Output zero to every color buffer except the first one.
	for (int i = 1; i < TD_NUM_COLOR_BUFFERS; i++)
	{{
		oFragColor[i] = vec4(0.0);
	}}
'''


def _block(keyword, instance, members):
	"""The Vertex interface block for members [(glsl type, name, vertex expression)]."""
	lines = [keyword, '{']
	for (t, member, _) in members:
		lines.append('\t%s %s;' % (t, member))
	lines.append('} %s;' % instance)
	return '\n'.join(lines) + '\n'


def _vertex(members):
	assigns = ''.join('\toVert.%s = %s;\n' % (member, expr) for (_, member, expr) in members)
	return ('// generated by tdx-matx -- do not edit\n' + _block('out Vertex', 'oVert', members)
	        + '\nvoid main()\n{\n' + VERTEX_HEAD + '\n' + assigns + '\n' + VERTEX_TAIL + '}\n')


def surface_color(var, type_):
	"""The vec4 the shader outputs for the surface variable `var`: a closure's radiance and alpha,
	or any other value as opaque emission (float x -> vec4(vec3(x), 1.0), vec3 c -> vec4(c, 1.0))."""
	if type_ == CLOSURE:
		return 'vec4(%s.radiance, %s.alpha)' % (var, var)
	if type_ == 'float':
		return 'vec4(vec3(%s), 1.0)' % var
	return convert(var, type_, 'vec4')


def menu_constant(type_, menu, item):
	"""GLSL name of a menu item: Math, operation, add -> MATX_MATH_OPERATION_ADD."""
	return ('MATX_%s_%s_%s' % (type_, menu, item)).upper()


def _at_pixel(members):
	"""matxV, the Vertex block as the nodes read it, and matxAtPixel(), which moves it (and
	matxFragCoord) to the pixel d pixels away by following the derivatives of every member."""
	struct = ['struct MatxVertex', '{'] + ['\t%s %s;' % (t.replace('flat ', ''), m) for (t, m, _) in members]
	moves = []
	for (t, m, _) in members:
		if t.startswith('flat '):
			moves.append('\tmatxV.%s = iVert.%s;' % (m, m))
		else:
			moves.append('\tmatxV.{0} = iVert.{0} + d.x * dFdx(iVert.{0}) + d.y * dFdy(iVert.{0});'.format(m))
	return '\n'.join(
		['// The Vertex block and gl_FragCoord as the nodes read them: at this pixel, or at a',
		 '// neighbouring one while an input is evaluated there again (@differentiate)']
		+ struct + ['};', 'MatxVertex matxV;', 'vec4 matxFragCoord;', '',
		            'void matxAtPixel(vec2 d)', '{'] + moves
		+ ['\tmatxFragCoord = gl_FragCoord + vec4(d, 0.0, 0.0);', '}']) + '\n'


def _read_at_pixel(text):
	"""Points the reads of the Vertex block and gl_FragCoord at matxV and matxFragCoord."""
	return re.sub(r'\bgl_FragCoord\b', 'matxFragCoord', re.sub(r'\biVert\.', 'matxV.', text))


def _pixel(functions, body, members, surface, decls, differentiating=False):
	moved = _read_at_pixel if differentiating else (lambda s: s)
	lines = ['// generated by tdx-matx -- do not edit', '#include <TDColorSpace>', '',
	         _block('in Vertex', 'iVert', members),
	         '// Output variable for the color',
	         'layout(location = 0) out vec4 oFragColor[TD_NUM_COLOR_BUFFERS];', '']
	if decls:
		lines += ['uniform %s %s;' % (ty, u) for (ty, u) in decls] + ['']
	lines += [PIXEL_PREAMBLE]
	if differentiating:
		lines += [_at_pixel(members)]
	lines += [moved(source) for (_, source) in functions]
	lines += ['void main()', '{', PIXEL_HEAD]
	if differentiating:
		lines += ['\tmatxAtPixel(vec2(0.0));']
	lines += [moved(s) for s in body]
	lines += ['', PIXEL_TAIL.format(surface=surface) + '}']
	return '\n'.join(lines) + '\n'


# --------------------------------------------------------------------------
# Path tracer target
# --------------------------------------------------------------------------

# The Vertex members a path tracer always has, so the code that fills them compiles whatever the
# materials read: every built-in attribute but the camera index. Then matxVertex()'s value.
TRACE_MEMBERS = {'worldSpacePos': 'position', 'objectPos': 'position', 'worldSpaceNorm': 'normal',
                 'objectNorm': 'normal', 'color': 'vec4(1.0)'}

# How the reads of TouchDesigner's raster stages are pointed at the hit, in this order.
TRACE_READS = [(re.compile(a), b) for a, b in (
	(r'\biVert\.cameraIndex\b', '0'),
	(r'\biVert\.', 'matxV.'),
	(r'\buTDMats\s*\[[^\]]*\]', 'matxTransforms'),
	(r'\bTDFrontFacing\s*\(', 'matx_front_facing('),
	(r'\bTDPixelColor\s*\(', 'vec4('),
)]

# What only a raster shader has. Left in a path tracer's source it would not compile.
RASTER_ONLY = re.compile(r'\b(?:iVert|gl_Frag\w+|dFd[xy]\w*|fwidth\w*|uTD\w+|TDFrontFacing|TDPixelColor'
                         r'|TD(?:Env)?Lighting\w*|TDInstance\w*|TD_NUM_\w*LIGHTS)\b')

# What a node's function calls when it needs rays of its own.
OWN_RAYS = re.compile(r'\bmatx(?:DirectLight|Occlusion)\s*\(')

TRACE_CLOSURE = '''\
// What the surface is like where the ray hit. The path tracer shades it:
//   L += throughput * emission;
//   with probability 1 - alpha the ray goes straight on, as if nothing was there;
//   otherwise it scatters: throughput *= weight * BSDF * cosine / pdf.
// One that decides about alpha while it still looks for the nearest hit adds emission / alpha instead,
// at the hits it accepts, and gets it from matxAlpha().
struct MatxClosure
{
	vec3 color;        // base colour: the diffuse albedo, or a metal's reflectance
	float metallic;    // 0 dielectric, 1 metal
	float roughness;   // perceptual, as the PBR node's: GGX alpha is roughness * roughness
	float specular;    // reflectance at normal incidence of the dielectric part, over 0.08
	vec3 normal;       // shading normal: unit length, on the side of the surface the ray came from
	vec3 emission;     // light the surface emits, not to be multiplied by alpha or weight
	float weight;      // what the scattered light is multiplied by, can be above 1 (Add Shader)
	float alpha;       // coverage
};
'''

# {members}: the struct's; {defaults}: matxVertex()'s assignments; the others are one expression per
# member, combining the vertices a, b, c or the hit and its steps.
TRACE_HEAD = '''\
// A random number in [0, 1), different at every call. The path tracer defines it: Mix Shader and
// Add Shader pick one of their two shaders at random, in proportion to its weight.
float matxRandom();

// The light the surface `s` reflects towards matxIncoming from the path tracer's own lights, at the
// hit: no emission, weight or alpha, no bounces. A white matte surface facing a light of intensity 1
// gives 1 / pi, as with TDLightingPBR(). The path tracer defines it if a material uses Toon BSDF or
// Shader To RGB, which cannot wait for the light to be traced: they work on the lit colour.
vec3 matxDirectLight(MatxClosure s);

// How open the surroundings of `position` are on the side `normal` points to: 1 when nothing is within
// `radius`, 0 when everything around is. The path tracer defines it if a material uses Ambient
// Occlusion: the share of rays, spread around the normal by the cosine, that hit nothing that close.
float matxOcclusion(vec3 position, vec3 normal, float radius);

// The geometry as the nodes read it, at a vertex or at the hit. A path tracer fills one per corner of
// the triangle, starting from matxVertex().
struct MatxVertex
{{
{members}
}};

// A vertex at `position` facing `normal` (pointing out of the geometry; 0 for the triangle's own), with
// the same object space, white, and 0 for everything else.
MatxVertex matxVertex(vec3 position, vec3 normal)
{{
	MatxVertex v;
{defaults}
	return v;
}}

// The transforms Camera Data, Matcap UV and Vector Transform read, as in uTDMats. Set them before
// matxEval() when a material uses these nodes. `cam` is world to camera, `world` object to world.
struct MatxTransforms
{{
	mat4 world;
	mat4 worldInverse;
	mat4 cam;
	mat4 camInverse;
	mat3 worldForNormals;
	mat3 camForNormals;
}};
MatxTransforms matxTransforms = MatxTransforms(mat4(1.0), mat4(1.0), mat4(1.0), mat4(1.0), mat3(1.0), mat3(1.0));

// What Instance Info and Instance Attribute read: the copy of the geometry that was hit. Set it before
// matxEval() when a material uses these nodes.
struct MatxInstance
{{
	int index;
	vec4 color;
	vec3 location;    // where the copy's origin is, in world space
	vec4 custom[4];   // the Geometry COMP's custom instance attributes
}};
MatxInstance matxInstance = MatxInstance(0, vec4(1.0), vec3(0.0), vec4[4](vec4(0.0), vec4(0.0), vec4(0.0), vec4(0.0)));

// Where the pixel is in the image, 0-1 from the bottom left: Texture Coordinate's Window.
vec2 matxWindow = vec2(0.0);

// The hit, set by matxSetTriangle() or matxSetHit().
MatxVertex matxHit;
MatxVertex matxHitDx;       // the change of every member over one step along the surface ...
MatxVertex matxHitDy;       // ... and over one step in another direction: what Bump measures slopes with
vec3 matxGeometricNormal;   // unit length, pointing out of the geometry
vec3 matxIncoming;          // unit vector towards where the ray came from
bool matxFront;             // the ray hit the outer side

// The hit as the nodes read it: there, or a step away while an input is evaluated again.
MatxVertex matxV;

void matxAtPixel(vec2 d)
{{
{moves}
}}

bool matx_front_facing(vec3 position, vec3 normal)
{{
	return matxFront;
}}

// Tells matxEval() what the ray hit, for any kind of geometry. `dx` and `dy` are the changes of
// `hit` over two small perpendicular steps along the surface.
void matxSetHit(MatxVertex hit, MatxVertex dx, MatxVertex dy, vec3 geometricNormal, vec3 rayDirection)
{{
	matxHit = hit;
	matxHitDx = dx;
	matxHitDy = dy;
	matxGeometricNormal = geometricNormal;
	matxIncoming = -normalize(rayDirection);
	matxFront = dot(matxIncoming, geometricNormal) >= 0.0;
}}

// The same for the triangle a, b, c of a ray query: `barycentrics` are the weights of b and c, as
// rayQueryGetIntersectionBarycentricsEXT() returns them. `footprint` is about the size of a pixel at
// the hit, in world units (hit distance * the angle of a pixel): the detail Bump resolves.
void matxSetTriangle(MatxVertex a, MatxVertex b, MatxVertex c, vec2 barycentrics, vec3 rayDirection,
                     float footprint)
{{
	vec3 e1 = b.worldSpacePos - a.worldSpacePos;
	vec3 e2 = c.worldSpacePos - a.worldSpacePos;
	vec3 n = cross(e1, e2);
	float area2 = max(dot(n, n), 1e-30);
	vec3 geometricNormal = n / sqrt(area2);
	vec3 w = vec3(1.0 - barycentrics.x - barycentrics.y, barycentrics);
	MatxVertex hit, dx, dy;
{hits}
	// the vertex normals tell which side is out; without any, the winding does
	if (dot(hit.worldSpaceNorm, geometricNormal) < 0.0)
		geometricNormal = -geometricNormal;
	if (dot(hit.worldSpaceNorm, hit.worldSpaceNorm) <= 0.0)
		hit.worldSpaceNorm = geometricNormal;
	if (dot(hit.objectNorm, hit.objectNorm) <= 0.0)
		hit.objectNorm = hit.worldSpaceNorm;

	// two perpendicular steps along the triangle, and how the weights of a, b and c change over them
	vec3 t1 = normalize(dot(e1, e1) > 0.0 ? e1 : vec3(1.0, 0.0, 0.0)) * footprint;
	vec3 t2 = cross(geometricNormal, t1);
	vec3 w1 = vec3(0.0, dot(cross(t1, e2), n), dot(cross(e1, t1), n)) / area2;
	vec3 w2 = vec3(0.0, dot(cross(t2, e2), n), dot(cross(e1, t2), n)) / area2;
	w1.x = -w1.y - w1.z;
	w2.x = -w2.y - w2.z;
{steps}
	matxSetHit(hit, dx, dy, geometricNormal, rayDirection);
}}
'''

TRACE_PARTS = '''\
// Whether rays can go through material `material` at all: where this is false its alpha counts as 1.
// (A vertex colour's alpha does not make a PBR see-through by itself: connect it to Alpha.)
bool matxSeeThrough(int material)
{{
	switch (material)
	{{
{through}
	}}
	return false;
}}

// Whether any material is see-through. When none is, rays do not have to look at what they pass.
bool matxAnySeeThrough()
{{
	return {any};
}}

// matxEval(material).alpha, without the rest: for rays that look for what stops them. 1 where
// matxSeeThrough() is false.
float matxAlpha(int material)
{{
	float alpha = 1.0;
	matxAtPixel(vec2(0.0));
	switch (material)
	{{
{alphas}
	}}
	return clamp(alpha, 0.0, 1.0);
}}

// matxEval(material).emission, without the rest: for sampling an emitter as a light. Emission that needs
// rays of its own (Toon BSDF, Shader To RGB, Ambient Occlusion) is left out: it is no light source.
vec3 matxEmission(int material)
{{
	vec3 emission = vec3(0.0);
	matxAtPixel(vec2(0.0));
	switch (material)
	{{
{emissions}
	}}
	return emission;
}}

// Whether the emission is random by itself, because it needs rays of its own: something for a denoiser to
// smooth, not detail to keep.
bool matxNoisy(int material)
{{
	switch (material)
	{{
{noisy}
	}}
	return false;
}}
'''

TRACE_PICK = '''\
// What the surface is on average, set by matxEval(): the shader it returns can be one picked at random, which
// would make the guide images of a denoiser noisy. (Of shaders mixed more than once, the last mix counts.)
struct MatxAverage
{
	vec3 diffuse;      // albedo
	vec3 specular;     // reflectance at normal incidence
	float roughness;
};
MatxAverage matxAverage;
bool matx_picked;

MatxAverage matx_average(MatxClosure s)
{
	return MatxAverage(s.color * (1.0 - s.metallic), mix(vec3(0.08 * s.specular), s.color, s.metallic), s.roughness);
}

// One of two shaders, picked at random in proportion to their weights, standing for their sum.
MatxClosure matx_pick(MatxClosure a, MatxClosure b)
{
	float weight = a.weight + b.weight;
	MatxAverage x = matx_average(a), y = matx_average(b);
	float share = weight > 0.0 ? b.weight / weight : 0.0;
	matxAverage = MatxAverage(mix(x.diffuse, y.diffuse, share), mix(x.specular, y.specular, share),
	                          mix(x.roughness, y.roughness, share));
	matx_picked = true;
	MatxClosure picked = matxRandom() * weight < a.weight ? a : b;
	picked.weight = weight;
	picked.emission = a.emission + b.emission;
	picked.alpha = a.alpha + b.alpha;
	return picked;
}
'''

TRACE_EVAL = '''\
const int MATX_NUM_MATERIALS = {count};

// The surface of material `material` at the hit. A number that is no material glows magenta.
MatxClosure matxEval(int material)
{{
	MatxClosure s = MatxClosure(vec3(0.0), 0.0, 1.0, 0.0, matxGeometricNormal, vec3(1.0, 0.0, 1.0), 0.0, 1.0);
	matxAtPixel(vec2(0.0));
	matx_picked = false;
	switch (material)
	{{
{cases}
	}}
	if (!matx_picked)
		matxAverage = matx_average(s);
	s.alpha = clamp(s.alpha, 0.0, 1.0);
	// the nodes' weight includes the coverage, which the path tracer applies by choosing to scatter
	s.weight = s.alpha > 0.0 ? s.weight / s.alpha : 0.0;
	return s;
}}
'''


def _trace_reads(text, what):
	"""text with its reads of the raster stages pointed at the hit."""
	for pattern, by in TRACE_READS:
		text = pattern.sub(by, text)
	code = re.sub(r'//[^\n]*|/\*.*?\*/', '', text, flags=re.S)
	m = RASTER_ONLY.search(code)
	if m:
		raise MatxError('%s uses %s, which a path tracer does not have: it needs an #ifdef MATX_TRACE branch'
		                % (what, m.group(0)))
	return text


def trace_surface(var, type_):
	"""The MatxClosure of the surface variable `var`: itself, or any other value as emission, opaque
	unless it is a vec4."""
	if type_ == CLOSURE:
		return var
	c = surface_color(var, type_)
	return ('MatxClosure(vec3(0.0), 0.0, 1.0, 0.0, matxGeometricNormal, (%s).rgb, 0.0, (%s).a)' % (c, c))


def _with_prefix(graph, prefix):
	"""graph with every node id prefixed, so several graphs fit in one shader."""
	def link(v):
		return [prefix + v[0], v[1]] if is_link(v) else v
	nodes = {}
	for nid, node in graph['nodes'].items():
		nodes[prefix + nid] = dict(node, inputs={k: link(v) for k, v in node.get('inputs', {}).items()})
	return dict(graph, nodes=nodes, output=link(graph['output']))


def _see_through(graph, snippets):
	"""GLSL condition for the graph's surface to have an alpha below 1 somewhere: 'true', 'false' or a test
	of the uniforms that hold alphas. It errs on the side of 'true': only shaders known to be opaque are."""
	nodes = graph['nodes']

	def closure(nid):
		node = nodes[nid]
		sn = snippets[node['type']]
		if node.get('code') or sn['alpha']:   # a node's own shader can do anything
			return {'true'}
		terms = set()
		for (ty, name, default) in sn['ins']:
			v = node.get('inputs', {}).get(name, default)
			if ty == CLOSURE:
				terms |= closure(v[0]) if is_link(v) else {'true'}   # nothing connected is empty
			elif name == 'alpha':
				if name in node.get('uniforms', {}) and not is_link(v):
					terms.add('uMatx_%s < 1.0' % _var(nid, name))
				elif not isinstance(v, (int, float)) or v < 1.0:
					terms.add('true')
		return terms

	root, socket = graph['output']
	ty = _output_type(graph, snippets)
	terms = closure(root) if ty == CLOSURE else {'true'} if ty == 'vec4' else set()
	return 'true' if 'true' in terms else ' || '.join(sorted(terms)) or 'false'


def _output_type(graph, snippets):
	"""The abstract type of the graph's surface."""
	root, socket = graph['output']
	node = graph['nodes'][root]
	sn = custom_snippet(node['code']) if node.get('code') else snippets[node['type']]
	return {name: t for (t, name) in sn['outs']}[socket]


def _part(graph, snippets, part):
	"""The graph with only the links and uniforms its surface's `part` ('alpha' or 'emission') comes from,
	or None when none of its shaders emits. The other inputs of its shaders have constants."""
	nodes = dict(graph['nodes'])
	found = []

	def closure(nid):
		node = nodes[nid]
		sn = snippets[node['type']]
		inner = [name for (ty, name, _) in sn['ins'] if ty == CLOSURE]
		if node.get('code'):
			found.append(nid)
			return
		if inner:
			for name in inner:
				v = node.get('inputs', {}).get(name)
				if is_link(v):
					closure(v[0])
			return
		keep = sn[part] + [name for (_, name, _) in sn['ins'] if name == part == 'alpha']
		if keep:
			found.append(nid)
		inputs = {name: v for name, v in node.get('inputs', {}).items() if name in keep}
		# a default can be an attribute: these cost next to nothing
		inputs.update({name: 0.0 for (_, name, default) in sn['ins'] if name not in keep and default is None})
		nodes[nid] = dict(node, inputs=inputs,
		                  uniforms={k: v for k, v in node.get('uniforms', {}).items() if k in keep})

	if _output_type(graph, snippets) != CLOSURE:
		return graph
	closure(graph['output'][0])
	return dict(graph, nodes=nodes) if found or part == 'alpha' else None


def generate_library(graphs, snippets, lib=None):
	"""The materials of a path tracer, one per graph and numbered in that order, as GLSL to #include in
	the compute shader of a GLSL POP. The path tracer defines matxRandom(), describes each hit with
	matxSetTriangle() (or matxSetHit()) and gets the surface from matxEval(material number).

	Returns dict(library=str, samplers=[[uniform, TOP path], ...], uniforms=[[uniform, op path, par name,
	'color' | 'vector', glsl type], ...], attribs=[[geometry attribute, abstract type], ...] that the
	materials read, members=[[geometry attribute's MatxVertex member, glsl type], ...] of those read
	by name). A GLSL POP declares the uniforms on its Samplers, Colors and Vectors pages itself, so
	the library does not. Each member read by name comes with a `#define MATX_HAS_<member>`."""
	lib = lib or {}
	functions, seen, materials = [], set(), []
	through, noisy, parts = [], [], {'alpha': [], 'emission': []}
	samplers, uniforms, named, geo = [], [], {}, {}
	for i, graph in enumerate(graphs):
		try:
			if graph.get('error'):
				raise MatxError('upstream node failed: ' + graph['error'])
			if not graph.get('output'):
				raise MatxError('graph has no output node')
			graph = _with_prefix(graph, 'm%d_' % i)
			b = _build(graph, snippets, lib, trace=True)
			see_through = _see_through(graph, snippets)
			for (key, source) in b['functions']:
				if key not in seen:
					functions.append(_trace_reads(source, key))
					seen.add(key)
			for name, ty in b['geo'].items():
				if geo.setdefault(name, ty) != ty:
					raise MatxError('attribute %s is read as %s, and as %s by another material'
					                % (name, ty, geo[name]))
			for (ty, member, _) in b['named']:
				named[member] = ty
			samplers += b['samplers']
			uniforms += b['uniforms']
			body = _trace_reads('\n'.join(b['body']), 'the graph')
		except MatxError as e:
			raise MatxError('material %d: %s' % (i, e))
		materials.append('MatxClosure matx_material_%d()\n{\n%s\n\treturn %s;\n}\n'
		                 % (i, body, trace_surface(b['surface'], b['surface_type'])))
		if see_through != 'false':
			through.append((i, see_through))
		if any(OWN_RAYS.search(source) for (_, source) in b['functions']):
			noisy.append(i)
		for part, ty in (('alpha', 'float'), ('emission', 'vec3')):
			reduced = _part(graph, snippets, part) if part == 'emission' or see_through != 'false' else None
			if reduced is None:
				continue
			b = _build(reduced, snippets, lib, trace=True)
			if part == 'emission' and any(OWN_RAYS.search(source) for (_, source) in b['functions']):
				continue
			materials.append('%s matx_%s_%d()\n{\n%s\n\treturn (%s).%s;\n}\n' % (
				ty, part, i, _trace_reads('\n'.join(b['body']), 'the graph'),
				trace_surface(b['surface'], b['surface_type']), part))
			parts[part].append(i)

	lines = ['// generated by tdx-matx -- do not edit']
	lines += ['#define MATX_HAS_%s' % m for m in named]
	lines += ['', TRACE_CLOSURE, _trace_head([(t, m) for (m, t) in named.items()]) + '\n' + TRACE_PICK]
	conditions = dict(through)

	def cases(rows):
		return '\n'.join(['\t\tcase %d: %s' % row for row in rows] + ['\t\tdefault: break;'])
	lines += functions + materials + [_trace_eval(len(graphs)), TRACE_PARTS.format(
		through=cases([(i, 'return %s;' % t) for i, t in through]),
		any='true' if 'true' in conditions.values() else ' || '.join(sorted(set(conditions.values()))) or 'false',
		alphas=cases([(i, 'if (%s) alpha = matx_alpha_%d(); break;' % (conditions[i], i)) for i in parts['alpha']]),
		emissions=cases([(i, 'emission = matx_emission_%d(); break;' % i) for i in parts['emission']]),
		noisy=cases([(i, 'return true;') for i in noisy]))]
	return {'library': '\n'.join(lines),
	        'samplers': [[u, path] for (_, u, path) in samplers],
	        'uniforms': [[u, path, par, page, ty] for (ty, u, path, par, page) in uniforms],
	        'attribs': [[name, ty] for name, ty in geo.items()],
	        'members': [[m, ty] for m, ty in named.items()]}


def _trace_head(named):
	"""TRACE_HEAD for the built-in attributes and the `named` ones [(glsl type, member)]."""
	members = [(t, m) for (t, m, _) in ATTRIBUTES.values() if not t.startswith('flat ')] + named

	def each(line, last=''):
		return '\n'.join('\t' + line.format(m=m) for (_, m) in members) + last
	return TRACE_HEAD.format(
		members='\n'.join('\t%s %s;' % (t, m) for (t, m) in members),
		defaults='\n'.join('\tv.%s = %s;' % (m, TRACE_MEMBERS.get(m, '%s(0.0)' % t)) for (t, m) in members),
		moves=each('matxV.{m} = matxHit.{m} + d.x * matxHitDx.{m} + d.y * matxHitDy.{m};'),
		hits=each('hit.{m} = w.x * a.{m} + w.y * b.{m} + w.z * c.{m};'),
		steps=each('dx.{m} = w1.x * a.{m} + w1.y * b.{m} + w1.z * c.{m};\n'
		           '\tdy.{m} = w2.x * a.{m} + w2.y * b.{m} + w2.z * c.{m};'))


def _trace_eval(count):
	cases = ['\t\tcase %d: s = matx_material_%d(); break;' % (i, i) for i in range(count)]
	return TRACE_EVAL.format(count=count, cases='\n'.join(cases + ['\t\tdefault: break;']))


# --------------------------------------------------------------------------
# Bake target
# --------------------------------------------------------------------------

BAKE_PICK = '''\
// Two shaders in one: the light each reflects is added up here, as if it were emitted, so that nothing
// is left to pick. The normal is that of the shader that counts most.
MatxClosure matx_pick(MatxClosure a, MatxClosure b)
{
	vec3 light = a.emission + b.emission;
	if (a.weight > 0.0)
		light += a.weight * matxDirectLight(a);
	if (b.weight > 0.0)
		light += b.weight * matxDirectLight(b);
	return MatxClosure(vec3(0.0), 0.0, 1.0, 0.0, a.alpha >= b.alpha ? a.normal : b.normal, light, 0.0, a.alpha + b.alpha);
}
'''

BAKE_HOST = '''\
// What a path tracer would define.
float matxRandom()
{
	return 0.5;
}

float matxOcclusion(vec3 position, vec3 normal, float radius)
{
	return 1.0;   // nothing to look for the surroundings in
}

vec3 matxDirectLight(MatxClosure s)
{
	vec3 diffuse = s.color * (1.0 - s.metallic);
	vec3 specular = mix(vec3(0.08 * s.specular), s.color, s.metallic);
	float roughness = max(s.roughness, 0.0001);
	vec3 sum = vec3(0.0);
	for (int i = 0; i < TD_NUM_LIGHTS; i++)
	{
		TDPBRResult res = TDLightingPBR(i, diffuse, specular, matxV.worldSpacePos, s.normal, 1.0, vec3(0.0),
		                                matxIncoming, roughness);
		sum += res.diffuse + res.specular;
	}
	for (int i = 0; i < TD_NUM_ENV_LIGHTS; i++)
	{
		TDPBRResult res = TDEnvLightingPBR(i, diffuse, specular, s.normal, matxIncoming, roughness, 1.0);
		sum += res.diffuse + res.specular;
	}
	return sum;
}
'''

BAKE_MAIN = '''\
void main()
{{
	TDCheckDiscard();
	vec3 N = normalize(iVert.worldSpaceNorm);

	// the hit is this texel, seen from straight above the surface
	MatxVertex hit = matxVertex(iVert.worldSpacePos, N);
	MatxVertex dx = hit, dy = hit;
{hits}
	matxSetHit(hit, dx, dy, N, -N);
	matxTransforms = MatxTransforms(uTDMats[iVert.cameraIndex].world, uTDMats[iVert.cameraIndex].worldInverse,
	                                uTDMats[iVert.cameraIndex].cam, uTDMats[iVert.cameraIndex].camInverse,
	                                uTDMats[iVert.cameraIndex].worldForNormals, uTDMats[iVert.cameraIndex].camForNormals);
	matxWindow = (gl_FragCoord.xy - uTDGeneral.viewport.xy) * uTDGeneral.viewport.zw;
{instance}
	MatxClosure s = matxEval(0);
{output}
	oFragColor[0] = TDOutputSwizzle(vec4(color, 1.0));
	for (int i = 1; i < TD_NUM_COLOR_BUFFERS; i++)
	{{
		oFragColor[i] = vec4(0.0);
	}}
}}
'''

# a value as it is, a shader as its lit colour
BAKE_COLOR = '''\
	vec3 color = s.emission;
	if (s.weight > 0.0)
		color += s.alpha * s.weight * matxDirectLight(s);'''

BAKE_NORMAL = '''\
	// The tangent frame a normal map is read with: the T attribute, as in the PBR MAT. Without one, the
	// direction in which u grows, which is where the next texel is.
	vec3 T = iVert.worldSpaceTangent.xyz;
	float handedness = iVert.worldSpaceTangent.w;
	if (dot(T, T) <= 0.0)
	{
		T = dFdx(iVert.worldSpacePos);
		T -= N * dot(N, T);
		handedness = dot(cross(N, T), dFdy(iVert.worldSpacePos)) < 0.0 ? -1.0 : 1.0;
	}
	vec3 normal = %s;
	vec3 color = vec3(0.0, 0.0, 1.0);
	if (dot(T, T) > 0.0 && dot(normal, normal) > 0.0)
		color = normalize(inverse(TDCreateTBNMatrix(N, normalize(T), handedness)) * normal);
	color = color * 0.5 + 0.5;'''


def generate_bake(graph, snippets, lib=None, normal_map=False):
	"""A GLSL MAT for a Render TOP in UV Unwrap mode, that outputs the graph's output as a colour: a value
	as it is, a shader as its lit colour. normal_map: the output is a normal (or a shader, for its normal),
	written as a tangent-space normal map. It runs the path tracer's version of the nodes on every texel,
	as seen from straight above the surface. Alpha is 1 where the geometry is. Returns the same keys as
	generate()."""
	b = _build(graph, snippets, lib or {}, trace=True)
	attrs = b['attrs'] + [a for a in ('world_pos', 'world_normal', 'world_tangent', 'camera_index') if a not in b['attrs']]
	text = '\n'.join([source for (_, source) in b['functions']] + b['body'])
	attrs += [a for a in ('instance_index', 'instance_location') if 'matxInstance' in text and a not in attrs]
	geo = dict(b['geo'])
	for a in attrs:
		if a in ATTRIBUTE_GEO:
			name, ty = ATTRIBUTE_GEO[a]
			if geo.setdefault(name, ty) != ty:
				raise MatxError('attribute %s is read as %s and as %s' % (name, geo[name], ty))
	members = [ATTRIBUTES[a] for a in ATTRIBUTES if a in attrs] + b['named']
	functions = [_trace_reads(source, key) for (key, source) in b['functions']]
	body = _trace_reads('\n'.join(b['body']), 'the graph')
	material = 'MatxClosure matx_material_0()\n{\n%s\n\treturn %s;\n}\n' % (body, trace_surface(b['surface'], b['surface_type']))
	decls = [(ty, u) for (ty, u, _) in b['samplers']] + [(ty, u) for (ty, u, _, _, _) in b['uniforms']]
	hits = '\n'.join('\thit.{0} = iVert.{0}; dx.{0} = dFdx(iVert.{0}); dy.{0} = dFdy(iVert.{0});'.format(m)
	                 for (t, m, _) in members if not t.startswith('flat '))
	instance = ''
	if 'instance_index' in attrs:
		instance = ('\tmatxInstance = MatxInstance(iVert.instanceIndex, TDInstanceColor(iVert.instanceIndex, vec4(1.0)),\n'
		            '\t                            iVert.instanceLocation, vec4[4](%s));\n'
		            % ', '.join('TDInstanceCustomAttrib%d(iVert.instanceIndex)' % i for i in range(4)))
	output = BAKE_COLOR
	if normal_map:
		output = BAKE_NORMAL % ('s.normal' if b['surface_type'] == CLOSURE else 's.emission')
	lines = ['// generated by tdx-matx -- do not edit', _block('in Vertex', 'iVert', members),
	         'layout(location = 0) out vec4 oFragColor[TD_NUM_COLOR_BUFFERS];', '']
	lines += ['uniform %s %s;' % (ty, u) for (ty, u) in decls] + ['']
	lines += [TRACE_CLOSURE, _trace_head([(t, m) for (t, m, _) in b['named']]), BAKE_PICK]
	lines += functions + [BAKE_HOST, material, _trace_eval(1),
	                      BAKE_MAIN.format(hits=hits, instance=instance, output=output)]
	return {'vertex': _vertex(members), 'pixel': '\n'.join(lines), 'attributes': attrs, 'order': b['order'],
	        'samplers': [[u, path] for (_, u, path) in b['samplers']],
	        'uniforms': [[u, path, par, page] for (_, u, path, par, page) in b['uniforms']],
	        'attribs': [[name, MAT_ATTRIB_TYPE[ty]] for name, ty in geo.items()]}


FALLBACK_VERTEX = '''\
// tdx-matx fallback shader: the graph could not be generated (see the vertex/pixel DAT errors)
void main()
{
	vec4 worldSpacePos = TDDeform(TDPos());
	vec3 uvUnwrapCoord = TDInstanceTexCoord(TDUVUnwrapCoord());
	gl_Position = TDWorldToProj(worldSpacePos, uvUnwrapCoord);

#ifdef TD_PICKING_ACTIVE
	TDWritePickingValues();
#endif
}
'''

FALLBACK_PIXEL = '''\
// tdx-matx fallback shader: the graph could not be generated (see the vertex/pixel DAT errors)
layout(location = 0) out vec4 oFragColor[TD_NUM_COLOR_BUFFERS];

void main()
{
	TDCheckDiscard();
	oFragColor[0] = TDOutputSwizzle(vec4(1.0, 0.0, 1.0, 1.0));
	for (int i = 1; i < TD_NUM_COLOR_BUFFERS; i++)
	{
		oFragColor[i] = vec4(0.0);
	}
}
'''


def fallback():
	"""A valid flat-magenta shader pair. A GLSL MAT must never get empty or broken source:
	TouchDesigner crashes cooking a rendered GLSL MAT whose shader DATs are empty."""
	return {'vertex': FALLBACK_VERTEX, 'pixel': FALLBACK_PIXEL}


if __name__ == '__main__':
	import json, os, sys
	root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
	snips, lib = load_snippets(os.path.join(root, 'glsl', 'nodes'), os.path.join(root, 'glsl', 'lib'))
	with open(sys.argv[1], encoding='utf-8') as fh:
		res = generate(json.load(fh), snips, lib)
	base = sys.argv[2] if len(sys.argv) > 2 else None
	if base:
		for k, ext in (('vertex', 'vert'), ('pixel', 'frag')):
			with open('%s.%s' % (base, ext), 'w', encoding='utf-8') as fh:
				fh.write(res[k])
	else:
		print(res['vertex']); print(res['pixel'])
