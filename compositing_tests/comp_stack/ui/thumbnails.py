"""Draws the pictures of the library: `op('thumbnails').module.bake(parent.CompStack)` renders every
effect on the image and the layers the stack is given, writes them into one file, thumbnails.jpg,
and shows it. Run it after adding an effect; until then the effect shows the icon of its category.

The stack is not touched: the passes are made in a COMP that is deleted at the end.
"""
from typing import Any

import cv2
import numpy as np

COLUMNS = 8
TILE = (176, 99)
# The effects are drawn small, so what they measure in pixels looks as big as on a larger image.
SOURCE = (352, 198)
# Settings that show what an effect does, where its defaults do nothing or too little
SHOW = {
	'blend_layer': {'Mode': 7, 'Scale': 1.2}, 'color_overlay': {'Opacity': 0.75}, 'gradient_overlay': {'Opacity': 0.8},
	'background': {'Color': (0.16, 0.42, 0.62)}, 'set_alpha': {'Channel': 1}, 'stroke': {'Color': (1.0, 0.62, 0.2), 'Size': 5.0},
	'drop_shadow': {'Distance': 14.0, 'Size': 8.0, 'Strength': 1.0},
	'brightness_contrast': {'Brightness': 0.12, 'Contrast': 0.45}, 'exposure': {'Exposure': 1.6},
	'levels': {'Inblack': 0.15, 'Inwhite': 0.6}, 'curves': {'Shadows': 0.1, 'Highlights': 0.93},
	'shadows_highlights': {'Shadows': 0.9, 'Highlights': -0.4}, 'hue_saturation': {'Hue': 110.0, 'Saturation': 0.1},
	'vibrance': {'Vibrance': 1.0, 'Saturation': 0.3}, 'selective_color': {'Target': (0.6, 0.1, 0.35), 'Range': 70.0, 'Hue': -110.0, 'Saturation': 0.4},
	'color_balance': {'Lift': (0.85, 1.0, 1.25), 'Gain': (1.25, 1.02, 0.75)}, 'white_balance': {'Temperature': 0.75},
	'photo_filter': {'Density': 0.7}, 'channel_mixer': {'Red': (0.0, 1.0, 0.0), 'Green': (0.0, 0.6, 0.4), 'Blue': (1.0, 0.0, 0.0)},
	'tone_map': {'Exposure': 1.5}, 'gaussian_blur': {'Radius': 9.0}, 'motion_blur': {'Angle': 25.0, 'Distance': 60.0},
	'radial_blur': {'Amount': 0.45}, 'bokeh_blur': {'Radius': 9.0, 'Boost': 4.0}, 'defocus': {'Radius': 14.0, 'Focus': 0.1},
	'tilt_shift': {'Radius': 14.0}, 'surface_blur': {'Radius': 8.0, 'Threshold': 0.25}, 'median': {'Size': 5.0},
	'sharpen': {'Amount': 3.0}, 'unsharp_mask': {'Amount': 4.0}, 'high_pass': {'Contrast': 3.0}, 'glow': {'Threshold': 0.35, 'Intensity': 2.0, 'Size': 40.0},
	'emboss': {'Height': 2.0, 'Amount': 2.0}, 'streaks': {'Threshold': 0.45, 'Intensity': 2.2}, 'sun_beams': {'Threshold': 0.35, 'Intensity': 2.0},
	'chromatic_aberration': {'Amount': 14.0}, 'vignette': {'Amount': 1.0, 'Size': 0.35}, 'grain': {'Amount': 0.45, 'Seed': 3.0},
	'halftone': {'Size': 8.0}, 'crystallize': {'Size': 18.0}, 'dilate_erode': {'Distance': 6.0},
	'transform': {'Scale': (0.7, 0.7), 'Rotate': 18.0}, 'crop': {'Left': 0.2, 'Right': 0.2, 'Top': 0.12, 'Bottom': 0.12},
	'corner_pin': {'Topleft': (0.2, 0.9), 'Topright': (0.95, 0.75), 'Bottomleft': (0.05, 0.1), 'Bottomright': (0.8, 0.2)},
	'lens_distortion': {'Distortion': 0.7, 'Dispersion': 0.1}, 'pinch_bulge': {'Amount': 0.9}, 'twirl': {'Angle': 160.0},
	'wave': {'Amplitude': (9.0, 0.0), 'Length': 50.0}, 'displace': {'Amount': (25.0, 25.0)},
	'chroma_key': {'Key': (0.3, 0.38, 0.12), 'Tolerance': 0.25}, 'luma_key': {'Low': 0.1, 'High': 0.4},
	'color_key': {'Key': (0.35, 0.05, 0.2), 'Hue': 0.12, 'Saturation': 0.6, 'Value': 0.6}, 'color_spill': {'Channel': 1},
	'posterize': {'Steps': 4}, 'threshold': {'Level': 0.22, 'Softness': 0.03}, 'polar': {}, 'kaleidoscope': {}, 'shape_mask': {'Shape': 1},
}
# Effects that need an image with transparent parts, and layers other than the second input
CUT_OUT = ('drop_shadow', 'stroke', 'background', 'dilate_erode')
LAYERS = {'displace': 'smooth_map', 'defocus': 'in4', 'map_uv': 'in4', 'difference_key': 'in4'}
# Effects that show little on the dark parts of the image
BRIGHT = ('halftone',)
FINISH = """layout(location = 0) out vec4 fragColor;
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	vec2 q = floor(gl_FragCoord.xy / 11.0);
	vec3 back = vec3(mod(q.x + q.y, 2.0) < 1.0 ? 0.17 : 0.26);
	fragColor = TDOutputSwizzle(vec4(c.rgb + back * (1.0 - clamp(c.a, 0.0, 1.0)), 1.0));
}
"""


def bake(stack: COMP) -> None:
	library = stack.ext.CompStack.library()
	home = stack.op('ui').create(baseCOMP, 'thumbnails_temporary')
	home.nodeX, home.nodeY = -2000, -2000
	for i, name in enumerate(('in1', 'in2', 'in3', 'in4')):
		top = home.create(selectTOP, name)
		top.par.top = '../../' + name
		top.par.outputresolution = 'custom'
		top.par.resolutionw, top.par.resolutionh = SOURCE
		top.nodeX, top.nodeY = 0, -200 * i
	bright = home.create(levelTOP, 'bright')
	bright.setInputs([home.op('in1')])
	bright.par.brightness1, bright.par.gamma1 = 2, 1.3
	bright.nodeX, bright.nodeY = 200, 0
	# The noise is too fine for a small picture: this small it is read as soft waves.
	smooth = home.create(selectTOP, 'smooth_map')
	smooth.par.top = '../../in3'
	smooth.par.outputresolution = 'custom'
	smooth.par.resolutionw, smooth.par.resolutionh = 16, 9
	smooth.nodeX, smooth.nodeY = 200, -400
	compiler, common = stack.op('fx_compiler').module, stack.op('effects/common').text
	for i, effect in enumerate(library.values()):
		_render(home, compiler, common, library, effect, i)
	run('args[0].module.save(args[1], args[2])', me, stack, home, delayFrames=30)


def _render(home: COMP, compiler: Any, common: str, library: dict, effect: Any, row: int) -> TOP:
	show = SHOW.get(effect.type, {})
	layers = {p.name: LAYERS.get(effect.type, 'in2') for p in effect.params if p.type == 'layer'}
	passes = compiler.compile_stack([compiler.Instance('fx', effect.type, layers)], library, common)
	image = home.op('in2' if effect.type in CUT_OUT else 'bright' if effect.type in BRIGHT else 'in1')
	tops = []
	for k, data in enumerate(passes):
		top = home.create(glslmultiTOP, '%s_%d' % (effect.type, k))
		top.nodeX, top.nodeY = 600 + 400 * k, -400 * row
		images = {'prev': tops[-1] if tops else image, 'orig': tops[data.orig] if data.orig >= 0 else image}
		top.setInputs([images.get(s) or home.op(s) for s in data.inputs])
		top.par.outputresolution = 'useinput' if data.scale == 'full' else data.scale
		top.par.format, top.par.inputextenduv, top.par.premultrgbbyalpha = 'rgba16float', 'hold', False
		top.seq.vec.numBlocks = max(1, len(data.uniforms))
		for i, (name, _, par, ptype) in enumerate(data.uniforms):
			param = {p.name: p for p in effect.params}.get(par)
			value = show.get(par, param.default if param else 1.0 if par == 'Opacity' else 0.0)
			top.par['vec%dname' % i] = name
			for axis, v in zip('xyzw', value if isinstance(value, tuple) else (float(value or 0),)):
				top.par['vec%dvalue%s' % (i, axis)] = v
		top.par.pixeldat.eval().text = data.text
		tops.append(top)
	last = home.create(glslmultiTOP, effect.type + '_tile')
	last.nodeX, last.nodeY = 3000, -400 * row
	last.setInputs([tops[-1]])
	last.par.outputresolution = 'custom'
	last.par.resolutionw, last.par.resolutionh = TILE
	last.par.pixeldat.eval().text = FINISH
	return last


def save(stack: COMP, home: COMP) -> None:
	"""One sheet of all tiles, and the effects on it in their order."""
	types = list(stack.ext.CompStack.library())
	sheet = np.zeros((TILE[1] * -(-len(types) // COLUMNS), TILE[0] * COLUMNS, 3), np.uint8)
	for i, name in enumerate(types):
		tile = np.flipud(home.op(name + '_tile').numpyArray())[:, :, 2::-1]
		x, y = TILE[0] * (i % COLUMNS), TILE[1] * (i // COLUMNS)
		sheet[y:y + TILE[1], x:x + TILE[0]] = np.clip(tile * 255 + 0.5, 0, 255)
	home.destroy()
	picture, index = stack.op('ui/thumbnails_sheet'), stack.op('ui/thumbnails_index')
	cv2.imwrite(tdu.expandPath(picture.par.file.eval()), sheet, [cv2.IMWRITE_JPEG_QUALITY, 93])
	index.text = '\n'.join(types)
	picture.par.reloadpulse.pulse()
