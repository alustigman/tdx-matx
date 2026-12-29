"""Renders the effects of the compositing stack and checks the pixels.

Needs an OpenGL 4.6 GPU and the moderngl package, which the project itself does not use:

	pip install moderngl
	python -m unittest tests.test_fx_pixels

Without them the tests are skipped. FX_ROOT points them at another copy of comp_stack.
"""
import os
import sys
import unittest

import numpy as np

ROOT = os.environ.get('FX_ROOT') or os.path.join(
	os.path.dirname(os.path.abspath(__file__)), '..', 'compositing_tests', 'comp_stack')
sys.path.insert(0, ROOT)
import fx_compiler as fx

try:
	import moderngl
	GPU = moderngl.create_standalone_context(require=460)
	WHY = ''
except Exception as e:
	GPU, WHY = None, 'cannot render: %s' % e

CATEGORIES = ('layer', 'adjust', 'blur', 'sharpen', 'stylize', 'distort', 'matte')
SCALES = {'full': 1, 'half': 2, 'quarter': 4, 'eighth': 8}
W, H = 96, 64
VERTEX = '''#version 460
out vec3 vUV;
void main() {
	vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
	vUV = vec3(p, 0.0);
	gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}'''
# What TouchDesigner puts in front of a pixel shader, as far as the effects use it
HEADER = '''#version 460
#define TD_NUM_2D_INPUTS %d
struct TDTexInfo { vec4 res; vec4 depth; };
in vec3 vUV;
uniform sampler2D sTD2DInputs[%d];
uniform TDTexInfo uTD2DInfos[%d];
vec4 TDOutputSwizzle(vec4 c) { return c; }
'''


def read(name):
	with open(os.path.join(ROOT, 'effects', name + '.glsl'), encoding='utf-8') as f:
		return f.read()


LIBRARY = fx.parse_library({c: read(c) for c in CATEGORIES})
COMMON = read('common')


def texture(pixels):
	pixels = np.ascontiguousarray(pixels, 'f4')
	return _setup(GPU.texture((pixels.shape[1], pixels.shape[0]), 4, pixels.tobytes(), dtype='f4'))


def _setup(t):
	t.repeat_x = t.repeat_y = False
	t.filter = moderngl.LINEAR, moderngl.LINEAR
	return t


def draw(data, inputs, size, values):
	n = len(inputs)
	program = GPU.program(vertex_shader=VERTEX, fragment_shader=HEADER % (n, n, n) + data.text)
	target = _setup(GPU.texture(size, 4, dtype='f4'))
	GPU.framebuffer([target]).use()
	GPU.disable(moderngl.BLEND)
	for i, t in enumerate(inputs):
		t.use(i)
		if 'uTD2DInfos[%d].res' % i in program:
			program['uTD2DInfos[%d].res' % i].value = 1 / t.width, 1 / t.height, t.width, t.height
	for name in ('sTD2DInputs', 'sTD2DInputs[0]'):
		if name in program:
			program[name].value = list(range(n)) if n > 1 else 0
			break
	for name, instance, par, _ in data.uniforms:
		if name in program:
			program[name].value = values[instance][par]
	GPU.vertex_array(program, []).render(moderngl.TRIANGLES, 3)
	return target


def render(image, *stack, mask='', layer=None):
	"""Premultiplied pixels of `image` after the effects, given as types or (type, {parameter: value}).
	`layer` is input 2. `mask` is the mask of the first effect."""
	instances, values = [], {}
	for i, entry in enumerate(stack):
		effect, pars = entry if isinstance(entry, tuple) else (entry, {})
		name = 'fx%d' % i
		instances.append(fx.Instance(name, effect, {}, mask if i == 0 else ''))
		values[name] = {p.name: p.default or 0 for p in LIBRARY[effect].params if p.type != 'layer'}
		values[name].update({'Opacity': 1.0, 'Blend': 0, 'Maskchannel': 0, 'Maskinvert': 0}, **pars)
	first, done = texture(image), []
	sources = {} if layer is None else {'in2': texture(layer)}
	for data in fx.compile_stack(instances, LIBRARY, COMMON):
		images = {'prev': done[-1] if done else first, 'orig': done[data.orig] if data.orig >= 0 else first}
		inputs = [images.get(s) or sources[s] for s in data.inputs]
		k = SCALES[data.scale]
		done.append(draw(data, inputs, (inputs[0].width // k, inputs[0].height // k), values))
	last = done[-1]
	return np.frombuffer(last.read(), 'f4').reshape(last.height, last.width, 4)


def flat(r, g, b, a=1.0):
	"""An image of one colour, given straight."""
	return np.tile(np.array([r * a, g * a, b * a, a], 'f4'), (H, W, 1))


def noise(seed=1):
	"""Random colours with a random alpha, a transparent and an opaque band."""
	rng = np.random.default_rng(seed)
	alpha = rng.random((H, W, 1))
	alpha[:10], alpha[10:20] = 0, 1
	return np.concatenate([rng.random((H, W, 3)) * alpha, alpha], 2).astype('f4')


def dot(size=1, width=101):
	"""A white square in the middle of a transparent image."""
	image = np.zeros((width, width, 4), 'f4')
	low = width // 2 - size // 2
	image[low:low + size, low:low + size] = 1
	return image


def distance(width=101):
	y, x = np.mgrid[:width, :width]
	return np.hypot(x - width // 2, y - width // 2)


BLEND = {name: i for i, name in enumerate(fx.BLEND_MODES)}


@unittest.skipIf(GPU is None, WHY)
class Pixels(unittest.TestCase):
	def close(self, pixels, wanted, within=2e-3, message=''):
		error = np.abs(np.asarray(pixels) - np.asarray(wanted, 'f4')).max()
		self.assertLessEqual(error, within, message)


class Mixing(Pixels):
	def test_opacity_and_masks_over_transparency(self):
		clear, red = flat(0, 0, 0, 0), flat(1, 0, 0)
		half = ('blend_layer', {'Opacity': 0.5})
		self.close(render(clear, half, layer=red), flat(1, 0, 0, 0.5))
		self.close(render(clear, 'background', mask='in2', layer=flat(0.5, 0.5, 0.5)), flat(0, 0, 0, 0.5))
		self.close(render(clear, ('background', {'Color': (1, 1, 1), 'Opacity': 0.5})), flat(1, 1, 1, 0.5))
		blue = flat(0, 0, 1, 0.2)
		self.close(render(blue, half, layer=red), 0.5 * blue + 0.5 * red)

	def test_no_opacity_leaves_the_image_alone(self):
		image = noise()
		for name in LIBRARY:
			self.close(render(image, (name, {'Opacity': 0.0}), layer=noise(2)), image, message=name)

	def test_blend_mode_over_transparency(self):
		image = dot(16) * np.array([0.8, 0.4, 0.2, 1], 'f4')
		blur = {'Radius': 20}
		normal = render(image, ('gaussian_blur', blur))[50, 60]
		multiplied = render(image, ('gaussian_blur', dict(blur, Blend=BLEND['Multiply'])))[50, 60]
		self.assertGreater(normal[3], 0.1)
		self.close(multiplied, normal)

	def test_blend_mode_of_a_soft_edge_is_the_one_inside(self):
		mode = {'Color': (0.5, 0.5, 0.5), 'Blend': BLEND['Multiply']}
		self.close(render(flat(0.8, 0.4, 0.2, 0.5), ('color_overlay', mode)), flat(0.4, 0.2, 0.1, 0.5))

	def test_sharing_a_pass_changes_nothing(self):
		image, layer = noise(), noise(2)
		apart = ('transform', {})       # does nothing, but starts a new pass
		for name, effect in LIBRARY.items():
			if effect.kind != 'color' or name == 'grain':
				continue
			for after in (('set_alpha', {}), ('invert', {'Alpha': 1}), ('levels', {})):
				self.close(render(image, name, after, layer=layer),
				           render(image, name, apart, after, layer=layer), 5e-3, (name, after[0]))

	def test_every_effect_gives_numbers(self):
		hdr = noise() * np.array([4, 4, 4, 1], 'f4')
		for image in (hdr, flat(0, 0, 0), flat(1, 1, 1), flat(0, 0, 0, 0)):
			for name in LIBRARY:
				self.assertTrue(np.isfinite(render(image, name, layer=hdr)).all(), name)


class Light(Pixels):
	def test_divide(self):
		def divided(b, s):
			return render(flat(b, b, b), ('blend_layer', {'Mode': BLEND['Divide']}), layer=flat(s, s, s))[0, 0, 0]
		self.assertAlmostEqual(divided(0.3, 0.6), 0.5, 3)
		self.assertAlmostEqual(divided(0.7, 0.0), 1.0, 3)
		self.assertAlmostEqual(divided(3.0, 1.0), 3.0, 3)

	def test_colours_brighter_than_white_stay(self):
		red = flat(3, 0, 0)
		self.close(render(red, ('photo_filter', {'Density': 0.0})), red)
		filtered = render(red, 'photo_filter')[0, 0]
		self.assertGreater(filtered[0], 2.8)
		self.assertLess(filtered[1], 0.1)

	def test_clipping_has_no_step_at_white(self):
		low, high = (render(flat(v, 0.2, 0.2), 'photo_filter')[0, 0] for v in (0.999, 1.001))
		self.close(low, high, 0.01)

	def test_levels_keeps_highlights(self):
		levels = ('levels', {'Inwhite': 0.5, 'Outwhite': 0.8})
		self.assertAlmostEqual(render(flat(0.5, 0.5, 0.5), levels)[0, 0, 0], 0.8, 3)
		self.assertGreater(render(flat(0.75, 0.75, 0.75), levels)[0, 0, 0], 0.8)

	def test_light_on_transparency_survives_the_next_effect(self):
		image = dot(16, 256)
		for name in ('glow', 'streaks', 'sun_beams'):
			lit = render(image, (name, {'Threshold': 0.3}))
			self.assertGreater(lit[..., 0][image[..., 3] == 0].max(), 0.02, name)
			self.close(render(image, (name, {'Threshold': 0.3}), 'levels'), lit, message=name)


def ramp(width=256):
	image = np.ones((8, width, 4), 'f4')
	image[..., :3] = np.linspace(0, 1, width)[None, :, None]
	return image


class Limits(Pixels):
	def test_threshold_is_black_or_white(self):
		def at(value, level):
			return render(flat(value, value, value), ('threshold', {'Level': level}))[0, 0, 0]
		self.assertEqual([at(v / 255, 128 / 255) for v in (127, 128, 129)], [0, 1, 1])
		self.assertEqual([at(1, 1), at(0.99, 1), at(0, 0)], [1, 0, 1])
		soft = render(ramp(), ('threshold', {'Softness': 0.5}))[0, :, 0]
		self.assertAlmostEqual(soft[127], 0.5, 1)
		self.assertGreaterEqual(np.diff(soft).min(), 0)

	def test_curves_stay_between_black_and_white(self):
		steep = render(ramp(), ('curves', {'Shadows': 0, 'Highlights': 1}))[..., :3]
		self.assertEqual((steep.min(), steep.max()), (0, 1))
		self.close(render(ramp(), 'curves'), ramp())
		self.assertAlmostEqual(render(flat(3, 3, 3), 'curves')[0, 0, 0], 3, 3)

	def test_nothing_darker_than_black(self):
		edge = flat(0, 0, 0)
		edge[:, W // 2:, :3] = 1
		for image in (flat(0, 0, 0), flat(0.02, 0.02, 0.02), edge):
			for stack in (('grain', {'Amount': 1, 'Midtones': 0}), 'grain', ('emboss', {'Amount': 5}),
			              ('emboss', {'Amount': 5, 'Color': 1})):
				self.assertGreaterEqual(render(image, stack).min(), 0, stack)

	def test_halftone_prints_solid_black_and_white(self):
		for mode in (0, 1):
			for softness in (0.01, 0.15, 1.0):
				pars = {'Mode': mode, 'Softness': softness}
				self.close(render(flat(0, 0, 0), ('halftone', pars)), flat(0, 0, 0), message=pars)
				self.close(render(flat(1, 1, 1), ('halftone', pars)), flat(1, 1, 1), message=pars)

	def test_lens_distortion_never_turns_back(self):
		image = np.ones((65, 65, 4), 'f4')
		image[..., 0] = np.linspace(0, 1, 65)
		for amount in (-0.9, -0.6, -0.3, -0.01, 0, 0.01, 0.5, 1):
			bent = render(image, ('lens_distortion', {'Distortion': amount, 'Dispersion': 0}))
			corner = np.array([bent[i, i, 0] for i in range(65)])
			self.assertGreater(np.diff(corner).min(), 0, amount)
			self.assertAlmostEqual(corner[32], 0.5, 3)


class Kernels(Pixels):
	def test_against_blender(self):
		"""The kernels of node_composite_filter.cc. Blender 5.2 applies their first row to the pixels
		below, renders of it were compared with these."""
		image = noise()
		image[..., 3] = 1
		edge = {3: np.full((3, 3), -1 / 8) + np.diag([0, 9 / 8, 0]),
		        4: np.array([[1, 0, -1], [2, 0, -2], [1, 0, -1]]),
		        5: np.array([[1, 0, -1]] * 3), 6: np.array([[5, -3, -2]] * 3)}

		def apply(kernel):
			# The first row of the array is the bottom of the image.
			return sum(kernel[j, i] * image[j:H - 2 + j, i:W - 2 + i, :3] for j in range(3) for i in range(3))

		for kind, kernel in edge.items():
			wanted = np.hypot(apply(kernel), apply(kernel.T))
			self.close(render(image, ('filter', {'Type': kind}))[1:-1, 1:-1, :3], wanted, 5e-3, kind)
		shadow = apply(np.array([[1, 2, 1], [0, 1, 0], [-1, -2, -1]]))
		self.close(render(image, ('filter', {'Type': 7}))[1:-1, 1:-1, :3], np.maximum(shadow, 0), 5e-3)

	def test_no_edges_in_a_flat_image(self):
		for kind in (3, 4, 5, 6):
			self.close(render(flat(0.5, 0.5, 0.5), ('filter', {'Type': kind})), flat(0, 0, 0), message=kind)

	def test_inverted_edges_stay_above_black(self):
		image = flat(0, 0, 0)
		image[:, W // 2:, :3] = 1
		self.assertGreaterEqual(render(image, ('filter', {'Type': 4, 'Invert': 1})).min(), 0)


class Growing(Pixels):
	def test_a_pixel_grows_into_a_disc(self):
		away = distance()
		for reach in (1, 2, 3, 4, 7, 12, 24, 32):
			grown = render(dot(), ('dilate_erode', {'Distance': reach}))[..., 3]
			self.assertGreater(grown[away <= reach - 1].min(), 0.5, reach)
			self.assertEqual(grown[away > reach + 1.5].max(), 0, reach)

	def test_a_hole_grows_when_eroding(self):
		away, image = distance(), 1 - dot()
		for reach in (4, 12, 32):
			eroded = render(image, ('dilate_erode', {'Distance': -reach}))[..., 3]
			self.assertLess(eroded[away <= reach - 1].max(), 0.5, reach)
			self.assertEqual(eroded[(away > reach + 1.5)].min(), 1, reach)

	def test_stroke_is_solid(self):
		away, image = distance(), dot(5)
		for size in (4, 16, 32):
			outline = render(image, ('stroke', {'Size': size, 'Color': (1, 0, 0)}))
			ring = (away <= size - 1) & (image[..., 3] == 0)
			self.assertGreater(outline[ring][:, 3].min(), 0.5, size)
			self.close(outline[50, 50], (1, 1, 1, 1))

	def test_stroke_inside_starts_at_the_border_of_the_frame(self):
		inside = render(flat(1, 1, 1), ('stroke', {'Size': 4, 'Position': 1, 'Color': (1, 0, 0)}))
		self.close(inside[H // 2, 0], (1, 0, 0, 1))
		self.close(inside[H // 2, W // 2], (1, 1, 1, 1))


if __name__ == '__main__':
	unittest.main()
