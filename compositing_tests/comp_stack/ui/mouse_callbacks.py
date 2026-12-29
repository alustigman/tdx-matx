"""Hands the mouse to StackUIExt, in pixels from the top left corner of the panel."""
BUTTONS = {'lselect': 'left', 'mselect': 'middle', 'rselect': 'right'}


def _at(panel: Panel, u: str, v: str) -> tuple:
	return getattr(panel, u).val * panel.owner.width, (1 - getattr(panel, v).val) * panel.owner.height


def onOffToOn(panelValue: PanelValue) -> None:
	ui = parent.StackUI
	if panelValue.name in BUTTONS:
		ui.ext.StackUI.onPress(*_at(ui.panel, 'u', 'v'), BUTTONS[panelValue.name])


def onOnToOff(panelValue: PanelValue) -> None:
	ui = parent.StackUI
	if panelValue.name in BUTTONS:
		ui.ext.StackUI.onRelease(*_at(ui.panel, 'u', 'v'))
	elif panelValue.name == 'inside':
		ui.ext.StackUI.onHover(-1, -1, inside=False)


def onValueChange(panelValue: PanelValue, prev: float) -> None:
	ui = parent.StackUI
	if panelValue.name in ('u', 'v'):
		ui.ext.StackUI.onMove(*_at(ui.panel, 'u', 'v'))
	elif panelValue.name in ('rollu', 'rollv'):
		ui.ext.StackUI.onHover(*_at(ui.panel, 'rollu', 'rollv'))
	elif panelValue.name == 'wheel' and panelValue.val:
		# The steps it turned, back to 0 right after.
		ui.ext.StackUI.onWheel(*_at(ui.panel, 'rollu', 'rollv'), panelValue.val)
