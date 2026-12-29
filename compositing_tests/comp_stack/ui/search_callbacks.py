def onTextEdit(comp: textCOMP) -> None:
	parent.StackUI.ext.StackUI.search(comp.editText)


def onTextEditEnd(comp: textCOMP, value: str, prevValue: str) -> None:
	parent.StackUI.ext.StackUI.search(value)
