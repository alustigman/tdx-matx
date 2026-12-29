"""Turns a stack of effects into as few GLSL passes as possible.

Pure Python, no TouchDesigner objects, so it runs under unittest too.

An effect is a block of GLSL in one of the DATs of `effects`:

	//@effect <type> "<Label>" color|sample [noblend]
	//@help One line shown in the library.
	//@par <Name> <type> <default> [range] "<Label>" [{A|B|C}] help text
	//@editor <name> [<Name> ...]      (only when sliders are not enough, color effects only)
	//@pass [half|quarter|eighth]      (only when the effect needs several passes)
	<body of: vec4 fx(vec4 c, vec2 uv, <the parameters>)>

`color` effects only need the pixel they are on. They get and return straight (unpremultiplied)
colour, and any number of them in a row share one pass. `sample` effects read other pixels of the
image through SRC, so everything before them has to be rendered first: they start a new pass. They
get and return premultiplied colour. In an effect of several passes SRC is the previous pass and
ORIG the image the effect was given.

`//@editor` shows one of the editors in `ui/editor/editors` under the preview while the effect is
selected. `histogram` takes the parameters to put on the histogram as handles, lowest first, so it
works for any effect that has values between 0 and 1. The others are made for one effect.
"""
import re
from dataclasses import dataclass, field

PAR_TYPES = {'float': 'float', 'int': 'int', 'toggle': 'bool', 'menu': 'int', 'color': 'vec3',
             'xy': 'vec2', 'xyz': 'vec3', 'layer': 'sampler2D'}
UNIFORM_TYPES = {'float': 'float', 'int': 'float', 'toggle': 'float', 'menu': 'float',
                 'color': 'vec3', 'xy': 'vec2', 'xyz': 'vec3'}
SUFFIXES = {'color': 'rgb', 'xy': 'xy', 'xyz': 'xyz'}
SCALES = ('full', 'half', 'quarter', 'eighth')
# Parameters that CompStackExt gives to every effect
RESERVED = ('Enable', 'Opacity', 'Blend', 'Masksource', 'Masktop', 'Maskchannel', 'Maskinvert',
            'Layertop', 'Fxtype', 'Index')

BLEND_MODES = ['Normal', 'Darken', 'Multiply', 'Color Burn', 'Linear Burn', 'Darker Color',
               'Lighten', 'Screen', 'Color Dodge', 'Linear Dodge (Add)', 'Lighter Color',
               'Overlay', 'Soft Light', 'Hard Light', 'Vivid Light', 'Linear Light', 'Pin Light',
               'Hard Mix', 'Difference', 'Exclusion', 'Subtract', 'Divide',
               'Hue', 'Saturation', 'Color', 'Luminosity']

EFFECT = re.compile(r'^//@effect\s+([a-z][a-z0-9_]*)\s+"([^"]+)"\s+(color|sample)(\s+noblend)?\s*$')
PAR = re.compile(r'^//@par\s+([A-Z][a-z0-9]*)\s+(\w+)\s+(\S+)'
                 r'(?:\s+([\[(]?)(-?[\d.]+?)\.\.(-?[\d.]+)([\])]?))?'
                 r'\s+"([^"]+)"(?:\s+\{([^}]*)\})?\s*(.*)$')


class LibraryError(ValueError):
	pass


@dataclass
class Param:
	name: str
	type: str
	default: object          # number, tuple of numbers, or None for an expression
	label: str
	help: str = ''
	expr: str = ''
	low: float = 0.0
	high: float = 1.0
	clampLow: bool = False
	clampHigh: bool = False
	options: list = field(default_factory=list)


@dataclass
class Effect:
	type: str
	label: str
	kind: str
	category: str
	blend: bool = True
	help: str = ''
	editor: str = ''
	handles: list = field(default_factory=list)     # parameters the histogram editor shows
	params: list = field(default_factory=list)
	passes: list = field(default_factory=list)      # [(scale, body)]


@dataclass
class Instance:
	"""One enabled effect of the stack. `layers` maps a layer parameter to a source name, `mask`
	is the source name of its mask, '' for none and 'self' for the image itself."""
	name: str
	type: str
	layers: dict = field(default_factory=dict)
	mask: str = ''


@dataclass
class Pass:
	inputs: list             # 'prev', 'orig' or the name of a source; the first gives the resolution
	scale: str = 'full'
	orig: int = -1           # index of the pass holding the effect's image, -1 for the stack's input
	uniforms: list = field(default_factory=list)    # [(uniform, instance, parameter, type)]
	effects: list = field(default_factory=list)
	text: str = ''


def blend_options():
	return list(BLEND_MODES)


def parse_number(text, where, kind=float):
	try:
		return kind(text)
	except ValueError:
		raise LibraryError('%s: %r is not %s' % (
			where, text, 'a whole number' if kind is int else 'a number')) from None


def parse_par(line, where):
	m = PAR.match(line)
	if not m:
		raise LibraryError('%s: cannot read %r' % (where, line))
	name, ptype, default, opening, low, high, closing, label, options, text = m.groups()
	if ptype not in PAR_TYPES:
		raise LibraryError('%s: %s has unknown type %s' % (where, name, ptype))
	if name in RESERVED:
		raise LibraryError('%s: every effect has a parameter %s already' % (where, name))
	if (ptype == 'layer') != (name == 'Layer'):
		# Only a change of `Layer` writes new shaders.
		raise LibraryError('%s: a layer has to be named Layer, and nothing else can be' % where)
	p = Param(name, ptype, None, label, text.strip())
	if low is not None:
		p.low, p.high = parse_number(low, where), parse_number(high, where)
		p.clampLow, p.clampHigh = opening == '[', closing == ']'
	if ptype == 'menu':
		if not options:
			raise LibraryError('%s: menu %s has no {options}' % (where, name))
		if options.strip() == 'BLEND_MODES':
			p.options = blend_options()
		else:
			p.options = [o.strip() for o in options.split('|')]
	if default.startswith('='):
		p.expr = default[1:]
	elif ptype in SUFFIXES:
		p.default = tuple(parse_number(v, where) for v in default.split(','))
		if len(p.default) != len(SUFFIXES[ptype]):
			raise LibraryError('%s: %s needs %d values' % (where, name, len(SUFFIXES[ptype])))
	elif ptype != 'layer':
		p.default = parse_number(default, where, float if ptype == 'float' else int)
		count = len(p.options) if ptype == 'menu' else 2
		if ptype in ('menu', 'toggle') and not 0 <= p.default < count:
			raise LibraryError('%s: the default of %s has to be from 0 to %d' % (where, name, count - 1))
	return p


def parse_library(sources):
	"""{category: text} to {type: Effect}, in the order they are written."""
	library = {}
	for category, text in sources.items():
		effect, body = None, []

		def close():
			if effect is None:
				return
			code = '\n'.join(body).strip('\n')
			if effect.passes:
				effect.passes[-1] = (effect.passes[-1][0], code)
			else:
				effect.passes.append(('full', code))
			if len(effect.passes) > 1 and effect.kind != 'sample':
				raise LibraryError('%s: only sample effects can have several passes' % effect.type)
			if effect.passes[-1][0] != 'full':
				raise LibraryError('%s: the last pass has to be full size' % effect.type)
			if any('return' not in code for _, code in effect.passes):
				raise LibraryError('%s: a pass returns nothing' % effect.type)
			if effect.editor and (effect.kind != 'color' or any(p.type == 'layer' for p in effect.params)):
				raise LibraryError('%s: only color effects without layers can have an editor' % effect.type)
			floats = [p.name for p in effect.params if p.type == 'float']
			if any(h not in floats for h in effect.handles):
				raise LibraryError('%s: the handles of its editor have to be float parameters' % effect.type)

		for number, line in enumerate(text.replace('\r', '').split('\n'), 1):
			where = '%s:%d' % (category, number)
			if line.startswith('//@effect'):
				close()
				m = EFFECT.match(line)
				if not m:
					raise LibraryError('%s: cannot read %r' % (where, line))
				if m.group(1) in library:
					raise LibraryError('%s: %s is defined twice' % (where, m.group(1)))
				effect = Effect(m.group(1), m.group(2), m.group(3), category, not m.group(4))
				library[effect.type] = effect
				body = []
			elif line.startswith('//@') and effect is None:
				raise LibraryError('%s: nothing can come before //@effect' % where)
			elif line.startswith('//@help'):
				effect.help = line[7:].strip()
			elif line.startswith('//@editor'):
				words = line[9:].split()
				if not words:
					raise LibraryError('%s: which editor?' % where)
				effect.editor, effect.handles = words[0], words[1:]
			elif line.startswith('//@par'):
				par = parse_par(line, where)
				if par.name in [p.name for p in effect.params]:
					raise LibraryError('%s: %s has two parameters %s' % (where, effect.type, par.name))
				effect.params.append(par)
			elif line.startswith('//@pass'):
				scale = line[7:].strip() or 'full'
				if scale not in SCALES:
					raise LibraryError('%s: unknown pass size %s' % (where, scale))
				if effect.passes:
					effect.passes[-1] = (effect.passes[-1][0], '\n'.join(body).strip('\n'))
				elif '\n'.join(body).strip():
					raise LibraryError('%s: code before the first //@pass' % where)
				effect.passes.append((scale, ''))
				body = []
			elif line.startswith('//@'):
				raise LibraryError('%s: unknown %r' % (where, line))
			elif effect is not None:
				body.append(line)
		close()
	return library


def uses(body, word):
	return re.search(r'\b%s\b' % re.escape(word), body) is not None


def identifier(name):
	"""GLSL reserves names holding two underscores in a row."""
	return re.sub(r'_+', '_', re.sub(r'\W', '_', name)).strip('_')


class _Writer:
	"""Collects what one pass needs while effects are added to it."""

	def __init__(self, inputs, scale='full', orig=-1):
		self.data = Pass(list(inputs), scale, orig)
		self.functions = {}
		self.lines = []
		self.straight = False

	def source(self, name):
		if name not in self.data.inputs:
			self.data.inputs.append(name)
		return 'sTD2DInputs[%d]' % self.data.inputs.index(name)

	def uniform(self, instance, par, ptype):
		name = 'u_%s_%s' % (identifier(instance.name), par)
		entry = (name, instance.name, par, ptype)
		if entry not in self.data.uniforms:
			self.data.uniforms.append(entry)
		if ptype in ('int', 'menu'):
			return 'int(round(%s))' % name
		return '(%s > 0.5)' % name if ptype == 'toggle' else name

	def want(self, straight):
		if self.straight != straight:
			self.lines.append('c = %s(c);' % ('unpremul' if straight else 'premul'))
			self.straight = straight

	def call(self, effect, index, instance):
		body = effect.passes[index][1]
		params = [p for p in effect.params if uses(body, p.name)]
		name = 'fx_' + effect.type + ('_p%d' % (index + 1) if len(effect.passes) > 1 else '')
		if name not in self.functions:
			signature = ''.join(', %s %s' % (PAR_TYPES[p.type], p.name) for p in params)
			self.functions[name] = 'vec4 %s(vec4 c, vec2 uv%s) {\n%s\n}' % (name, signature, body)
		args = ''
		for p in params:
			if p.type == 'layer':
				args += ', ' + self.source(instance.layers.get(p.name, 'in2'))
			else:
				args += ', ' + self.uniform(instance, p.name, p.type)
		return '%s(c, uv%s)' % (name, args)

	def amount(self, instance):
		"""Opacity times mask."""
		amount = self.uniform(instance, 'Opacity', 'float')
		if not instance.mask:
			return amount
		pixel = 'before' if instance.mask == 'self' else \
			'tex(%s, uv)' % self.source(instance.mask)
		return '%s * maskValue(%s, %s, %s)' % (
			amount, pixel, self.uniform(instance, 'Maskchannel', 'menu'),
			self.uniform(instance, 'Maskinvert', 'toggle'))

	def add(self, effect, index, instance):
		self.data.effects.append(instance.name)
		self.lines.append('// %s: %s%s' % (instance.name, effect.label,
		                  ', pass %d of %d' % (index + 1, len(effect.passes))
		                  if len(effect.passes) > 1 else ''))
		self.want(effect.kind == 'color')
		if index < len(effect.passes) - 1:
			self.lines.append('c = %s;' % self.call(effect, index, instance))
			return
		self.lines.append('before = %s;' % ('tex(ORIG, uv)' if len(effect.passes) > 1 else 'c'))
		result = self.call(effect, index, instance)
		mode = self.uniform(instance, 'Blend', 'menu') if effect.blend else '0'
		self.lines.append('c = %s(before, %s, %s, %s);' % (
			'mixStraight' if self.straight else 'mixPremul', result, mode, self.amount(instance)))

	def finish(self, common):
		self.want(False)
		inputs = self.data.inputs
		orig = inputs.index('orig') if 'orig' in inputs else inputs.index('prev')
		text = ['// Written by the effect stack, changes here are lost at the next rebuild.',
		        'layout(location = 0) out vec4 fragColor;',
		        '#define SRC sTD2DInputs[%d]' % inputs.index('prev'),
		        '#define ORIG sTD2DInputs[%d]' % orig,
		        '#define PX uTD2DInfos[%d].res.xy' % orig,
		        '#define RES uTD2DInfos[%d].res.zw' % orig]
		text += ['uniform %s %s;' % (UNIFORM_TYPES[t], n) for n, _, _, t in self.data.uniforms]
		text += ['', common.strip('\n'), '']
		text += [f + '\n' for f in self.functions.values()]
		text += ['void main() {', '\tvec2 uv = vUV.st;', '\tvec4 c = tex(SRC, uv);',
		         '\tvec4 before;']
		text += ['\t' + line for line in self.lines]
		text += ['\tfragColor = TDOutputSwizzle(c);', '}', '']
		self.data.text = '\n'.join(text)
		return self.data


def compile_editor(effect, instance, source, common, shared):
	"""The shader of an effect's editor: (text, uniforms). `source` defines
	vec3 draw(vec2 p, vec2 size), both in pixels. In it the effect's parameters go by their names and
	effect(colour) is the effect itself, so that a graph cannot disagree with the image."""
	writer = _Writer(['prev'])
	call = writer.call(effect, 0, instance)
	names = {p.name: writer.uniform(instance, p.name, p.type) for p in effect.params}
	text = ['// Written by the effect stack, changes here are lost at the next rebuild.',
	        'layout(location = 0) out vec4 fragColor;',
	        '#define RES uTDOutputInfo.res.zw']
	text += ['uniform %s %s;' % (UNIFORM_TYPES[t], n) for n, _, _, t in writer.data.uniforms]
	text += ['', common.strip('\n'), '', shared.strip('\n'), '']
	text += list(writer.functions.values())
	text += ['', 'vec4 effect(vec4 c) {', '\tvec2 uv = vec2(0.5);', '\treturn %s;' % call, '}', '']
	text += ['#define %s %s' % item for item in names.items()]
	if effect.handles:
		text += ['#define HANDLES %d' % len(effect.handles),
		         'float handleValue(int i) { return float[HANDLES](%s)[i]; }' % ', '.join(effect.handles)]
	text += ['', source.strip('\n'), '', 'void main() {', '\tvec2 size = uTDOutputInfo.res.zw;',
	         '\tfragColor = TDOutputSwizzle(vec4(draw(vUV.st * size, size), 1.0));', '}', '']
	return '\n'.join(text), writer.data.uniforms


def compile_stack(instances, library, common):
	"""The passes that render `instances`, first effect first. No instance gives no pass."""
	passes, writer = [], None

	def finish():
		if writer is not None:
			passes.append(writer.finish(common))

	for instance in instances:
		effect = library.get(instance.type)
		if effect is None:
			raise LibraryError('%s: there is no effect %s' % (instance.name, instance.type))
		several = len(effect.passes) > 1
		if several:
			finish()
			first = len(passes) - 1
			for index, (scale, body) in enumerate(effect.passes):
				if index:
					finish()
				# The effect's own image comes first where it can: it carries the full size.
				inputs = ['prev'] if index == 0 else ['orig', 'prev']
				writer = _Writer(inputs, scale, first)
				writer.add(effect, index, instance)
		else:
			if writer is None or (effect.kind == 'sample' and writer.lines):
				finish()
				writer = _Writer(['prev'], 'full', len(passes) - 1)
			writer.add(effect, 0, instance)
	finish()
	return passes
