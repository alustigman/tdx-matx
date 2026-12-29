"""The line at the bottom: what is under the mouse and how to use it, or what is wrong."""
from typing import Any


class Panel:
	def __init__(self, ui: Any) -> None:
		self.ui = ui

	def draw(self, p: Any) -> None:
		ui, at, G = self.ui, self.ui.layout(), self.ui.G
		status = ui.stack().par.Status.eval()
		hit = next((h for h in reversed(ui.hits) if h.id == (ui.active or ui.hover)), None)
		y, middle = at.body, at.body + 12.5
		p.box(0, y, at.width, 24, G.header - 7, G.header - 8)
		if status.startswith('Error'):
			p.box(0, y, at.width, 24, [74, 40, 34])
			p.icon('warn', 12, y + 4, 16, ui.C.warn)
			p.text(status, 36, middle, 'label', [250, 208, 194], w=at.width - 50)
			ui.hit(('status', 'error'), 0, y, at.width, 24, title='Error', help=status)
		elif hit is None:
			p.text(status, 14, middle, 'label', G.dim)
		p.box(0, y, at.width, 1, G.gap)
		p.box(0, y + 1, at.width, 1, 255, a=0.05)
		if hit is None or status.startswith('Error'):
			return
		keys = p.width(hit.keys, 'label') if hit.keys else 0
		used = p.text(hit.title, 14, middle, 'label', G.text)
		p.text(hit.help, 14 + used + 9, middle, 'label', G.dim, w=max(at.width - used - keys - 60, 40))
		p.text(hit.keys, at.width - 14, middle, 'label', G.faint + 14, 'right')
