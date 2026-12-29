"""Shared by the List COMPs of the panel: hands every callback to StackUIExt. Where there is no cell TD
gives None as the row and column, StackUIExt gets -1."""


def _call(comp: listCOMP, callback: str, *args) -> None:
	ext = getattr(parent.StackUI.ext, 'StackUI', None)
	method = getattr(ext, '%s_%s' % (comp.name, callback), None)
	if method is not None:
		method(*args)


def _at(index: int) -> int:
	return -1 if index is None else index


def onInitCell(comp: listCOMP, row: int, col: int, attribs: ListAttribute) -> None:
	_call(comp, 'onInitCell', row, col, attribs)


def onInitRow(comp: listCOMP, row: int, attribs: ListAttribute) -> None:
	_call(comp, 'onInitRow', row, attribs)


def onInitCol(comp: listCOMP, col: int, attribs: ListAttribute) -> None:
	_call(comp, 'onInitCol', col, attribs)


def onInitTable(comp: listCOMP, attribs: ListAttribute) -> None:
	_call(comp, 'onInitTable', attribs)


def onRollover(comp: listCOMP, row: int, col: int, coords, prevRow: int, prevCol: int,
               prevCoords) -> None:
	_call(comp, 'onRollover', _at(row), _at(col), _at(prevRow), _at(prevCol))


def onSelect(comp: listCOMP, startRow: int, startCol: int, startCoords, endRow: int, endCol: int,
             endCoords, start, end) -> None:
	_call(comp, 'onSelect', _at(startRow), _at(startCol), _at(endRow), _at(endCol), endCoords, start,
	      end)
