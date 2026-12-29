"""The place under the preview for effects that need more than sliders.

An effect asks for an editor with //@editor in its definition. The GLSL in `editors` draws it from
the effect's parameters, and the class of the same name here finds the handle under the mouse and
turns its movement into parameter values. The parameters are the only state, so the editor, the
sliders and animation always agree. The Text COMPs `label1` to `label5` read the values from here.
"""
import colorsys
import math
import time
from typing import Any, NamedTuple, Optional

PAD, HEAD = 20, 36      # as in editors/shared
DOUBLE_CLICK = 0.35     # seconds
BLANK = 'layout(location = 0) out vec4 fragColor;\nvoid main() { fragColor = vec4(0.0); }\n'
HINT = 'Double-click a handle to reset it'
LABELS = 5              # Text COMPs there are
DIM, INK = 0.68, 0.0    # greys of the text next to a graph and on a colour


class Readout(NamedTuple):
	"""A text of an editor. `text` is a handle, whose value it shows, or a text in quotes."""
	text: str
	x: float            # 0 at the left end of the graph, 1 at the right end
	y: float            # bottom of its line in pixels, negative from the top
	lines: int = 1
	grey: float = DIM


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
	return max(low, min(high, value))


class Editor:
	"""x and y are in pixels from the bottom left corner."""
	HANDLES = ()        # in the order of their numbers in the GLSL

	def __init__(self, comp: COMP, effect: Any, width: float = 1.0, height: float = 1.0) -> None:
		self.comp, self.effect = comp, effect
		self.width, self.height = width, height

	def handles(self) -> tuple:
		return self.HANDLES

	def readouts(self) -> list:
		return []

	def describe(self, handle: str) -> str:
		"""The name and value of a handle, named like its slider."""
		par = self.pars(handle)[0]
		return '%s  %.2f' % (par.label, par.eval())

	def get(self, name: str) -> float:
		return self.comp.par[name].eval()

	def value(self, x: float) -> float:
		return clamp((x - PAD) / (self.width - 2 * PAD))

	def nearest(self, x: float, names: Any, places: Any) -> str:
		"""Of handles in the same place, the one that can move towards x."""
		value = (x - PAD) / (self.width - 2 * PAD)
		best = min(abs(value - p) for p in places)
		close = [n for n, p in zip(names, places) if abs(value - p) - best < 1e-6]
		return close[-1] if value >= places[names.index(close[0])] else close[0]

	def pars(self, handle: str) -> list:
		return [self.comp.par[handle]]

	def locked(self, handle: str) -> bool:
		"""Moving the handle would erase an expression or fight an export."""
		return any(p.mode in (ParMode.EXPRESSION, ParMode.EXPORT) for p in self.pars(handle))

	def pick(self, x: float, y: float) -> Optional[str]:
		raise NotImplementedError

	def drag(self, handle: str, x: float, y: float) -> dict:
		"""{parameter: value}"""
		raise NotImplementedError


class LevelsEditor(Editor):
	HANDLES = ('Inblack', 'Gamma', 'Inwhite', 'Outblack', 'Outwhite')

	def readouts(self) -> list:
		return [Readout('Inblack', 0, 58), Readout('Gamma', 0.5, 58), Readout('Inwhite', 1, 58),
		        Readout('Outblack', 0, 6), Readout('Outwhite', 1, 6)]

	def pick(self, x: float, y: float) -> Optional[str]:
		if y < 56:
			return self.nearest(x, ['Outblack', 'Outwhite'], [self.get('Outblack'), self.get('Outwhite')])
		black, white = self.get('Inblack'), self.get('Inwhite')
		middle = black + (white - black) * 0.5 ** self.get('Gamma')
		return self.nearest(x, ['Inblack', 'Gamma', 'Inwhite'], [black, middle, white])

	def drag(self, handle: str, x: float, y: float) -> dict:
		value = self.value(x)
		black, white = self.get('Inblack'), self.get('Inwhite')
		if handle == 'Inblack':
			value = min(value, white - 0.01)
		elif handle == 'Inwhite':
			value = max(value, black + 0.01)
		elif handle == 'Gamma':
			t = clamp((value - black) / max(white - black, 1e-4), 0.001, 0.999)
			value = clamp(math.log(t) / math.log(0.5), 0.1, 9.99)
		return {handle: value}


class CurvesEditor(Editor):
	HANDLES = ('Blacks', 'Shadows', 'Midtones', 'Highlights', 'Whites')
	LOW = 50            # bottom of the graph

	def readouts(self) -> list:
		return [Readout(name, i * 0.25, 6, 2) for i, name in enumerate(self.HANDLES)]

	def describe(self, handle: str) -> str:
		return super().describe(handle).replace('  ', '\n')

	def pick(self, x: float, y: float) -> Optional[str]:
		return self.HANDLES[int(round(self.value(x) * 4))]

	def drag(self, handle: str, x: float, y: float) -> dict:
		return {handle: clamp((y - self.LOW) / (self.height - HEAD - 6 - self.LOW))}


class HistogramEditor(Editor):
	def handles(self) -> tuple:
		return tuple(self.effect.handles)

	def readouts(self) -> list:
		names = self.effect.handles
		return [Readout(n, i / max(len(names) - 1, 1), 6) for i, n in enumerate(names)][:LABELS]

	def pick(self, x: float, y: float) -> Optional[str]:
		names = self.effect.handles
		return self.nearest(x, names, [self.get(n) for n in names]) if names else None

	def drag(self, handle: str, x: float, y: float) -> dict:
		names = self.effect.handles
		i = names.index(handle)
		low = self.get(names[i - 1]) if i else 0.0
		high = self.get(names[i + 1]) if i + 1 < len(names) else 1.0
		return {handle: clamp(self.value(x), low, max(low, high))}


class HueEditor(Editor):
	HANDLES = ('Target', 'Range')

	def readouts(self) -> list:
		return [Readout('Target', 0, 6), Readout('Range', 1, 6),
		        Readout('"Before"', 0.012, -HEAD - 18, 1, INK), Readout('"After"', 0.012, 32, 1, INK)]

	def describe(self, handle: str) -> str:
		if handle == 'Target':
			return 'Target  %d\u00B0' % round(self._target()[0] * 360)
		return 'Range  \u00B1%d\u00B0' % round(self.get('Range'))

	def _target(self) -> tuple:
		return colorsys.rgb_to_hsv(*(clamp(self.get('Target' + s)) for s in 'rgb'))

	def pars(self, handle: str) -> list:
		return [self.comp.par['Target' + s] for s in 'rgb'] if handle == 'Target' else \
			[self.comp.par.Range]

	def pick(self, x: float, y: float) -> Optional[str]:
		hue, reach = self._target()[0], self.get('Range') / 360
		top, bottom = self.height - HEAD - 36, 66
		places = [('Target', hue, top), ('Range', (hue - reach) % 1, bottom),
		          ('Range', (hue + reach) % 1, bottom)]
		return min(places, key=lambda p: math.hypot(PAD + p[1] * (self.width - 2 * PAD) - x, p[2] - y))[0]

	def drag(self, handle: str, x: float, y: float) -> dict:
		hue, saturation, value = self._target()
		if handle == 'Range':
			away = abs((self.value(x) - hue + 0.5) % 1 - 0.5) * 360
			return {'Range': clamp(away, 1, 180)}
		# A grey target has no hue to turn.
		rgb = colorsys.hsv_to_rgb(self.value(x), saturation if saturation > 0.05 else 1.0,
		                          value if value > 0.05 else 1.0)
		return {'Target' + s: v for s, v in zip('rgb', rgb)}


class WheelsEditor(Editor):
	HANDLES = ('Lift', 'Lift level', 'Gamma', 'Gamma level', 'Gain', 'Gain level')
	STRENGTH = 0.5      # as in editors/wheels

	def _wheel(self, index: int) -> tuple:
		column, room = self.width / 3, self.height - HEAD - 34
		return ((index + 0.5) * column - 14, 34 + room * 0.5,
		        min(room * 0.5 - 6, column * 0.5 - 30))

	def readouts(self) -> list:
		return [Readout(name, None, 8) for name in self.HANDLES[::2]]

	def describe(self, handle: str) -> str:
		return '%s  %s' % (handle, ' '.join('%.2f' % p.eval() for p in self.pars(handle)))

	def pars(self, handle: str) -> list:
		return [self.comp.par[handle.split(' ')[0] + s] for s in 'rgb']

	def pick(self, x: float, y: float) -> Optional[str]:
		index = int(clamp(x / self.width * 3, 0, 2))
		cx, cy, radius = self._wheel(index)
		if x > cx + radius + 11:
			return self.HANDLES[index * 2 + 1]
		return self.HANDLES[index * 2] if math.hypot(x - cx, y - cy) < radius + 8 else None

	def drag(self, handle: str, x: float, y: float) -> dict:
		name = handle.split(' ')[0]
		cx, cy, radius = self._wheel(self.HANDLES.index(name) // 2)
		rgb = [self.get(name + s) for s in 'rgb']
		level = sum(rgb) / 3
		if handle.endswith('level'):
			new = clamp(1 + (y - cy) / radius, 0, 2)
			return {name + s: max(v - level + new, 0) for s, v in zip('rgb', rgb)}
		px, py = (x - cx) / radius, (y - cy) / radius
		k = self.STRENGTH / max(math.hypot(px, py), 1)
		s60 = math.sqrt(3) / 2
		apart = (px, -0.5 * px + s60 * py, -0.5 * px - s60 * py)
		return {name + s: max(level + k * d, 0) for s, d in zip('rgb', apart)}


EDITORS = {'levels': LevelsEditor, 'curves': CurvesEditor, 'histogram': HistogramEditor,
           'hue': HueEditor, 'wheels': WheelsEditor}


class EditorExt:
	def __init__(self, ownerComp: COMP) -> None:
		self.ownerComp = ownerComp
		self._held = None
		self._lastPress = (None, 0.0)

	def onDestroyTD(self) -> None:
		pass

	def onInitTD(self) -> None:
		pass

	def show(self, comp: Optional[COMP], effect: Any) -> bool:
		"""Draws the editor of an effect. False when it has none."""
		owner, stack = self.ownerComp, self.ownerComp.parent.CompStack
		self._held = None
		if comp is None or effect is None or not effect.editor:
			self._clear()
			return False
		compiler = stack.op('fx_compiler').module
		source = owner.op('editors/' + effect.editor)
		if source is None or effect.editor not in EDITORS:
			raise compiler.LibraryError('%s: there is no editor %s' % (effect.type, effect.editor))
		text, uniforms = compiler.compile_editor(
			effect, compiler.Instance(comp.name, effect.type), source.text,
			stack.op('effects/common').text, owner.op('editors/shared').text)
		image = '../../passes/probe' if stack.op('passes/probe') else '../../passes/in1'
		if owner.op('image').par.top.val != image:
			owner.op('image').par.top = image
		# The histogram only cooks for the editors that draw it.
		draw, wanted = owner.op('draw'), compiler.uses(source.text, 'histogram')
		if wanted != bool(draw.inputs):
			draw.setInputs([owner.op('histogram')] if wanted else [])
		stack.ext.CompStack.bindUniforms(draw, uniforms, "parent.CompStack.op('stack/%s').par.%s")
		if draw.par.pixeldat.eval().text != text:
			draw.par.pixeldat.eval().text = text
		owner.op('heading').par.text = effect.label
		self._placeLabels(EDITORS[effect.editor](comp, effect).readouts())
		self.hover()
		return True

	def readout(self, index: int) -> str:
		"""What label number `index` says. The labels ask for it in an expression, so that they
		follow the parameters like the shader does."""
		editor = self._editor()
		readouts = editor.readouts() if editor else []
		if index >= len(readouts):
			return ''
		text = readouts[index].text
		return text.strip('"') if text.startswith('"') else editor.describe(text)

	# Called by mouse_callbacks

	def press(self) -> None:
		editor = self._editor()
		handle = self._pick(editor, *self._mouse('u', 'v'))
		if handle is None or editor.locked(handle):
			return
		now = time.monotonic()
		if self._lastPress[0] == handle and now - self._lastPress[1] < DOUBLE_CLICK:
			self._lastPress = (None, 0.0)
			for par in editor.pars(handle):
				par.val = par.default
			return
		self._lastPress = (handle, now)
		self._held = handle
		self._markHandle(editor, handle)
		self.move()

	def move(self) -> None:
		editor = self._editor() if self._held else None
		if editor is not None:
			for name, value in editor.drag(self._held, *self._mouse('u', 'v')).items():
				editor.comp.par[name].val = value

	def release(self) -> None:
		self._held = None
		self.hover()

	def hover(self) -> None:
		if self._held:
			return
		editor = self._editor() if self.ownerComp.panel.rollover.val else None
		self._markHandle(editor, self._pick(editor, *self._mouse('rollu', 'rollv')))

	# Private

	def _clear(self) -> None:
		"""The effect may be gone, nothing can keep pointing at it. The cook drops the error of a
		parameter that went missing, a hidden operator would keep showing it."""
		draw = self.ownerComp.op('draw')
		if draw.par.pixeldat.eval().text == BLANK:
			return
		self.ownerComp.op('image').par.top = '../../passes/in1'
		self.ownerComp.parent.CompStack.ext.CompStack.bindUniforms(draw, [])
		draw.par.pixeldat.eval().text = BLANK
		draw.cook(force=True)

	def _pick(self, editor: Optional[Editor], x: float, y: float) -> Optional[str]:
		"""The handle for a place. The title above the editor has none."""
		return editor.pick(x, y) if editor and y < editor.height - HEAD else None

	def _markHandle(self, editor: Optional[Editor], handle: Optional[str]) -> None:
		"""Shows which handle the mouse would take, or why it cannot."""
		locked = handle is not None and editor.locked(handle)
		number = -1 if handle is None or locked else editor.handles().index(handle)
		hint = '%s follows an expression or export' % editor.describe(handle).split('  ')[0].split('\n')[0] \
			if locked else HINT
		for par, value in ((self.ownerComp.op('draw').par.color0rgbr, number),
		                   (self.ownerComp.op('hint').par.text, hint)):
			if par.val != value:
				par.val = value

	def _placeLabels(self, readouts: list) -> None:
		for i in range(LABELS):
			label = self.ownerComp.op('label%d' % (i + 1))
			label.par.display = i < len(readouts)
			if i >= len(readouts):
				continue
			r = readouts[i]
			# Without an x the editor has a column for each label.
			x = (i + 0.5) / len(readouts) if r.x is None else r.x
			inset = 0 if r.x is None else PAD * (1 - 2 * x)
			align = 'left' if x < 0.1 else 'right' if x > 0.9 else 'center'
			before, after = {'left': (0, 180), 'center': (-90, 90), 'right': (-180, 0)}[align]
			label.par.alignx = align
			label.par.leftanchor = label.par.rightanchor = x
			label.par.leftoffset, label.par.rightoffset = inset + before, inset + after
			label.par.bottomanchor = label.par.topanchor = 0 if r.y >= 0 else 1
			label.par.bottomoffset, label.par.topoffset = r.y, r.y + 16 * r.lines
			label.par.fontcolorr = label.par.fontcolorg = label.par.fontcolorb = r.grey

	def _mouse(self, u: str, v: str) -> tuple:
		panel = self.ownerComp.panel
		return getattr(panel, u).val * self.ownerComp.width, getattr(panel, v).val * self.ownerComp.height

	def _editor(self) -> Optional[Editor]:
		stack = self.ownerComp.parent.CompStack
		name = stack.par.Selected.eval()
		comp = stack.op('stack/' + name) if name else None
		effect = stack.ext.CompStack.library().get(comp.par.Fxtype.eval()) if comp else None
		if effect is None or effect.editor not in EDITORS:
			return None
		return EDITORS[effect.editor](comp, effect, self.ownerComp.width, self.ownerComp.height)
