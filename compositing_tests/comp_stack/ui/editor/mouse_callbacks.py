# The left button takes a handle of the editor, moving the mouse drags it. Without a button the
# handle that would be taken is shown.
def onOffToOn(panelValue) -> None:
	if panelValue.name == 'lselect':
		parent().ext.Editor.press()


def onOnToOff(panelValue) -> None:
	if panelValue.name == 'lselect':
		parent().ext.Editor.release()


def onValueChange(panelValue, prev) -> None:
	if panelValue.name in ('u', 'v'):
		parent().ext.Editor.move()
	elif panelValue.name in ('rollover', 'rollu', 'rollv'):
		parent().ext.Editor.hover()
