"""What floats above the panel: menus, the colour picker, the pad for positions, and what is dragged."""
import colorsys
from typing import Any

ITEM = 22


class Panel:
	def __init__(self, ui: Any) -> None:
		self.ui = ui
		self._hue = (None, 0.0, 0.0)        # colour, its hue and saturation: grey has none of its own

	def draw(self, p: Any) -> None:
		ui, popup = self.ui, self.ui.popup
		if popup:
			at = ui.layout()
			if not (popup['kind'] == 'color' and ui.picking):
				ui.hit(('popup', 'behind'), 0, 0, at.width, at.height, press=lambda e: self.close())
			getattr(self, '_' + popup['kind'])(p, ui.kit(), at, popup)
		if ui.ghost:
			self._ghost(p, ui.kit(), ui.ghost)

	def close(self) -> None:
		self.ui.popup = self.ui.picking = None
		self.ui.touch()

	def _menu(self, p: Any, kit: Any, at: Any, popup: dict) -> None:
		ui, G, items = self.ui, self.ui.G, popup['items']
		x, y, w = popup['at']
		w = max(w, max(p.width(t, 'body') for t in items) + 42)
		content = len(items) * ITEM
		h = min(content + 8, at.height - 16)
		x, y = min(x, at.width - w - 6), max(6, min(y, at.height - h - 8))
		kit.floating(ui, x, y, w, h)
		if 'scrolled' not in popup:
			popup['scrolled'] = max(0, (popup['on'] + 1) * ITEM - (h - 8))
		offset = max(0, min(popup['scrolled'], content - h + 8))

		def wheel(e: Any) -> None:
			popup['scrolled'] = max(0, min(offset - e.steps * ITEM * 2, content - h + 8))
			ui.touch()

		ui.hit(('popup', 'menu'), x, y, w, h, wheel=wheel)
		p.pushClip(x, y + 4, w, h - 8)
		for i, text in enumerate(items):
			top, hot = y + 4 + i * ITEM - offset, ui.isHot('popup', 'item', i)
			if not p.visible(top, ITEM):
				continue
			if hot:
				p.box(x + 4, top, w - 8, ITEM, G.knob, r=3)
			if i == popup['on']:
				p.icon('check', x + 9, top + 4, 14, 20 if hot else G.ink, 1.6)
			p.text(text, x + (28 if popup['on'] >= 0 else 14), top + ITEM / 2, 'body', 20 if hot else G.text)

			def click(e: Any, i: int = i) -> None:
				self.close()
				popup['pick'](i)

			ui.hit(('popup', 'item', i), x, top, w, ITEM, title=text, cursor='linkselect', click=click)
		p.popClip()

	def _beside(self, at: Any, y: int, w: int, h: int) -> tuple:
		return at.right - w - 8, max(at.head + 8, min(y - 60, at.body - h - 8))

	def _pars(self, popup: dict) -> list:
		comp = self.ui.stack().op('stack/' + popup['comp'])
		return [q for q in comp.customPars if q.tupletName == popup['name']] if comp else []

	def _color(self, p: Any, kit: Any, at: Any, popup: dict) -> None:
		ui, G, pars = self.ui, self.ui.G, self._pars(popup)
		if not pars:
			return
		w, h = 236, 228
		x, y = self._beside(at, popup['y'], w, h)
		kit.floating(ui, x, y, w, h)
		ui.hit(('popup', 'panel'), x, y, w, h)
		high = max(pars[0].normMax, 1e-3)
		rgb = tuple(kit.clamp(q.eval() / high) for q in pars)
		hue, saturation, value = colorsys.rgb_to_hsv(*rgb)
		if self._hue[0] is not None and max(abs(a - b) for a, b in zip(self._hue[0], rgb)) < 2e-3:
			hue, saturation = self._hue[1:]
		fixed = kit.locked(pars)
		p.text(pars[0].label, x + 12, y + 17, 'strong', G.ink)
		if not fixed:
			def pick(color: Any) -> None:
				for q, v in zip(pars, color):
					kit.setPar(q, kit.clamp(v) * high)

			def start(e: Any) -> None:
				ui.picking = None if ui.picking else pick
				ui.touch()

			kit.iconButton(ui, ('popup', 'pick'), 'pick', x + w - 34, y + 5, 'Pick from the image',
			               'Then click the colour in the image.', start, on=ui.picking is not None)
		else:
			driven = next((d for d in (kit.drivenBy(ui, q) for q in pars) if d), None)
			if driven:
				p.text(driven[0], x + w - 14, y + 17, 'label', driven[1], 'right')

		def put(hue: float, saturation: float, value: float) -> None:
			new = colorsys.hsv_to_rgb(hue, saturation, value)
			self._hue = new, hue, saturation
			if not fixed:
				for q, v in zip(pars, new):
					kit.setPar(q, v * high)
			ui.touch()

		left, top, size, tall = x + 12, y + 33, w - 24, 128
		p.special(5, left, top, size, tall, 3, hue)
		field = lambda e: put(self._held, kit.clamp((e.x - left) / size), 1 - kit.clamp((e.y - top) / tall))

		def hold(e: Any) -> None:
			self._held = hue
			field(e)

		ui.hit(('popup', 'field'), left, top, size, tall, title=pars[0].label, help='Saturation from left to right, brightness upwards.',
		       cursor='cross', press=hold, drag=field)
		self._knob(p, left + saturation * size, top + (1 - value) * tall, [v * 255 for v in rgb], ui.isHot('popup', 'field'))
		strip = top + tall + 11
		p.special(6, left, strip, size, 12, 2)

		def turn(e: Any) -> None:
			_, s, v = self._heldColor
			put(min(kit.clamp((e.x - left) / size), 0.9999), s, v)

		def holdHue(e: Any) -> None:
			# Without saturation or brightness turning the hue would change nothing.
			self._heldColor = hue, saturation if saturation > 0.02 else 1.0, value if value > 0.02 else 1.0
			turn(e)

		ui.hit(('popup', 'hue'), left - 4, strip - 4, size + 8, 20, title='Hue', cursor='linkselect', press=holdHue, drag=turn)
		at_ = round(left + hue * size)
		p.shadow(at_ - 4, strip - 3, 8, 18, 3, 3, 0.6, 1)
		p.box(at_ - 4, strip - 3, 8, 18, 235, 210, r=3, border=10)
		p.box(at_ - 2, strip - 1, 4, 14, [v * 255 for v in colorsys.hsv_to_rgb(hue, 1, 1)], r=1.5)
		low = y + h - 32
		p.box(left, low, 40, 19, [v * 255 for v in rgb], r=3, border=8)
		box = (left + 46, low, 80, 19)
		text = ''.join('%02X' % round(v * 255) for v in rgb)
		kit.well(ui, *box)
		if ui.typing(box) or ui.isHot('popup', 'hex'):
			p.box(*box, r=3, border=G.fill if ui.typing(box) else G.raised)
		p.text('#', left + 53, low + 9.5, 'label', G.faint)
		if not ui.typing(box):
			p.text(text, left + 120, low + 9.5, 'value', G.text, 'right')

		def done(typed: str) -> None:
			typed = typed.strip().lstrip('#')
			if len(typed) == 3:
				typed = ''.join(ch * 2 for ch in typed)
			try:
				new = [int(typed[i:i + 2], 16) / 255 for i in (0, 2, 4)] if len(typed) == 6 else None
			except ValueError:
				new = None
			if new and not fixed:
				for q, v in zip(pars, new):
					kit.setPar(q, v * high)

		ui.hit(('popup', 'hex'), *box, title='Hex', help='The colour as #RRGGBB.', cursor='ibeam', keys='Click to type',
		       click=lambda e: None if fixed else ui.openEntry(*box, text, done, align='right'))
		p.text('H %d\u00b0  S %d  V %d' % (round(hue * 360), round(saturation * 100), round(value * 100)), x + w - 12, low + 9.5,
		       'label', G.dim, 'right')

	def _pad(self, p: Any, kit: Any, at: Any, popup: dict) -> None:
		ui, G, pars = self.ui, self.ui.G, self._pars(popup)
		if len(pars) != 2:
			return
		w = 252
		tall = round((w - 24) * 9 / 16)
		h = tall + 46
		x, y = self._beside(at, popup['y'], w, h)
		kit.floating(ui, x, y, w, h)
		ui.hit(('popup', 'panel'), x, y, w, h)
		p.text(pars[0].label, x + 12, y + 17, 'strong', G.ink)
		p.text('   '.join('%s %s' % (axis, kit.decimals(q, q.eval())) for axis, q in zip('XY', pars)), x + w - 12, y + 17,
		       'value', G.text, 'right')
		left, top, size = x + 12, y + 33, w - 24
		kit.well(ui, left, top, size, tall, 3)
		for i in range(1, 4):
			p.box(round(left + size * i / 4), top + 1, 1, tall - 2, 255, a=0.12 if i == 2 else 0.05)
			p.box(left + 1, round(top + tall * i / 4), size - 2, 1, 255, a=0.12 if i == 2 else 0.05)
		u, v = (kit.clamp((q.eval() - q.normMin) / ((q.normMax - q.normMin) or 1)) for q in pars)
		px, py = left + u * size, top + (1 - v) * tall
		p.box(round(px), top + 1, 1, tall - 2, 255, a=0.25)
		p.box(left + 1, round(py), size - 2, 1, 255, a=0.25)

		def put(e: Any) -> None:
			for q, t in zip(pars, ((e.x - left) / size, 1 - (e.y - top) / tall)):
				kit.setPar(q, q.normMin + kit.clamp(t) * (q.normMax - q.normMin))

		def drag(e: Any) -> None:
			if e.fine:
				for q, d in zip(pars, (e.dx / size, -e.dy / tall)):
					kit.setPar(q, q.eval() + d * 0.1 * (q.normMax - q.normMin))
			else:
				put(e)

		ui.hit(('popup', 'place'), left, top, size, tall, title=pars[0].label, help=pars[0].help, cursor='cross', press=put,
		       drag=drag, keys='Drag to move   Shift fine   Double-click resets', double=lambda e: kit.reset(pars))
		self._knob(p, px, py, G.dim, ui.isHot('popup', 'place'))

	def _knob(self, p: Any, x: float, y: float, fill: Any, hot: bool) -> None:
		if hot:
			p.box(x - 10, y - 10, 20, 20, 255, r=10, a=0.2)
		p.shadow(x - 7, y - 7, 14, 14, 7, 4, 0.6, 1)
		p.box(x - 7, y - 7, 14, 14, 8, r=7)
		p.box(x - 6, y - 6, 12, 12, 238, 214, r=6)
		p.box(x - 4, y - 4, 8, 8, fill, r=4)

	def _ghost(self, p: Any, kit: Any, ghost: dict) -> None:
		ui, G = self.ui, self.ui.G
		w = p.width(ghost['label'], 'strong') + 52
		x, y = ghost['x'] - 24, ghost['y'] - 14
		nowhere = ghost.get('gap') is None
		p.shadow(x, y, w, 28, 4, 12, 0.6, 5)
		p.box(x, y, w, 28, G.raised + 6, G.raised, r=4, border=10, a=0.75 if nowhere else 0.96)
		p.box(x + 4, y + 1, w - 8, 1, 255, a=0.12)
		p.box(x + 11, y + 9, 10, 10, ui.theme['category'][ghost['category']][1], r=5, border=15)
		p.text(ghost['label'], x + 32, y + 14, 'strong', G.dim if nowhere else G.ink)
