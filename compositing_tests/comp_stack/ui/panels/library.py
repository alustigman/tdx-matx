"""The effects to pick from, with a picture of what each does. A click adds one after the selected
effect, dragging it onto the stack puts it anywhere."""
from typing import Any

EDGE, GAP = 12, 10


class Panel:
	def __init__(self, ui: Any) -> None:
		self.ui = ui

	def draw(self, p: Any) -> None:
		ui = self.ui
		at, view = ui.layout(), ui.view
		if not view['library']:
			return
		search = (EDGE, at.head + 10, at.left - 2 * EDGE, 28)
		key = (at.left, at.body, view['filter'], view['category'], view['grid'], tuple(view['closed']),
		       view['scroll'].get('library'), ui.hotIn('library'), ui.hotIn('scroll', 'library'), ui.typing(search),
		       ui.ownerComp.op('thumbnails_index').text)
		effects = ui.effects()
		ui.cached(('library',), (key, tuple(effects), id(effects)), lambda: self._draw(p, at, view, effects, search))

	def _draw(self, p: Any, at: Any, view: dict, effects: dict, search: tuple) -> None:
		ui, kit, G = self.ui, self.ui.kit(), self.ui.G
		p.box(0, at.head, at.left, at.body - at.head, G.panel)
		kit.header(ui, 0, at.left)
		p.text('Effects', 14, 18, 'title', G.ink)
		for i, (icon, grid, title, help) in enumerate((
				('grid', True, 'Pictures', 'Shows what every effect does.'), ('list', False, 'List', 'Shows more effects at once.'))):
			kit.iconButton(ui, ('library', 'mode', icon), icon, at.left - 62 + 26 * i, 6, title, help,
			               lambda e, grid=grid: ui.setView(grid=grid), on=view['grid'] == grid)
		self._search(p, kit, search, len(effects))
		self._categories(p, kit, at, view)
		top = at.head + 80
		p.box(0, top - 2, at.left, 1, G.line - 6)
		p.box(0, top - 1, at.left, 1, 255, a=0.04)
		self._list(p, kit, at, view, effects, top)

	def _search(self, p: Any, kit: Any, box: tuple, count: int) -> None:
		ui, G, text = self.ui, self.ui.G, self.ui.view['filter']
		x, y, w, h = box
		typing, hot = ui.typing((x + 28, y + 4, w - 54, h - 8)), ui.isHot('library', 'search')
		kit.well(ui, x, y, w, h, 4)
		if typing or hot:
			p.box(x, y, w, h, r=4, border=G.fill if typing else G.raised)
		p.icon('search', x + 6, y + 6, 16, G.text if typing else G.dim)
		if not typing:
			p.text(text or 'Search %d effects' % count, x + 30, y + h / 2, 'body', G.ink if text else G.faint, w=w - 56)

		def open(e: Any) -> None:
			ui.openEntry(x + 28, y + 4, w - 54, h - 8, ui.view['filter'], self._find, self._find, 'body')

		ui.hit(('library', 'search'), x, y, w, h, title='Search', help='Looks in names, categories and descriptions.',
		       cursor='ibeam', click=open)
		if text:
			hot = ui.isHot('library', 'forget')
			p.icon('close', x + w - 22, y + 6, 16, G.ink if hot else G.dim)
			ui.hit(('library', 'forget'), x + w - 26, y, 26, h, title='Clear search', help='Shows every effect again.',
			       cursor='linkselect', click=lambda e: self._find(''))

	def _find(self, text: str) -> None:
		ui = self.ui
		if text.strip() != ui.view['filter']:
			ui.setView(filter=text.strip(), scroll={**ui.view['scroll'], 'library': 0})

	def _categories(self, p: Any, kit: Any, at: Any, view: dict) -> None:
		ui, G = self.ui, self.ui.G
		names = ['', *ui.theme['category']]
		w, y = (at.left - 2 * EDGE) / len(names), at.head + 48
		for i, name in enumerate(names):
			x, on, hot = EDGE + i * w, view['category'] == name, ui.isHot('library', 'only', name)
			if on or hot:
				kit.raised(ui, round(x) + 1, y, round(w) - 2, 24, 3, G.raised if on else G.control)
			p.icon(name or 'all', round(x + (w - 16) / 2), y + 4, 16, ui.theme['category'][name][1] if name else G.ink if on or hot else G.dim)
			label = ui.theme['category'][name][0] if name else 'All effects'
			ui.hit(('library', 'only', name), x, y, w, 24, title=label, cursor='linkselect',
			       help='Shows only these. Click again for all.' if name else 'Shows every category.',
			       click=lambda e, name=name: ui.setView(category='' if ui.view['category'] == name else name,
			                                             scroll={**ui.view['scroll'], 'library': 0}))

	def _found(self, effects: dict, view: dict) -> dict:
		words, found = view['filter'].lower().split(), {}
		for effect in effects.values():
			label = self.ui.theme['category'].get(effect.category, (effect.category,))[0]
			text = ' '.join((effect.label, effect.type, effect.help, label)).lower()
			if all(word in text for word in words) and view['category'] in ('', effect.category):
				found.setdefault(effect.category, []).append(effect)
		# Names that match come before descriptions that do.
		if words:
			for group in found.values():
				group.sort(key=lambda e: not all(word in e.label.lower() for word in words))
		return found

	def _list(self, p: Any, kit: Any, at: Any, view: dict, effects: dict, top: int) -> None:
		ui, G, found = self.ui, self.ui.G, self._found(effects, view)
		h, w = at.body - top, at.left
		if not found:
			self._nothing(p, kit, top, w)
			return
		columns = max(1, int((w - 2 * EDGE + GAP) // (88 + GAP))) if view['grid'] else 1
		cell = (w - 2 * EDGE - GAP * (columns - 1)) / columns
		tall = round(cell * 9 / 16) + 24 if view['grid'] else 30
		closed = () if view['filter'] or view['category'] else view['closed']
		content = 6 + sum(40 + (0 if c in closed else -(-len(group) // columns) * tall) for c, group in found.items())
		offset = ui.scroll('library', content, h)
		kit.wheel(ui, ('library', 'all'), 'library', 0, top, w, h, content)
		p.pushClip(0, top, w, h)
		y = top + 2 - round(offset)
		for category, group in found.items():
			if p.visible(y, 32):
				self._group(p, y, w, category, len(group), category in closed)
			y += 32
			if category not in closed:
				for i, effect in enumerate(group):
					x, line = EDGE + (i % columns) * (cell + GAP), y + i // columns * tall
					if p.visible(line - 4, tall + 4):
						(self._card if view['grid'] else self._row)(p, kit, effect, round(x), line, round(cell), tall)
				y += -(-len(group) // columns) * tall
			y += 8
		p.popClip()
		kit.scrollbar(ui, 'library', w - 8, top, h, content, offset)

	def _group(self, p: Any, y: int, w: int, category: str, count: int, closed: bool) -> None:
		ui, G = self.ui, self.ui.G
		label, color = ui.theme['category'][category]
		hot = ui.isHot('library', 'group', category)
		p.icon('right' if closed else 'down', 10, y + 7, 12, G.ink if hot else G.dim)
		p.text(label, 26, y + 13, 'strong', G.ink if hot else G.text)
		p.text(str(count), w - 14, y + 13, 'label', G.faint, 'right')
		p.box(26, y + 23, 14, 2, color, r=1)

		def click(e: Any) -> None:
			now = ui.view['closed']
			ui.setView(closed=[c for c in now if c != category] if category in now else [*now, category])

		ui.hit(('library', 'group', category), 0, y, w - 10, 28, title=label, help='Click to fold or unfold.',
		       cursor='linkselect', click=click)

	def _card(self, p: Any, kit: Any, effect: Any, x: int, y: int, w: int, tall: int) -> None:
		ui, G, h = self.ui, self.ui.G, tall - 24
		hot = ui.isHot('library', 'effect', effect.type)
		if hot:
			p.box(x - 4, y - 4, w + 8, tall, G.hover, r=5)
		kit.picture(ui, effect, x, y, w, h)
		if hot:
			p.box(x, y, w, h, r=3, border=235)
			self._plus(p, x + w - 22, y + 4)
		p.text(effect.label, x + 1, y + h + 10, 'label', G.ink if hot else G.dim + 22, w=w)
		self._hit(effect, x - 4, y - 4, w + 8, tall)

	def _row(self, p: Any, kit: Any, effect: Any, x: int, y: int, w: int, tall: int) -> None:
		ui, G = self.ui, self.ui.G
		hot = ui.isHot('library', 'effect', effect.type)
		if hot:
			p.box(x - 6, y, w + 8, tall, G.hover, r=4)
		kit.picture(ui, effect, x, y + 3, 42, 24, 2)
		p.text(effect.label, x + 52, y + tall / 2, 'body', G.ink if hot else G.text, w=w - 52 - (24 if hot else 0))
		if hot:
			self._plus(p, x + w - 20, y + 6)
		self._hit(effect, x - 6, y, w + 8, tall)

	def _plus(self, p: Any, x: int, y: int) -> None:
		p.box(x, y, 18, 18, 235, r=9)
		p.icon('plus', x + 2, y + 2, 14, 20, 1.6)

	def _hit(self, effect: Any, x: int, y: int, w: int, h: int) -> None:
		ui = self.ui

		def drag(e: Any) -> None:
			ui.panel('stack').dragTo(e, {'type': effect.type, 'label': effect.label, 'category': effect.category})

		ui.hit(('library', 'effect', effect.type), x, y, w, h, title=effect.label, help=effect.help,
		       keys='Click to add   Drag onto the stack', cursor='linkselect', click=lambda e: ui.addEffect(effect.type),
		       drag=drag, release=lambda e: ui.panel('stack').drop(e))

	def _nothing(self, p: Any, kit: Any, top: int, w: int) -> None:
		ui, G, view = self.ui, self.ui.G, self.ui.view
		p.icon('search', w / 2 - 12, top + 56, 24, G.faint, 1.5)
		p.text('No effect matches', w / 2, top + 100, 'strong', G.text, 'center')
		p.text(p.fit('\u201c%s\u201d' % view['filter'], 'body', w - 40), w / 2, top + 119, 'body', G.dim, 'center')
		inside = ui.theme['category'][view['category']][0] if view['category'] else ''
		if inside:
			p.text('in %s' % inside, w / 2, top + 137, 'label', G.dim, 'center')
		kit.button(ui, ('library', 'again'), 'Show all effects', w / 2 - 54, top + 156, 108, 24, 'Show all effects',
		           'Forgets the search and the category.', lambda e: ui.setView(filter='', category=''))
