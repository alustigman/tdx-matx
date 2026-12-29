"""The image: the result, the original or both beside a line that can be moved. The wheel zooms, dragging
moves an image that is larger than its place. Under it the editor of the selected effect."""
from typing import Any

MARGIN = 16


class Panel:
	def __init__(self, ui: Any) -> None:
		self.ui = ui

	def draw(self, p: Any) -> None:
		ui, at = self.ui, self.ui.layout()
		stack, view = ui.stack(), ui.view
		image = stack.op('out1')
		size, bypass = (max(image.width, 1), max(image.height, 1)), bool(stack.par.Bypass.eval())
		key = (at.x, at.w, at.body, at.editor, size, bypass, view['split'], view['wipe'], view['zoom'], view['pan'],
		       view['library'], ui.hotIn('viewer'), ui.picking is not None)
		ui.cached(('viewer',), key, lambda: self._draw(p, at, size, bypass))
		if at.editor:
			self._editor(p, at)

	def place(self, at: Any, size: tuple) -> tuple:
		"""Where the image is: x, y, width, height and how large a pixel of it is"""
		view, h = self.ui.view, at.body - at.head - at.editor
		fit = min((at.w - 2 * MARGIN) / size[0], (h - 2 * MARGIN) / size[1])
		scale = view['zoom'] or fit
		w, t = size[0] * scale, size[1] * scale
		px, py = view['pan'] if view['zoom'] else (0, 0)
		# It cannot leave its place, one that fits stays in the middle.
		roomX, roomY = max(0, (w - at.w) / 2 + MARGIN), max(0, (t - h) / 2 + MARGIN)
		px, py = max(-roomX, min(roomX, px)), max(-roomY, min(roomY, py))
		return round(at.x + (at.w - w) / 2 + px), round(at.head + (h - t) / 2 + py), round(w), round(t), scale

	def _draw(self, p: Any, at: Any, size: tuple, bypass: bool) -> None:
		ui, kit, G, view = self.ui, self.ui.kit(), self.ui.G, self.ui.view
		h = at.body - at.head - at.editor
		kit.header(ui, at.x, at.w)
		x = at.x + 8
		kit.iconButton(ui, ('viewer', 'library'), 'panel', x, 6, 'Effects', 'Hides or shows the effects on the left.',
		               lambda e: ui.setView(library=not ui.view['library']), on=False,
		               color=None if view['library'] else G.faint)
		split = view['split'] and not bypass
		kit.segments(ui, ('viewer', 'show'), x + 32, 6, 186, 24, [
			('Result', 'Shows the image with all effects.'), ('Split', 'Shows the original beside the result. Drag the line.'),
			('Original', 'Shows the image without the effects, also in the output.')], 2 if bypass else 1 if split else 0, self._show)
		ix, iy, iw, ih, scale = self.place(at, size)
		right = at.x + at.w
		actual = abs(scale - 1) < 1e-3
		kit.segments(ui, ('viewer', 'zoom'), right - 150, 6, 90, 24, [
			('Fit', 'Shows the whole image.'), ('1:1', 'Shows every pixel of the image as one on the screen.')],
			0 if not view['zoom'] else 1 if actual else -1, lambda i: ui.setView(zoom=float(i), pan=(0, 0)))
		p.text('%d%%' % round(scale * 100), right - 14, 18, 'label', G.dim, 'right')
		if at.w > 560:
			p.text('%d \u00d7 %d' % size, (x + 218 + right - 150) / 2, 18, 'label', G.faint, 'center')

		p.box(at.x, at.head, at.w, h, G.viewer)
		p.pushClip(at.x, at.head, at.w, h)
		p.shadow(ix, iy, iw, ih, 2, 16, 0.55, 4)
		p.box(ix - 1, iy - 1, iw + 2, ih + 2, 8)
		p.image(1, ix, iy, iw, ih)
		self._hits(at, size, h, iw > at.w or ih > h)
		if split:
			self._split(p, kit, at, h, ix, iy, iw, ih)
		p.popClip()

	def _split(self, p: Any, kit: Any, at: Any, h: int, x: int, y: int, w: int, t: int) -> None:
		ui, G, wipe = self.ui, self.ui.G, self.ui.view['wipe']
		line = round(x + w * wipe)
		p.pushClip(at.x, at.head, max(line - at.x, 0), h)
		p.image(2, x, y, w, t)
		p.popClip()
		low, high = max(y, at.head), min(y + t, at.head + h)
		hot = ui.isHot('viewer', 'wipe')
		p.box(line - 2, low, 5, high - low, 0, a=0.22)
		p.box(line - 1, low, 3, high - low, 0, a=0.3)
		p.box(line, low, 1, high - low, 245)
		middle = (low + high) / 2
		p.shadow(line - 9, middle - 14, 19, 28, 9.5, 5, 0.6, 1)
		p.box(line - 9, middle - 14, 19, 28, 245 if hot else G.knob + 6, 226 if hot else G.knob - 12, r=9.5)
		for d in (-2, 2):
			p.box(line + d, middle - 5, 1, 10, 60)
		left, right = max(x, at.x) + 8, min(x + w, at.x + at.w) - 8
		for text, tx in (('Original', left), ('Result', right - p.width('Result', 'label') - 12)):
			wide = p.width(text, 'label') + 12
			if tx + wide < line - 8 if text == 'Original' else tx > line + 8:
				p.box(tx, low + 8, wide, 18, 12, r=3, a=0.62)
				p.text(text, tx + 6, low + 17, 'label', 230)

		def drag(e: Any) -> None:
			ui.setView(wipe=max(0.0, min(1.0, (e.x - x) / w)))

		ui.hit(('viewer', 'wipe'), line - 9, low, 19, high - low, title='Split',
		       help='Original on the left, result on the right.', keys='Drag to move   Double-click for the middle',
		       cursor='arrowLeftRight', drag=drag, double=lambda e: ui.setView(wipe=0.5))

	def _hits(self, at: Any, size: tuple, h: int, larger: bool) -> None:
		ui = self.ui

		def pan(e: Any) -> None:
			view = ui.view
			if view['zoom']:
				x, y, w, t, _ = self.place(at, size)
				middle = at.x + (at.w - w) / 2, at.head + (h - t) / 2
				ui.setView(pan=(x - middle[0] + e.dx, y - middle[1] + e.dy))

		def zoom(e: Any) -> None:
			self.zoomAt(at, size, e.x, e.y, 1.15 ** e.steps)

		def pick(e: Any) -> None:
			if ui.picking is not None:
				picking, ui.picking = ui.picking, None
				color = self._colorAt(at, size, e.x, e.y)
				if color is not None:
					picking(color)
				ui.touch()

		ui.hit(('viewer', 'pan'), at.x, at.head, at.w, h, title='Pick a colour' if ui.picking else 'Image',
		       help='Click the colour in the image.' if ui.picking else 'What comes out of the stack.',
		       keys='Click to pick' if ui.picking else 'Wheel zooms   Drag moves   Double-click fits',
		       cursor='arrowAll' if larger else 'pointer', drag=None if ui.picking else pan, wheel=zoom, click=pick,
		       double=None if ui.picking else lambda e: ui.setView(zoom=0.0 if ui.view['zoom'] else 1.0, pan=(0, 0)))

	def zoomAt(self, at: Any, size: tuple, x: float, y: float, by: float) -> None:
		"""Zooms so that the place under the mouse stays there."""
		ix, iy, iw, ih, scale = self.place(at, size)
		new = max(0.05, min(32.0, scale * by))
		if abs(new - 1) < 0.06:
			new = 1.0
		u, v = (x - ix) / iw, (y - iy) / ih
		h = at.body - at.head - at.editor
		w, t = size[0] * new, size[1] * new
		self.ui.setView(zoom=new, pan=(x - u * w - at.x - (at.w - w) / 2, y - v * t - at.head - (h - t) / 2))

	def _colorAt(self, at: Any, size: tuple, x: float, y: float) -> Any:
		ix, iy, iw, ih, _ = self.place(at, size)
		u, v = (x - ix) / iw, (y - iy) / ih
		if not (0 <= u < 1 and 0 <= v < 1):
			return None
		view, stack = self.ui.view, self.ui.stack()
		image = stack.op('in1') if view['split'] and not stack.par.Bypass.eval() and u < view['wipe'] else stack.op('out1')
		return image.sample(u=u, v=1 - v)[:3]

	def _show(self, i: int) -> None:
		self.ui.stack().par.Bypass = i == 2
		self.ui.setView(split=i == 1)

	def _editor(self, p: Any, at: Any) -> None:
		ui, kit = self.ui, self.ui.kit()
		p.box(at.x, at.editorTop, at.w, at.editor, ui.G.panel)
		kit.bar(ui, at.x, at.editorTop, at.w, 30)
		p.image(3, at.x, at.editorTop + 30, at.w, at.editor - 30)
		ui.ownerComp.op('editor').ext.Editor.draw(p, at.x, at.editorTop, at.w, at.editor)
		hot = ui.isHot('viewer', 'size')
		p.box(at.x + at.w / 2 - 14, at.editorTop, 28, 1, ui.G.ink if hot else ui.G.selected)
		ui.hit(('viewer', 'size'), at.x, at.editorTop - 3, at.w, 7, title='Editor', help='Drag to make it larger or smaller.',
		       keys='Double-click resets', cursor='arrowUpDown', double=lambda e: ui.setView(editorHeight=0),
		       drag=lambda e: ui.setView(editorHeight=max(1, at.body - e.y)))
