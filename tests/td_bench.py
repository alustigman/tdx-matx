"""Shader test bench helpers, run inside TouchDesigner: /matx/scratch/rig/harness is synced to this file.

The rig renders a POP plane (left) and a SOP plane (right) with the material of eval1, an
EvaluateShader fed by the graph_json DAT. From a textport or a script:

	H = op.Matx.op('scratch/rig/harness').module
	H.compile_all()                       # {type: problems} for every snippet, {} when all compile
	H.compile_type('VoronoiTexture', menus={'feature': 'f2'}, out='color')
	H.sheet([(label, type, kwargs), ...], 'C:/tmp/sheet.png')   # contact sheet of rendered variants (POP plane)
	H.use_ball(True)                      # a sphere instead of the SOP plane
	H.check_values()                      # rendered values against known answers, {} when all match
	H.compare_targets()                   # Edit against Baked mode of the GLSL MAT, {} when equal
	H.compare_targets('C:/.../td-pathtracing/release/PathTracer.tox')   # and what that path tracer shows, in both modes
	H.check_tracer('C:/.../PathTracer.tox')   # shaders in the path tracer against known answers, {} when all match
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


class _Tracer:
	"""td-pathtracing's Path Tracer COMP, loaded in the rig for a while: `with _Tracer(rig, tox) as tracer`. It shows
	the POP plane through the rig's camera, without jitter or lights. Rows of its material table are the tests' (row
	0) and one per slot, each an Evaluate Shader fed by its own graph."""

	def __init__(self, rig, tox, slots=8):
		self.rig, self.tox, self.made = rig, tox, []
		self.slots = slots

	def make(self, ty, name, x, y, **pars):
		o = self.rig.create(ty, name)
		o.nodeX, o.nodeY = x, y
		for k, v in pars.items():
			o.par[k] = v
		self.made.append(o)
		return o

	def triangles(self, name, y, source, mat):
		"""`source` as triangles with the row `mat` of the material table."""
		tri = self.make(convertPOP, name, 200, y, convert='quadstotriangles')
		tri.inputConnectors[0].connect(source)
		ids = self.make(attributePOP, name + '_ids', 400, y, attrclass='primitive', attr0name='custom', attr0customname='MatId',
		                attr0value0=mat)
		ids.inputConnectors[0].connect(tri)
		return ids

	def __enter__(self):
		try:
			self.build()
		except Exception:
			self.__exit__()
			raise
		return self

	def build(self):
		rig = self.rig
		self.table = self.make(tableDAT, 'tmp_materials', 800, -1200)
		self.table.clear()
		self.table.appendRow('name base_r base_g base_b roughness emit_r emit_g emit_b metallic matx'.split())
		self.table.appendRow(['constants', 0, 0, 0, 1, 0, 0, 0, 0, ''])
		self.graphs, self.evals = [], []
		for i in range(self.slots):
			self.graphs.append(self.make(textDAT, 'tmp_graph%d' % i, 0, -1600 - 200 * i))
			ev = rig.copy(rig.op('eval1'), name='tmp_eval%d' % i)
			ev.nodeX, ev.nodeY = 400, -1600 - 200 * i
			self.made.append(ev)
			ev.inputConnectors[0].connect(self.graphs[i])
			self.evals.append(ev)
			self.table.appendRow(['slot%d' % i, 0, 0, 0, 1, 0, 0, 0, 0, ev.name])
		plane = self.make(selectPOP, 'tmp_select', 0, -1200, pop=rig.op('geo_pop/null_out'))
		self.plane = self.triangles('tmp_plane', -1200, plane, 0)
		# the path tracer always wants an emitter: this one is black and behind the camera
		self.light = self.make(rectanglePOP, 'tmp_light', 0, -1400, tz=50)
		self.emitter = self.triangles('tmp_emitter', -1400, self.light, 0)
		self.comp = rig.loadTox(self.tox)
		self.made.append(self.comp)
		self.comp.name, self.comp.nodeX, self.comp.nodeY = 'tmp_tracer', 1200, -1200
		render = rig.op('render1')
		for k, v in dict(Emitters=self.emitter, Scene=self.plane, Camera=rig.op('cam1'), Materials=self.table, Lights='',
		                 Resolution1=render.width, Resolution2=render.height, Bounces=0, Samples=1, Accumulate=False,
		                 Denoiser='none', Fireflyclamp=0, Directlighting='standard', Indirectlighting='standard').items():
			self.comp.par[k] = v
		self.pop = self.comp.op('glsl_path')
		for i in range(self.pop.seq.vec.numBlocks):
			if self.pop.par['vec%dname' % i].eval() == 'uJitter':
				self.pop.par['vec%dvaluex' % i] = self.pop.par['vec%dvaluey' % i] = 0.0

	def __exit__(self, *_):
		for o in reversed(self.made):
			if o.valid:
				for d in list(o.docked):
					d.destroy()
				o.destroy()

	def show(self, graphs, mode):
		"""Puts the graphs in the slots and returns what is wrong with them."""
		for i, (dat, ev) in enumerate(zip(self.graphs, self.evals)):
			ev.par.Mode = mode
			dat.text = json.dumps(graphs[i]) if i < len(graphs) else ''
			self.table[2 + i, 'matx'] = ev.name if i < len(graphs) else ''
		self.comp.op('module_matx').module.updateMaterials(self.comp)
		self.pop.cook(force=True)
		info = self.comp.op('glsl_path_info')
		info.cook(force=True)
		status = self.comp.par.Matxstatus.eval()
		problems = [l for l in info.text.splitlines() if 'ERROR' in l][:3] or ([self.pop.errors()] if self.pop.errors() else [])
		return problems + ([status] if '. ' in status else [])

	def image(self, material):
		"""RGB (height, width, 3), rows from the bottom, with the plane made of row `material` of the table."""
		import numpy as np
		self.plane.par.attr0value0 = material
		self.pop.cook(force=True)
		w, h = self.comp.par.Resolution1.eval(), self.comp.par.Resolution2.eval()
		return np.array(list(self.pop.points('Color')))[:, :3].reshape(h, w, 3)


OFFSET = 100.0   # the path tracer has no negative light: values are shown this much brighter


def compare_targets(tracer=None, types=None, all_menus=False, tolerance=0.005):
	"""{type.output [menu item], target: problem} where a node's value is not the one a Baked GLSL MAT renders at the
	same pixels: in Edit mode and, with the .tox of td-pathtracing's Path Tracer COMP, in the path tracer in both modes
	(which needs a GPU with hardware ray tracing). all_menus: every item of every menu instead of the defaults."""
	import numpy as np
	rig = me.parent()
	cg, cb = (op.Matx.op('core/' + n).module for n in ('codegen', 'td_eval_callbacks'))
	mode = rig.op('eval1').par.Mode
	mode_before = mode.eval()
	snippets, lib = cb.load_library(op.Matx.op('snippets'))
	render = rig.op('render1')
	before = render.par.format.val, render.par.dither.eval()
	w, h = render.width, render.height
	# pixels in the plane's half of the render
	side = 24
	x0, y0, dx, dy = int(0.07 * w), int(0.12 * h), int(0.37 * w / side), int(0.76 * h / side)
	ys, xs = np.meshgrid(y0 + dy * np.arange(side), x0 + dx * np.arange(side), indexing='ij')
	bad, tests = {}, []

	def compare(name, expected, got):
		off = ~(np.abs(got - expected) <= tolerance * np.maximum(1.0, np.abs(expected))).all(axis=-1)
		if off.any():
			i = np.unravel_index(np.argmax(off), off.shape)
			bad[name] = ('%d of %d pixels differ' % (off.sum(), off.size), 'expected', expected[i].round(3).tolist(),
			             'got', got[i].round(3).tolist())

	try:
		render.par.format, render.par.dither = 'rgba32float', False
		for t in types or sorted(snippets):
			sn = snippets[t]
			if cg.CLOSURE in [i[0] for i in sn['ins']] or (cg.CLOSURE in [o[0] for o in sn['outs']] and t != 'EmissionShader'):
				continue
			if sn['raster_samplers']:   # Ambient Occlusion: each target has its own way
				continue
			variants = [None]
			if all_menus and t != 'Bump':
				variants += [{m: i} for (m, items) in sn['menus'] for i in items[1:]]
			for menus in variants:
				for (_, out) in sn['outs']:
					name = '%s.%s%s' % (t, out, ' %s' % menus if menus else '')
					graph = _varied_graph(t, out, menus)
					images = {}
					for m in ('bake', 'edit'):
						mode.val = m
						problems = set_graph(graph)
						if problems:
							bad['%s, MAT %s' % (name, m)] = problems[:3]
							break
						images[m] = render.numpyArray()[ys, xs, :3]
					if len(images) == 2:
						compare(name + ', MAT edit', images['bake'], images['edit'])
						tests.append((name, graph, images['bake']))
		if tracer:
			with _Tracer(rig, tracer) as tr:
				for i in range(0, len(tests), tr.slots):
					batch = tests[i:i + tr.slots]
					for m in ('bake', 'edit'):
						shown = [_brighter(graph) for (_, graph, _) in batch]
						problems = tr.show([graph for (graph, _) in shown], m)
						if problems:
							bad['path tracer %s: %s' % (m, ', '.join(name for (name, _, _) in batch))] = problems
							continue
						for k, (name, _, expected) in enumerate(batch):
							compare('%s, path tracer %s' % (name, m), np.maximum(expected, -shown[k][1]), tr.image(1 + k)[ys, xs] - shown[k][1])
	finally:
		render.par.format, render.par.dither = before
		mode.val = mode_before
	return bad


def _brighter(graph):
	"""(The graph with OFFSET added to its output, OFFSET). Emission Shader's stays as it is: it is a shader."""
	if graph['nodes'][graph['output'][0]]['type'] == 'EmissionShader':
		return graph, 0.0
	offset = {'type': 'VectorMath', 'inputs': {'vector_a': list(graph['output']), 'vector_b': [OFFSET] * 3}}
	return dict(graph, nodes=dict(graph['nodes'], offset=offset), output=['offset', 'vector']), OFFSET


def check_tracer(tracer, tolerance=0.02):
	"""{check: (got, expected)} for the shaders in td-pathtracing's Path Tracer COMP, given as a .tox: means over the plane.
	The plane is black in the constants of its rows, so a graph that is not used shows too."""
	bad = {}

	def surface(shader, **nodes):
		return {'version': 1, 'nodes': dict(nodes, s=shader), 'output': ['s', 'shader' if 'Mix' in shader['type'] or 'Add' in shader['type'] else 'bsdf']}

	def emission(*rgb, strength=1.0):
		return {'type': 'EmissionShader', 'inputs': {'emissionColor': list(rgb), 'strength': strength}}
	copper = {'color': [0.7, 0.3, 0.1], 'roughness': 0.4}   # Glossy BSDF: a PBR would multiply it by the plane's vertex colours
	rig = me.parent()
	with _Tracer(rig, tracer) as tr:
		w, h = rig.op('render1').width, rig.op('render1').height
		ys, xs = slice(int(0.15 * h), int(0.85 * h)), slice(int(0.09 * w), int(0.42 * w))

		def check(name, material, expected):
			got = tr.image(material)[ys, xs].mean(axis=(0, 1))
			if any(abs(g - e) > tolerance * max(1.0, e) for g, e in zip(got, expected)):
				bad[name] = ([round(float(g), 4) for g in got], [round(float(e), 4) for e in expected])

		# what is seen, in front of a wall that glows 1, 2, 3
		tr.table[1, 'emit_r'], tr.table[1, 'emit_g'], tr.table[1, 'emit_b'] = 1, 2, 3
		tr.light.par.tz, tr.light.par.sizeu, tr.light.par.sizev = -2, 50, 50
		graphs = [
			('Emission', surface(emission(4, 5, 6, strength=0.5)), (2, 2.5, 3)),
			('Transparent', surface({'type': 'TransparentBSDF', 'inputs': {'color': 1.0}}), (1, 2, 3)),
			('PBR alpha 0.3, emission 1', surface({'type': 'PBR', 'inputs': {'base_color': 0.0, 'specular_level': 0.0, 'alpha': 0.3, 'emission': 1.0}}),
			 (1.7, 2.4, 3.1)),
			('Mix with Transparent', surface({'type': 'MixShader', 'inputs': {'fac': 0.25, 'shader_a': ['e', 'bsdf'], 'shader_b': ['t', 'bsdf']}},
			                                 e=emission(4, 0, 0), t={'type': 'TransparentBSDF', 'inputs': {}}), (3.25, 0.5, 0.75)),
			('Mix with nothing', surface({'type': 'MixShader', 'inputs': {'fac': 0.25, 'shader_a': ['e', 'bsdf']}}, e=emission(4, 0, 0)), (3.25, 0.5, 0.75)),
			('Add', surface({'type': 'AddShader', 'inputs': {'shader_a': ['e', 'bsdf'], 'shader_b': ['f', 'bsdf']}}, e=emission(4, 0, 0), f=emission(1, 2, 0)),
			 (5, 2, 0))]
		for m in ('bake', 'edit'):
			problems = tr.show([g for (_, g, _) in graphs], m)
			if problems:
				bad['compile ' + m] = problems
				continue
			for k, (name, _, expected) in enumerate(graphs):
				check('%s, %s' % (name, m), 1 + k, expected)

		# what is lit, by an emitter behind the camera: the constants of a row and the same graph look the same
		tr.light.par.tz, tr.light.par.sizeu, tr.light.par.sizev = 6, 4, 4
		tr.table[1, 'emit_r'], tr.table[1, 'emit_g'], tr.table[1, 'emit_b'] = 5, 4, 3
		tr.comp.par.Bounces = 1
		problems = tr.show([surface({'type': 'GlossyBSDF', 'inputs': copper}), surface(emission(5, 4, 3))], 'edit')
		for c, v in zip(('base_r', 'base_g', 'base_b', 'roughness', 'metallic'), copper['color'] + [copper['roughness'], 1]):
			tr.table[4, c] = v
		if problems:
			bad['compile lit'] = problems
		expected = tr.image(3)[ys, xs].mean(axis=(0, 1))
		if expected.min() <= 0.001:
			bad['constants'] = (expected.tolist(), 'lit')
		check('Glossy against constants', 1, expected)
		tr.emitter.par.attr0value0 = 2
		check('Emission as a light', 3, expected)
	return bad
