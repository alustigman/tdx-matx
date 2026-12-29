"""The text field that StackUIExt puts where something is typed"""


def onTextEdit(comp: textCOMP) -> None:
	parent.StackUI.ext.StackUI.onType(comp.editText)


def onFocusEnd(comp: textCOMP, info: dict) -> None:
	parent.StackUI.ext.StackUI.closeEntry(info.get('reason', ''))
