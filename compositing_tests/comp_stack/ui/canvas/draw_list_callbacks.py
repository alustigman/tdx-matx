"""Puts the shapes of the panel into the Script TOP that shapes.glsl reads: a row per shape."""


def onCook(scriptOp: scriptTOP) -> None:
	scriptOp.copyNumpyArray(parent.StackUI.ext.StackUI.draw())
