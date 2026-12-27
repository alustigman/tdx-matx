"""Shader test bench helpers, run inside TouchDesigner: /matx/scratch/rig/harness is synced to this file.

The rig renders a POP plane (left) and a SOP plane (right) with the material of eval1, an
EvaluateShader fed by the graph_json DAT. From a textport or a script:

	H = op.Matx.op('scratch/rig/harness').module
	H.compile_all()                       # {type: problems} for every snippet, {} when all compile
	H.compile_type('VoronoiTexture', menus={'feature': 'f2'}, out='color')
	H.sheet([(label, type, kwargs), ...], 'C:/tmp/sheet.png')   # contact sheet of rendered variants (POP plane)
	H.use_ball(True)                      # a sphere instead of the SOP plane
	H.check_values()                      # rendered values against known answers, {} when all match
	H.compare_targets()                   # GLSL MAT and path tracer library, in Edit and Baked mode, {} when equal
"""
import json
import math


def set_graph(graph):
	rig = me.parent()
	rig.op('graph_json').text = json.dumps(graph)
	ev = rig.op('eval1')
	for n in ('vertex', 'pixel', 'samplers', 'uniforms', 'attribs'):
		ev.op(n).cook(force=True)
	cb = op.Matx.op('core/td_eval_callbacks').module
	mat = ev.op('glsl_mat')
	cb.apply_samplers(ev.op('samplers'), mat)
	cb.apply_uniforms(ev.op('uniforms'), mat)
	cb.apply_attribs(ev.op('attribs'), mat)
	rig.op('render1').cook(force=True)
	problems = [str(e) for n in ('vertex', 'pixel') for e in [ev.op(n).errors()] if e]
	info = ev.op('glsl_mat_info').text
	problems += [l for l in info.splitlines() if 'ERROR' in l or 'WARNING' in l]
	if not problems and (info.count('Compiled Successfully') < 2 or 'Linked Successfully' not in info):
		problems.append('not compiled: ' + info[:200])
	if mat.warnings():
		problems.append(mat.warnings())
	return problems


ARRAY_LAYERS = 4
ARRAY_PIXEL = '''
// layer i of the test array: red (i + 1) / 4, green u, blue v
layout(location = 0) out vec4 fragColor;
void main() { fragColor = TDOutputSwizzle(vec4((float(uTDCurrentDepth) + 1.0) / 4.0, vUV.st, 1.0)); }
'''


def test_top(sampler_type='sampler2D'):
	"""The TOP the test graphs read through a sampler of that type; the array one is made when missing."""
	rig = me.parent()
	if sampler_type == 'sampler2D':
		return rig.op('ramp_test')
	top = rig.op('array_test')
	if top is None:
		top = rig.create(glslTOP, 'array_test')
		top.nodeX, top.nodeY = -400, -800
		for i, d in enumerate([d for d in top.docked]):
			if d.name.endswith('_compute'):
				d.destroy()
			else:
				d.nodeX, d.nodeY = top.nodeX + 150 * i, top.nodeY - d.nodeHeight - 30
		top.par.type, top.par.depth, top.par.customdepth = 'texture2darray', 'custom', ARRAY_LAYERS
		top.par.outputresolution, top.par.resolutionw, top.par.resolutionh = 'custom', 64, 64
		top.par.format = 'rgba16float'
	rig.op('array_test_pixel').text = ARRAY_PIXEL
	top.cook(force=True)
	return top


def node_graph(node_type, menus=None, inputs=None, out=None, extra=None):
	"""A graph of one node with default inputs. extra: {id: node} of other nodes to link to."""
	cg = op.Matx.op('core/codegen').module
	snip = cg.parse_snippet(op.Matx.op('snippets').op(node_type).text)
	node = {'type': node_type, 'inputs': dict(inputs or {}), 'menus': dict(menus or {})}
	if snip['samplers']:
		node['samplers'] = {name: test_top(ty).path for (ty, name) in snip['samplers']}
	nodes = dict(extra or {})
	nodes['n1'] = node
	return {'version': 1, 'nodes': nodes, 'output': ['n1', out or snip['outs'][0][1]]}


def compile_type(node_type, **kw):
	return set_graph(node_graph(node_type, **kw))


def compile_all(types=None):
	"""{type: problems} for every snippet (first output, default menus)."""
	names = types or sorted(d.name for d in op.Matx.op('snippets').children if not d.name.startswith('lib_'))
	bad = {}
	for t in names:
		p = compile_type(t)
		if p:
			bad[t] = p[:4]
	return bad


def sample(points=((0.25, 0.75), (0.5, 0.5), (0.8, 0.2))):
	"""RGB of the POP plane (left) and SOP plane (right) at the given plane uv positions."""
	a = me.parent().op('render1').numpyArray()
	h, w = a.shape[:2]
	def px(u, v):
		return [round(float(x), 3) for x in a[int(v * h), int(u * w)][:3]]
	return {'pop': [px(0.056 + u * 0.403, 0.1 + v * 0.8) for (u, v) in points],
	        'sop': [px(0.54 + u * 0.403, 0.1 + v * 0.8) for (u, v) in points]}


def sheet(variants, path, cols=4, out=None):
	"""Renders each (label, node type, kwargs) on the POP plane and saves them as one image."""
	import numpy as np, cv2
	tiles, problems = [], {}
	for (label, node_type, kw) in variants:
		kw = dict(kw)
		if out and 'out' not in kw:
			kw['out'] = out
		p = compile_type(node_type, **kw)
		if p:
			problems[label] = p[:3]
		a = me.parent().op('render1').numpyArray()
		hh, ww = a.shape[:2]
		crop = a[int(0.1 * hh):int(0.9 * hh), int(0.056 * ww):int(0.459 * ww), :3]
		img = (np.clip(np.flipud(crop), 0, 1) * 255).astype(np.uint8)[:, :, ::-1].copy()
		cv2.putText(img, label, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 3)
		cv2.putText(img, label, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
		tiles.append(img)
	rows = []
	blank = np.zeros_like(tiles[0])
	for i in range(0, len(tiles), cols):
		row = tiles[i:i + cols]
		row += [blank] * (cols - len(row))
		rows.append(np.hstack(row))
	cv2.imwrite(path, np.vstack(rows))
	return problems


def _surface(nodes, out, back=False):
	"""RGB at the centre of the POP plane, its front or its back, shaded with the graph's output."""
	geo = me.parent().op('geo_pop')
	geo.par.ry = 180 if back else 0
	try:
		problems = set_graph({'version': 1, 'nodes': nodes, 'output': out})
		return problems or sample(((0.5, 0.5),))['pop'][0]
	finally:
		geo.par.ry = 0


def check_values(tolerance=0.01):
	"""{check: (got, expected)} for every rendered value that is wrong: bugs that compile fine."""
	bad = {}

	def check(name, got, expected):
		if len(got) != 3 or any(isinstance(g, str) or not abs(g - e) <= tolerance for g, e in zip(got, expected)):
			bad[name] = (got, expected)

	# a normal that changes nothing shades like no normal at all, on both sides of a surface
	normals = {
		'Bump low': {'n1': {'type': 'Bump', 'inputs': {'distance': 0.0}}},
		'Bump high, distance 0': {
			'n0': {'type': 'NoiseTexture', 'inputs': {}},
			'n1': {'type': 'Bump', 'menus': {'quality': 'high'}, 'inputs': {'height': ['n0', 'fac'], 'distance': 0.0}}},
		'Bump high, filter width 0': {
			'n0': {'type': 'NoiseTexture', 'inputs': {}},
			'n1': {'type': 'Bump', 'menus': {'quality': 'high'}, 'inputs': {'height': ['n0', 'fac'], 'filter_width': 0.0}}},
		'Geometry': {'n1': {'type': 'Geometry', 'inputs': {}}},
	}
	for back in (False, True):
		plain = _surface({'p': {'type': 'PBR', 'inputs': {}}}, ['p', 'bsdf'], back)
		if not any(isinstance(c, float) and c > tolerance for c in plain):
			bad['PBR %s' % back] = (plain, 'lit')
		for name, nodes in normals.items():
			out = 'normal' if name == 'Geometry' else 'result'
			nodes = dict(nodes, p={'type': 'PBR', 'inputs': {'normal': ['n1', out]}})
			check('%s, %s' % (name, 'back' if back else 'front'), _surface(nodes, ['p', 'bsdf'], back), plain)

	# the ends of a ramp do not blend into each other
	ramp = me.parent().op('ramp_test')
	row = ramp.numpyArray()[ramp.height // 2]
	for fac, texel in ((0.0, row[0]), (1.0, row[-1])):
		got = _surface({'n1': {'type': 'ColorRamp', 'inputs': {'fac': fac}, 'samplers': {'ramp': ramp.path}}}, ['n1', 'color'])
		check('ColorRamp %s' % fac, got, [min(max(float(c), 0.0), 1.0) for c in texel[:3]])

	# curves go through their points, are straight when these are, and never overshoot
	points = {'black': 0.1, 'shadows': 0.1, 'midtones': 0.6, 'highlights': 0.7, 'white': 0.9}
	for x, expected in ((0.0, 0.1), (0.125, 0.1), (0.25, 0.1), (0.5, 0.6), (0.75, 0.7), (1.0, 0.9)):
		check('RGB Curves at %s' % x, _surface({'n1': {'type': 'RGBCurves', 'inputs': dict(points, color=x)}},
		                                       ['n1', 'result']), [expected] * 3)
	check('RGB Curves identity', _surface({'n1': {'type': 'RGBCurves', 'inputs': {'color': [0.13, 0.42, 0.88]}}},
	                                      ['n1', 'result']), [0.13, 0.42, 0.88])

	# the layers of a texture array: (layer, menus) -> red, which is (layer + 1) / 4
	array = test_top('sampler2DArray').path
	for layer, menus, red in ((0.0, {}, 0.25), (1.5, {}, 0.625), (1.6, {'interpolation': 'closest'}, 0.75),
	                          (3.5, {}, 0.625), (5.0, {}, 0.5), (-1.0, {}, 1.0), (9.0, {'extension': 'extend'}, 1.0),
	                          (3.5, {'extension': 'extend'}, 1.0), (-2.0, {'extension': 'extend'}, 0.25)):
		node = {'type': 'TextureArray', 'menus': menus, 'samplers': {'image': array},
		        'inputs': {'layer': layer, 'vector': [0.3, 0.7, 0.0]}}
		check('Texture Array %s %s' % (layer, menus), _surface({'n1': node}, ['n1', 'color']), [red, 0.3, 0.7])

	# two nodes with their own code, defining the same names, in one material
	code = op.Matx.op('snippets').op('CustomGLSL').text
	other = code.replace('fac = mod(cell.x + cell.y, 2.0);', 'fac = 0.25;')
	nodes = {'n0': {'type': 'CustomGLSL', 'code': other, 'inputs': {}},
	         'n1': {'type': 'CustomGLSL', 'code': code, 'inputs': {'vector': 0.1, 'color_a': ['n0', 'fac']}}}
	check('Custom GLSL', _surface(nodes, ['n1', 'color']), [0.25] * 3)

	# no NaN or infinity (which render as 0 or 1): 1 when the value is below 2, as it should be
	for name, node, out in (
			('Vector Math reflect', {'type': 'VectorMath', 'menus': {'operation': 'reflect'}, 'inputs': {'vector_a': [1.0, 1.0, 1.0]}}, 'vector'),
			('Vector Math refract', {'type': 'VectorMath', 'menus': {'operation': 'refract'}, 'inputs': {'vector_a': [1.0, 1.0, 1.0]}}, 'vector'),
			('Math power 0^-1', {'type': 'Math', 'menus': {'operation': 'power'}, 'inputs': {'a': 0.0, 'b': -1.0}}, 'value')):
		nodes = {'n0': node, 'n1': {'type': 'Math', 'menus': {'operation': 'less_than'}, 'inputs': {'a': ['n0', out], 'b': 2.0}}}
		check(name, _surface(nodes, ['n1', 'value']), [1.0, 1.0, 1.0])
	return bad


def use_ball(on=True):
	"""Shows a sphere (on) or the plane (off) as the SOP geometry on the right: lighting nodes
	(Fresnel, Toon BSDF, Bump) read better on a sphere."""
	geo = me.parent().op('geo_sop')
	geo.op('sphere_ball').render = geo.op('sphere_ball').display = bool(on)
	geo.op('rectangle_plane').render = geo.op('rectangle_plane').display = not on


# Traces the POP plane (input 1, triangles) from the rig's camera, one ray per point of input 0 through
# the pixels uPixels (first x, first y, step x, step y) of the render, uSide in a row, and outputs the
# emission of material 0.
TRACER = '''
float matxRandom() { return 0.5; }

vec3 matxDirectLight(MatxClosure s) { return s.color * (1.0 - s.metallic) * 0.25; }

float matxOcclusion(vec3 position, vec3 normal, float radius) { return 0.5; }

MatxVertex corner(uint prim, uint k)
{
	uint p = TDInputPointIndex(1, prim * 3 + k);
	MatxVertex v = matxVertex(TDIn_P(1, p), TDIn_N(1, p));
	v.uv = TDIn_Tex(1, p);
	v.color = TDIn_Color(1, p);
	v.worldSpaceTangent = TDIn_T(1, p);
#ifdef MATX_HAS_attr_Color
	v.attr_Color = TDIn_Color(1, p);
#endif
	return v;
}

void main()
{
	uint id = TDIndex();
	if (id >= TDNumElements())
		return;
	uint side = uint(uSide);
	vec2 pixel = uPixels.xy + uPixels.zw * vec2(id % side, id / side) + 0.5;
	matxWindow = pixel / uResolution;
	matxInstance.location = uLocation;
	matxTransforms.camInverse[3] = vec4(uCamera, 1.0);
	matxTransforms.cam[3] = vec4(-uCamera, 1.0);
	float size = 2.0 * uTan / uResolution.x;   // of a pixel at distance 1
	vec3 ray = vec3((pixel - 0.5 * uResolution) * size, -1.0);
	rayQueryEXT q;
	rayQueryInitializeEXT(q, uScene, gl_RayFlagsOpaqueEXT, 0xFF, uCamera, 0.001, normalize(ray), 100.0);
	while (rayQueryProceedEXT(q)) {}
	vec3 res = vec3(-1.0);
	if (rayQueryGetIntersectionTypeEXT(q, true) == gl_RayQueryCommittedIntersectionTriangleEXT)
	{
		uint prim = uint(rayQueryGetIntersectionPrimitiveIndexEXT(q, true));
		matxSetTriangle(corner(prim, 0), corner(prim, 1), corner(prim, 2),
		                rayQueryGetIntersectionBarycentricsEXT(q, true), ray,
		                size * rayQueryGetIntersectionTEXT(q, true));
		res = matxEval(0).emission;
	}
	P[id] = res;
}
'''


def _varied_graph(node_type, out, menus=None):
	"""node_type fed with values that change over the plane, through its output `out`."""
	cg = op.Matx.op('core/codegen').module
	snip = cg.parse_snippet(op.Matx.op('snippets').op(node_type).text)
	inputs, floats, vectors = {}, 0, 0
	for (ty, name, default) in snip['ins']:
		if cg.is_color(ty, name):
			inputs[name] = ['c', 'vector']
		elif ty == 'vec3' and not isinstance(default, str):
			# one alone: an operation on two equal vectors can be all rounding noise (modulo, snap)
			inputs[name] = 0.37 if vectors else ['g', 'object_position']
			vectors += 1
		elif ty == 'float' and not floats:
			inputs[name] = ['s', 'x']
			floats += 1
	extra = {'g': {'type': 'Geometry', 'inputs': {}},
	         's': {'type': 'SeparateXYZ', 'inputs': {'vector': ['g', 'object_position']}},
	         'c': {'type': 'VectorMath', 'inputs': {'vector_a': ['g', 'object_position'], 'vector_b': [0.6, 0.6, 0.4]}}}
	if node_type == 'Bump':
		extra['n'] = {'type': 'NoiseTexture', 'inputs': {'vector': ['g', 'object_position'], 'scale': 2.0, 'detail': 0.0}}
		inputs = {'height': ['n', 'fac'], 'distance': 0.3}
		menus = dict(menus or {}, quality='high')
	if node_type == 'WhiteNoise':   # hashes the bits of its input: the last digit's rounding must not count
		extra['k'] = {'type': 'VectorMath', 'menus': {'operation': 'snap'},
		              'inputs': {'vector_a': ['g', 'object_position'], 'vector_b': 0.13}}
		inputs = {'vector': ['k', 'vector']}
	if node_type == 'InstanceInfo':   # hashes the bits of its seed too
		inputs = {'seed': 3.0}
	graph = node_graph(node_type, menus=menus, inputs=inputs, out=out, extra=extra)
	# the other values are those of the library's node, as references to its parameters
	matx = op.Matx.op('core/matx').module
	comp = [c for c in op.Matx.op('nodes').children if c.par['Nodetype'] is not None and c.par.Nodetype.eval() == node_type][0]
	graph['nodes']['n1']['pars'] = {
		name: [comp.path, matx.par_name(name)] for (ty, name, default) in snip['ins']
		if name not in inputs and ty != cg.CLOSURE and matx.value_pars(comp, matx.par_name(name))}
	return graph


def _bind_library(cb, pop, library, own):
	"""Binds the TOPs and uniforms of a generate_library() result on a GLSL POP whose first `own` vectors
	are the tracer's."""
	pop.seq.sampler.numBlocks = max(1, len(library['samplers']))
	for i, (uniform, path) in enumerate(library['samplers']):
		pop.par['sampler%dname' % i], pop.par['sampler%dtop' % i] = uniform, path
		pop.par['sampler%dextendu' % i] = pop.par['sampler%dextendv' % i] = 'repeat'
	for page, (seq, suffixes, _) in cb.UNIFORM_PAGES.items():
		rows = [u for u in library['uniforms'] if u[3] == page]
		first = own if page == 'vector' else 0
		getattr(pop.seq, seq).numBlocks = max(1, first + len(rows))
		for i, (uniform, path, par, _, ty) in enumerate(rows, first):
			if page == 'vector':
				pop.par['vec%dtype' % i] = ty
			cb._bind_block(pop, '%s%d' % (seq, i), suffixes, uniform, op(path), par)


def compare_targets(types=None, all_menus=False, tolerance=0.005):
	"""{type.output [menu item], target: problem} where a node's value is not the one a Baked GLSL MAT
	renders at the same pixels: in Edit mode, and in the path tracer library in both modes, traced in a
	GLSL POP with hardware rays. all_menus: every item of every menu instead of the defaults."""
	import numpy as np
	rig = me.parent()
	core = op.Matx.op('core')
	cg, cb, matx = core.op('codegen').module, core.op('td_eval_callbacks').module, core.op('matx').module
	mode = rig.op('eval1').par.Mode
	mode_before = mode.eval()
	snippets, lib = cb.load_library(op.Matx.op('snippets'))
	render, cam = rig.op('render1'), rig.op('cam1')
	before = render.par.format.val, render.par.dither.eval()
	made = []

	def make(ty, name):
		o = rig.create(ty, name)
		o.nodeX, o.nodeY = 200 * len(made), -1200
		made.append(o)
		return o
	bad = {}
	try:
		render.par.format, render.par.dither = 'rgba32float', False
		w, h = render.width, render.height
		# pixels in the plane's half of the render
		side = 24
		x0, y0, dx, dy = int(0.07 * w), int(0.12 * h), int(0.37 * w / side), int(0.76 * h / side)
		px = [(x0 + dx * i, y0 + dy * j) for j in range(side) for i in range(side)]
		rays = make(gridPOP, 'tmp_rays')
		rays.par.rows = rays.par.cols = side
		tri = make(convertPOP, 'tmp_plane')
		tri.par.convert = 'quadstotriangles'
		sel = make(selectPOP, 'tmp_select')
		sel.par.pop = rig.op('geo_pop/null_out')
		tri.inputConnectors[0].connect(sel)
		pop = make(glslPOP, 'tmp_tracer')
		pop.inputConnectors[0].connect(rays)
		pop.inputConnectors[1].connect(tri)
		pop.par.colpop, pop.par.asname, pop.par.outputattrs = tri, 'uScene', 'P'
		own = 6
		origin = rig.op('geo_pop').worldTransform * tdu.Position(0, 0, 0)
		pop.seq.vec.numBlocks = own
		for i, (name, ty, value) in enumerate((('uCamera', 'vec3', (cam.par.tx, cam.par.ty, cam.par.tz)),
		                                       ('uResolution', 'vec2', (w, h)),
		                                       ('uPixels', 'vec4', (x0, y0, dx, dy)), ('uSide', 'float', (side,)),
		                                       ('uLocation', 'vec3', tuple(origin)),
		                                       ('uTan', 'float', (math.tan(math.radians(cam.par.fov / 2)),)))):
			pop.par['vec%dname' % i], pop.par['vec%dtype' % i] = name, ty
			for c, v in zip('xyzw', value):
				pop.par['vec%dvalue%s' % (i, c)] = float(v)
		for t in types or sorted(snippets):
			sn = snippets[t]
			if cg.CLOSURE in [i[0] for i in sn['ins']] or (cg.CLOSURE in [o[0] for o in sn['outs']] and t != 'EmissionShader'):
				continue
			if sn['raster_samplers']:   # Ambient Occlusion: each target has its own way, see check_values
				continue
			variants = [None]
			if all_menus and t != 'Bump':
				variants += [{m: i} for (m, items) in sn['menus'] for i in items[1:]]
			for menus in variants:
				for (_, out) in sn['outs']:
					name = '%s.%s%s' % (t, out, ' %s' % menus if menus else '')
					graph = _varied_graph(t, out, menus)

					def compare(target, got):
						off = ~(np.abs(got - expected) <= tolerance * np.maximum(1.0, np.abs(expected))).all(axis=1)
						if off.any():
							i = int(np.argmax(off))
							bad[name + ', ' + target] = ('%d of %d pixels differ' % (off.sum(), len(px)), 'expected',
							                             expected[i].round(3).tolist(), 'got', got[i].round(3).tolist())
					expected = None
					for m in ('bake', 'edit'):
						mode.val = m
						problems = set_graph(graph)
						if problems:
							bad['%s, MAT %s' % (name, m)] = problems[:3]
							break
						image = render.numpyArray()
						got = np.array([image[y, x, :3] for (x, y) in px])
						if expected is None:
							expected = got
						else:
							compare('MAT ' + m, got)
					if problems:
						continue
					for m, resolved in (('bake', matx.baked_graph(graph, matx.read_value)), ('edit', matx.edit_graph(graph))):
						r = cg.generate_library([resolved], snippets, lib)
						_bind_library(cb, pop, r, own)
						rig.op('tmp_tracer_compute').text = r['library'] + TRACER
						pop.cook(force=True)
						info = rig.op('tmp_tracer_info')
						info.cook(force=True)
						errors = [l for l in info.text.splitlines() if 'ERROR' in l]
						if errors or pop.errors():
							bad['%s, library %s' % (name, m)] = errors[:3] or pop.errors()
							continue
						compare('library ' + m, np.array([tuple(p) for p in pop.points('P')]))
	finally:
		render.par.format, render.par.dither = before
		mode.val = mode_before
		for o in reversed(made):
			for d in list(o.docked):
				d.destroy()
			o.destroy()
	return bad
