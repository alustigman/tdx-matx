import json
import re
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'core'))
import codegen
import matx

SNIPS, LIB = codegen.load_snippets(os.path.join(ROOT, 'glsl', 'nodes'), os.path.join(ROOT, 'glsl', 'lib'))


def example():
	with open(os.path.join(ROOT, 'examples', 'noise_pbr.json'), encoding='utf-8') as f:
		return json.load(f)


class Codegen(unittest.TestCase):
	def test_example_generates(self):
		r = codegen.generate(example(), SNIPS, LIB)
		self.assertEqual(sorted(r['attributes']),
		                 ['camera_index', 'color', 'uv', 'world_normal', 'world_pos'])
		v, p = r['vertex'], r['pixel']
		self.assertIn('out Vertex', v)
		self.assertIn('} oVert;', v)
		self.assertIn('oVert.cameraIndex = TDCameraIndex();', v)
		self.assertIn('TDWritePickingValues();', v)
		self.assertIn('in Vertex', p)
		self.assertIn('flat int cameraIndex;', p)
		self.assertIn('} iVert;', p)
		self.assertNotIn('TDCameraIndex', p)
		self.assertIn('matx_PBR(', p)
		for call in ('#include <TDColorSpace>', 'TDCheckDiscard();',
		             'TDFog(finalColor, iVert.worldSpacePos.xyz, iVert.cameraIndex)',
		             'TDDither(finalColor)', 'TDAlphaTest(finalColor.a)',
		             'TDConvertColorSpace(outVal)', 'oFragColor[0] = TDOutputSwizzle(outVal)'):
			self.assertIn(call, p)
		o = r['order']
		self.assertLess(o.index('n_uv'), o.index('n_noise'))
		self.assertLess(o.index('n_mix'), o.index('n_bsdf'))
		self.assertEqual(o[-1], 'n_bsdf')
		self.assertIn('vec4 finalColor = vec4(n_bsdf_bsdf.radiance, n_bsdf_bsdf.alpha);', p)

	def test_unused_attribute_not_emitted(self):
		g = example()
		for k in ('n_uv', 'n_noise'):
			del g['nodes'][k]
		g['nodes']['n_mix']['inputs']['fac'] = 0.25
		r = codegen.generate(g, SNIPS, LIB)
		self.assertNotIn('oVert.uv', r['vertex'])
		self.assertNotIn('matx_NoiseTexture', r['pixel'])

	def test_conversion_and_literals(self):
		self.assertEqual(codegen.literal('vec3', 0.5), 'vec3(0.5, 0.5, 0.5)')
		self.assertEqual(codegen.literal('float', 1), '1.0')
		self.assertEqual(codegen.convert('x', 'float', 'vec3'), 'vec3(x)')
		self.assertEqual(codegen.convert('x', 'vec4', 'vec3'), '(x).xyz')

	def test_cycle(self):
		g = example()
		g['nodes']['n_a'] = {'type': 'MixColor', 'inputs': {'a': ['n_mix', 'result']}}
		g['nodes']['n_mix']['inputs']['a'] = ['n_a', 'result']
		with self.assertRaisesRegex(codegen.MatxError, 'cycle'):
			codegen.generate(g, SNIPS, LIB)

	def test_missing_or_bad_output(self):
		g = example()
		g['output'] = None
		with self.assertRaises(codegen.MatxError):
			codegen.generate(g, SNIPS, LIB)
		g['output'] = ['n_bsdf', 'nope']
		with self.assertRaisesRegex(codegen.MatxError, 'no output'):
			codegen.generate(g, SNIPS, LIB)

	def test_value_surface_is_emission(self):
		# a non-closure surface is shaded as emission, converted to vec4 like any link
		for out, ty, expected in ((['n_mix', 'result'], 'vec3', 'vec4(n_mix_result, 1.0)'),
		                          (['n_noise', 'fac'], 'float', 'vec4(vec3(n_noise_fac), 1.0)')):
			g = example()
			del g['nodes']['n_bsdf']
			g['output'] = out
			r = codegen.generate(g, SNIPS, LIB)
			self.assertIn('vec4 finalColor = %s;' % expected, r['pixel'], ty)
			self.assertNotIn('matx_PBR', r['pixel'])
			# fog still gets its attributes without a shading node
			self.assertIn('oVert.worldSpacePos = ', r['vertex'])
			self.assertIn('oVert.cameraIndex = ', r['vertex'])

	def test_upstream_error_reported(self):
		g = example()
		g['error'] = '/project1/foo: boom'
		with self.assertRaisesRegex(codegen.MatxError, 'boom'):
			codegen.generate(g, SNIPS, LIB)

	def test_fallback_is_complete(self):
		# EvaluateShader outputs this on any error; empty shaders crash TD's GLSL MAT
		fb = codegen.fallback()
		self.assertIn('gl_Position = TDWorldToProj', fb['vertex'])
		self.assertIn('TDWritePickingValues', fb['vertex'])
		self.assertIn('oFragColor[0] = TDOutputSwizzle', fb['pixel'])
		self.assertNotIn('iVert', fb['pixel'])

	def _sampler_graph(self, top='/project1/moviefilein1'):
		g = example()
		g['nodes']['n_tex'] = {'type': 'Sampler', 'inputs': {}, 'samplers': {'image': top} if top else {}}
		g['nodes']['n_mix']['inputs']['a'] = ['n_tex', 'color']
		return g

	def test_sampler_uniform_and_binding(self):
		r = codegen.generate(self._sampler_graph(), SNIPS, LIB)
		self.assertEqual(r['samplers'], [['sMatx_n_tex_image', '/project1/moviefilein1']])
		p = r['pixel']
		self.assertIn('uniform sampler2D sMatx_n_tex_image;', p)
		self.assertIn('matx_Sampler(sMatx_n_tex_image, iVert.uv, n_tex_color, n_tex_alpha);', p)
		self.assertLess(p.index('uniform sampler2D'), p.index('void matx_Sampler'))

	def test_sampler_without_top_fails(self):
		with self.assertRaisesRegex(codegen.MatxError, 'no TOP for sampler'):
			codegen.generate(self._sampler_graph(top=None), SNIPS, LIB)

	def test_attribute_default_adds_attribute(self):
		g = self._sampler_graph()
		for k in ('n_uv', 'n_noise'):
			del g['nodes'][k]
		g['nodes']['n_mix']['inputs']['fac'] = 0.5
		r = codegen.generate(g, SNIPS, LIB)
		self.assertIn('uv', r['attributes'])
		self.assertIn('oVert.uv = ', r['vertex'])
		g['nodes']['n_tex']['inputs']['vector'] = [0.5, 0.5, 0.0]
		r = codegen.generate(g, SNIPS, LIB)
		self.assertNotIn('uv', r['attributes'])

	def test_no_samplers_by_default(self):
		r = codegen.generate(example(), SNIPS, LIB)
		self.assertEqual(r['samplers'], [])
		self.assertNotIn('uniform sampler2D', r['pixel'])

	def _uniform_graph(self):
		g = example()
		g['nodes']['n_a']['inputs'] = {}
		g['nodes']['n_a']['uniforms'] = {'color': ['/demo/RGB1', 'Color']}
		g['nodes']['n_val'] = {'type': 'Value', 'inputs': {}, 'uniforms': {'value': ['/demo/Value1', 'Value']}}
		g['nodes']['n_bsdf']['inputs']['roughness'] = ['n_val', 'value_out']
		return g

	def test_uniform_inputs(self):
		r = codegen.generate(self._uniform_graph(), SNIPS, LIB)
		p = r['pixel']
		self.assertIn('uniform vec4 uMatx_n_a_color;', p)   # the Colors page feeds a vec4
		self.assertIn('uniform float uMatx_n_val_value;', p)
		self.assertIn('matx_RGB(uMatx_n_a_color.rgb, n_a_color_out);', p)
		self.assertIn('matx_Value(uMatx_n_val_value, n_val_value_out);', p)
		self.assertNotIn('0.05', p)   # n_a's old literal is gone
		self.assertEqual(sorted(r['uniforms']), [['uMatx_n_a_color', '/demo/RGB1', 'Color', 'color'],
		                                         ['uMatx_n_val_value', '/demo/Value1', 'Value', 'vector']])
		self.assertTrue(codegen.is_color('vec3', 'base_color'))
		self.assertFalse(codegen.is_color('vec3', 'vector'))
		self.assertFalse(codegen.is_color('float', 'value'))
		self.assertEqual(codegen.generate(example(), SNIPS, LIB)['uniforms'], [])

	def test_any_value_can_be_a_uniform(self):
		g = self._uniform_graph()
		g['nodes']['n_mix']['uniforms'] = {'fac': ['/demo/Mix', 'Fac']}
		g['nodes']['n_mix']['inputs'].pop('fac')
		self.assertIn('uniform float uMatx_n_mix_fac;', codegen.generate(g, SNIPS, LIB)['pixel'])
		g['nodes']['n_add'] = {'type': 'AddShader', 'inputs': {}, 'uniforms': {'shader_a': ['/demo/Add', 'A']}}
		g['output'] = ['n_add', 'shader']
		with self.assertRaisesRegex(codegen.MatxError, 'cannot be a uniform'):
			codegen.generate(g, SNIPS, LIB)
		with self.assertRaisesRegex(codegen.MatxError, '@uniform'):
			codegen.parse_snippet('// @type X\n// @in closure s\n// @uniform s\nvoid matx_X() {}')

	def _math_graph(self, menus=None):
		return {'version': 1, 'output': ['n_m', 'value'], 'nodes': {
			'n_m': {'type': 'Math', 'inputs': {'a': 0.25, 'b': 2.0}, 'menus': menus or {}}}}

	def test_menu_is_a_constant_argument(self):
		self.assertEqual(SNIPS['Math']['menus'][0][1][:3], ['add', 'subtract', 'multiply'])
		self.assertEqual([n for (_, n, _) in SNIPS['Math']['ins']], ['a', 'b', 'c'])   # no socket for the menu
		p = codegen.generate(self._math_graph({'operation': 'power'}), SNIPS, LIB)['pixel']
		self.assertIn('const int MATX_MATH_OPERATION_ADD = 0;', p)
		self.assertIn('const int MATX_MATH_OPERATION_POWER = 4;', p)
		self.assertIn('matx_Math(MATX_MATH_OPERATION_POWER, 0.25, 2.0, 0.5, n_m_value);', p)
		self.assertLess(p.index('MATX_MATH_OPERATION_ADD = 0'), p.index('void matx_Math('))
		p = codegen.generate(self._math_graph(), SNIPS, LIB)['pixel']   # unset: first item
		self.assertIn('matx_Math(MATX_MATH_OPERATION_ADD, ', p)
		self.assertEqual(p.count('const int MATX_MATH_OPERATION_ADD'), 1)
		with self.assertRaisesRegex(codegen.MatxError, 'not a operation option'):
			codegen.generate(self._math_graph({'operation': 'bogus'}), SNIPS, LIB)
		g = example()   # the constants are only declared for the node types in use
		g['output'] = ['n_a', 'color_out']
		self.assertNotIn('const int', codegen.generate(g, SNIPS, LIB)['pixel'])

	def test_vector_nodes(self):
		g = {'version': 1, 'output': ['n_vm', 'vector'], 'nodes': {
			'n_xyz': {'type': 'XYZ', 'inputs': {}, 'uniforms': {'vector': ['/demo/XYZ1', 'Vector']}},
			'n_sep': {'type': 'SeparateXYZ', 'inputs': {'vector': ['n_xyz', 'vector_out']}},
			'n_comb': {'type': 'CombineXYZ', 'inputs': {'x': ['n_sep', 'z'], 'y': ['n_sep', 'y'], 'z': 1.0}},
			'n_vm': {'type': 'VectorMath', 'menus': {'operation': 'cross_product'},
			         'inputs': {'vector_a': ['n_xyz', 'vector_out'], 'vector_b': ['n_comb', 'vector']}}}}
		r = codegen.generate(g, SNIPS, LIB)
		p = r['pixel']
		self.assertIn('uniform vec3 uMatx_n_xyz_vector;', p)   # the Vectors page, not the Colors page
		self.assertEqual(r['uniforms'], [['uMatx_n_xyz_vector', '/demo/XYZ1', 'Vector', 'vector']])
		self.assertIn('matx_CombineXYZ(n_sep_z, n_sep_y, 1.0, n_comb_vector);', p)
		self.assertIn('matx_VectorMath(MATX_VECTORMATH_OPERATION_CROSS_PRODUCT, n_xyz_vector_out, '
		              'n_comb_vector, vec3(0.0, 0.0, 0.0), 1.0, n_vm_vector, n_vm_value);', p)
		self.assertEqual([n for (_, n, _) in SNIPS['VectorMath']['ins']],
		                 ['vector_a', 'vector_b', 'vector_c', 'scale'])

	def test_geometry_attributes(self):
		g = {'version': 1, 'output': ['n_mix', 'result'], 'nodes': {
			'n_uv': {'type': 'TexCoord', 'inputs': {}},
			'n_uv2': {'type': 'TexCoord', 'inputs': {}, 'attribs': {'attribute': ['Tex2', 'vec3']}},
			'n_c': {'type': 'Attribute', 'inputs': {}},
			'n_f': {'type': 'Attribute', 'inputs': {}, 'attribs': {'attribute': ['Age', 'float']}},
			'n_f2': {'type': 'Attribute', 'inputs': {}, 'attribs': {'attribute': ['Age', 'float']}},
			'n_add': {'type': 'VectorMath', 'inputs': {'vector_a': ['n_uv', 'uv'], 'vector_b': ['n_uv2', 'uv'],
			                                           'scale': ['n_f2', 'fac']}},
			'n_mix': {'type': 'MixColor', 'inputs': {'fac': ['n_f', 'fac'], 'a': ['n_c', 'color'],
			                                         'b': ['n_add', 'vector']}}}}
		r = codegen.generate(g, SNIPS, LIB)
		v, p = r['vertex'], r['pixel']
		# Tex read as a texture coordinate is the built-in uv; TDTexCoord(0u) is empty for POPs
		self.assertIn('oVert.uv = TDInstanceTexCoord(TDTexAttrib_Tex(0u));', v)
		self.assertIn('oVert.tex_Tex2 = TDInstanceTexCoord(TDTexAttrib_Tex2(0u));', v)
		self.assertIn('oVert.attr_Color = TDAttrib_Color();', v)
		self.assertEqual(v.count('oVert.attr_Age = TDAttrib_Age();'), 1)   # shared by both nodes
		self.assertIn('\tvec4 attr_Color;', p)
		self.assertIn('\tfloat attr_Age;', p)
		self.assertIn('matx_TexCoord(iVert.uv, n_uv_uv, n_uv_window);', p)
		self.assertIn('matx_Attribute(vec4(iVert.attr_Age), n_f_color', p)   # typed: converted to vec4
		self.assertEqual(sorted(r['attribs']), [['Age', 'float'], ['Color', 'float4'],
		                                        ['Tex', 'float3'], ['Tex2', 'float3']])
		self.assertEqual(codegen.generate(example(), SNIPS, LIB)['attribs'], [['Tex', 'float3']])
		g['nodes']['n_f']['attribs'] = {'attribute': ['Color', 'vec3']}
		with self.assertRaisesRegex(codegen.MatxError, 'Color is read as'):
			codegen.generate(g, SNIPS, LIB)
		g['nodes']['n_f']['attribs'] = {'attribute': ['not a name', 'vec3']}
		with self.assertRaisesRegex(codegen.MatxError, 'not an attribute name'):
			codegen.generate(g, SNIPS, LIB)
		g['nodes']['n_f']['attribs'] = {'attribute': ['Age', 'float']}
		g['nodes']['n_uv']['attribs'] = {'attribute': ['Tex', 'vec2']}   # not typed: fixed size
		with self.assertRaisesRegex(codegen.MatxError, 'cannot be read as vec2'):
			codegen.generate(g, SNIPS, LIB)

	def test_normal_map_reads_the_tangent_attribute(self):
		g = {'version': 1, 'nodes': {'n_nm': {'type': 'NormalMap', 'inputs': {}, 'samplers': {'image': '/top'}}},
		     'output': ['n_nm', 'normal']}
		r = codegen.generate(g, SNIPS, LIB)
		self.assertEqual(sorted(r['attribs']), [['T', 'float4'], ['Tex', 'float3']])
		self.assertIn('vec4 worldSpaceTangent;', r['vertex'])
		self.assertIn('oVert.worldSpaceTangent = vec4(TDDeformNorm(TDAttrib_T().xyz), TDAttrib_T().w);', r['vertex'])
		self.assertIn('matx_NormalMap(sMatx_n_nm_image, 1.0, iVert.uv, n_nm_normal);', r['pixel'])

	def test_attribs_recorded_on_node(self):
		spec = matx.spec_from_snippet(SNIPS['Attribute'])
		self.assertEqual(spec['attribs'], {'attribute': ('vec4', 'Color', 'typed')})
		g = matx.make_node(spec, 'n1', {}, {}, attribs={'attribute': ['Foo', 'vec3'], 'other': ['X', 'float']})
		self.assertEqual(g['nodes']['n1']['attribs'], {'attribute': ['Foo', 'vec3']})
		self.assertNotIn('attribs', matx.make_node(Graph.SPEC, 'n2', {}, {})['nodes']['n2'])

	def test_every_snippet_generates(self):
		"""Each node type alone, on defaults, through every output."""
		for t, sn in SNIPS.items():
			nodes = {'n_em': {'type': 'EmissionShader', 'inputs': {}}}
			node = {'type': t, 'inputs': {name: ['n_em', 'bsdf'] for (ty, name, _) in sn['ins'] if ty == 'closure'},
			        'samplers': {name: '/top' for (_, name) in sn['samplers']}}
			nodes['n1'] = node
			for (_, out) in sn['outs']:
				r = codegen.generate({'version': 1, 'nodes': nodes, 'output': ['n1', out]}, SNIPS, LIB)
				self.assertIn('matx_%s(' % t, r['pixel'], t)

	def test_unconnected_closure_is_empty(self):
		g = {'version': 1, 'output': ['n1', 'shader'], 'nodes': {
			'n_em': {'type': 'EmissionShader', 'inputs': {}},
			'n1': {'type': 'MixShader', 'inputs': {'shader_a': ['n_em', 'bsdf']}}}}
		p = codegen.generate(g, SNIPS, LIB)['pixel']
		self.assertIn('matx_MixShader(0.5, n_em_bsdf, MatxClosure(vec3(0.0), 0.0), n1_shader);', p)

	def test_lib_requires_are_included_once_in_order(self):
		g = {'version': 1, 'output': ['n1', 'shader'], 'nodes': {
			'n_a': {'type': 'DiffuseBSDF', 'inputs': {}}, 'n_b': {'type': 'GlossyBSDF', 'inputs': {}},
			'n1': {'type': 'AddShader', 'inputs': {'shader_a': ['n_a', 'bsdf'], 'shader_b': ['n_b', 'bsdf']}}}}
		r = codegen.generate(g, SNIPS, LIB)
		p = r['pixel']
		self.assertEqual(p.count('vec3 matx_view_vector()'), 1)
		self.assertEqual(p.count('vec3 matx_pbr_lighting('), 1)
		self.assertLess(p.index('vec3 matx_view_vector()'), p.index('vec3 matx_pbr_lighting('))   # lighting requires view
		self.assertLess(p.index('vec3 matx_pbr_lighting('), p.index('void matx_DiffuseBSDF('))
		self.assertIn('world_normal', r['attributes'])   # the unconnected normal reads the attribute

	def test_driven_uniform(self):
		spec = matx.spec_from_snippet(SNIPS['Time'])
		self.assertEqual((spec['uniforms'], spec['driven']), (['time'], ['time']))
		self.assertEqual(matx.spec_from_snippet(SNIPS['Value'])['driven'], [])

	def test_enable_conditions(self):
		snip = codegen.parse_snippet(
			'// @type X\n// @menu mode a b c\n// @menu other on off\n// @in float x\n// @in float y\n'
			'// @enable x y if mode b c\n// @enable y unless other off\n// @enable other if mode a\n'
			'void matx_X() {}')
		self.assertEqual(snip['enables'], {'x': [('mode', ['b', 'c'], True)],
		                                   'y': [('mode', ['b', 'c'], True), ('other', ['off'], False)],
		                                   'other': [('mode', ['a'], True)]})
		self.assertEqual(SNIPS['Math']['enables']['c'][0][0], 'operation')
		self.assertIn('4d', SNIPS['NoiseTexture']['enables']['w'][0][1])
		for bad in ('// @enable x if mode', '// @enable x when mode a', '// @enable z if mode a',
		            '// @enable x if nomenu a', '// @enable x if mode d', '// @enable mode if mode a',
		            '// @enable v if mode a'):
			with self.assertRaisesRegex(codegen.MatxError, '@enable'):
				codegen.parse_snippet('// @type X\n// @menu mode a b c\n// @in float x\n// @in closure v\n'
				                      '%s\nvoid matx_X() {}' % bad)

	def test_socket_kinds(self):
		kind = codegen.socket_kind
		self.assertEqual([kind(SNIPS['Mapping'], 'vec3', 'result'), kind(SNIPS['MixColor'], 'vec3', 'result'),
		                  kind(SNIPS['NoiseTexture'], 'float', 'fac'),
		                  kind(SNIPS['PBR'], 'closure', 'bsdf'), kind(SNIPS['Mapping'], 'vec3', 'vector')],
		                 ['vector', 'color', 'float', 'shader', 'vector'])
		self.assertEqual(SNIPS['TexCoord']['kinds'], {'window': 'vector'})
		with self.assertRaisesRegex(codegen.MatxError, '@out'):
			codegen.parse_snippet('// @type X\n// @out float f vector\nvoid matx_X() {}')

	def test_menu_recorded_on_node(self):
		spec = matx.spec_from_snippet(SNIPS['Math'])
		self.assertNotIn('operation', spec['inputs'])
		g = matx.make_node(spec, 'n1', {'a': 1.0}, {}, menus={'operation': 'sine', 'other': 'x'})
		self.assertEqual(g['nodes']['n1']['menus'], {'operation': 'sine'})
		self.assertNotIn('menus', matx.make_node(Graph.SPEC, 'n2', {}, {})['nodes']['n2'])

	def test_bad_snippet_headers(self):
		for bad in ('// @menu op', '// @menu op Add', '// @menu op a a', '// @menu a x y\n// @in float a'):
			with self.assertRaisesRegex(codegen.MatxError, '@menu'):
				codegen.parse_snippet('// @type X\n%s\nvoid matx_X() {}' % bad)
		with self.assertRaisesRegex(codegen.MatxError, '@sampler'):
			codegen.parse_snippet('// @type X\n// @sampler samplerCube s\nvoid matx_X() {}')
		for bad in ('// @attrib vec3 a', '// @attrib vec2 a = Tex texcoord', '// @attrib vec3 a = Tex other',
		            '// @attrib closure a = Tex', '// @in float a\n// @attrib vec3 a = Tex'):
			with self.assertRaisesRegex(codegen.MatxError, '@attrib'):
				codegen.parse_snippet('// @type X\n%s\nvoid matx_X() {}' % bad)
		with self.assertRaisesRegex(codegen.MatxError, '@uniform'):
			codegen.parse_snippet('// @type X\n// @in float t\n// @uniform t =\nvoid matx_X() {}')
		s = codegen.parse_snippet('// @type X\n// @in float t = 0\n// @uniform t = absTime.seconds\n'
		                          '// @menu dims 3d 2d\nvoid matx_X() {}')
		self.assertEqual((s['uniforms'], s['driven']), (['t'], {'t': 'absTime.seconds'}))
		self.assertEqual(s['menus'], [('dims', ['3d', '2d'])])   # an item may start with a digit
		s = codegen.parse_snippet('// @type X\n// @in vec3 axis = 0 0 1 [-1 1]\n// @in float a [0 10]\n'
		                          '// @in vec3 v = uv\nvoid matx_X() {}')
		self.assertEqual(s['ins'], [('vec3', 'axis', [0.0, 0.0, 1.0]), ('float', 'a', None), ('vec3', 'v', 'uv')])
		self.assertEqual(s['ranges'], {'axis': (-1.0, 1.0), 'a': (0.0, 10.0)})   # slider range of the parameter
		with self.assertRaisesRegex(codegen.MatxError, 'range'):
			codegen.parse_snippet('// @type X\n// @in float a = 0 [lo hi]\nvoid matx_X() {}')
		with self.assertRaisesRegex(codegen.MatxError, 'neither'):
			codegen.parse_snippet('// @type X\n// @in vec3 v = bogus\nvoid matx_X() {}')
		for bad in ('// @differentiate', '// @differentiate h by', '// @differentiate h\n// @differentiate h',
		            '// @differentiate nope', '// @differentiate h by v', '// @differentiate h if m',
		            '// @differentiate h if m x', '// @differentiate c'):
			with self.assertRaisesRegex(codegen.MatxError, '@differentiate'):
				codegen.parse_snippet('// @type X\n// @menu m a b\n// @in float h\n// @in vec3 v\n'
				                      '// @in closure c\n%s\nvoid matx_X() {}' % bad)

	def _bump_graph(self, quality='high', height=None, width=None):
		"""TexCoord -> Noise Texture (scale from a Value) -> Bump.height."""
		nodes = {'n_uv': {'type': 'TexCoord', 'inputs': {}},
		         'n_k': {'type': 'Value', 'inputs': {'value': 4.0}},
		         'n_noise': {'type': 'NoiseTexture', 'inputs': {'vector': ['n_uv', 'uv'],
		                                                        'scale': ['n_k', 'value_out']}},
		         'n_b': {'type': 'Bump', 'inputs': {'height': height or ['n_noise', 'fac']},
		                 'menus': {'quality': quality}}}
		if width is not None:
			nodes['n_b']['inputs']['filter_width'] = width
		return {'version': 1, 'nodes': nodes, 'output': ['n_b', 'result']}

	def test_bump_low_quality_differentiates_the_height(self):
		self.assertEqual(SNIPS['Bump']['differentiate'], {'height': ('filter_width', 'quality', ['high'])})
		p = codegen.generate(self._bump_graph('low'), SNIPS, LIB)['pixel']
		self.assertIn('MATX_BUMP_QUALITY_LOW, 1.0, 1.0, 0.1, n_noise_fac, n_noise_fac, n_noise_fac, '
		              'iVert.worldSpaceNorm, n_b_result);', p)
		self.assertNotIn('matxAtPixel', p)
		self.assertNotIn('matxV', p)
		self.assertEqual(p.count('matx_NoiseTexture('), 2)   # definition and one call

	def test_bump_high_quality_repeats_the_height_graph(self):
		p = codegen.generate(self._bump_graph(), SNIPS, LIB)['pixel']
		self.assertIn('MATX_BUMP_QUALITY_HIGH, 1.0, 1.0, 0.1, n_noise_fac, n_noise_fac_dx0, n_noise_fac_dy0, '
		              'matxV.worldSpaceNorm, n_b_result);', p)
		self.assertEqual(p.count('matx_NoiseTexture('), 4)   # at this pixel, right of it and above it
		self.assertEqual(p.count('matx_Value('), 2)          # does not depend on the pixel: not repeated
		self.assertIn('n_uv_uv_dx0, 0.0, n_k_value_out, ', p)   # the repeat reads the Value at this pixel
		main = p[p.index('void main()'):]
		for line in ('matxAtPixel(vec2(0.0));', 'matxAtPixel(vec2(0.1, 0.0));', 'matxAtPixel(vec2(0.0, 0.1));'):
			self.assertIn(line, main)
		self.assertLess(main.index('vec2(0.0, 0.1)'), main.index('matx_Bump('))
		self.assertLess(main.rindex('matxAtPixel(vec2(0.0));'), main.index('matx_Bump('))
		# every read of the pixel goes through matxV, except the struct's own update and the fog
		self.assertIn('matxV.uv = iVert.uv + d.x * dFdx(iVert.uv) + d.y * dFdy(iVert.uv);', p)
		self.assertIn('matxV.cameraIndex = iVert.cameraIndex;', p)
		self.assertIn('matxFragCoord.xy', p)
		self.assertNotIn('gl_FragCoord.xy', p)
		self.assertIn('TDFog(finalColor, iVert.worldSpacePos.xyz, iVert.cameraIndex)', p)
		update = p[p.index('void matxAtPixel'):]
		update = update[:update.index('}') + 1]
		self.assertEqual(re.findall(r'iVert\.\w+', p.replace(update, '')),
		                 ['iVert.worldSpacePos', 'iVert.cameraIndex'])   # the fog's

	def test_bump_high_quality_without_a_varying_height(self):
		for height in (0.5, ['n_k', 'value_out']):   # constant height: no slope, nothing repeated
			p = codegen.generate(self._bump_graph(height=height), SNIPS, LIB)['pixel']
			self.assertNotIn('matxAtPixel', p)
		p = codegen.generate(self._bump_graph(width=['n_k', 'value_out']), SNIPS, LIB)['pixel']
		self.assertIn('matxAtPixel(vec2(n_k_value_out, 0.0));', p)   # a wired filter width


class Library(unittest.TestCase):
	"""generate_library(): the materials of a path tracer."""

	def _single(self, node_type, out, **node):
		return {'version': 1, 'nodes': {'n1': dict({'type': node_type, 'inputs': {}}, **node)}, 'output': ['n1', out]}

	def test_target_branches(self):
		text = 'a\n#ifdef MATX_TRACE\nt\n#if X\ntx\n#else\nty\n#endif\n#else\nr\n#endif\n#ifndef MATX_TRACE\nr2\n#endif\nb\n'
		self.assertEqual(codegen.for_target(text, True), 'a\nt\n#if X\ntx\n#else\nty\n#endif\nb\n')
		self.assertEqual(codegen.for_target(text, False), 'a\nr\nr2\nb\n')
		for bad in ('#ifdef MATX_TRACE\n', '#endif // MATX_TRACE\n', '#ifdef MATX_TRACE\n#elif X\n#endif\n'):
			with self.assertRaises(codegen.MatxError):
				codegen.for_target(bad, True)

	def test_every_snippet_generates(self):
		"""Each node type alone, through every output: nothing of the raster stages is left, and the
		GLSL MAT never sees the path tracer's branches."""
		for t, sn in SNIPS.items():
			for (_, out) in sn['outs']:
				g = self._single(t, out, samplers={name: '/top' for (_, name) in sn['samplers']})
				self.assertNotRegex(codegen.generate(g, SNIPS, LIB)['pixel'], r'MATX_TRACE|matxIncoming|matxHit')
				code = codegen.generate_library([g], SNIPS, LIB)['library']
				code = re.sub(r'//[^\n]*', '', code)
				self.assertNotRegex(code, codegen.RASTER_ONLY)
				self.assertNotIn('MATX_TRACE', code)
				self.assertNotIn('radiance', code)
				self.assertNotIn('uniform ', code)   # a GLSL POP declares them itself
				self.assertIn('matx_%s(' % t, code)

	def test_materials_share_functions_not_variables(self):
		r = codegen.generate_library([example(), example(), self._single('Value', 'value_out')], SNIPS, LIB)
		code = r['library']
		self.assertEqual(code.count('void matx_NoiseTexture('), 1)
		self.assertEqual(code.count('const int MATX_NOISETEXTURE_TYPE_FBM ='), 1)
		self.assertIn('const int MATX_NUM_MATERIALS = 3;', code)
		for i in range(3):
			self.assertIn('case %d: s = matx_material_%d(); break;' % (i, i), code)
		self.assertIn('return m0_n_bsdf_bsdf;', code)
		self.assertIn('return m1_n_bsdf_bsdf;', code)
		self.assertIn('(vec4(vec3(m2_n1_value_out), 1.0)).rgb, 0.0,', code)   # a value is shaded as emission
		self.assertEqual(r['attribs'], [['Tex', 'vec3']])
		self.assertIn('case', codegen.generate_library([example()], SNIPS, LIB)['library'])
		self.assertIn('MATX_NUM_MATERIALS = 0;', codegen.generate_library([], SNIPS, LIB)['library'])

	def test_bump_always_repeats_the_height_graph(self):
		for quality in ('low', 'high'):
			g = {'version': 1, 'output': ['b', 'result'], 'nodes': {
				'g': {'type': 'Geometry', 'inputs': {}},
				'n': {'type': 'NoiseTexture', 'inputs': {'vector': ['g', 'object_position']}},
				'b': {'type': 'Bump', 'menus': {'quality': quality}, 'inputs': {'height': ['n', 'fac'], 'filter_width': 0.25}}}}
			code = codegen.generate_library([g], SNIPS, LIB)['library']
			self.assertIn('matxAtPixel(vec2(0.25, 0.0));', code)
			self.assertIn('m0_n_fac, m0_n_fac_dx0, m0_n_fac_dy0,', code)

	def test_uniforms_and_samplers_are_per_material(self):
		value = self._single('Value', 'value_out', uniforms={'value': ['/a', 'Value']})
		color = self._single('RGB', 'color_out', uniforms={'color': ['/b', 'Color']})
		image = self._single('Sampler', 'color', samplers={'image': '/top'})
		r = codegen.generate_library([value, value, color, image], SNIPS, LIB)
		self.assertEqual(r['uniforms'], [['uMatx_m0_n1_value', '/a', 'Value', 'vector', 'float'],
		                                 ['uMatx_m1_n1_value', '/a', 'Value', 'vector', 'float'],
		                                 ['uMatx_m2_n1_color', '/b', 'Color', 'color', 'vec4']])
		self.assertEqual(r['samplers'], [['sMatx_m3_n1_image', '/top']])

	def test_named_attributes_are_members(self):
		def attribute(ty):
			return self._single('Attribute', 'color', attribs={'attribute': ['Heat', ty]})
		r = codegen.generate_library([attribute('float'), example()], SNIPS, LIB)
		self.assertEqual(r['members'], [['attr_Heat', 'float']])
		self.assertEqual(r['attribs'], [['Heat', 'float'], ['Tex', 'vec3']])
		self.assertIn('#define MATX_HAS_attr_Heat\n', r['library'])
		self.assertIn('\tv.attr_Heat = float(0.0);\n', r['library'])
		with self.assertRaisesRegex(codegen.MatxError, 'material 1: attribute Heat is read as vec3'):
			codegen.generate_library([attribute('float'), attribute('vec3')], SNIPS, LIB)

	def test_errors_name_the_material(self):
		for bad, message in (({'version': 1, 'nodes': {}, 'output': None, 'error': 'boom'}, 'boom'),
		                     ({'version': 1, 'nodes': {}, 'output': None}, 'no output'),
		                     (self._single('Bogus', 'x'), 'no snippet for node type')):
			with self.assertRaisesRegex(codegen.MatxError, 'material 1: .*' + message):
				codegen.generate_library([example(), bad], SNIPS, LIB)

	def test_raster_only_snippet_is_refused(self):
		lit = codegen.parse_snippet('// @type Lit\n// @out closure s\nvoid matx_Lit(out MatxClosure s) { s.radiance = vec3(1.0); }')
		with self.assertRaisesRegex(codegen.MatxError, 'Lit has no path tracer version'):
			codegen.generate_library([self._single('Lit', 's')], dict(SNIPS, Lit=lit), LIB)
		snip = codegen.parse_snippet('// @type Slope\n// @in float x = 0.0\n// @out float s\n'
		                             'void matx_Slope(float x, out float s) { s = dFdx(x); }')
		with self.assertRaisesRegex(codegen.MatxError, 'Slope uses dFdx'):
			codegen.generate_library([self._single('Slope', 's')], dict(SNIPS, Slope=snip), LIB)

	def test_instance_data_comes_from_the_host(self):
		r = codegen.generate_library([self._single('InstanceInfo', 'random')], SNIPS, LIB)
		self.assertIn('matxInstance.index', r['library'])
		self.assertNotIn('int instanceIndex;', r['library'])   # not something a triangle's corners have
		g = codegen.generate(self._single('InstanceInfo', 'random'), SNIPS, LIB)
		self.assertIn('oVert.instanceIndex = TDInstanceID();', g['vertex'])
		self.assertIn('flat int instanceIndex;', g['pixel'])

	def test_raster_sampler_is_not_bound_in_the_library(self):
		node = self._single('AmbientOcclusion', 'ao', samplers={'depth': '/depth'})
		self.assertEqual(codegen.generate(node, SNIPS, LIB)['samplers'], [['sMatx_n1_depth', '/depth']])
		r = codegen.generate_library([self._single('AmbientOcclusion', 'ao')], SNIPS, LIB)   # no TOP needed
		self.assertEqual(r['samplers'], [])
		self.assertNotIn('sampler2D', re.sub(r'//[^\n]*', '', r['library']))

	@staticmethod
	def _function(library, name):
		"""The body of a function of the library."""
		m = re.search(r'\w+ %s\([^)]*\)\n\{\n(.*?)\n\}\n' % name, library, re.S)
		return m.group(1) if m else None

	def test_see_through(self):
		def through(nodes, out=('s', 'bsdf')):
			library = codegen.generate_library([{'nodes': nodes, 'output': list(out)}], SNIPS, LIB)['library']
			m = re.search(r'case 0: return (.*);', self._function(library, 'matxSeeThrough'))
			condition = m.group(1) if m else 'false'
			self.assertIn('return %s;' % condition, self._function(library, 'matxAnySeeThrough'))
			self.assertEqual('matx_alpha_0()' in self._function(library, 'matxAlpha'), condition != 'false')
			return condition
		pbr = {'type': 'PBR', 'inputs': {}}
		self.assertEqual(through({'s': pbr}), 'false')
		self.assertEqual(through({'s': dict(pbr, inputs={'alpha': 0.5})}), 'true')
		self.assertEqual(through({'s': dict(pbr, uniforms={'alpha': ['/pbr', 'Alpha']})}), 'uMatx_m0_s_alpha < 1.0')
		noise = {'type': 'NoiseTexture', 'inputs': {}}
		self.assertEqual(through({'n': noise, 's': dict(pbr, inputs={'alpha': ['n', 'fac']})}), 'true')
		self.assertEqual(through({'s': {'type': 'TransparentBSDF', 'inputs': {}}}), 'true')
		mix = {'type': 'MixShader', 'inputs': {'shader_a': ['a', 'bsdf']}}
		self.assertEqual(through({'a': pbr, 'm': mix}, ('m', 'shader')), 'true')   # with nothing
		both = dict(mix, inputs={'shader_a': ['a', 'bsdf'], 'shader_b': ['a', 'bsdf']})
		self.assertEqual(through({'a': pbr, 'm': both}, ('m', 'shader')), 'false')
		self.assertEqual(through({'n': noise}, ('n', 'fac')), 'false')

	def test_alpha_and_emission_run_only_their_part_of_the_graph(self):
		nodes = {'color': {'type': 'NoiseTexture', 'inputs': {}}, 'cut': {'type': 'VoronoiTexture', 'inputs': {}},
		         'glow': {'type': 'MagicTexture', 'inputs': {}},
		         's': {'type': 'PBR', 'inputs': {'base_color': ['color', 'color'], 'alpha': ['cut', 'distance'],
		                                         'emission': ['glow', 'color']}}}
		library = codegen.generate_library([{'nodes': nodes, 'output': ['s', 'bsdf']}], SNIPS, LIB)['library']
		runs = {part: [t for t in ('NoiseTexture', 'VoronoiTexture', 'MagicTexture')
		               if 'matx_%s(' % t in self._function(library, 'matx_%s_0' % part)] for part in ('material', 'alpha', 'emission')}
		self.assertEqual(runs, {'material': ['NoiseTexture', 'VoronoiTexture', 'MagicTexture'],
		                        'alpha': ['VoronoiTexture'], 'emission': ['MagicTexture']})

	def test_emission_that_needs_rays_is_no_light(self):
		ao = {'ao': {'type': 'AmbientOcclusion', 'inputs': {}},
		      's': {'type': 'EmissionShader', 'inputs': {'emissionColor': ['ao', 'ao']}}}
		for nodes, noisy in ((ao, True), ({'s': {'type': 'ToonBSDF', 'inputs': {}}}, True),
		                     ({'s': {'type': 'EmissionShader', 'inputs': {}}}, False)):
			library = codegen.generate_library([{'nodes': nodes, 'output': ['s', 'bsdf']}], SNIPS, LIB)['library']
			self.assertEqual('case 0' in self._function(library, 'matxNoisy'), noisy)
			self.assertEqual('case 0' in self._function(library, 'matxEmission'), not noisy)


class Custom(unittest.TestCase):
	"""Nodes that bring their own code (Custom GLSL)."""

	CODE = ('// @type CustomGLSL\n// @menu mode one two\n// @in float x = 0.5\n// @out float y\n'
	        '#define SCALE 2.0\nconst float BIAS = 0.1;\nstruct Pair { float a; float b; };\n'
	        'float helper(float v) { return v * SCALE; }\n'
	        'void matx_CustomGLSL(int mode, float x, out float y) { Pair helped = Pair(x, BIAS); float inner = helped.a;\n'
	        'y = mode == MATX_CUSTOMGLSL_MODE_TWO ? helper(inner) : helped.b; }\n')

	def _graph(self, *codes):
		nodes = {}
		for i, code in enumerate(codes):
			nodes['n%d' % i] = {'type': 'CustomGLSL', 'code': code, 'inputs': {'x': ['n%d' % (i - 1), 'y']} if i else {}}
		return {'version': 1, 'nodes': nodes, 'output': ['n%d' % (len(codes) - 1), 'y']}

	def test_two_codes_with_the_same_names(self):
		other = self.CODE.replace('v * SCALE', 'v + SCALE')
		for generate in (lambda g: codegen.generate(g, SNIPS, LIB)['pixel'],
		                 lambda g: codegen.generate_library([g], SNIPS, LIB)['library'],
		                 lambda g: codegen.generate_bake(g, SNIPS, LIB)['pixel']):
			p = generate(self._graph(self.CODE, other))
			self.assertEqual(len(set(re.findall(r'void (matx_CustomGLSL_\w+)\(', p))), 2)
			for name in (r'float (helper_\w+)\(', r'#define (SCALE_\w+) ', r'const float (BIAS_\w+) =', r'struct (Pair_\w+) '):
				self.assertEqual(len(set(re.findall(name, p))), 2, name)
			self.assertNotRegex(p, r'\b(helper|SCALE|BIAS|Pair)\b')
			self.assertIn('float inner = helped.a;', p)   # what is inside a function keeps its name

	def test_same_code_twice_is_one_function(self):
		p = codegen.generate(self._graph(self.CODE, self.CODE), SNIPS, LIB)['pixel']
		self.assertEqual(len(re.findall(r'void matx_CustomGLSL_\w+\(', p)), 1)

	def test_library_snippet_is_untouched(self):
		before = SNIPS['CustomGLSL']['body']
		codegen.generate(self._graph(self.CODE), SNIPS, LIB)
		self.assertEqual(SNIPS['CustomGLSL']['body'], before)

	def test_bad_header_is_an_error(self):
		with self.assertRaises(codegen.MatxError):
			codegen.generate(self._graph('// @type CustomGLSL\n// @in flot x\n'), SNIPS, LIB)

	def test_node_code_travels_with_the_graph(self):
		for resolve in (lambda g: matx.edit_graph(g), lambda g: matx.baked_graph(g, lambda *a: 0.0)):
			g = resolve(self._graph(self.CODE))
			self.assertEqual([n['code'] for n in g['nodes'].values()], [self.CODE])


class Bake(unittest.TestCase):
	"""generate_bake(): any node output as an image."""

	def test_every_snippet_generates(self):
		for t, sn in SNIPS.items():
			for (_, out) in sn['outs']:
				g = {'version': 1, 'output': ['n1', out], 'nodes': {
					'n1': {'type': t, 'inputs': {}, 'samplers': {name: '/top' for (_, name) in sn['samplers']}}}}
				r = codegen.generate_bake(g, SNIPS, LIB, normal_map=out in ('result', 'normal'))
				p = re.sub(r'//[^\n]*', '', r['pixel'])
				self.assertNotIn('MATX_TRACE', p)
				self.assertNotIn('radiance', p)
				self.assertIn('matx_%s(' % t, p)
				for member in set(re.findall(r'\biVert\.(\w+)', p)):   # everything read is passed down
					self.assertIn('oVert.%s =' % member, r['vertex'], t)
				for uniform, _ in r['samplers']:
					self.assertRegex(p, r'uniform sampler2D(Array)? %s;' % uniform)

	def test_normal_map(self):
		def main(node_type, out, **kw):
			g = {'version': 1, 'nodes': {'n1': {'type': node_type, 'inputs': {}}}, 'output': ['n1', out]}
			p = codegen.generate_bake(g, SNIPS, LIB, **kw)['pixel']
			return p[p.index('void main()'):]
		self.assertNotIn('TDCreateTBNMatrix', main('Bump', 'result'))
		self.assertIn('vec3 normal = s.emission;', main('Bump', 'result', normal_map=True))
		self.assertIn('vec3 normal = s.normal;', main('PBR', 'bsdf', normal_map=True))

	def test_nothing_is_random(self):
		self.assertNotIn('matxRandom() *', codegen.generate_bake(example(), SNIPS, LIB)['pixel'])


class Graph(unittest.TestCase):
	SPEC = {'type': 'MixColor', 'inputs': {'fac': 'float', 'a': 'vec3', 'b': 'vec3'},
	        'outputs': {'result': 'vec3'}}

	def test_make_node_links_and_literals(self):
		up = matx.make_node({'type': 'RGB', 'inputs': {'color': 'vec3'}, 'outputs': {'color_out': 'vec3'}},
		                    'n1', {'color': [1, 0, 0]}, {})
		g = matx.make_node(self.SPEC, 'n2', {'fac': 0.3, 'a': [0, 0, 0]}, {'b': up})
		self.assertEqual(g['nodes']['n2']['inputs'],
		                 {'fac': 0.3, 'a': [0, 0, 0], 'b': ['n1', 'color_out']})
		self.assertEqual(g['output'], ['n2', 'result'])
		self.assertIn('n1', g['nodes'])

	def test_merge_conflict(self):
		a = {'version': 1, 'nodes': {'n1': {'type': 'A'}}}
		b = {'version': 1, 'nodes': {'n1': {'type': 'B'}}}
		with self.assertRaises(matx.MatxError):
			matx.merge_graphs([a, b])

	def test_diamond_merge_ok(self):
		root = matx.make_node({'type': 'Value', 'inputs': {}, 'outputs': {'value_out': 'float'}}, 'n0', {}, {})
		spec = {'type': 'Math', 'inputs': {'x': 'float'}, 'outputs': {'r': 'float'}}
		l = matx.make_node(spec, 'nl', {}, {'x': root})
		r = matx.make_node(spec, 'nr', {}, {'x': root})
		spec2 = {'type': 'Math2', 'inputs': {'x': 'float', 'y': 'float'}, 'outputs': {'r': 'float'}}
		g = matx.make_node(spec2, 'nm', {}, {'x': l, 'y': r})
		self.assertEqual(set(g['nodes']), {'n0', 'nl', 'nr', 'nm'})

	def test_renumbered_graph_does_not_depend_on_the_ids(self):
		"""Operator ids change when a project is opened or a COMP copied; the shader must not."""
		def material(*ids):
			tex, val, noise, bump, pbr = ('n%d' % i for i in ids)
			return {'version': 1, 'output': [pbr, 'bsdf'], 'nodes': {
				tex: {'type': 'Sampler', 'inputs': {}, 'samplers': {'image': '/top'}},
				val: {'type': 'Value', 'inputs': {}, 'uniforms': {'value': ['/Value1', 'Value']}},
				noise: {'type': 'NoiseTexture', 'inputs': {'scale': [val, 'value_out']}},
				bump: {'type': 'Bump', 'inputs': {'height': [noise, 'fac'], 'strength': [val, 'value_out']},
				       'menus': {'quality': 'high'}},
				pbr: {'type': 'PBR', 'inputs': {'normal': [bump, 'result'], 'base_color': [tex, 'color'],
				                                'emission': [0.1, 0.2, 0.3]}}}}
		first, second = (codegen.generate(matx.renumber_graph(matx.parse_graph(matx.dump_graph(g))), SNIPS, LIB)
		                 for g in (material(45801, 9466, 12, 7, 300), material(2, 9522, 9468, 9999, 10001)))
		self.assertEqual(first, second)
		self.assertEqual(len(first['samplers'] + first['uniforms']), 2)
		self.assertNotEqual(codegen.generate(material(1, 2, 3, 4, 5), SNIPS, LIB)['uniforms'],
		                    codegen.generate(material(6, 7, 8, 9, 10), SNIPS, LIB)['uniforms'])

	def test_renumbering_keeps_the_graph_and_its_errors(self):
		g = example()
		r = matx.renumber_graph(g)
		self.assertEqual(g, example())   # the input is not modified
		self.assertEqual(sorted(n['type'] for n in r['nodes'].values()), sorted(n['type'] for n in g['nodes'].values()))
		self.assertEqual(r['nodes'][r['output'][0]]['type'], 'PBR')
		for bad in ({'version': 1, 'nodes': {}, 'output': None, 'error': 'x'}, matx.empty_graph()):
			self.assertEqual(matx.renumber_graph(bad), bad)
		g['nodes']['n_mix']['inputs']['a'] = ['n_gone', 'x']
		with self.assertRaisesRegex(codegen.MatxError, 'missing node'):
			codegen.generate(matx.renumber_graph(g), SNIPS, LIB)
		g['nodes']['n_mix']['inputs']['a'] = ['n_bsdf', 'bsdf']
		with self.assertRaisesRegex(codegen.MatxError, 'cycle'):
			codegen.generate(matx.renumber_graph(g), SNIPS, LIB)

	def _node_graph(self):
		"""What the node COMPs send: references to parameters. Two nodes are named Noise__1."""
		def pars(path, **names):
			return {socket: [path, par] for socket, par in names.items()}
		return {'version': 1, 'output': ['n3', 'bsdf'], 'nodes': {
			'n1': {'type': 'NoiseTexture', 'inputs': {}, 'pars': pars('/a/Noise__1', vector='Vector', scale='Scale')},
			'n2': {'type': 'NoiseTexture', 'inputs': {}, 'pars': pars('/b/Noise__1', vector='Vector', scale='Scale')},
			'n5': {'type': 'Geometry', 'inputs': {}},
			'n4': {'type': 'Value', 'inputs': {}, 'uniforms': pars('/a/Value1', value='Value')},
			'n3': {'type': 'PBR', 'inputs': {'metallic': ['n1', 'fac'], 'roughness': ['n2', 'fac'], 'alpha': ['n4', 'value_out'],
			                                 'normal': ['n5', 'normal']},
			       'pars': pars('/a/PBR1', base_color='Basecolor')}}}

	def test_edit_graph_binds_every_value(self):
		g = self._node_graph()
		r = matx.edit_graph(g)
		self.assertEqual(g, self._node_graph())   # the input is not modified
		self.assertEqual(sorted(r['nodes']), ['n5', 'n_Noise_1', 'n_Noise_1_2', 'n_PBR1', 'n_Value1'])
		self.assertEqual(r['output'], ['n_PBR1', 'bsdf'])
		for out in (codegen.generate(r, SNIPS, LIB), codegen.generate_library([r], SNIPS, LIB)):
			self.assertEqual({tuple(u[1:4]) for u in out['uniforms']}, {
				('/a/Noise__1', 'Vector', 'vector'), ('/a/Noise__1', 'Scale', 'vector'),
				('/b/Noise__1', 'Vector', 'vector'), ('/b/Noise__1', 'Scale', 'vector'),
				('/a/Value1', 'Value', 'vector'), ('/a/PBR1', 'Basecolor', 'color')})
			self.assertFalse([u[0] for u in out['uniforms'] if '__' in u[0]])   # reserved in GLSL
		# a node added to the graph leaves the other uniforms' names alone
		bigger = dict(g, output=['n0', 'shader'], nodes=dict(g['nodes'], n0={'type': 'MixShader', 'pars': {'fac': ['/a/Mix', 'Fac']},
		                                                                     'inputs': {'shader_a': ['n3', 'bsdf']}}))
		before = {tuple(u) for u in codegen.generate(r, SNIPS, LIB)['uniforms']}
		after = {tuple(u) for u in codegen.generate(matx.edit_graph(bigger), SNIPS, LIB)['uniforms']}
		self.assertTrue(before < after)

	def test_baked_graph_compiles_the_values_in(self):
		values = {'Vector': [1.0, 2.0, 3.0], 'Scale': 7.25, 'Basecolor': [0.1, 0.2, 0.3]}
		g = self._node_graph()
		r = matx.baked_graph(g, lambda path, par: values[par])
		self.assertEqual(g, self._node_graph())
		for out in (codegen.generate(r, SNIPS, LIB), codegen.generate_library([r], SNIPS, LIB)):
			code = out.get('pixel') or out['library']
			self.assertIn('vec3(1.0, 2.0, 3.0), 0.0, 7.25,', code)
			self.assertIn('vec3(0.1, 0.2, 0.3)', code)
			self.assertEqual([u[1:3] for u in out['uniforms']], [['/a/Value1', 'Value']])   # As Uniform stays one

	def test_a_graph_with_references_is_not_generated_as_is(self):
		with self.assertRaisesRegex(codegen.MatxError, 'is in a parameter'):
			codegen.generate(self._node_graph(), SNIPS, LIB)
		bad = {'version': 1, 'nodes': {}, 'output': None, 'error': 'x'}
		self.assertEqual(matx.edit_graph(bad), bad)
		self.assertEqual(matx.baked_graph(bad, None), bad)

	def test_parameters_recorded_on_node(self):
		up = matx.make_node(matx.spec_from_snippet(SNIPS['Value']), 'n0', {}, {}, pars={'value': ['/V', 'Value']})
		self.assertEqual(up['nodes']['n0'], {'type': 'Value', 'inputs': {}, 'pars': {'value': ['/V', 'Value']}})
		g = matx.make_node(self.SPEC, 'n1', {}, {'a': up}, pars={'a': ['/N', 'A'], 'b': ['/N', 'B']})
		self.assertEqual(g['nodes']['n1']['inputs'], {'a': ['n0', 'value_out']})   # a wire wins
		self.assertEqual(g['nodes']['n1']['pars'], {'b': ['/N', 'B']})

	def test_geometry_default_beats_leftover_parameter(self):
		# the library's Noise kept a Vector parameter from before its vector defaulted to uv
		spec = matx.spec_from_snippet(SNIPS['NoiseTexture'])
		self.assertEqual(spec['geometry'], ['vector'])

		class Par:
			tupletName, vecIndex = None, 0
			def __init__(self, name):
				self.name = name

		class Comp:
			id, path, par = 7, '/Noise', dict.fromkeys(['Asuniform', 'Dimensions', 'Type', 'Normalize'])
			def pars(self, pattern):
				return [Par(pattern[:-1])]   # one of every name
			def op(self, name):
				return None

		class Script:
			def parent(self):
				return Comp()
			def clear(self):
				pass

		script = Script()
		matx.build_node(script, spec, 'color')
		pars = matx.parse_graph(script.text)['nodes']['n7']['pars']
		self.assertNotIn('vector', pars)
		self.assertEqual(pars['scale'], ['/Noise', 'Scale'])

	def test_samplers_recorded_on_node(self):
		spec = matx.spec_from_snippet(SNIPS['Sampler'])
		self.assertEqual(spec['samplers'], {'image': 'sampler2D'})
		g = matx.make_node(spec, 'n1', {}, {}, samplers={'image': '/a/b', 'other': '/x'})
		self.assertEqual(g['nodes']['n1']['samplers'], {'image': '/a/b'})
		g = matx.make_node(spec, 'n1', {}, {}, samplers={'image': None})
		self.assertEqual(g['nodes']['n1']['samplers'], {})
		g = matx.make_node(self.SPEC, 'n2', {}, {})
		self.assertNotIn('samplers', g['nodes']['n2'])

	def test_uniform_replaces_literal_not_link(self):
		spec = matx.spec_from_snippet(SNIPS['Value'])
		self.assertEqual(spec['uniforms'], ['value'])
		g = matx.make_node(spec, 'n1', {'value': 0.3}, {}, uniforms={'value': ['/a/Value1', 'Value']})
		self.assertEqual(g['nodes']['n1'], {'type': 'Value', 'inputs': {},
		                                    'uniforms': {'value': ['/a/Value1', 'Value']}})
		up = matx.make_node(spec, 'n0', {'value': 1.0}, {})
		g = matx.make_node(spec, 'n1', {}, {'value': up}, uniforms={'value': ['/a/Value1', 'Value']})
		self.assertEqual(g['nodes']['n1']['inputs'], {'value': ['n0', 'value_out']})
		self.assertNotIn('uniforms', g['nodes']['n1'])

	def test_error_propagates_and_roundtrip(self):
		bad = {'version': 1, 'nodes': {}, 'output': None, 'error': 'x'}
		g = matx.make_node(self.SPEC, 'n2', {}, {'a': bad})
		self.assertEqual(g['error'], 'x')
		self.assertEqual(matx.parse_graph(matx.dump_graph(g)), g)
		self.assertNotIn('\n', matx.dump_graph(g))


if __name__ == '__main__':
	unittest.main()
