"""The settings of the selected effect. The controls are made from its custom parameters: their style,
range, default, label, help, menu and whether they are enabled."""
from typing import Any

ROW, HEAD, LABELS = 24, 58, 116
GROUPS = {'Effect': 'Settings', 'Blending': 'Blending'}
TINTS = ('red', 'green', 'blue')


class Panel:
	def __init__(self, ui: Any) -> None:
		self.ui = ui

	def draw(self, p: Any) -> None:
		ui, at = self.ui, self.ui.layout()
		top = at.head + ui.panel('stack').height()
		comp = ui.stackExt().selectedComp()
		effect = ui.effectOf(comp)
		x, w = at.right, at.rw
		p.box(x, top, w, at.body - top, ui.G.panel)
		if comp is None or effect is None:
			ui.cached(('inspector', 'none'), (x, top, w, at.body, comp is None, bool(ui.stackExt().effectComps())),
			          lambda: self._nothing(p, x, top, w, at.body, comp))
			self._splitter(p, at, top)
			return
		on, changed = bool(comp.par.Enable.eval()), any(not q.isDefault for q in self._pars(comp))
		ui.cached(('inspector', 'head'), (comp.name, effect.type, x, top, w, on, changed, ui.hotIn('inspector'),
		                                 ui.ownerComp.op('thumbnails_index').text, id(effect)),
		          lambda: self._head(p, comp, effect, x, top, w, on, changed))
		self._rows(p, at, comp, x, top + 2 + HEAD, w)
		self._splitter(p, at, top)

	def _pars(self, comp: COMP) -> list:
		return [q for q in comp.customPars if q.page.name in GROUPS]

	def _splitter(self, p: Any, at: Any, top: int) -> None:
		ui, G = self.ui, self.ui.G
		hot = ui.isHot('inspector', 'size')
		p.box(at.right, top - 1, at.rw, 3, G.gap)
		p.box(at.right + at.rw / 2 - 14, top, 28, 1, G.ink if hot else G.selected)
		ui.hit(('inspector', 'size'), at.right, top - 3, at.rw, 7, title='Stack and settings',
		       help='Drag to give one of them more room.', keys='Double-click resets', cursor='arrowUpDown',
		       drag=lambda e: ui.setView(stackHeight=max(1, e.y - at.head)), double=lambda e: ui.setView(stackHeight=0))

	def _head(self, p: Any, comp: COMP, effect: Any, x: int, top: int, w: int, on: bool, changed: bool) -> None:
		ui, kit, G, y = self.ui, self.ui.kit(), self.ui.G, top + 2
		kit.bar(ui, x, y, w, HEAD)
		kit.picture(ui, effect, x + 12, y + 11, 64, 36, a=1 if on else 0.35)
		right = x + w - 12
		kit.iconButton(ui, ('inspector', 'parameters'), 'sliders', right - 24, y + 5, 'Parameters in TouchDesigner',
		               'Opens the parameter window of the effect, for expressions and exports.', lambda e: comp.openParameters())
		if changed:
			kit.iconButton(ui, ('inspector', 'reset'), 'reset', right - 50, y + 5, 'Reset',
			               'Sets everything back, except what an expression, export or binding drives.',
			               lambda e: kit.reset(self._pars(comp)))
		lines = p.wrap(effect.help, 'small', w - 100, 2)
		first = y + (18 if len(lines) < 2 else 15)
		p.text(effect.label, x + 86, first, 'title', G.ink if on else G.dim, w=right - 54 - x - 86)
		for i, line in enumerate(lines):
			p.text(line, x + 86, first + (19 if len(lines) < 2 else 17) + 13 * i, 'small', G.dim)

	def _nothing(self, p: Any, x: int, top: int, w: int, bottom: int, comp: Any) -> None:
		G, y = self.ui.G, top + (bottom - top) / 2 - 30
		if comp is not None:
			title, text = 'Unknown effect', 'The library has no effect %s.' % comp.par.Fxtype.eval()
		elif self.ui.stackExt().effectComps():
			title, text = 'Nothing selected', 'Click an effect in the stack to change it.'
		else:
			title, text = 'No settings yet', 'They show here once you add an effect.'
		p.icon('sliders', x + w / 2 - 12, y - 30, 24, G.faint, 1.5)
		p.text(title, x + w / 2, y + 16, 'strong', G.text, 'center')
		p.text(text, x + w / 2, y + 36, 'body', G.dim, 'center')

	def _rows(self, p: Any, at: Any, comp: COMP, x: int, top: int, w: int) -> None:
		ui, kit = self.ui, self.ui.kit()
		groups = []
		for page in ('Effect', 'Blending'):
			tuplets = {}
			for q in comp.customPars:
				# On and off is in the stack.
				if q.page.name == page and q.name != 'Enable':
					tuplets.setdefault(q.tupletName, []).append(q)
			if tuplets:
				groups.append((page, list(tuplets.items())))
		folded, h = ui.view['folded'], at.body - top
		content = 10 + sum(25 + 9 + (0 if page in folded else ROW * len(rows)) for page, rows in groups)
		offset = round(ui.scroll('inspector', content, h))
		kit.wheel(ui, ('inspector', 'all'), 'inspector', x, top, w, h, content)
		p.pushClip(x, top, w, h)
		y = top + 2 - offset
		for i, (page, rows) in enumerate(groups):
			if i:
				p.box(x + 12, y, w - 24, 1, ui.G.line)
				p.box(x + 12, y + 1, w - 24, 1, 255, a=0.04)
				y += 4
			changed = sum(any(not q.isDefault for q in pars) for _, pars in rows)
			ui.cached(('inspector', 'group', page), (x, y, w, page in folded, changed, ui.isHot('inspector', 'group', page)),
			          lambda: self._group(p, x, y, w, page, changed))
			y += 25
			if page not in folded:
				for name, pars in rows:
					if p.visible(y, ROW):
						self._row(p, comp, name, pars, x, y, w)
					y += ROW
			y += 5
		p.popClip()
		kit.scrollbar(ui, 'inspector', x + w - 7, top, h, content, offset)

	def _group(self, p: Any, x: int, y: int, w: int, page: str, changed: int) -> None:
		ui, G = self.ui, self.ui.G
		folded, hot = page in ui.view['folded'], ui.isHot('inspector', 'group', page)
		p.icon('right' if folded else 'down', x + 6, y + 7, 12, G.ink if hot else G.dim)
		p.text(GROUPS[page], x + 22, y + 13, 'strong', G.ink if hot else G.text)
		if folded and changed:
			p.text('%d changed' % changed, x + w - 14, y + 13, 'label', G.dim, 'right')

		def click(e: Any) -> None:
			now = ui.view['folded']
			ui.setView(folded=[g for g in now if g != page] if page in now else [*now, page])

		ui.hit(('inspector', 'group', page), x, y, w - 12, 24, title=GROUPS[page], help='Click to fold or unfold.',
		       cursor='linkselect', click=click)

	def _row(self, p: Any, comp: COMP, name: str, pars: list, x: int, y: int, w: int) -> None:
		ui = self.ui
		state = tuple((q.eval() if q.style != 'TOP' else str(q.val), str(q.mode), q.expr if q.mode == ParMode.EXPRESSION else '',
		               q.isDefault) for q in pars)
		popup = ui.popup.get('id') if ui.popup else None
		key = (state, x, y, w, pars[0].enable, ui.hotIn('par', name), popup if popup and popup[1] == name else None,
		       ui._entry['box'] if ui._entry and y <= ui._entry['box'][1] < y + ROW else None, pars[0].label)
		ui.cached(('par', comp.name, name), key, lambda: self._drawRow(p, comp, name, pars, x, y, w))

	def _drawRow(self, p: Any, comp: COMP, name: str, pars: list, x: int, y: int, w: int) -> None:
		ui, kit, G, first = self.ui, self.ui.kit(), self.ui.G, pars[0]
		off, middle = not first.enable, y + ROW / 2
		changed, driven = any(not q.isDefault for q in pars) and not off, next((d for d in (kit.drivenBy(ui, q) for q in pars) if d), ())
		if ui.hotIn('par', name):
			p.box(x + 4, y, w - 12, ROW, 255, r=3, a=0.035)
		if changed:
			p.box(x + 11.5, middle - 2.5, 5, 5, G.ink, r=2.5)
		label = p.fit(first.label, 'body', LABELS - 28)
		p.text(label, x + 22, middle, 'body', G.faint if off else G.ink if changed else G.dim + 22)
		about = {'title': first.label, 'help': driven[2] if driven else first.help, 'menu': lambda e: self._menu(e, comp, pars, off)}
		if off:
			about.update(help='%s Not used at the moment.' % first.help, keys='')
		elif kit.locked(pars[:1]):
			about['keys'] = 'Click the value to edit it   Right-click for more' if first.mode == ParMode.EXPRESSION else 'Right-click for more'
		ui.hit(('par', name, 'label'), x + 4, y, w - 12, ROW, double=None if off else lambda e: kit.reset(pars),
		       **{'keys': 'Double-click resets   Right-click for more', **about})
		left, right, top = x + LABELS, x + w - 14, y + 2.5
		id = lambda part: ('par', name, part)
		if first.style in ('Float', 'Int') and len(pars) == 1:
			kit.slider(ui, id('slider'), first, left - 4, middle, right - 60 - left + 4, off, about)
			kit.scrub(ui, id('value'), first, right - 52, top, 52, off=off, about=about)
		elif first.style == 'Menu':
			kit.choice(ui, id('menu'), first, left, top, right - left, off, about)
		elif first.style == 'Toggle':
			kit.switch(ui, id('switch'), first, left, middle, off, about)
		elif first.style in ('RGB', 'RGBA') and first.normMax <= 1:
			self._color(p, kit, comp, name, pars, left, right, y, off, about)
		elif len(pars) == 2 and first.style in ('XY', 'XYZW'):
			self._place(p, kit, comp, name, pars, left, right, y, off, about)
		elif first.style == 'TOP':
			self._top(p, kit, comp, name, first, left, right, top, off, about)
		else:
			# Colours beyond 1 are factors for the channels.
			factors, wide = first.style in ('RGB', 'RGBA'), (right - left - 4 * (len(pars) - 1)) / len(pars)
			for i, q in enumerate(pars):
				kit.scrub(ui, id(q.name), q, left + i * (wide + 4), top, wide, '' if factors else q.name[-1].upper(), off=off,
				          about=about, tint=getattr(ui.C, TINTS[i]) if factors else None)

	def _color(self, p: Any, kit: Any, comp: COMP, name: str, pars: list, left: int, right: int, y: int, off: bool,
	           about: dict) -> None:
		ui, high, id = self.ui, max(pars[0].normMax, 1e-3), ('par', name, 'swatch')
		color = [kit.clamp(q.eval() / high) * 255 for q in pars]
		hot = ui.isHot(*id) or ui.popup is not None and ui.popup.get('id') == id
		p.box(left, y + 3, 34, 18, color, r=3, border=235 if hot else 8, a=0.4 if off else 1)
		p.box(left + 1, y + 4, 32, 16, r=2, border=255, ba=0 if hot else 0.12)
		wide = (right - left - 34 - 12) / 3
		for i, q in enumerate(pars):
			kit.scrub(ui, ('par', name, q.name), q, left + 38 + i * (wide + 4), y + 2.5, wide, off=off, about=about,
			          tint=getattr(ui.C, TINTS[i]))
		if not off:
			def open(e: Any) -> None:
				ui.popup = {'kind': 'color', 'id': id, 'comp': comp.name, 'name': name, 'y': y}
				ui.touch()
			ui.hit(id, left, y + 2, 34, 20, **{'keys': 'Click to pick a colour', **about}, cursor='linkselect', click=open)

	def _place(self, p: Any, kit: Any, comp: COMP, name: str, pars: list, left: int, right: int, y: int, off: bool,
	           about: dict) -> None:
		ui, G, id = self.ui, self.ui.G, ('par', name, 'pad')
		wide = (right - left - 28) / 2
		for i, q in enumerate(pars):
			kit.scrub(ui, ('par', name, q.name), q, left + i * (wide + 4), y + 2.5, wide, 'XY'[i], off=off, about=about)
		x = right - 20
		hot = ui.isHot(*id) or ui.popup is not None and ui.popup.get('id') == id
		kit.well(ui, x, y + 2, 20, 20)
		p.box(x + 10, y + 4, 1, 16, 48)
		p.box(x + 2, y + 12, 16, 1, 48)
		u, v = (kit.clamp((q.eval() - q.normMin) / ((q.normMax - q.normMin) or 1)) for q in pars)
		p.box(x + 1.5 + u * 13, y + 16.5 - v * 13, 4, 4, G.faint if off else G.ink, r=2)
		if hot:
			p.box(x, y + 2, 20, 20, r=3, border=G.knob)
		if not off:
			def open(e: Any) -> None:
				ui.popup = {'kind': 'pad', 'id': id, 'comp': comp.name, 'name': name, 'y': y}
				ui.touch()
			ui.hit(id, x, y + 2, 20, 20, **{'keys': 'Click for a pad to drag on', **about}, cursor='linkselect', click=open)

	def _top(self, p: Any, kit: Any, comp: COMP, name: str, par: Any, left: int, right: int, top: float, off: bool,
	         about: dict) -> None:
		ui, G, box, id = self.ui, self.ui.G, (left, top, right - left, 19), ('par', name, 'path')
		text, hot = str(par.val or ''), ui.isHot(*id) and not off
		found = par.eval()
		driven = kit.drivenBy(ui, par)
		kit.well(ui, *box)
		if ui.typing(box):
			p.box(*box, r=3, border=G.fill)
		elif hot or driven:
			p.box(*box, r=3, border=driven[1] if driven else G.raised, ba=0.55 if driven else 1)
		if not ui.typing(box):
			missing = text and found is None and not driven
			p.text((found.name if found is not None else text) or 'Path of a TOP', left + 8, top + 9.5, 'label',
			       G.faint if off or not text and not driven else ui.C.warn if missing else driven[1] if driven else G.text,
			       w=right - left - 16)
		if off:
			return

		def done(text: str) -> None:
			if kit.locked([par]):
				return
			target = comp.op(text.strip()) if text.strip() else None
			par.val = target if isinstance(target, TOP) else text.strip()

		ui.hit(id, *box, **{'keys': 'Click to type a path', **about, 'help': (found.path if found is not None else
		       'There is no TOP %s.' % text if text else about['help'])}, cursor='ibeam',
		       click=lambda e: None if kit.locked([par]) else ui.openEntry(*box, text, done))

	def _menu(self, e: Any, comp: COMP, pars: list, off: bool) -> None:
		ui, kit = self.ui, self.ui.kit()
		actions = [('Reset', lambda: kit.reset(pars))] if not all(kit.locked([q]) for q in pars) else []
		for mode, kind in (ParMode.EXPRESSION, 'expression'), (ParMode.BIND, 'binding'):
			driven = [q for q in pars if q.mode == mode]
			if driven:
				actions.append(('Keep value, drop ' + kind, lambda driven=driven: self._release(driven)))
		actions.append(('Parameters in TouchDesigner', comp.openParameters))
		ui.popup = {'kind': 'menu', 'comp': comp.name, 'at': (e.x, e.y, 196), 'items': [a[0] for a in actions], 'on': -1,
		            'pick': lambda i: actions[i][1]()}
		ui.touch()

	def _release(self, pars: list) -> None:
		"""Makes plain values of what an expression or a binding gives now."""
		for q in pars:
			value = q.eval()
			q.mode = ParMode.CONSTANT
			q.val = value
