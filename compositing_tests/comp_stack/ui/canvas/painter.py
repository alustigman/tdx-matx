"""Draws the panel as a list of shapes that shapes.glsl renders. One Painter method per kind of shape,
coordinates in pixels from the top left corner, colours from 0 to 255 as a grey or as (r, g, b).

Nothing in here knows about the effect stack. The theme (theme.json) gives the fonts and the icons.
"""
from typing import Any, Optional

import numpy as np

COLUMNS = 28            # floats per shape, seven texels
BOX, GLYPH, LINE, IMAGE, SHADOW, SATURATION, HUES, CHECKER = range(8)
THUMBS, RESULT, ORIGINAL, GRAPH = range(4)      # images
NOWHERE = (-1e5, -1e5, 1e5, 1e5)

# The sheet of letters: every one of CHARS in its own cell, PEN from its left end and BASE above its
# bottom. EM is the font size in it.
CHARS = ''.join(chr(c) for c in range(33, 127)) + '\u00d7\u00b0\u00b1\u2013\u2019\u201c\u201d\u2026\u00b7'
EM, CELL_W, CELL_H, PEN, BASE, PER_ROW = 64, 88, 96, 12, 28, 16
SHEET = (CELL_W * PER_ROW, CELL_H * -(-len(CHARS) // PER_ROW))
# TouchDesigner only draws the regular weight of a variable font. The others are made from it: how
# much bolder the strokes are in pixels of the sheet, how wide the letters, space between them in em.
WEIGHTS = {'SemiLight': (-0.25, 1.0, 0.0), 'Regular': (0.35, 1.0, 0.0), 'SemiBold': (1.5, 1.0, 0.014),
           'SemiCondensed': (0.35, 0.91, 0.0)}


def letter_rows() -> list:
	"""The Specification DAT of the Text TOP that draws the sheet, with y at the baseline"""
	rows = [['x', 'y', 'text']]
	for i, ch in enumerate(CHARS):
		rows.append([CELL_W * (i % PER_ROW) + PEN, SHEET[1] - CELL_H * (i // PER_ROW + 1) + BASE, ch])
	return rows


class Letters:
	"""Widths of the letters, from the Text TOP that draws them."""

	def __init__(self, sheet: textTOP) -> None:
		self._measure = lambda text: sheet.evalTextSize(text)[0] / EM
		self.advance = {ch: self._measure(ch) for ch in CHARS}
		self.advance[' '] = self._measure('H H') - self._measure('HH')
		self._kern = {}

	def kern(self, a: str, b: str) -> float:
		pair = a + b
		if pair not in self._kern:
			known = ' ' not in pair and a in self.advance and b in self.advance
			self._kern[pair] = self._measure(pair) - self.advance[a] - self.advance[b] if known else 0.0
		return self._kern[pair]


class Painter:
	def __init__(self, theme: dict, letters: Letters) -> None:
		self.theme, self.letters = theme, letters
		self.rows = np.zeros((4096, COLUMNS), np.float32)
		self.count = 0
		self._clips = [NOWHERE]
		self._runs, self._icons, self._widths = {}, {}, {}
		self._colors = {}

	# Clipping and recording

	def pushClip(self, x: float, y: float, w: float, h: float) -> None:
		a = self._clips[-1]
		self._clips.append((max(a[0], x), max(a[1], y), min(a[2], x + w), min(a[3], y + h)))

	def popClip(self) -> None:
		self._clips.pop()

	def clip(self) -> tuple:
		return self._clips[-1]

	def visible(self, y: float, h: float) -> bool:
		"""Whether anything of these lines can be seen."""
		return y < self._clips[-1][3] and y + h > self._clips[-1][1]

	def record(self) -> int:
		return self.count

	def recorded(self, start: int) -> np.ndarray:
		"""What was drawn since record(), to draw() again."""
		return self.rows[start:self.count].copy()

	def draw(self, rows: np.ndarray) -> None:
		start = self._room(len(rows))
		self.rows[start:self.count] = rows

	def clear(self) -> None:
		self.count = 0
		self._clips = [NOWHERE]

	# Shapes

	def box(self, x: float, y: float, w: float, h: float, fill: Any = None, to: Any = None, r: float = 0,
	        border: Any = None, bw: float = 1, a: float = 1, ba: float = 1) -> None:
		"""`to` is the colour at the bottom, the border runs inside."""
		c = self._rgb(fill) if fill is not None else (0, 0, 0)
		alpha = a if fill is not None else 0
		self._add(x, y, x + w, y + h, BOX, r, bw if border is not None else 0, 0, *c, alpha,
		          *(self._rgb(to) if to is not None else c), alpha,
		          *(self._rgb(border) if border is not None else c), ba)

	def shadow(self, x: float, y: float, w: float, h: float, r: float, blur: float, a: float, dy: float = 0) -> None:
		self._add(x, y + dy, x + w, y + h + dy, SHADOW, r, 0, blur, 0, 0, 0, a, 0, 0, 0, a, 0, 0, 0, 0)

	def line(self, x0: float, y0: float, x1: float, y1: float, width: float, color: Any, a: float = 1) -> None:
		c, k = self._rgb(color), width * 0.5
		self._add(min(x0, x1) - k, min(y0, y1) - k, max(x0, x1) + k, max(y0, y1) + k, LINE, 0, width, 0,
		          *c, a, *c, a, 0, 0, 0, 0, (x0, y0, x1, y1))

	def image(self, which: int, x: float, y: float, w: float, h: float, uv: tuple = (0, 0, 1, 1), r: float = 0,
	          a: float = 1, border: Any = None, ba: float = 1) -> None:
		self._add(x, y, x + w, y + h, IMAGE, r, 1 if border is not None else 0, which, 0, 0, 0, a, 0, 0, 0, a,
		          *self._rgb(border or 0), ba, uv)

	def special(self, kind: int, x: float, y: float, w: float, h: float, r: float = 0, value: float = 0) -> None:
		"""SATURATION, HUES or CHECKER"""
		self._add(x, y, x + w, y + h, kind, r, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, *self._rgb(8), 1, (value, 0, 0, 0))

	def text(self, text: str, x: float, middle: float, style: str = 'body', color: Any = 255, align: str = 'left',
	         w: float = 0, a: float = 1) -> float:
		"""One line, its capitals centred on `middle`. With a width it ends in an ellipsis when it is
		too long. Returns how wide it is."""
		text = self.fit(text, style, w) if w else text
		run, width = self._run(text, style)
		if not len(run):
			return width
		x -= width if align == 'right' else width * 0.5 if align == 'center' else 0
		if align == 'center':
			x = round(x * 2) / 2
		size = self.theme['text'][style][1]
		base = round(middle + size * 0.355)
		start = self._room(len(run))
		out = self.rows[start:self.count]
		out[:] = run
		out[:, 0:4] += (x, base, x, base)
		c = self._rgb(color)
		out[:, 8:16] = (*c, a, *c, a)
		out[:, 20:24] = self._clips[-1]
		return width

	def width(self, text: str, style: str = 'body') -> float:
		key = (text, style)
		if key not in self._widths:
			if len(self._widths) > 4000:
				self._widths.clear()
			_, wide, space = WEIGHTS[self.theme['text'][style][0]]
			advance, total = self.letters.advance, 0.0
			for i, ch in enumerate(text):
				total += advance.get(ch, 0.5) + space + (self.letters.kern(text[i - 1], ch) if i else 0.0)
			self._widths[key] = total * wide * self.theme['text'][style][1]
		return self._widths[key]

	def fit(self, text: str, style: str, w: float) -> str:
		if self.width(text, style) <= w:
			return text
		while text and self.width(text + '\u2026', style) > w:
			text = text[:-1]
		return text.rstrip() + '\u2026'

	def wrap(self, text: str, style: str, w: float, lines: int) -> list:
		out, line = [], ''
		words = text.split()
		for i, word in enumerate(words):
			longer = (line + ' ' + word).strip()
			if self.width(longer, style) <= w or not line:
				line = longer
			elif len(out) == lines - 1:
				return out + [self.fit(' '.join([line] + words[i:]), style, w)]
			else:
				out.append(line)
				line = word
		return out + [line] if line else out

	def icon(self, name: str, x: float, y: float, size: float, color: Any, weight: float = 1.25, a: float = 1) -> None:
		"""The icons are lines, circles and boxes on a grid of 16, see theme.json."""
		k = size / 16
		for kind, *v in self.theme['icon'][name]:
			v = [n * k for n in v]
			if kind == 'l':
				self.line(x + v[0], y + v[1], x + v[2], y + v[3], weight, color, a)
			elif kind == 'p':
				for i in range(0, len(v) - 2, 2):
					self.line(x + v[i], y + v[i + 1], x + v[i + 2], y + v[i + 3], weight, color, a)
			elif kind == 'o':
				r = v[2] + weight / 2
				self.box(x + v[0] - r, y + v[1] - r, 2 * r, 2 * r, r=r, border=color, bw=weight, ba=a)
			elif kind == 'd':
				self.box(x + v[0] - v[2], y + v[1] - v[2], 2 * v[2], 2 * v[2], color, r=v[2], a=a)
			elif kind == 'r':
				h = weight / 2
				self.box(x + v[0] - h, y + v[1] - h, v[2] + weight, v[3] + weight, r=v[4] + h, border=color, bw=weight, ba=a)

	# Private

	def _rgb(self, color: Any) -> tuple:
		if isinstance(color, (int, float)):
			v = color / 255
			return v, v, v
		return color[0] / 255, color[1] / 255, color[2] / 255

	def _room(self, count: int) -> int:
		start = self.count
		while start + count > len(self.rows):
			self.rows = np.vstack([self.rows, np.zeros_like(self.rows)])
		self.count += count
		return start

	def _add(self, *values: Any) -> None:
		more = values[20] if len(values) > 20 else (0, 0, 0, 0)
		self.rows[self._room(1)] = values[:20] + self._clips[-1] + tuple(more)

	def _run(self, text: str, style: str) -> tuple:
		"""The shapes of a text whose baseline starts at 0, 0, and its width."""
		key = (text, style)
		if key in self._runs:
			return self._runs[key]
		if len(self._runs) > 2000:
			self._runs.clear()
		face, size = self.theme['text'][style]
		bolder, wide, space = WEIGHTS[face]
		scale, rows, pen = EM / size, [], 0.0
		for i, ch in enumerate(text):
			pen += self.letters.kern(text[i - 1], ch) * size * wide if i else 0.0
			index = CHARS.find(ch)
			if index >= 0:
				cx, cy = CELL_W * (index % PER_ROW), SHEET[1] - CELL_H * (index // PER_ROW + 1)
				x0, y0 = pen - 6 / scale * wide, -(CELL_H - BASE - 6) / scale
				x1, y1 = pen + (min(self.letters.advance[ch] * EM + 6, CELL_W - PEN - 2)) / scale * wide, (BASE - 6) / scale
				rows.append((x0, y0, x1, y1, GLYPH, bolder, 0, 0) + (0,) * 16 +
				            (cx + PEN - 6, cy + CELL_H - 6, scale / wide, -scale))
			pen += (self.letters.advance.get(ch, 0.5) + space) * size * wide
		self._runs[key] = np.array(rows, np.float32).reshape(-1, COLUMNS), self.width(text, style)
		return self._runs[key]
