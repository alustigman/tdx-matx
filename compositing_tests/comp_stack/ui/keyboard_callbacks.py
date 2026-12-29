"""Hands the keys of the panel to StackUIExt. TouchDesigner only sends them while the panel has the focus."""


def onKey(dat: DAT, key: str, character: str, alt: bool, lAlt: bool, rAlt: bool, ctrl: bool, lCtrl: bool, rCtrl: bool,
          shift: bool, lShift: bool, rShift: bool, state: bool, time: float, cmd: bool, lCmd: bool, rCmd: bool) -> None:
	if state:
		parent.StackUI.ext.StackUI.onKey(key)
