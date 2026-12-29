import os
import re
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compositing_tests', 'comp_stack')
sys.path.insert(0, ROOT)
import fx_compiler as fx

CATEGORIES = ('layer', 'adjust', 'blur', 'sharpen', 'stylize', 'distort', 'matte')


def read(name):
	with open(os.path.join(ROOT, 'effects', name + '.glsl'), encoding='utf-8') as f:
		return f.read()


LIBRARY = fx.parse_library({c: read(c) for c in CATEGORIES})
COMMON = read('common')


def passes(*effects):
	"""Compiles a stack given as types, or (type, layers, mask)."""
	instances = []
	for i, e in enumerate(effects):
		e = e if isinstance(e, tuple) else (e,)
		instances.append(fx.Instance('fx%d' % i, *e))
	return fx.compile_stack(instances, LIBRARY, COMMON)


class Library(unittest.TestCase):
	def test_every_parameter_is_used_and_documented(self):
		for e in LIBRARY.values():
			self.assertTrue(e.help, e.type)
			for p in e.params:
				self.assertTrue(any(fx.uses(body, p.name) for _, body in e.passes), (e.type, p.name))
				self.assertTrue(p.help, (e.type, p.name))

	def test_color_effects_do_not_read_the_image(self):
		for e in LIBRARY.values():
			if e.kind == 'color':
				self.assertFalse(fx.uses(e.passes[0][1], 'SRC'), e.type)

	def test_blend_modes_match_the_shader(self):
		cases = [int(n) for n in re.findall(r'case (\d+):', COMMON)]
		self.assertEqual(cases, list(range(1, len(fx.BLEND_MODES))))

	def test_bad_definitions_are_refused(self):
		for text in ('//@effect Bad "Bad" color\n\treturn c;',
		             '//@effect a "A" color\n//@par X nothing 0 "X" help\n\treturn c * X;',
		             '//@effect a "A" color\n\tc *= 2.0;',
		             '//@effect a "A" color\n//@pass\n\treturn c;\n//@pass\n\treturn c;',
		             '//@effect a "A" sample\n//@pass\n\treturn c;\n//@pass half\n\treturn c;',
		             '//@effect a "A" color\n//@editor\n\treturn c;',
		             '//@effect a "A" color\n//@editor histogram X\n\treturn c;',
		             '//@effect a "A" sample\n//@editor levels\n\treturn SRC(uv);'):
			with self.assertRaises(fx.LibraryError, msg=text):
				fx.parse_library({'test': text})

	def test_bad_parameters_are_refused_with_their_line(self):
		for par in ('X int 0.5 "X" help', 'X float abc "X" help', 'X toggle on "X" help',
		            'X toggle 2 "X" help', 'X float 0 0..1.2.3 "X" help', 'X color 1,a,1 "X" help',
		            'X color 1,1 "X" help', 'X menu 2 "X" {A|B} help', 'X menu -1 "X" {A|B} help',
		            'Opacity int 0 "X" help', 'Image layer - "X" help', 'Layer float 0 "X" help'):
			with self.assertRaisesRegex(fx.LibraryError, '^test:2: ', msg=par):
				fx.parse_library({'test': '//@effect a "A" color\n//@par %s\n\treturn c;' % par})
		twice = '//@effect a "A" color\n//@par X int 0 "X" help\n//@par X int 0 "X" help\n\treturn c;'
		with self.assertRaisesRegex(fx.LibraryError, '^test:3: '):
			fx.parse_library({'test': twice})


class Editors(unittest.TestCase):
	def read(self, name):
		with open(os.path.join(ROOT, 'ui', 'editor', 'editors', name + '.glsl'), encoding='utf-8') as f:
			return f.read()

	def test_every_editor_compiles_to_a_shader_of_its_effect(self):
		with_editor = [e for e in LIBRARY.values() if e.editor]
		self.assertIn('levels', [e.type for e in with_editor])
		self.assertFalse(LIBRARY['brightness_contrast'].editor)
		for e in with_editor:
			text, uniforms = fx.compile_editor(e, fx.Instance(e.type + '1', e.type), self.read(e.editor),
			                                   COMMON, self.read('shared'))
			self.assertEqual([u[2] for u in uniforms], [p.name for p in e.params], e.type)
			self.assertIn('fx_' + e.type + '(', text)
			self.assertEqual('#define HANDLES' in text, bool(e.handles), e.type)


class Passes(unittest.TestCase):
	def test_nothing_to_render(self):
		self.assertEqual(passes(), [])

	def test_color_effects_share_a_pass(self):
		self.assertEqual(len(passes('levels', 'vignette', 'invert', 'levels')), 1)

	def test_sample_effect_needs_what_is_before_it(self):
		p = passes('levels', 'sharpen', 'invert')
		self.assertEqual([q.effects for q in p], [['fx0'], ['fx1', 'fx2']])

	def test_leading_sample_effect_needs_no_extra_pass(self):
		self.assertEqual(len(passes('sharpen', 'levels')), 1)
		self.assertEqual(len(passes('sharpen', 'sharpen')), 2)

	def test_several_passes_keep_the_original(self):
		p = passes('levels', 'glow', 'vignette')
		self.assertEqual([q.scale for q in p], ['full', 'quarter', 'quarter', 'quarter', 'full'])
		self.assertEqual(p[-1].inputs, ['orig', 'prev'])
		self.assertEqual(p[-1].orig, 0)
		self.assertEqual(p[-1].effects, ['fx1', 'fx2'])

	def test_only_the_used_sources_are_wired(self):
		self.assertEqual(passes('levels')[0].inputs, ['prev'])
		p = passes(('blend_layer', {'Layer': 'in3'}), ('levels', {}, 'in4'), ('vignette', {}, 'self'))
		self.assertEqual(p[0].inputs, ['prev', 'in3', 'in4'])

	def test_the_same_effect_twice_has_one_function(self):
		text = passes('levels', 'levels')[0].text
		self.assertEqual(text.count('vec4 fx_levels('), 1)
		self.assertIn('uniform float u_fx0_Gamma;', text)
		self.assertIn('uniform float u_fx1_Gamma;', text)

	def test_no_reserved_names(self):
		p = fx.compile_stack([fx.Instance('my__blur_', 'levels')], LIBRARY, '')
		for name, *_ in p[0].uniforms:
			self.assertNotIn('__', name)

	def test_unknown_effect(self):
		with self.assertRaises(fx.LibraryError):
			passes('nothing')


if __name__ == '__main__':
	unittest.main()
