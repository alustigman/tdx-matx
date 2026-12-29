# Only the parameters that change the shaders or the wires. The others are uniforms.
def onValueChange(par: Par, prev) -> None:
	parent.CompStack.ext.CompStack.scheduleRebuild()
