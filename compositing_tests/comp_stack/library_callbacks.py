# Editing the GLSL of an effect or the compiler shows right away.
def onTableChange(dat: DAT) -> None:
	stack = parent.CompStack.ext.CompStack
	stack.scheduleRebuild()
	parent.CompStack.op('ui').ext.StackUI.refresh(library=True)
