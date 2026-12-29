"""The panel of the effect stack: the library on the left, the image in the middle with the editor of
the selected effect under it, the stack and the settings of the selected effect on the right.

The three List COMPs share `list_callbacks`, which calls <list name>_<callback> here. A cell is
always drawn from the state by <list name>_onInitCell, also when only the mouse moved.

The look: every surface is a neutral grey, a tint would bias the eye. PANEL is the grey the Parameter
COMP paints itself in, the only part that cannot be styled, so the rest follows it. Colour always
means something: a category, a channel of the image or a problem. What is selected, under the mouse
or turned on differs in lightness only. editors/shared.glsl and the Look and Font pages of the panels
use the same greys.
"""
import time
from typing import Any


def grey(value: float) -> tuple:
	return value, value, value, 1


WELL = grey(0.15)       # around the image, behind graphs, the search field
PANEL = grey(0.25)      # ui.colors['parms.dialog.bg']
HOVER = grey(0.31)
SELECTED = grey(0.42)
LINE = grey(0.15)
BRIGHT = grey(1.0)
TEXT = grey(0.9)
DIM = grey(0.68)
SOFT = grey(0.8)         # DIM on SELECTED
FAINT = grey(0.56)      # what is turned off or cannot be used
DARK = grey(0.1)        # text on BRIGHT
WARN = (1, 0.6, 0.53, 1)
CLEAR = (0, 0, 0, 0)

FONT, ICONS = 'Verdana', 'Segoe MDL2 Assets'
EYE, HIDDEN, COPY_ICON, CROSS, GRIP_ICON, PLUS = '\uE7B3', '\uED1A', '\uE8C8', '\uE711', '\uE76F', '\uE710'

CATEGORY = {
	'layer': ('Layers', (0.32, 0.66, 0.66)), 'adjust': ('Adjustments', (0.82, 0.63, 0.28)),
	'blur': ('Blur', (0.36, 0.55, 0.85)), 'sharpen': ('Sharpen', (0.45, 0.74, 0.88)),
	'stylize': ('Stylize', (0.74, 0.44, 0.74)), 'distort': ('Distort', (0.45, 0.7, 0.42)),
	'matte': ('Keying & Mattes', (0.82, 0.4, 0.38)),
}
# Columns of the header, the library and the stack
TITLE, STATUS, ORIGINAL, CLEAR_ALL = range(4)
TICK, LABEL, ADD = range(3)
BAR, ENABLE, NAME, INFO, COPY, REMOVE, GRIP = range(7)
# What lists without rows say: a title and the lines under it, a cell does not break them
NO_EFFECTS = ('No effects yet', 'Click an effect on the left to add it.',
              'The one at the top of the list is applied first.')
NOT_FOUND = ('Nothing found for "%s"', 'The search looks in names,', 'categories and descriptions.')


# Clear needs a second click, not sooner than a double-click and not later than this, in seconds
SURE_AFTER, SURE_WITHIN = 0.4, 4.0


class StackUIExt:
	def __init__(self, ownerComp: COMP) -> None:
		self.ownerComp = ownerComp
		self._filter = ''
		self._libraryRows = []
		self._stackRows = []
		self._mouseAt = {}      # {list name: (row, column) under the mouse}
		self._dragRow = self._dropRow = -1
		self._clearAsked = 0.0      # when Clear was clicked first, 0 when it was not

	def onDestroyTD(self) -> None:
		pass

	def onInitTD(self) -> None:
		self.refresh(library=True)

	def categoryColor(self, category: str) -> tuple:
		return CATEGORY.get(category, ('', (0.5, 0.5, 0.5)))[1]

	def refresh(self, library: bool = False) -> None:
		"""Draws the lists again from the state of the stack."""
		self._clearAsked = 0.0
		if not self._stackExt():
			return
		if library:
			self._resetList('library')
		self._resetList('stack')
		selected = self._selectedComp()
		effect = self._effects().get(selected.par.Fxtype.eval()) if selected else None
		self._writeTitle(selected, effect)
		settings = self.ownerComp.op('settings')
		settings.par.display = selected is not None
		settings.par.op = '../stack/' + selected.name if selected else ''
		self._showEditor(selected, effect)
		self._resetList('header')       # last, the editor may have reported an error

	def search(self, text: str) -> None:
		self._filter = text.strip()
		self._resetList('library')

	# Header

	def header_size(self) -> tuple:
		return 1, 4

	def header_onInitTable(self, attribs: Any) -> None:
		self._table(attribs, 11, PANEL)
		attribs.rowHeight = 44

	def header_onInitCol(self, col: int, attribs: Any) -> None:
		attribs.colWidth = (176, 100, 124, 72)[col]
		attribs.colStretch = col == STATUS

	def header_onInitCell(self, row: int, col: int, attribs: Any) -> None:
		stack, hover = self._comp(), self._mouseAt.get('header') == (row, col)
		if col == TITLE:
			attribs.text, attribs.fontBold = 'Compositing Stack', True
			attribs.textColor, attribs.fontSizeX, attribs.textOffsetX = BRIGHT, 13, 16
		elif col == STATUS:
			status = stack.par.Status.eval()
			attribs.text = attribs.help = status
			attribs.textColor = WARN if status.startswith('Error') else DIM
		else:
			attribs.textJustify = JustifyType.CENTER
			on = col == ORIGINAL and bool(stack.par.Bypass.eval())
			attribs.leftBorderInColor = CLEAR if on else LINE
			if col == ORIGINAL:
				attribs.text, attribs.help = 'Show Original', 'Shows the image without the effects.'
				attribs.bgColor = BRIGHT if on and hover else TEXT if on else HOVER if hover else PANEL
				attribs.textColor = DARK if on else BRIGHT if hover else TEXT
			else:
				empty, asked = not self._stackRows, self._clearAsked > 0
				attribs.text = 'Clear all?' if asked else 'Clear'
				attribs.help = 'Click again to delete every effect.' if asked else 'Deletes every effect.'
				attribs.bgColor = HOVER if asked or hover and not empty else PANEL
				attribs.textColor = FAINT if empty else WARN if asked or hover else DIM

	def header_onRollover(self, row: int, col: int, prevRow: int, prevCol: int) -> None:
		if col != CLEAR_ALL:
			self._askClear(False)
		self._hover('header', row, col)

	def header_onSelect(self, startRow: int, startCol: int, endRow: int, endCol: int,
	                    coords: Any, start: bool, end: bool) -> None:
		if not end or startCol != endCol:
			return
		if endCol == ORIGINAL:
			par = self._comp().par.Bypass
			par.val = not par.eval()
		elif endCol == CLEAR_ALL and self._stackRows:
			if not self._clearAsked:
				self._askClear(True)
			elif time.monotonic() - self._clearAsked > SURE_AFTER:
				self._later('ClearStack')

	def forgetClear(self) -> None:
		"""Called a while after the first click on Clear."""
		if time.monotonic() - self._clearAsked >= SURE_WITHIN:
			self._askClear(False)

	# Library

	def library_size(self) -> tuple:
		self._libraryRows = []
		category = None
		for effect in self._effects().values():
			label = CATEGORY[effect.category][0]
			words = ' '.join((effect.label, effect.type, effect.help, label)).lower()
			if not all(word in words for word in self._filter.lower().split()):
				continue
			if effect.category != category:
				category = effect.category
				self._libraryRows.append((None, category))
			self._libraryRows.append((effect, category))
		return (len(self._libraryRows), 3) if self._libraryRows else (len(NOT_FOUND), 1)

	def library_onInitTable(self, attribs: Any) -> None:
		self._table(attribs, 11, PANEL)
		attribs.rowHeight = 24

	def library_onInitCol(self, col: int, attribs: Any) -> None:
		attribs.colWidth = (4, 100, 28)[col] if self._libraryRows else 100
		attribs.colStretch = col == LABEL or not self._libraryRows

	def library_onInitRow(self, row: int, attribs: Any) -> None:
		if not self._libraryRows:
			attribs.rowHeight = 44 if row == 0 else 18
		elif self._isEffect(row):
			attribs.bgColor = HOVER if self._mouseAt.get('library', (-1, 0))[0] == row else PANEL
		else:
			attribs.rowHeight = 32

	def library_onInitCell(self, row: int, col: int, attribs: Any) -> None:
		if not self._libraryRows:
			text = NOT_FOUND[row]
			self._message(row, attribs, text % self._filter if row == 0 else text, 16)
			return
		effect, category = self._libraryRows[row]
		label, color = CATEGORY[category]
		hover = effect is not None and self._mouseAt.get('library', (-1, 0))[0] == row
		if col == TICK:
			if effect is None:
				attribs.bgColor = (*color, 1)
		elif col == LABEL:
			attribs.text = effect.label if effect else label
			attribs.fontBold = effect is None
			attribs.textColor = BRIGHT if hover or effect is None else TEXT
			attribs.textOffsetX = 12
			attribs.help = effect.help if effect else ''
		elif effect is not None:
			self._icon(attribs, PLUS if hover else '', BRIGHT, 'Adds it after the selected effect.')

	def library_onRollover(self, row: int, col: int, prevRow: int, prevCol: int) -> None:
		self._hover('library', row, 0)

	def library_onSelect(self, startRow: int, startCol: int, endRow: int, endCol: int,
	                     coords: Any, start: bool, end: bool) -> None:
		if not end or startRow != endRow or not self._isEffect(endRow):
			return
		selected = self._selectedComp()
		self._later('AddEffect', self._libraryRows[endRow][0].type,
		            selected.par.Index.eval() + 1 if selected else None)

	# Stack

	def stack_size(self) -> tuple:
		self._stackRows = [c.name for c in self._stackExt().effectComps()]
		self._dragRow = self._dropRow = -1
		return (len(self._stackRows), 7) if self._stackRows else (len(NO_EFFECTS), 1)

	def stack_onInitTable(self, attribs: Any) -> None:
		self._table(attribs, 11, PANEL)
		attribs.rowHeight = 32

	def stack_onInitCol(self, col: int, attribs: Any) -> None:
		attribs.colWidth = (4, 36, 100, 84, 30, 30, 26)[col] if self._stackRows else 100
		attribs.colStretch = col == NAME or not self._stackRows

	def stack_onInitRow(self, row: int, attribs: Any) -> None:
		if not self._stackRows:
			attribs.rowHeight = 44 if row == 0 else 18
			return
		hover = self._mouseAt.get('stack', (-1, 0))[0] == row
		attribs.bgColor = SELECTED if self._isSelected(row) else HOVER if hover else PANEL

	def stack_onInitCell(self, row: int, col: int, attribs: Any) -> None:
		if not self._stackRows:
			self._message(row, attribs, NO_EFFECTS[row], 10)
			return
		comp = self._comp().op('stack/' + self._stackRows[row])
		if comp is None:
			return      # deleted, and the list is about to be drawn again
		effect = self._effects().get(comp.par.Fxtype.eval())
		on, selected = bool(comp.par.Enable.eval()), self._isSelected(row)
		hoverRow, hoverCol = self._mouseAt.get('stack', (-1, -1))
		active = selected or hoverRow == row
		under = (hoverRow, hoverCol) == (row, col) and self._dragRow < 0
		moving = self._dragRow == row
		quiet = SOFT if selected else DIM
		# The line where the dragged effect lands, above row `line`. Borders inside a cell stop short of
		# its corners, so both rows draw outside of theirs.
		line = -1 if self._dropRow < 0 else self._dropRow + (self._dropRow > self._dragRow)
		attribs.topBorderOutColor = BRIGHT if line == row else CLEAR
		attribs.bottomBorderOutColor = BRIGHT if line == row + 1 else CLEAR
		attribs.topBorderInColor = BRIGHT if line == row == 0 else CLEAR
		attribs.bottomBorderInColor = BRIGHT if line == row + 1 == len(self._stackRows) else CLEAR
		if col == BAR:
			color = self.categoryColor(effect.category if effect else '')
			attribs.bgColor = (*(v if on else 0.36 for v in color), 1)
		elif col == ENABLE:
			self._icon(attribs, EYE if on else HIDDEN,
			           BRIGHT if under else TEXT if on else quiet if active else FAINT,
			           'Turns the effect on or off.')
		elif col == NAME:
			label = effect.label if effect else comp.par.Fxtype.eval()
			same = [c for c in self._stackExt().effectComps()
			        if c.par.Fxtype.eval() == comp.par.Fxtype.eval()]
			attribs.text = label + (' %d' % (same.index(comp) + 1) if len(same) > 1 else '')
			attribs.textColor = quiet if moving or not on else BRIGHT if active else TEXT
			attribs.fontBold = selected
			attribs.help = '%s Drag to reorder.' % (effect.help if effect else '')
		elif col == INFO:
			numbers = self._stackExt().passNumbers().get(comp.name, [])
			attribs.text = 'off' if not on else '' if not numbers else \
				'pass %d' % numbers[0] if len(numbers) == 1 else \
				'passes %d\u2013%d' % (numbers[0], numbers[-1])
			attribs.textColor = quiet
			attribs.textJustify, attribs.textOffsetX = JustifyType.CENTERRIGHT, -8
			attribs.help = 'The GLSL TOPs it renders in. Effects in the same pass share one.'
		elif col == GRIP:
			self._icon(attribs, GRIP_ICON if active else '', BRIGHT if moving else quiet, 'Drag to reorder.')
		else:
			self._icon(attribs, (COPY_ICON if col == COPY else CROSS) if active else '',
			           quiet if not under else BRIGHT if col == COPY else WARN,
			           'Duplicate' if col == COPY else 'Remove')

	def stack_onRollover(self, row: int, col: int, prevRow: int, prevCol: int) -> None:
		if self._dragRow < 0:
			self._hover('stack', row, col)

	def stack_onSelect(self, startRow: int, startCol: int, endRow: int, endCol: int,
	                   coords: Any, start: bool, end: bool) -> None:
		count = len(self._stackRows)
		if not 0 <= startRow < count:
			return
		name = self._stackRows[startRow]
		if startCol in (ENABLE, COPY, REMOVE):
			if end and (startRow, startCol) == (endRow, endCol):
				if startCol == ENABLE:
					par = self._comp().op('stack/' + name).par.Enable
					par.val = not par.eval()
				else:
					self._later('DuplicateEffect' if startCol == COPY else 'RemoveEffect', name)
			return
		target = self._dropTarget(startRow, endRow)
		if not end:
			self._showDrop(startRow, target)
			return
		self._showDrop(-1, -1)
		if target != startRow:
			self._later('MoveEffect', name, target)
		self._comp().par.Selected = name

	# Private

	def _comp(self) -> COMP:
		return self.ownerComp.parent.CompStack

	def _stackExt(self) -> Any:
		return getattr(self._comp().ext, 'CompStack', None)

	def _effects(self) -> dict:
		try:
			return self._stackExt().library()
		except ValueError:
			return {}

	def _selectedComp(self) -> Any:
		return self._stackExt().selectedComp()

	def _isSelected(self, row: int) -> bool:
		return self._stackRows[row] == self._comp().par.Selected.eval()

	def _isEffect(self, row: int) -> bool:
		"""Whether a row of the library is an effect and not a category."""
		return 0 <= row < len(self._libraryRows) and self._libraryRows[row][0] is not None

	def _dropTarget(self, startRow: int, endRow: int) -> int:
		"""The row to drop on. Above the rows it is the first one, below them the last one, and next to
		the list the effect stays where it is."""
		if 0 <= endRow < len(self._stackRows):
			return endRow
		panel = self.ownerComp.op('stack').panel
		if not 0 <= panel.u.val <= 1:
			return startRow
		return 0 if panel.v.val > 1 else len(self._stackRows) - 1

	def _askClear(self, ask: bool) -> None:
		if ask == bool(self._clearAsked):
			return
		self._clearAsked = time.monotonic() if ask else 0.0
		self._drawRow('header', 0)
		if ask:
			run('if args[0].valid: args[0].ext.StackUI.forgetClear()', self.ownerComp,
			    delayMilliSeconds=int(SURE_WITHIN * 1000) + 100)

	def _later(self, method: str, *args: Any) -> None:
		"""Runs a method of the stack once the List COMP is done with its callback."""
		run('getattr(args[0], args[1])(*args[2:])', self._comp(), method, *args, delayFrames=1)

	def _writeTitle(self, comp: Any, effect: Any) -> None:
		if effect:
			title, text = effect.label, effect.help
		elif comp:
			title, text = comp.par.Fxtype.eval(), 'This effect is not in the library.'
		else:
			title, text = 'No effect selected', \
				'Click an effect in the stack to see its settings.' if self._stackRows else ''
		self.ownerComp.op('title').par.text = title
		self.ownerComp.op('about').par.text = text

	def _showEditor(self, comp: Any, effect: Any) -> None:
		"""The editor takes its height from the image, and gives it back when there is none."""
		editor, preview = self.ownerComp.op('editor'), self.ownerComp.op('preview')
		try:
			shown = editor.ext.Editor.show(comp, effect)
		except ValueError as e:
			self._comp().par.Status = 'Error: %s' % e
			shown = False
		editor.par.display = shown
		preview.par.bottomoffset = editor.par.topoffset.eval() + 1 if shown else 0

	def _resetList(self, name: str) -> None:
		comp = self.ownerComp.op(name)
		rows, cols = getattr(self, name + '_size')()
		comp.par.rows, comp.par.cols = rows, cols
		comp.reset()

	def _table(self, attribs: Any, size: int, color: tuple) -> None:
		attribs.bgColor, attribs.textColor = color, TEXT
		attribs.fontSizeX, attribs.fontFace = size, FONT
		attribs.textJustify = JustifyType.CENTERLEFT

	def _icon(self, attribs: Any, icon: str, color: tuple, text: str) -> None:
		attribs.text, attribs.textColor, attribs.help = icon, color, text
		attribs.fontFace, attribs.fontSizeX = ICONS, 14
		attribs.textJustify = JustifyType.CENTER

	def _message(self, row: int, attribs: Any, text: str, offset: int) -> None:
		attribs.text, attribs.textOffsetX = text, offset
		attribs.fontBold = row == 0
		attribs.textColor = TEXT if row == 0 else DIM

	def _hover(self, name: str, row: int, col: int) -> None:
		before = self._mouseAt.get(name, (-1, -1))
		if (row, col) == before:
			return
		self._mouseAt[name] = (row, col)
		for changed in {before[0], row}:
			self._drawRow(name, changed)

	def _drawRow(self, name: str, row: int) -> None:
		comp = self.ownerComp.op(name)
		if not 0 <= row < comp.par.rows.eval():
			return
		initRow, initCell = getattr(self, name + '_onInitRow', None), getattr(self, name + '_onInitCell')
		if initRow is not None:
			initRow(row, comp.rowAttribs[row])
		for col in range(comp.par.cols.eval()):
			initCell(row, col, comp.cellAttribs[row, col])

	def _showDrop(self, startRow: int, target: int) -> None:
		"""A line where the dragged effect would land."""
		drop = -1 if target == startRow else target
		drag = startRow if drop >= 0 else -1
		if (drag, drop) == (self._dragRow, self._dropRow):
			return
		changed = {self._dragRow, drag}
		for row in (self._dropRow, drop):
			changed |= {row - 1, row, row + 1}
		self._dragRow, self._dropRow = drag, drop
		for row in changed:
			self._drawRow('stack', row)
