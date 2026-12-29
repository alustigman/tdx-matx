"""The controls and surfaces the parts of the panel are made of. They draw with the Painter and leave
the hits that make them work. Every function gets the StackUIExt first."""
import ast
import math
from typing import Any, Callable, Optional


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
	return max(low, min(high, value))


# Surfaces

def well(ui: Any, x: float, y: float, w: float, h: float, r: float = 3, fill: Any = None) -> None:
	"""Something sunken: light catches its lower edge."""
	ui.painter.box(x, y + 1, w, h, 255, r=r, a=0.045)
	ui.painter.box(x, y, w, h, ui.G.track if fill is None else fill, r=r, border=9)


def raised(ui: Any, x: float, y: float, w: float, h: float, r: float = 3, fill: Optional[int] = None) -> None:
	fill = ui.G.control if fill is None else fill
	ui.painter.shadow(x, y, w, h, r, 2, 0.35, 1)
	ui.painter.box(x, y, w, h, fill + 3, fill - 1, r=r, border=14)
	ui.painter.box(x + r, y + 1, w - 2 * r, 1, 255, a=0.07)


def floating(ui: Any, x: float, y: float, w: float, h: float) -> None:
	"""A menu or another popup"""
	r = ui.theme['radius']['float']
	ui.painter.shadow(x, y, w, h, r, 16, 0.6, 6)
	ui.painter.box(x, y, w, h, ui.G.control + 5, ui.G.control, r=r, border=10)
	ui.painter.box(x + r, y + 1, w - 2 * r, 1, 255, a=0.09)


def header(ui: Any, x: float, w: float) -> None:
	p, G = ui.painter, ui.G
	p.box(x, 0, w, 36, G.header + 1, G.header - 1)
	p.box(x, 35, w, 1, G.gap)
	p.box(x, 0, w, 1, 255, a=0.05)


def bar(ui: Any, x: float, y: float, w: float, h: float) -> None:
	p, G = ui.painter, ui.G
	p.box(x, y, w, h, G.header + 1, G.header - 1)
	p.box(x, y - 1, w, 1, G.gap)
	p.box(x, y, w, 1, 255, a=0.06)
	p.box(x, y + h - 1, w, 1, G.gap)


# Controls

def iconButton(ui: Any, id: tuple, icon: str, x: float, y: float, title: str, help: str, click: Callable,
               on: bool = False, size: float = 24, color: Any = None) -> None:
	hot = ui.isHot(*id)
	if on:
		well(ui, x, y, size, size)
	elif hot:
		raised(ui, x, y, size, size, fill=ui.G.hover)
	ui.painter.icon(icon, x + (size - 16) / 2, y + (size - 16) / 2, 16,
	                color or (ui.G.ink if on or hot else ui.G.dim))
	ui.hit(id, x, y, size, size, title=title, help=help, click=click, cursor='linkselect')


def button(ui: Any, id: tuple, text: str, x: float, y: float, w: float, h: float, title: str, help: str,
           click: Callable, color: Any = None) -> None:
	hot = ui.isHot(*id)
	raised(ui, x, y, w, h, fill=ui.G.hover if hot else ui.G.control)
	ui.painter.text(text, x + w / 2, y + h / 2, 'label', color or (ui.G.ink if hot else ui.G.text), 'center')
	ui.hit(id, x, y, w, h, title=title, help=help, click=click, cursor='linkselect')


def segments(ui: Any, id: tuple, x: float, y: float, w: float, h: float, items: list, on: int,
             pick: Callable) -> None:
	"""One of a few. `items` are (text, help), `pick` gets the number of the one clicked."""
	G = ui.G
	well(ui, x, y, w, h, 4)
	k = (w - 4) / len(items)
	for i, (text, help) in enumerate(items):
		at, hot = x + 2 + i * k, ui.isHot(*id, i)
		if i == on:
			raised(ui, at, y + 2, k, h - 4, 3, G.raised)
		ui.painter.text(text, at + k / 2, y + h / 2, 'label', G.ink if i == on or hot else G.dim, 'center')
		ui.hit((*id, i), at, y, k, h, title=text, help=help, click=lambda e, i=i: pick(i), cursor='linkselect')


def scrollbar(ui: Any, name: str, x: float, y: float, h: float, content: float, offset: float, step: float = 60) -> None:
	"""The wheel anywhere on the panel is up to the panel, this is the bar itself."""
	if content <= h + 0.5:
		return
	id, room = ('scroll', name), h - 8
	size = max(room * h / content, 28)
	per = (content - h) / (room - size)
	hot = ui.isHot(*id)
	top = y + 4 + offset / per
	ui.painter.box(x + (0 if hot else 1), top, 5 if hot else 3, size, ui.G.fill if hot else ui.G.selected + 6, r=2.5 if hot else 1.5)
	start = {}

	def press(e: Any) -> None:
		at = clamp(offset, 0, content - h)
		if not top <= e.y <= top + size:
			at = clamp((e.y - y - 4 - size / 2) * per, 0, content - h)
			ui.scrollTo(name, at)
		start.update(y=e.y, at=at)

	ui.hit(id, x - 4, y, 12, h, press=press,
	       drag=lambda e: ui.scrollTo(name, clamp(start['at'] + (e.y - start['y']) * per, 0, content - h)))


def wheel(ui: Any, id: tuple, name: str, x: float, y: float, w: float, h: float, content: float) -> None:
	"""Makes a place scroll with the mouse wheel. Comes before what is in it."""
	ui.hit(id, x, y, w, h, wheel=lambda e: ui.scrollTo(name, clamp(
		ui.scroll(name, content, h) - e.steps * 56, 0, max(0, content - h))))


# Parameters

def locked(pars: Any) -> bool:
	"""Whether something else than the user sets these: dragging must not touch them."""
	return any(q.mode != ParMode.CONSTANT or q.readOnly for q in pars)


def decimals(par: Any, value: float) -> str:
	if par.style == 'Int' or par.isInt:
		return str(int(round(value)))
	if abs(par.normMax - par.normMin) >= 50:
		return '%.1f' % value
	return '%.3f' % value if 0 < abs(value) < 0.0095 else '%.2f' % (value + 0.0)


def drivenBy(ui: Any, par: Any) -> tuple:
	"""What sets a parameter other than the user: short name, colour, explanation. Empty if nothing."""
	if par.mode == ParMode.EXPRESSION:
		return 'fx', ui.C.expression, 'Follows the expression %s' % par.expr
	if par.mode == ParMode.EXPORT:
		return 'ex', ui.C.export, 'Exported from %s' % (par.exportOP.path if par.exportOP else 'a CHOP')
	if par.mode == ParMode.BIND:
		return 'bd', ui.C.bind, 'Bound to %s' % par.bindExpr
	return ()


def setPar(par: Any, value: float) -> None:
	"""Sets a number the way dragging does: within the range, and only if nothing else sets it."""
	if locked([par]):
		return
	low, high = min(par.normMin, par.normMax), max(par.normMin, par.normMax)
	value = clamp(value, low, high)
	par.val = int(round(value)) if par.isInt else value


def typed(par: Any, text: str) -> None:
	"""Sets what was typed: a number, a calculation like 1/3, or an expression after an equals sign.
	What cannot be read changes nothing."""
	text = text.strip()
	if not text or par.mode in (ParMode.EXPORT, ParMode.BIND) or par.readOnly:
		return
	if text.startswith('='):
		if par.mode == ParMode.EXPRESSION and par.expr == text[1:].strip():
			return
		before = par.mode, par.expr, par.val
		try:
			par.expr = text[1:].strip()
			par.eval()
		except Exception:
			mode, par.expr, value = before
			if mode == ParMode.CONSTANT:
				par.val = value
		return
	value = calculate(text)
	if value is None:
		return
	par.val = int(round(value)) if par.isInt else value


def calculate(text: str) -> Optional[float]:
	"""The value of numbers with + - * / % ** and brackets, None for anything else."""
	operators = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
	             ast.Div: lambda a, b: a / b, ast.Mod: lambda a, b: a % b, ast.Pow: lambda a, b: a ** b}

	def value(node: Any) -> float:
		if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
			return node.value
		if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
			return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
		if isinstance(node, ast.BinOp) and type(node.op) in operators:
			a, b = value(node.left), value(node.right)
			if isinstance(node.op, ast.Pow) and (abs(a) > 1e4 or abs(b) > 16):
				raise ValueError
			return operators[type(node.op)](a, b)
		raise ValueError
	try:
		result = float(value(ast.parse(text.replace(',', '.'), mode='eval').body))
	except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
		return None
	return result if math.isfinite(result) else None


def reset(pars: Any) -> None:
	"""To the defaults, unless something else sets them."""
	for q in pars:
		if not locked([q]):
			q.reset()


def scrub(ui: Any, id: tuple, par: Any, x: float, y: float, w: float, pre: str = '', tint: Any = None,
          off: bool = False, about: Optional[dict] = None) -> None:
	"""A number: drag it sideways, click it to type."""
	p, G, box = ui.painter, ui.G, (x, y, w, 19)
	hot, driven = ui.isHot(*id) and not off, drivenBy(ui, par)
	well(ui, *box, 3, G.track if not hot else G.track + 7)
	if ui.typing(box):
		p.box(*box, r=3, border=G.fill)
	elif hot or driven:
		p.box(*box, r=3, border=driven[1] if driven else G.raised, ba=0.55 if driven else 1)
	if tint:
		p.box(x + 3, y + 16, w - 6, 1.5, tint, r=1, a=0.35 if off else 0.8)
	if driven and w >= 44:
		p.text(driven[0], x + 6, y + 9.5, 'label', driven[1])
	elif pre:
		p.text(pre, x + 6, y + 9.5, 'label', G.faint)
	if not ui.typing(box):
		p.text(decimals(par, par.eval()), x + w - 6, y + 9.5, 'value',
		       G.faint if off else driven[1] if driven else G.ink if hot else G.text, 'right')
	if off:
		return
	state = {}

	def drag(e: Any) -> None:
		if 'at' not in state or locked([par]):
			return
		state['at'] += e.dx * (0.1 if e.fine else 1) * (par.normMax - par.normMin) / 260
		setPar(par, state['at'])

	def click(e: Any) -> None:
		if par.mode in (ParMode.EXPORT, ParMode.BIND) or par.readOnly:
			return
		text = '=' + par.expr if par.mode == ParMode.EXPRESSION else decimals(par, par.eval()) \
			if par.isInt else ('%.4f' % par.eval()).rstrip('0').rstrip('.')
		ui.openEntry(*box, text, lambda t: typed(par, t), align='right')

	ui.hit(id, *box, **{'keys': 'Click to type   Drag to change   Shift fine', **(about or {})},
	       cursor='arrowLeftRight', press=lambda e: state.update(at=par.eval()), drag=drag, click=click)


def slider(ui: Any, id: tuple, par: Any, x: float, middle: float, w: float, off: bool = False,
           about: Optional[dict] = None) -> None:
	"""The fill runs from the default to the value, so it shows what was changed."""
	p, G = ui.painter, ui.G
	low, span = par.normMin, (par.normMax - par.normMin) or 1
	place = lambda v: clamp((v - low) / span)
	left, room, value = x + 5, w - 10, place(par.eval())
	default = par.default if isinstance(par.default, (int, float)) and not par.defaultExpr else par.eval()
	start = place(default)
	fixed, hot = off or locked([par]), ui.isHot(*id)
	well(ui, left - 3, middle - 2, room + 6, 4, 2, G.track - 3)
	a, b = min(value, start), max(value, start)
	if b - a > 0.001:
		p.box(left + a * room, middle - 1.5, (b - a) * room, 3, G.selected if fixed else G.fill + (30 if hot else 0))
	p.box(round(left + start * room) - 0.5, middle + 5, 1, 3, G.faint)
	thumb(ui, left + value * room, middle, fixed, hot)
	if off:
		return
	state = {}

	def press(e: Any) -> None:
		if locked([par]):
			return
		knob = left + place(par.eval()) * room
		state['at'] = par.eval() if abs(e.x - knob) <= 7 else low + clamp((e.x - left) / room) * span
		if abs(e.x - knob) > 7:
			setPar(par, state['at'])

	def drag(e: Any) -> None:
		if 'at' in state and not locked([par]):
			state['at'] += e.dx * (0.1 if e.fine else 1) * span / room
			setPar(par, state['at'])

	ui.hit(id, x - 2, middle - 10, w + 4, 20, **{'keys': 'Drag to change   Shift fine   Double-click resets', **(about or {})},
	       cursor='linkselect', press=press, drag=drag, release=lambda e: state.clear(), double=lambda e: reset([par]))


def thumb(ui: Any, x: float, middle: float, off: bool = False, hot: bool = False) -> None:
	p, G = ui.painter, ui.G
	x = round(x)
	if not off:
		p.shadow(x - 4, middle - 7, 8, 14, 3, 3, 0.5, 1)
	fill = G.selected if off else G.knob + (24 if hot else 6)
	p.box(x - 4, middle - 7, 8, 14, fill, fill - 18, r=3, border=10)
	if not off:
		p.box(x - 0.5, middle - 3, 1, 6, 70)


def choice(ui: Any, id: tuple, par: Any, x: float, y: float, w: float, off: bool = False,
           about: Optional[dict] = None) -> None:
	"""A menu"""
	p, G, driven = ui.painter, ui.G, drivenBy(ui, par)
	hot = (ui.isHot(*id) or ui.popup is not None and ui.popup.get('id') == id) and not off
	raised(ui, x, y, w, 19, 3, G.hover if hot else G.control - (8 if off else 0))
	if driven:
		p.box(x, y, w, 19, r=3, border=driven[1], ba=0.55)
	labels, index = par.menuLabels, par.menuIndex
	p.text(labels[index] if 0 <= index < len(labels) else str(par.eval()), x + 8, y + 9.5, 'label',
	       G.faint if off else driven[1] if driven else G.ink if hot else G.text, w=w - 28)
	p.icon('down', x + w - 17, y + 3.5, 12, G.faint if off else G.dim)
	if off:
		return

	def pick(i: int) -> None:
		if not locked([par]):
			par.menuIndex = i

	def open(e: Any) -> None:
		if not locked([par]):
			ui.popup = {'kind': 'menu', 'id': id, 'comp': par.owner.name, 'at': (x, y + 21, w), 'items': list(par.menuLabels),
			            'on': par.menuIndex, 'pick': pick}
			ui.touch()

	ui.hit(id, x, y, w, 19, **{'keys': 'Click to choose', **(about or {})}, cursor='linkselect', click=open)


def switch(ui: Any, id: tuple, par: Any, x: float, middle: float, off: bool = False, about: Optional[dict] = None) -> None:
	p, G, on, driven = ui.painter, ui.G, bool(par.eval()), drivenBy(ui, par)
	y, hot = middle - 7.5, ui.isHot(*id) and not off
	if on:
		p.box(x, y, 28, 15, G.control if off else G.fill + 26, G.control if off else G.fill + 8, r=7.5, border=10)
	else:
		well(ui, x, y, 28, 15, 7.5)
	if driven:
		p.box(x - 2, y - 2, 32, 19, r=9.5, border=driven[1], ba=0.7)
	at = x + 14.5 if on else x + 1.5
	p.shadow(at, y + 1.5, 12, 12, 6, 2, 0.4)
	p.box(at, y + 1.5, 12, 12, (28 if on else G.knob if hot else G.fill) if not off else G.selected, r=6)
	if off:
		return

	def click(e: Any) -> None:
		if not locked([par]):
			par.val = not par.eval()

	ui.hit(id, x - 2, y - 3, 32, 21, **{'keys': 'Click to switch', **(about or {})}, cursor='linkselect', click=click)


def picture(ui: Any, effect: Any, x: float, y: float, w: float, h: float, r: float = 3, a: float = 1) -> None:
	"""What an effect does to the image, from the sheet of thumbnails.py"""
	p = ui.painter
	types = ui.ownerComp.op('thumbnails_index').text.split()
	if effect.type in types:
		sheet = ui.ownerComp.op('thumbnails').module
		i, rows = types.index(effect.type), -(-len(types) // sheet.COLUMNS)
		u, v = i % sheet.COLUMNS, i // sheet.COLUMNS
		p.image(0, x, y, w, h, (u / sheet.COLUMNS, v / rows, (u + 1) / sheet.COLUMNS, (v + 1) / rows), r, a, 0, 0.45)
	else:
		well(ui, x, y, w, h, r)
		size = min(h - 6, 22)
		p.icon(effect.category, x + (w - size) / 2, y + (h - size) / 2, size, ui.theme['category'][effect.category][1])
