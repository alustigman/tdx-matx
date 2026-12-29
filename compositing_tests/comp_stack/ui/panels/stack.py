"""The stack as the way the image takes: in at the top, through the effects in their order, out at the
bottom. Effects on the same card are rendered together, in one pass of the GPU."""
from typing import Any

ROW, CAP, GAP, EDGE = 28, 20, 5, 12


class Panel:
	def __init__(self, ui: Any) -> None:
		self.ui = ui
		self._tops = []         # y of every row, as they were drawn
		self._area = (0, 0)     # where rows can be seen

	def height(self) -> int:
		"""How high the panel is, from under the header to the settings"""
		ui, at = self.ui, self.ui.layout()
		count = len(ui.stackExt().effectComps())
		need = 16 + 2 * CAP + (sum(GAP + ROW * len(card) for card in self.cards()) + GAP if count else 150)
		room = at.body - at.head
		if ui.view['stackHeight']:
			return round(max(90, min(ui.view['stackHeight'], room - 120, need)))
		return round(min(need, room * 0.51))

	def cards(self) -> list:
		"""The effects, those that share a pass together: [[(comp, passes)]]. One that is turned off stays
		on the card of its neighbours when it lies between them."""
		stack = self.ui.stackExt()
		numbers = stack.passNumbers()
		cards, waiting, last = [], [], None
		for comp in stack.effectComps():
			passes = numbers.get(comp.name, []) if comp.par.Enable.eval() else []
			if not passes:
				waiting.append((comp, passes))
				continue
			if cards and last == passes[0]:
				cards[-1] += waiting
				cards[-1].append((comp, passes))
			else:
				cards += [[row] for row in waiting]
				cards.append([(comp, passes)])
			waiting, last = [], passes[-1]
		return cards + [[row] for row in waiting]

	def draw(self, p: Any) -> None:
		ui, at = self.ui, self.ui.layout()
		cards = self.cards()
		rows = [(comp.name, comp.par.Fxtype.eval(), bool(comp.par.Enable.eval()), self._note(comp), tuple(passes))
		        for card in cards for comp, passes in card]
		image = ui.stack().op('in1')
		h = self.height()
		self._reveal(cards, h)
		drop = ui.ghost.get('gap') if ui.ghost else None
		key = (at.right, at.rw, at.head, h, tuple(rows), tuple(len(c) for c in cards), ui.stack().par.Selected.eval(),
		       ui.stack().par.Status.eval(), ui.hotIn('stack'), ui.hotIn('scroll', 'stack'), ui.view['scroll'].get('stack'),
		       bool(ui.clearAsked), drop, ui.ghost.get('name') if ui.ghost else None, image.width, image.height, id(ui.effects()))
		ui.cached(('stack',), key, lambda: self._draw(p, at, h, cards, rows, drop))

	def _reveal(self, cards: list, h: int) -> None:
		"""Scrolls to an effect that was just selected, once it is in the stack."""
		ui, y = self.ui, 8 + CAP
		for card in cards if ui.reveal else ():
			y += GAP
			for comp, _ in card:
				if comp.name == ui.reveal:
					now = ui.scroll('stack', self._content(cards), h)
					shown = max(min(now, y - 12), y + ROW + 12 - h)
					ui.view = {**ui.view, 'scroll': {**ui.view['scroll'], 'stack': shown}}
					ui.reveal = None
				y += ROW

	def _note(self, comp: COMP) -> tuple:
		"""How the effect is mixed with the image, where that is not the usual: text and mask"""
		blend, opacity = comp.par['Blend'], comp.par.Opacity.eval()
		words = [blend.menuLabels[blend.menuIndex]] if blend is not None and blend.menuIndex > 0 else []
		if opacity < 0.995:
			words.append('%d%%' % round(opacity * 100))
		return ' '.join(words), comp.par.Masksource.eval() != 'off'

	def _draw(self, p: Any, at: Any, h: int, cards: list, rows: list, drop: Any) -> None:
		ui, kit, G = self.ui, self.ui.kit(), self.ui.G
		x, w, top = at.right + EDGE, at.rw - 2 * EDGE, at.head
		p.box(at.right, top, at.rw, h, G.panel)
		self._header(p, kit, at, rows)
		kit.wheel(ui, ('stack', 'all'), 'stack', at.right, top, at.rw, h, self._content(cards))
		offset = round(ui.scroll('stack', self._content(cards), h))
		self._area = top, top + h
		p.pushClip(at.right, top, at.rw, h)
		image, y, rail = ui.stack().op('in1'), top + 8 - offset, x + 14
		self._cap(p, 'Image in', '%d \u00d7 %d' % (image.width, image.height), x, y, w)
		y += CAP
		self._tops = []
		if rows:
			bottom = y + self._content(cards) - 16 - 2 * CAP
			p.box(rail, y - 1, 1, bottom - y + 2, G.selected + 4)
			selected = ui.stack().par.Selected.eval()
			for card in cards:
				y += GAP
				self._card(p, kit, x, y, w, card, selected)
				y += ROW * len(card)
			y += GAP
		else:
			y = self._empty(p, x, y, w)
		self._cap(p, 'Image out', '', x, y, w)
		if drop is not None:
			self._dropLine(p, x, w, drop)
		p.popClip()
		kit.scrollbar(ui, 'stack', at.right + at.rw - 8, top, h, self._content(cards), offset)

	def _content(self, cards: list) -> int:
		return 16 + 2 * CAP + (sum(GAP + ROW * len(card) for card in cards) + GAP if cards else 150)

	def _header(self, p: Any, kit: Any, at: Any, rows: list) -> None:
		ui, G = self.ui, self.ui.G
		kit.header(ui, at.right, at.rw)
		wide = p.text('Stack', at.right + 14, 18, 'title', G.ink)
		right = at.width - 12
		clear = lambda e: ui.clearClicked()
		if ui.clearAsked:
			p.box(right - 76, 6, 76, 24, [92, 46, 38], [82, 40, 33], r=3, border=14)
			p.text('Delete all?', right - 38, 18, 'label', [255, 214, 200], 'center')
			ui.hit(('stack', 'clear'), right - 76, 6, 76, 24, title='Delete all?', help='Click again to delete every effect.',
			       cursor='linkselect', click=clear)
		elif rows:
			kit.iconButton(ui, ('stack', 'clear'), 'trash', right - 24, 6, 'Clear', 'Deletes every effect. Asks once more.', clear)
		if rows and not ui.clearAsked:
			passes = max((n for row in rows for n in row[4]), default=0)
			text = '%d effect%s in %d pass%s' % (len(rows), '' if len(rows) == 1 else 's', passes, '' if passes == 1 else 'es')
			p.text(text, at.right + 14 + wide + 9, 19, 'label', G.dim, w=at.rw - wide - 70)

	def _cap(self, p: Any, text: str, size: str, x: int, y: int, w: int) -> None:
		G = self.ui.G
		p.icon('image', x + 6, y + 2, 16, G.dim)
		p.text(text, x + 34, y + 10, 'label', G.dim)
		p.text(size, x + w - 8, y + 10, 'label', G.faint, 'right')

	def _card(self, p: Any, kit: Any, x: int, y: int, w: int, card: list, selected: str) -> None:
		ui, G, h = self.ui, self.ui.G, ROW * len(card)
		p.shadow(x, y, w, h, 4, 4, 0.4, 1.5)
		p.box(x, y, w, h, G.control, G.control - 2, r=4, border=14)
		p.box(x + 4, y + 1, w - 8, 1, 255, a=0.07)
		for i, (comp, passes) in enumerate(card):
			top = y + ROW * i
			self._tops.append(top)
			self._row(p, kit, x, top, w, comp, passes, comp.name == selected, i == 0, i == len(card) - 1,
			          i > 0 and card[i - 1][0].name == selected, card)

	def _row(self, p: Any, kit: Any, x: int, y: int, w: int, comp: COMP, passes: list, selected: bool, first: bool,
	         last: bool, after: bool, card: list) -> None:
		ui, G, name = self.ui, self.ui.G, comp.name
		effect, on = ui.effectOf(comp), bool(comp.par.Enable.eval())
		hotId = ui.hotIn('stack', name) if not ui.ghost else None
		moving = bool(ui.ghost) and ui.ghost.get('name') == name
		if selected or hotId:
			tone = G.selected if selected else G.hover
			p.box(x + 1, y + 1, w - 2, ROW - (2 if last else 1), tone + 1, tone - 1, r=3)
			# Only the corners on the edge of the card are round.
			if not last:
				p.box(x + 1, y + ROW - 5, w - 2, 5, tone, tone - 1)
			if not first:
				p.box(x + 1, y + 1, w - 2, 5, tone + 1)
			if selected:
				p.box(x + 3, y + 1, w - 6, 1, 255, a=0.12)
		if not first:
			p.box(x + 1, y, w - 2, 1, 18 if selected or after else G.line + 8)
		rail, color = x + 14, ui.theme['category'][effect.category][1] if effect else ui.C.warn
		p.box(rail, y + (1 if not first else 0), 1, ROW - (1 if not first else 0), G.fill - 20 if selected else G.selected + 22)
		if on:
			p.box(rail - 4.5, y + ROW / 2 - 5, 10, 10, color, r=5, border=15)
		else:
			p.box(rail - 4.5, y + ROW / 2 - 5, 10, 10, G.selected if selected else G.control, r=5, border=G.faint, bw=1.5)
		ink = G.faint if moving or (not on and not selected) else G.dim if not on else G.ink if selected or hotId else G.text
		self._rowHit(comp, effect, x, y, w)
		right = x + w - 6
		if (hotId or selected) and not ui.ghost:
			for part, icon, title, help in (('remove', 'close', 'Remove', 'Takes the effect out of the stack.'),
			                                ('copy', 'copy', 'Duplicate', 'Adds a copy right after it.'),
			                                ('enable', 'eye' if on else 'eyeoff', 'Turn off' if on else 'Turn on',
			                                 'Takes the effect out of the image, its settings stay.')):
				right -= 24
				hot = hotId == ('stack', name, part)
				if hot:
					p.box(right, y + 3, 24, ROW - 6, 0, r=3, a=0.25)
				tint = ui.C.warn if hot and part == 'remove' else G.ink if hot or part == 'enable' and on else G.dim + 24
				p.icon(icon, right + 4, y + 6, 16, tint)
				ui.hit(('stack', name, part), right, y, 24, ROW, title=title, help=help, cursor='linkselect',
				       click=self._action(part, name))
		elif not on:
			right -= 22
			p.icon('eyeoff', right + 2, y + 6, 16, G.faint)
		elif first and passes:
			numbers = [n for _, row in card for n in row]
			text = 'pass %d' % passes[0] if len(passes) == 1 else 'passes %d\u2013%d' % (passes[0], passes[-1])
			right -= p.text(text, right - 2, y + ROW / 2, 'label', G.faint, 'right') + 8
		note, mask = self._note(comp)
		if mask:
			right -= 18
			p.icon('mask', right, y + 7, 14, G.dim, 1.1)
		if note:
			right -= p.text(note, right - 4, y + ROW / 2, 'label', G.dim if on else G.faint, 'right') + 10
		p.text(self._label(comp, effect), x + 34, y + ROW / 2, 'strong' if selected else 'body', ink, w=right - x - 38)

	def _label(self, comp: COMP, effect: Any) -> str:
		if effect is None:
			return comp.par.Fxtype.eval()
		same = [c for c in self.ui.stackExt().effectComps() if c.par.Fxtype.eval() == effect.type]
		return effect.label + (' %d' % (same.index(comp) + 1) if len(same) > 1 else '')

	def _action(self, part: str, name: str) -> Any:
		ui = self.ui

		def enable(e: Any) -> None:
			par = ui.stack().op('stack/' + name).par.Enable
			if not ui.kit().locked([par]):
				par.val = not par.eval()

		return enable if part == 'enable' else lambda e: ui.later(
			'DuplicateEffect' if part == 'copy' else 'RemoveEffect', name)

	def _rowHit(self, comp: COMP, effect: Any, x: int, y: int, w: int) -> None:
		ui, name = self.ui, comp.name
		label = self._label(comp, effect)

		def menu(e: Any) -> None:
			on = comp.par.Enable.eval()
			actions = [('Turn off' if on else 'Turn on', self._action('enable', name)), ('Duplicate', self._action('copy', name)),
			           ('Reset settings', lambda e: ui.kit().reset([q for q in comp.customPars if q.page.name != 'Info'])),
			           ('Remove', self._action('remove', name))]
			ui.popup = {'kind': 'menu', 'at': (e.x, e.y, 150), 'items': [a[0] for a in actions], 'on': -1,
			            'pick': lambda i: actions[i][1](e)}
			ui.touch()

		def press(e: Any) -> None:
			ui.stack().par.Selected = name

		def drag(e: Any) -> None:
			self.dragTo(e, {'name': name, 'label': label, 'category': effect.category if effect else 'layer'})

		ui.hit(('stack', name, 'row'), x, y, w, ROW, title=label, help=effect.help if effect else 'Not in the library.',
		       keys='Drag to reorder   Right-click for more', cursor='linkselect', press=press, drag=drag,
		       release=self.drop, menu=menu)

	# Dragging, also for the library

	def dragTo(self, e: Any, what: dict) -> None:
		"""Shows what is dragged and where it would go."""
		self.ui.ghost = {**what, 'x': e.x, 'y': e.y, 'gap': self._gapAt(e, what.get('name'))}
		self.ui.touch()

	def drop(self, e: Any) -> None:
		ui, ghost = self.ui, self.ui.ghost
		ui.ghost = None
		if ghost is None or ghost['gap'] is None:
			return
		if 'name' not in ghost:
			ui.addEffect(ghost['type'], ghost['gap'])
			return
		names = [c.name for c in ui.stackExt().effectComps()]
		if ghost['name'] not in names:
			return
		start = names.index(ghost['name'])
		target = ghost['gap'] - (ghost['gap'] > start)
		if target != start:
			ui.later('MoveEffect', ghost['name'], target)

	def _gapAt(self, e: Any, name: Any) -> Any:
		"""How many effects would be before it. Above the rows it comes first, below them last, and next to
		the stack nothing happens."""
		at = self.ui.layout()
		if not at.right <= e.x <= at.width:
			return None
		return sum(1 for top in self._tops if e.y > top + ROW / 2)

	def _dropLine(self, p: Any, x: int, w: int, gap: int) -> None:
		if not self._tops:
			y = self._area[0] + 8 + CAP + 4
		elif gap < len(self._tops):
			y = self._tops[gap]
			if gap and y - self._tops[gap - 1] > ROW:
				y -= 3
		else:
			y = self._tops[-1] + ROW + 1
		p.box(x - 2, y - 1, w + 4, 2, 245, r=1)
		p.box(x - 5, y - 3, 6, 6, 245, r=3)

	def _empty(self, p: Any, x: int, y: int, w: int) -> int:
		G = self.ui.G
		p.box(x + 14, y - 1, 1, 152, G.selected + 4)
		p.box(x + 34, y + 12, w - 42, 126, r=4, border=G.edge + 10, a=0)
		p.icon('plus', x + 34 + (w - 42) / 2 - 9, y + 30, 18, G.dim, 1.5)
		p.text('No effects yet', x + 34 + (w - 42) / 2, y + 66, 'strong', G.text, 'center')
		for i, line in enumerate(('Click an effect on the left,', 'or drag it here.')):
			p.text(line, x + 34 + (w - 42) / 2, y + 86 + 17 * i, 'body', G.dim, 'center')
		return y + 150
