"""The panel of the effect stack: effects to pick from on the left, the image with the editor of the
selected effect in the middle, the stack and the settings of the selected effect on the right.

How it works. Nothing in here is a TouchDesigner widget. `canvas` renders the whole panel from a list
of shapes, and the Script TOP `canvas/draw_list` asks draw() for that list. Everything the drawing
reads while the TOP cooks, like the parameters of the effects, makes it cook again when it changes.
So the panel follows animation, expressions and other windows by itself, and costs nothing while
nothing changes. What only the panel knows, like the scroll positions, calls touch() when it changes.

While it draws, a panel leaves a Hit for every place that reacts to the mouse. The mouse callbacks
look for the topmost one and call its functions. The parameters of the effects are the only state of
the effects. The state of the panel is in `view`, stored on the COMP, so it outlives a reload.

The files: theme.json has the colours, fonts, sizes and icons for this, the kit and the shaders of the
editors. `panels` has a file per part of the panel and kit, the controls they share.

The look: every surface is a neutral grey, a tint would bias the eye. Colour always means something:
a category, a channel, a value driven from elsewhere or a problem. What is selected, under the mouse
or changed differs in lightness only.
"""
import json
import time
from types import SimpleNamespace
from typing import Any, Callable, Optional

import numpy as np

PANELS = ('library', 'viewer', 'stack', 'inspector', 'status', 'popups')     # the last one on top
VIEW = {'filter': '', 'category': '', 'grid': True, 'closed': [], 'library': True, 'scroll': {}, 'folded': [],
        'split': False, 'wipe': 0.5, 'zoom': 0.0, 'pan': (0.0, 0.0), 'stackHeight': 0, 'editorHeight': 0}
DOUBLE_CLICK = 0.35     # seconds
DRAG_FROM = 3           # pixels the mouse has to move before a click becomes a drag
# Clear needs a second click, not sooner than a double-click and not later than this, in seconds
SURE_AFTER, SURE_WITHIN = 0.4, 4.0


class Hit:
	"""A place that reacts to the mouse. The functions get an event: x and y in pixels from the top
	left corner, dx and dy since the last one, `fine` while Shift is held and `moved` once it is a
	drag. `press` comes first, then `drag`, then `release`, and `click` when it was not a drag.
	`find` gets x and y and gives the id of another hit to use there, for what is not a box."""
	__slots__ = ('id', 'box', 'title', 'help', 'keys', 'cursor', 'press', 'drag', 'release', 'click', 'double',
	             'menu', 'wheel', 'find')

	def __init__(self, id: tuple, box: tuple, title: str = '', help: str = '', keys: str = '', cursor: str = 'pointer',
	             press: Optional[Callable] = None, drag: Optional[Callable] = None, release: Optional[Callable] = None,
	             click: Optional[Callable] = None, double: Optional[Callable] = None, menu: Optional[Callable] = None,
	             wheel: Optional[Callable] = None, find: Optional[Callable] = None) -> None:
		self.id, self.box, self.title, self.help, self.keys, self.cursor = id, box, title, help, keys, cursor
		self.press, self.drag, self.release, self.click = press, drag, release, click
		self.double, self.menu, self.wheel, self.find = double, menu, wheel, find


class StackUIExt:
	def __init__(self, ownerComp: COMP) -> None:
		self.ownerComp = ownerComp
		self.painter = None
		self.hits = []
		self.hover = self.active = None         # id of the hit under the mouse, and of the one held
		self.popup = None                       # what `popups` shows: {'kind': ..., ...}
		self.ghost = None                       # what is being dragged: {'label': ..., 'x': ..., 'y': ...}
		self.picking = None                     # called with the colour of the next pixel that is clicked
		self.clearAsked = 0.0                   # when Clear was clicked first, 0 when it was not
		self.theme = self.G = self.C = None
		self._hoverHit = self._activeHit = None
		self._entry = None                      # the functions the text being typed goes to
		self._mouse = (0.0, 0.0)
		self._pressed = (0.0, 0.0)
		self._moved = False
		self._lastPress = (None, 0.0)
		self._shown = None                      # the COMP of the effect that was selected last
		self.reveal = None                      # the name of the effect that the stack still has to scroll to
		self._cache = {}
		self._panels = {}
		self._themeText = None
		self._changed = tdu.Dependency(0)
		self._laidOut = tdu.Dependency(0)
		self.view = {**VIEW, **ownerComp.fetch('view', {}, search=False)}

	def onDestroyTD(self) -> None:
		pass

	def onInitTD(self) -> None:
		self.refresh(library=True)

	# For the stack

	def refresh(self, library: bool = False) -> None:
		"""Shows another selected effect, and the editor made for it. The drawing follows by itself."""
		self.clearAsked = 0.0
		stack = self.stackExt()
		if not stack:
			return
		comp = stack.selectedComp()
		if self._shown != comp:
			self._shown = comp
			self.hover = None
			self.reveal = comp.name if comp else None
		effect = self.effects().get(comp.par.Fxtype.eval()) if comp else None
		if self.popup and self.popup.get('comp') not in (None, comp.name if comp else ''):
			self.popup = None
			self.closeEntry()
		editor = self.ownerComp.op('editor')
		try:
			shown = editor.ext.Editor.show(comp, effect)
		except ValueError as e:
			self.stack().par.Status = 'Error: %s' % e
			shown = False
		if shown != self.view.get('editor'):
			self.setView(editor=shown)
		self.touch()

	def categoryColor(self, category: str) -> tuple:
		"""From 0 to 1"""
		color = self.loadTheme()['category'].get(category, ('', (128, 128, 128)))[1]
		return tuple(v / 255 for v in color)

	# Drawing, called by canvas/draw_list

	def draw(self) -> np.ndarray:
		"""The shapes of the panel. Reads all it draws, so that a change of it draws again."""
		self._changed.val
		self.loadTheme()
		canvas = self.ownerComp.op('canvas')
		module = canvas.op('painter').module
		if self.painter is None or self.painter.theme is not self.theme or type(self.painter) is not module.Painter:
			self.painter = module.Painter(self.theme, module.Letters(canvas.op('letters')))
			self._cache.clear()
		if len(self._cache) > 4000:
			self._cache.clear()
		p, self.hits = self.painter, []
		p.clear()
		width, height = self.size()
		p.box(0, 0, width, height, self.G.gap)
		for name in PANELS:
			self.panel(name).draw(p)
		rows = np.zeros((len(p.rows), 7, 4), np.float32)
		rows[:p.count] = p.rows[:p.count].reshape(-1, 7, 4)
		self._hoverHit = next((h for h in self.hits if h.id == self.hover), None)
		return rows

	def touch(self) -> None:
		self._changed.val += 1

	def cached(self, id: tuple, key: Any, draw: Callable) -> None:
		"""Draws and leaves hits as the last time when `key` is what it was then."""
		key = (key, self.painter.clip())
		old = self._cache.get(id)
		if old and old[0] == key:
			self.painter.draw(old[1])
			self.hits += old[2]
			return
		start, first = self.painter.record(), len(self.hits)
		draw()
		self._cache[id] = key, self.painter.recorded(start), self.hits[first:]

	def hit(self, id: tuple, x: float, y: float, w: float, h: float, **about: Any) -> None:
		"""Leaves a Hit, as far as the clipping lets it show."""
		c = self.painter.clip()
		x0, y0, x1, y1 = max(x, c[0]), max(y, c[1]), min(x + w, c[2]), min(y + h, c[3])
		if x1 > x0 and y1 > y0:
			self.hits.append(Hit(id, (x0, y0, x1, y1), **about))

	def isHot(self, *id: Any) -> bool:
		"""Under the mouse, or held by it"""
		return self.active == id or (self.active is None and self.hover == id)

	def hotIn(self, *start: Any) -> Any:
		"""The id that is hot when it begins with `start`, for the key of cached()."""
		hot = self.active or self.hover
		return hot if hot and hot[:len(start)] == start else None

	# Layout

	def size(self) -> tuple:
		return self.ownerComp.width, self.ownerComp.height

	def layout(self) -> SimpleNamespace:
		"""Where everything is. Panels get wider with the window, within limits."""
		self._laidOut.val
		width, height = self.size()
		view, head, foot = self.view, 36, 24
		left = round(min(max(width * 0.184, 214), 300)) if view['library'] else -1
		right = round(min(max(width * 0.26, 296), 400))
		x, w, body = left + 1, width - left - right - 2, height - foot
		editor = 0
		if view.get('editor'):
			editor = view['editorHeight'] or (height - 60) * 0.35
			editor = round(min(max(editor, 212), 460, (body - head) * 0.68))
		return SimpleNamespace(width=width, height=height, head=head, body=body, left=left, x=x, w=w,
		                       right=width - right, rw=right, editor=editor, editorTop=body - editor)

	def editorSize(self, axis: int) -> int:
		"""The size of the graph of the editor, for the TOP that draws it."""
		at = self.layout()
		return max(at.w, 16) if axis == 0 else max(at.editor - 30, 16)

	def setView(self, **values: Any) -> None:
		"""Changes what the panel remembers."""
		self.view = {**self.view, **values}
		self.ownerComp.store('view', self.view)
		if {'library', 'editor', 'editorHeight', 'stackHeight'} & values.keys():
			self._laidOut.val += 1
		self.touch()

	def scroll(self, name: str, content: float, room: float) -> float:
		"""How far a panel is scrolled, never past its content."""
		return max(0.0, min(self.view['scroll'].get(name, 0.0), content - room))

	def scrollTo(self, name: str, value: float) -> None:
		self.setView(scroll={**self.view['scroll'], name: max(0.0, value)})

	# The mouse and the keyboard, called by the callbacks

	def onPress(self, x: float, y: float, button: str = 'left') -> None:
		self._mouse = self._pressed = (x, y)
		self._moved = False
		hit = self.hitAt(x, y)
		event = self.event(x, y)
		if self._entry:
			self.closeEntry()
		if button == 'right':
			if hit and hit.menu:
				hit.menu(event)
			return
		if button == 'middle':
			hit = next((h for h in self.hits if h.id == ('viewer', 'pan')), None) if hit and hit.id[0] == 'viewer' else None
		if hit is None:
			return
		now = time.monotonic()
		twice = self._lastPress[0] == hit.id and now - self._lastPress[1] < DOUBLE_CLICK
		self._lastPress = (None, 0.0) if twice else (hit.id, now)
		if twice and hit.double:
			hit.double(event)
			return
		self._activeHit, self.active = hit, hit.id
		if hit.press:
			hit.press(event)
		self.touch()

	def onMove(self, x: float, y: float) -> None:
		hit = self._activeHit
		if hit is None:
			return
		if not self._moved and max(abs(x - self._pressed[0]), abs(y - self._pressed[1])) < DRAG_FROM:
			return
		if (x, y) == self._mouse and self._moved:
			return
		event = self.event(x, y)
		self._moved = event.moved = True
		self._mouse = (x, y)
		if hit.drag:
			hit.drag(event)

	def onRelease(self, x: float, y: float) -> None:
		hit = self._activeHit
		if hit is None:
			return
		self._activeHit = self.active = None
		event = self.event(x, y)
		if hit.release:
			hit.release(event)
		if self._moved:
			self._lastPress = (None, 0.0)
		elif hit.click:
			hit.click(event)
		self.touch()
		self.onHover(x, y)

	def onHover(self, x: float, y: float, inside: bool = True) -> None:
		if self._activeHit is not None:
			return
		hit = self.hitAt(x, y) if inside else None
		id = hit.id if hit else None
		if id != self.hover:
			self.hover = id
			self.ownerComp.op('editor').ext.Editor.mark(id[2] if id and id[:2] == ('editor', 'handle') else None)
			if self.clearAsked and id != ('stack', 'clear'):
				self.clearAsked = 0.0
			cursor = 'cross' if self.picking and id and id[0] == 'viewer' else hit.cursor if hit else 'pointer'
			if self.ownerComp.par.cursor.eval() != cursor:
				self.ownerComp.par.cursor = cursor
			self.touch()

	def onWheel(self, x: float, y: float, steps: float) -> None:
		self.closeEntry()
		event = self.event(x, y)
		event.steps = steps
		for hit in reversed(self.hits):
			if hit.wheel and hit.box[0] <= x < hit.box[2] and hit.box[1] <= y < hit.box[3]:
				hit.wheel(event)
				return
			if hit.id == ('popup', 'behind'):
				return

	def onKey(self, key: str) -> None:
		"""A key pressed while the mouse was last clicked in the panel and nothing is being typed."""
		if self._entry:
			return
		if key == 'esc' and (self.popup or self.picking):
			self.popup = self.picking = None
			self.touch()
		elif key == 'delete' and not self.popup and self.stack().par.Selected.eval():
			self.later('RemoveEffect', self.stack().par.Selected.eval())

	def hitAt(self, x: float, y: float) -> Optional[Hit]:
		for hit in reversed(self.hits):
			if hit.box[0] <= x < hit.box[2] and hit.box[1] <= y < hit.box[3]:
				id = hit.find(x, y) if hit.find else None
				return next((h for h in self.hits if h.id == id), hit) if id else hit
		return None

	def event(self, x: float, y: float) -> SimpleNamespace:
		keys = self.ownerComp.op('modifier_keys')
		return SimpleNamespace(x=x, y=y, dx=x - self._mouse[0], dy=y - self._mouse[1], moved=self._moved,
		                       fine=bool(self.ownerComp.panel.shift.val or max(c.eval() for c in keys.chans())))

	# Typing

	def openEntry(self, x: float, y: float, w: float, h: float, text: str, done: Callable,
	              edit: Optional[Callable] = None, style: str = 'value', align: str = 'left') -> None:
		"""Puts the text field at a place. `done` gets the text unless Escape is pressed, `edit` gets it
		with every key."""
		field = self.ownerComp.op('entry')
		self._entry = {'done': done, 'edit': edit, 'box': (x, y, w, h), 'was': text}
		field.par.text = text
		field.par.fontsize = self.theme['text'][style][1]
		field.par.alignx = align
		# The edge of what it lies on stays visible.
		field.par.x, field.par.y = round(x) + 1, self.ownerComp.height - round(y) - h + 1
		field.par.w, field.par.h = round(w) - 2, h - 2
		field.par.display = True
		self.touch()
		run('if args[0].valid and args[0].par.display: args[0].setKeyboardFocus(selectAll=True)', field, delayFrames=1)

	def closeEntry(self, reason: str = 'done') -> None:
		"""Ends typing, called when the field loses the focus too. Escape gives another reason than Enter,
		Tab and a click somewhere else, also when it closes the window."""
		entry, self._entry = self._entry, None
		if entry is None:
			return
		field = self.ownerComp.op('entry')
		text = field.editText if field.editText is not None else field.par.text.eval()
		field.par.display = False
		if reason in ('done', 'enter', 'tab'):
			entry['done'](text)
		elif reason == 'escape' and entry['edit']:
			entry['edit'](entry['was'])
		self.touch()

	def onType(self, text: str) -> None:
		if self._entry and self._entry['edit']:
			self._entry['edit'](text)

	def typing(self, box: tuple) -> bool:
		"""Whether the text field is at this place, which then need not be drawn."""
		return self._entry is not None and self._entry['box'] == box

	# What the panels need

	def stack(self) -> COMP:
		return self.ownerComp.parent.CompStack

	def stackExt(self) -> Any:
		return getattr(self.stack().ext, 'CompStack', None)

	def effects(self) -> dict:
		try:
			return self.stackExt().library()
		except ValueError:
			return {}

	def effectOf(self, comp: Optional[COMP]) -> Any:
		return self.effects().get(comp.par.Fxtype.eval()) if comp else None

	def panel(self, name: str) -> Any:
		"""The part of the panel, made again when its file changed."""
		# A changed DAT keeps its module, what is in it is new.
		made = self.ownerComp.op('panels/' + name).module.Panel
		button = self.kit().button
		old = self._panels.get(name)
		if old is None or type(old[0]) is not made or old[1] is not button:
			self._panels[name] = made(self), button
			self._cache.clear()
		return self._panels[name][0]

	def kit(self) -> Any:
		return self.ownerComp.op('panels/kit').module

	def loadTheme(self) -> dict:
		text = self.ownerComp.op('theme').text
		if text != self._themeText:
			self._themeText, self.theme = text, json.loads(text)
			self.G = SimpleNamespace(**self.theme['grey'])
			self.C = SimpleNamespace(**self.theme['color'])
		return self.theme

	def later(self, method: str, *args: Any, **values: Any) -> None:
		"""Runs a method of the stack after the mouse callback, some of them delete operators."""
		run('getattr(args[0], args[1])(*args[2], **args[3])', self.stack(), method, args, values, delayFrames=1)

	def addEffect(self, effectType: str, index: Optional[int] = None) -> None:
		"""Adds an effect, without an index after the selected one."""
		comp = self.stackExt().selectedComp()
		if index is None and comp:
			index = int(comp.par.Index.eval()) + 1
		self.later('AddEffect', effectType, index)

	def clearClicked(self) -> None:
		if not self.stackExt().effectComps():
			return
		if not self.clearAsked:
			self.clearAsked = time.monotonic()
			run('if args[0].valid: args[0].ext.StackUI.forgetClear()', self.ownerComp,
			    delayMilliSeconds=int(SURE_WITHIN * 1000) + 100)
		elif time.monotonic() - self.clearAsked > SURE_AFTER:
			self.clearAsked = 0.0
			self.later('ClearStack')
		self.touch()

	def forgetClear(self) -> None:
		"""Called a while after the first click on Clear."""
		if self.clearAsked and time.monotonic() - self.clearAsked >= SURE_WITHIN:
			self.clearAsked = 0.0
			self.touch()
