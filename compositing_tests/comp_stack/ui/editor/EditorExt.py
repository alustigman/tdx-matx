"""The place under the image for effects that need more than sliders.

An effect asks for an editor with //@editor in its definition. The GLSL in `editors` draws its graph
from the effect's parameters, and the class of the same name here finds the handle under the mouse and
turns its movement into parameter values. The parameters are the only state, so the editor, the
settings and animation always agree. The viewer panel calls draw(), which adds the title and the
values to the graph with the Painter of the panel.
"""
import colorsys
import json
import math
from typing import Any, NamedTuple, Optional

PAD, BAR = 20, 30       # PAD as in editors/shared, BAR is the height of the title
GRIP = 9                # so close to its middle a handle is taken without jumping to the mouse
BLANK = 'layout(location = 0) out vec4 fragColor;\nvoid main() { fragColor = vec4(0.0); }\n'
HINT = 'Double-click a handle to reset it'


class Readout(NamedTuple):
	"""A name and a value next to a handle. x is in pixels, y in pixels from the bottom."""
	name: str
	value: str
	x: float
	y: float
	align: str = 'center'


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
	return max(low, min(high, value))


class Editor:
	"""x and y are in pixels from the bottom left corner of the graph."""
	HANDLES = ()        # in the order of their numbers in the GLSL

	def __init__(self, comp: COMP, effect: Any, width: float = 1.0, height: float = 1.0) -> None:
		self.comp, self.effect = comp, effect
		self.width, self.height = width, height

	def handles(self) -> tuple:
		return self.HANDLES

	def readouts(self) -> list:
		return []

	def extras(self, ui: Any, p: Any, x: float, y: float) -> None:
		"""Draws what else the editor has, `x` and `y` is the top left corner of its title."""

	def get(self, name: str) -> float:
		return self.comp.par[name].eval()

	def value(self, x: float) -> float:
		return clamp((x - PAD) / (self.width - 2 * PAD))

	def at(self, value: float) -> float:
		return PAD + value * (self.width - 2 * PAD)

	def nearest(self, x: float, names: Any, places: Any) -> str:
		"""Of handles in the same place, the one that can move towards x."""
		value = (x - PAD) / (self.width - 2 * PAD)
		best = min(abs(value - p) for p in places)
		close = [n for n, p in zip(names, places) if abs(value - p) - best < 1e-6]
		return close[-1] if value >= places[names.index(close[0])] else close[0]

	def pars(self, handle: str) -> list:
		return [self.comp.par[handle]]

	def locked(self, handle: str) -> bool:
		"""Moving the handle would erase an expression or fight an export or binding."""
		return any(p.mode != ParMode.CONSTANT or p.readOnly for p in self.pars(handle))

	def pick(self, x: float, y: float) -> Optional[str]:
		raise NotImplementedError

	def grip(self, handle: str, x: float, y: float) -> tuple:
		"""Where the handle is, for a mouse at x, y. No y when only its x matters."""
		return self.at(self.get(handle)), None

	def drag(self, handle: str, x: float, y: float) -> dict:
		"""{parameter: value}"""
		raise NotImplementedError


class LevelsEditor(Editor):
	HANDLES = ('Inblack', 'Gamma', 'Inwhite', 'Outblack', 'Outwhite')

	def _middle(self) -> float:
		black, white = self.get('Inblack'), self.get('Inwhite')
		return black + (white - black) * 0.5 ** self.get('Gamma')

	def readouts(self) -> list:
		out = [Readout(name, '%.2f' % self.get(par), self.at(at), 57) for name, par, at in (
			('Black', 'Inblack', self.get('Inblack')), ('Midtones', 'Gamma', self._middle()), ('White', 'Inwhite', self.get('Inwhite')))]
		return out + [Readout('Output black', '%.2f' % self.get('Outblack'), self.at(self.get('Outblack')), 9),
		              Readout('Output white', '%.2f' % self.get('Outwhite'), self.at(self.get('Outwhite')), 9)]

	def pick(self, x: float, y: float) -> Optional[str]:
		if y < 46:
			return self.nearest(x, ['Outblack', 'Outwhite'], [self.get('Outblack'), self.get('Outwhite')])
		return self.nearest(x, ['Inblack', 'Gamma', 'Inwhite'], [self.get('Inblack'), self._middle(), self.get('Inwhite')])

	def grip(self, handle: str, x: float, y: float) -> tuple:
		return self.at(self._middle() if handle == 'Gamma' else self.get(handle)), None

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
	LEFT, LOW, TOP = PAD + 12, 50, 12       # the graph

	def readouts(self) -> list:
		wide = self.width - self.LEFT - PAD
		return [Readout(name, '%.2f' % self.get(name), self.LEFT + wide * i / 4, 25) for i, name in enumerate(self.HANDLES)]

	def extras(self, ui: Any, p: Any, x: float, y: float) -> None:
		par = self.comp.par.Channel

		def pick(i: int) -> None:
			if par.mode == ParMode.CONSTANT:
				par.menuIndex = i

		ui.kit().segments(ui, ('editor', 'channel'), x + self.width - 14 - 168, y + 4, 168, 22, [
			(label, 'Curve of %s.' % ('all three channels' if not i else label.lower()))
			for i, label in enumerate(('RGB', 'Red', 'Green', 'Blue'))], par.menuIndex, pick)

	def pick(self, x: float, y: float) -> Optional[str]:
		return self.HANDLES[int(round(clamp((x - self.LEFT) / (self.width - self.LEFT - PAD)) * 4))]

	def grip(self, handle: str, x: float, y: float) -> tuple:
		"""They only move up and down."""
		return x, self.LOW + self.get(handle) * (self.height - self.TOP - self.LOW)

	def drag(self, handle: str, x: float, y: float) -> dict:
		return {handle: clamp((y - self.LOW) / (self.height - self.TOP - self.LOW))}


class HistogramEditor(Editor):
	def handles(self) -> tuple:
		return tuple(self.effect.handles)

	def readouts(self) -> list:
		return [Readout(self.comp.par[n].label, '%.2f' % self.get(n), self.at(self.get(n)), 21) for n in self.effect.handles]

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
		hue = self._target()[0]
		return [Readout('Before', '', PAD + 10, self.height - 19, 'inside'), Readout('After', '', PAD + 10, 43, 'inside'),
		        Readout('Target', '%d\u00B0' % round(hue * 360), self.at((hue + 0.5) % 1), 17),
		        Readout('Range', '\u00B1%d\u00B0' % round(self.get('Range')), self.width - PAD, 17, 'right')]

	def _target(self) -> tuple:
		return colorsys.rgb_to_hsv(*(clamp(self.get('Target' + s)) for s in 'rgb'))

	def pars(self, handle: str) -> list:
		return [self.comp.par['Target' + s] for s in 'rgb'] if handle == 'Target' else [self.comp.par.Range]

	def _nearestPlace(self, x: float, y: float) -> tuple:
		hue, reach = self._target()[0] + 0.5, min(self.get('Range') / 360, 0.4999)
		top, bottom = self.height - 45, 57
		places = [('Target', hue % 1, top), ('Range', (hue - reach) % 1, bottom), ('Range', (hue + reach) % 1, bottom)]
		return min(places, key=lambda q: math.hypot(self.at(q[1]) - x, q[2] - y))

	def pick(self, x: float, y: float) -> Optional[str]:
		return self._nearestPlace(x, y)[0]

	def grip(self, handle: str, x: float, y: float) -> tuple:
		return self.at(self._nearestPlace(x, y)[1]), None

	def drag(self, handle: str, x: float, y: float) -> dict:
		hue, saturation, value = self._target()
		at = (self.value(x) + 0.5) % 1
		if handle == 'Range':
			return {'Range': clamp(abs((at - hue + 0.5) % 1 - 0.5) * 360, 1, 180)}
		# A grey target has no hue to turn.
		rgb = colorsys.hsv_to_rgb(at, saturation if saturation > 0.05 else 1.0, value if value > 0.05 else 1.0)
		return {'Target' + s: v for s, v in zip('rgb', rgb)}


class WheelsEditor(Editor):
	HANDLES = ('Lift', 'Lift level', 'Gamma', 'Gamma level', 'Gain', 'Gain level')
	STRENGTH = 0.5      # as in editors/wheels

	def _wheel(self, index: int) -> tuple:
		"""Middle, and the radius the handle moves in"""
		column = self.width / 3
		radius = min((self.height - 60) * 0.5, column * 0.5 - 30)
		return (index + 0.5) * column, self.height / 2 + 20, radius

	def extras(self, ui: Any, p: Any, x: float, y: float) -> None:
		top, bottom = y + BAR, y + BAR + self.height
		for i, name in enumerate(self.HANDLES[::2]):
			cx, _, radius = self._wheel(i)
			p.text(name, x + self.width / 3 * i + 14, top + 18, 'strong', ui.G.text)
			for k, par in enumerate(self.pars(name)):
				at = x + cx + (k - 1) * min((radius + 16) * 0.68, 58)
				p.box(at - 18, bottom - 14.5, 5, 5, getattr(ui.C, ('red', 'green', 'blue')[k]), r=2.5)
				p.text('%.2f' % par.eval(), at - 9, bottom - 12, 'value', ui.G.text)

	def pars(self, handle: str) -> list:
		return [self.comp.par[handle.split(' ')[0] + s] for s in 'rgb']

	def pick(self, x: float, y: float) -> Optional[str]:
		index = int(clamp(x / self.width * 3, 0, 2))
		cx, cy, radius = self._wheel(index)
		if y < 46 and abs(x - cx) < radius + 22:
			return self.HANDLES[index * 2 + 1]
		return self.HANDLES[index * 2] if math.hypot(x - cx, y - cy) < radius + 4 else None

	def grip(self, handle: str, x: float, y: float) -> tuple:
		name = handle.split(' ')[0]
		cx, cy, radius = self._wheel(self.HANDLES.index(name) // 2)
		r, g, b = (self.get(name + s) for s in 'rgb')
		level = (r + g + b) / 3
		if handle.endswith('level'):
			return cx + (clamp(level, 0, 2) - 1) * (radius + 11), None
		r, g, b = ((v - level) / self.STRENGTH for v in (r, g, b))
		px, py = (r - 0.5 * (g + b)) * 2 / 3, (g - b) / math.sqrt(3)
		k = (radius - 14) / max(math.hypot(px, py), 1)
		return cx + px * k, cy + py * k

	def drag(self, handle: str, x: float, y: float) -> dict:
		name = handle.split(' ')[0]
		cx, cy, radius = self._wheel(self.HANDLES.index(name) // 2)
		rgb = [self.get(name + s) for s in 'rgb']
		level = sum(rgb) / 3
		if handle.endswith('level'):
			new = clamp(1 + (x - cx) / (radius + 11), 0, 2)
			return {name + s: max(v - level + new, 0) for s, v in zip('rgb', rgb)}
		px, py = (x - cx) / (radius - 14), (y - cy) / (radius - 14)
		k = self.STRENGTH / max(math.hypot(px, py), 1)
		s60 = math.sqrt(3) / 2
		apart = (px, -0.5 * px + s60 * py, -0.5 * px - s60 * py)
		return {name + s: max(level + k * d, 0) for s, d in zip('rgb', apart)}


EDITORS = {'levels': LevelsEditor, 'curves': CurvesEditor, 'histogram': HistogramEditor,
           'hue': HueEditor, 'wheels': WheelsEditor}


def theme_glsl(theme: dict) -> str:
	"""The greys and colours of theme.json as constants for the editors"""
	lines = ['const vec3 %s = vec3(%.5f);' % (name.upper(), v / 255) for name, v in theme['grey'].items()]
	lines += ['const vec3 %s = vec3(%s);' % (name.upper(), ', '.join('%.5f' % (v / 255) for v in color))
	          for name, color in theme['color'].items()]
	return '\n'.join(lines)


class EditorExt:
	def __init__(self, ownerComp: COMP) -> None:
		self.ownerComp = ownerComp
		# Where a handle is dragged to: with Shift it moves less than the mouse
		self._mouse = (0.0, 0.0)

	def onDestroyTD(self) -> None:
		pass

	def onInitTD(self) -> None:
		pass

	def show(self, comp: Optional[COMP], effect: Any) -> bool:
		"""Writes the shader of an effect's editor. False when it has none."""
		owner, stack = self.ownerComp, self.ownerComp.parent.CompStack
		if comp is None or effect is None or not effect.editor:
			self._clear()
			return False
		compiler = stack.op('fx_compiler').module
		source = owner.op('editors/' + effect.editor)
		if source is None or effect.editor not in EDITORS:
			raise compiler.LibraryError('%s: there is no editor %s' % (effect.type, effect.editor))
		theme = json.loads(owner.op('../theme').text)
		text, uniforms = compiler.compile_editor(
			effect, compiler.Instance(comp.name, effect.type), source.text,
			stack.op('effects/common').text, theme_glsl(theme) + '\n' + owner.op('editors/shared').text)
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
			self.mark(None)
		return True

	def draw(self, p: Any, x: float, y: float, w: float, h: float) -> None:
		"""The title, the values and the places for the mouse. The graph is there already."""
		ui = self._ui()
		editor = self._editor(w, h - BAR)
		if editor is None:
			return
		values = tuple(q.eval() for q in editor.comp.customPars if q.page.name == 'Effect' and q.style != 'TOP')
		key = (x, y, w, h, editor.comp.name, editor.effect.type, values, ui.hotIn('editor'))
		ui.cached(('editor',), key, lambda: self._draw(ui, p, editor, x, y, w, h))

	# Private

	def _draw(self, ui: Any, p: Any, editor: Editor, x: float, y: float, w: float, h: float) -> None:
		G = ui.G
		name = p.text(editor.effect.label, x + 14, y + 15, 'strong', G.ink)
		hot = ui.hotIn('editor', 'handle')
		# It may still be one of the editor that was here before.
		locked = hot is not None and hot[2] in editor.handles() and editor.locked(hot[2])
		hint = '%s is driven from elsewhere' % editor.pars(hot[2])[0].label if locked else HINT
		if w > 420 and type(editor) is not CurvesEditor:
			p.text(hint, x + w - 14, y + 15, 'label', ui.C.expression if locked else G.faint + 8, 'right', w=w - name - 40)
		self._write(ui, p, editor, x, y + h, w)
		for part in editor.handles():
			about = {'title': part if ' ' in part else editor.pars(part)[0].label, 'help': editor.pars(part)[0].help,
			         'keys': 'Drag to change   Shift fine   Double-click resets', 'cursor': 'linkselect'}
			# The graph finds them, their own box is nothing.
			ui.hit(('editor', 'handle', part), x, y + BAR, 0.01, 0.01, press=lambda e, part=part: self._press(part, e, x, y + h),
			       drag=lambda e, part=part: self._drag(part, e, x, y + h), double=lambda e, part=part: self._reset(part), **about)
		def find(mx: float, my: float) -> Optional[tuple]:
			part = editor.pick(mx - x, y + h - my)
			return ('editor', 'handle', part) if part else None

		ui.hit(('editor', 'graph'), x, y + BAR, w, h - BAR, title=editor.effect.label, help='Drag the handles.', find=find)
		editor.extras(ui, p, x, y)

	def _write(self, ui: Any, p: Any, editor: Editor, x: float, bottom: float, w: float) -> None:
		"""The values, in a row where they do not cover each other"""
		G, rows = ui.G, {}
		for r in editor.readouts():
			if r.align == 'inside':
				p.text(r.name, x + r.x, bottom - r.y, 'label', 16)
				continue
			first = p.width(r.name, 'label') + 6
			wide = first + p.width(r.value, 'value')
			left = r.x - (wide if r.align == 'right' else wide / 2)
			rows.setdefault(r.y, []).append([clamp(left, PAD - 4, w - PAD + 4 - wide), wide, first, r])
		for y, row in rows.items():
			row.sort(key=lambda item: item[3].x)
			for a, b in zip(row, row[1:]):
				b[0] = max(b[0], a[0] + a[1] + 14)
			limit = w - PAD + 4
			for item in reversed(row):
				item[0] = min(item[0], limit - item[1])
				limit = item[0] - 14
			for left, _, first, r in row:
				p.text(r.name, x + left, bottom - y, 'label', G.dim)
				p.text(r.value, x + left + first, bottom - y, 'value', G.ink)

	def mark(self, handle: Optional[str]) -> None:
		"""Lights up the handle the mouse would take."""
		editor = self._editor(*self._size())
		number = -1 if editor is None or handle not in editor.handles() or editor.locked(handle) else \
			editor.handles().index(handle)
		par = self.ownerComp.op('draw').par.color0rgbr
		if par.val != number:
			par.val = number

	def _press(self, handle: str, e: Any, x: float, bottom: float) -> None:
		editor = self._editor(*self._size())
		if editor is None:
			return
		px, py = e.x - x, bottom - e.y
		hx, hy = editor.grip(handle, px, py)
		on = abs(hx - px) <= GRIP and (hy is None or abs(hy - py) <= GRIP)
		self._mouse = (hx, py if hy is None else hy) if on else (px, py)
		if not on:
			self._drag(handle, e, x, bottom)

	def _size(self) -> tuple:
		at = self._ui().layout()
		return at.w, at.editor - BAR

	def _drag(self, handle: str, e: Any, x: float, bottom: float) -> None:
		editor = self._editor(*self._size())
		if editor is None or handle not in editor.handles() or editor.locked(handle):
			return
		by = 0.1 if e.fine else 1.0
		self._mouse = self._mouse[0] + e.dx * by, self._mouse[1] - e.dy * by
		for name, value in editor.drag(handle, *self._mouse).items():
			editor.comp.par[name].val = value

	def _reset(self, handle: str) -> None:
		editor = self._editor(*self._size())
		if editor and not editor.locked(handle):
			for par in editor.pars(handle):
				par.reset()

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

	def _ui(self) -> Any:
		return self.ownerComp.parent.StackUI.ext.StackUI

	def _editor(self, w: float, h: float) -> Optional[Editor]:
		stack = self.ownerComp.parent.CompStack
		comp = stack.ext.CompStack.selectedComp()
		effect = stack.ext.CompStack.library().get(comp.par.Fxtype.eval()) if comp else None
		if effect is None or effect.editor not in EDITORS:
			return None
		return EDITORS[effect.editor](comp, effect, w, h)
