"""An effect stack that renders in as few GLSL TOPs as possible.

Every effect of the stack is a COMP in `stack` whose custom parameters are the effect's settings, so
they can be animated, exported to and bound like any other. Rebuild() hands the enabled ones to
`fx_compiler` and turns the passes it returns into the GLSL Multi TOPs of `passes`. Parameters reach
the shaders as uniforms: only adding, removing, reordering, switching effects on and off or changing
a source writes new shaders.
"""
import hashlib
from typing import Any, Optional

CATEGORIES = ('layer', 'adjust', 'blur', 'sharpen', 'stylize', 'distort', 'matte')
SOURCES = (('in2', 'Input 2'), ('in3', 'Input 3'), ('in4', 'Input 4'), ('top', 'TOP Below'))
MASKS = (('off', 'Off'), ('self', 'The Image Itself')) + SOURCES
CHANNELS = (('luminance', 'Luminance'), ('alpha', 'Alpha'), ('red', 'Red'), ('green', 'Green'),
            ('blue', 'Blue'))
STYLES = {'float': 'Float', 'int': 'Int', 'toggle': 'Toggle', 'menu': 'Menu', 'layer': 'Menu',
          'color': 'RGB', 'xy': 'XY', 'xyz': 'XYZ'}
SUFFIXES = {'color': 'rgb', 'xy': 'xy', 'xyz': 'xyz'}
# What TouchDesigner calls the style of a parameter with several values, and how many it has
GROUPS = {'RGB': ('RGBA', 3), 'XY': ('XYZW', 2), 'XYZ': ('XYZW', 3)}
# Changing one of these needs new shaders or wires, the others are uniforms.
STRUCTURAL = 'Enable Layer Masksource'


def menuToken(label: str) -> str:
	return ''.join(ch for ch in label.lower() if ch.isalnum())


class CompStackExt:
	def __init__(self, ownerComp: COMP) -> None:
		self.ownerComp = ownerComp
		self._library = {}
		self._libraryKey = None
		self._pending = False

	def onDestroyTD(self) -> None:
		self._pending = False

	def onInitTD(self) -> None:
		"""The code or the effects may have changed since the shaders were written, also while the
		project was closed. Without a change this writes nothing."""
		run('if args[0].valid: args[0].ext.CompStack.Rebuild()', self.ownerComp, delayFrames=5)

	# Public

	def AddEffect(self, effectType: str, index: Optional[int] = None, **values: Any) -> COMP:
		"""Adds an effect at `index`, by default at the end, and sets the parameters in `values`."""
		effect = self.library()[effectType]
		comp = self._createEffect(effect, values)
		order = [c for c in self.effectComps() if c != comp]
		order.insert(len(order) if index is None else max(0, min(index, len(order))), comp)
		self._writeOrder(order)
		self.ownerComp.par.Selected = comp.name
		self.Rebuild()
		return comp

	def RemoveEffect(self, name: str) -> None:
		"""Deletes an effect. The one that takes its place becomes the selected one."""
		order = self.effectComps()
		index = [c.name for c in order].index(name)
		order.pop(index).destroy()
		self._writeOrder(order)
		if self.ownerComp.par.Selected.eval() == name:
			self.ownerComp.par.Selected = order[min(index, len(order) - 1)].name if order else ''
		self.Rebuild()

	def DuplicateEffect(self, name: str) -> COMP:
		"""Copies an effect with its settings right after itself."""
		order = self.effectComps()
		index = [c.name for c in order].index(name)
		comp = self._stack().copy(order[index], name=order[index].par.Fxtype.eval() + '1')
		order.insert(index + 1, comp)
		self._writeOrder(order)
		self.ownerComp.par.Selected = comp.name
		self.Rebuild()
		return comp

	def MoveEffect(self, name: str, index: int) -> None:
		"""Moves an effect so that it is the one at `index`, 0 being applied first."""
		order = self.effectComps()
		comp = order.pop([c.name for c in order].index(name))
		order.insert(max(0, min(index, len(order))), comp)
		self._writeOrder(order)
		self.Rebuild()

	def ClearStack(self) -> None:
		"""Deletes every effect."""
		for comp in self.effectComps():
			comp.destroy()
		self.ownerComp.par.Selected = ''
		self.Rebuild()

	def GetStack(self) -> list:
		"""The stack as plain data that json can write: [{'type': ..., <parameter>: value}]. A value is
		a number, a menu name, the path of a TOP, '=<expression>' or {'bind': <expression>}. An export
		is made by the CHOP it comes from, only the value it has now is kept."""
		data = []
		for comp in self.effectComps():
			entry = {'type': comp.par.Fxtype.eval()}
			for p in comp.customPars:
				if p.page.name == 'Info':
					continue
				if p.mode == ParMode.BIND:
					entry[p.name] = {'bind': p.bindExpr}
				elif p.mode == ParMode.EXPORT:
					entry[p.name] = self._plain(comp, p.eval())
				elif p.isDefault:
					continue
				elif p.mode == ParMode.EXPRESSION:
					entry[p.name] = '=' + p.expr
				else:
					# A TOP that is missing right now still has its path in val.
					entry[p.name] = self._plain(comp, p.eval() if p.eval() is not None else p.val)
			data.append(entry)
		return data

	def SetStack(self, data: list) -> None:
		"""Replaces the stack with what GetStack() returned. An entry that cannot be used raises an
		error and leaves the stack as it is."""
		library, old, order = self.library(), self.effectComps(), []
		try:
			for entry in data:
				values = dict(entry)
				effectType = values.pop('type', None)
				if effectType not in library:
					raise ValueError('There is no effect %s' % effectType)
				order.append(self._createEffect(library[effectType], values))
		except Exception:
			for comp in order:
				comp.destroy()
			raise
		for comp in old:
			comp.destroy()
		# The old ones held the first numbers.
		numbers = {}
		for comp in order:
			effectType = comp.par.Fxtype.eval()
			numbers[effectType] = numbers.get(effectType, 0) + 1
			name = '%s%d' % (effectType, numbers[effectType])
			if comp.name != name:
				comp.name = name
		self._writeOrder(order)
		self.ownerComp.par.Selected = order[0].name if order else ''
		self.Rebuild()

	def Rebuild(self) -> None:
		"""Writes the shaders and wires of the stack. What did not change is left alone."""
		self._pending = False
		owner = self.ownerComp
		compiler = owner.op('fx_compiler').module
		try:
			instances = self._instances()
			passes = compiler.compile_stack(instances, self.library(), owner.op('effects/common').text)
		except compiler.LibraryError as e:
			owner.par.Status = 'Error: %s' % e
			self._refreshUi()
			return
		self._buildPasses(passes)
		self._buildProbe()
		owner.par.Status = '%d effect%s, %d pass%s' % (
			len(instances), '' if len(instances) == 1 else 's',
			len(passes), '' if len(passes) == 1 else 'es')
		self._refreshUi()

	# Called by the UI and the callbacks

	def scheduleRebuild(self) -> None:
		"""One rebuild at the end of the frame, however many parameters changed."""
		if not self._pending:
			self._pending = True
			run('args[0].ext.CompStack.runPendingRebuild()', self.ownerComp, endFrame=True)

	def runPendingRebuild(self) -> None:
		if self._pending:
			self.Rebuild()

	def onParValueChange(self, par: Par, prev: Any) -> None:
		handler = getattr(self, '_on%sValueChange' % par.name, None)
		if handler is not None:
			handler(par, prev)

	def onParPulse(self, par: Par) -> None:
		handler = getattr(self, '_on%sPulse' % par.name, None)
		if handler is not None:
			handler(par)

	def library(self) -> dict:
		"""{type: Effect}, read again when the compiler or one of the DATs in `effects` changed."""
		sources = {c: self.ownerComp.op('effects/' + c).text for c in CATEGORIES}
		text = '\0'.join([self.ownerComp.op('fx_compiler').text] + list(sources.values()))
		key = hashlib.md5(text.encode()).hexdigest()
		if key != self._libraryKey:
			self._library = self.ownerComp.op('fx_compiler').module.parse_library(sources)
			self._libraryKey = key
		return self._library

	def effectComps(self) -> list:
		"""The effects, first applied first."""
		comps = [c for c in self._stack().findChildren(type=baseCOMP, maxDepth=1)
		         if hasattr(c.par, 'Fxtype')]
		return sorted(comps, key=lambda c: (c.par.Index.eval(), c.name))

	def passNumbers(self) -> dict:
		"""{effect name: [numbers of the passes it renders in]}"""
		numbers = {}
		for i, top in enumerate(self._passTops(), 1):
			for name in top.fetch('effects', [], search=False):
				numbers.setdefault(name, []).append(i)
		return numbers

	def selectedComp(self) -> Optional[COMP]:
		name = self.ownerComp.par.Selected.eval()
		return self._stack().op(name) if name else None

	def bindUniforms(self, top: TOP, uniforms: list, reach: str = "op('../stack/%s').par.%s") -> None:
		"""Points the uniforms of a GLSL TOP at the parameters of the effects. `reach` is how an
		expression on the TOP gets to a parameter."""
		blocks = max(1, len(uniforms))
		if top.seq.vec.numBlocks != blocks:
			top.seq.vec.numBlocks = blocks
		for i in range(blocks):
			name, exprs = '', []
			if i < len(uniforms):
				name, effect, par, ptype = uniforms[i]
				base = reach % (effect, par)
				exprs = [base + s for s in SUFFIXES.get(ptype, ('.menuIndex' if ptype == 'menu' else '',))]
			self._assign(top.par['vec%dname' % i], name)
			for k, axis in enumerate('xyzw'):
				value = top.par['vec%dvalue%s' % (i, axis)]
				if k < len(exprs):
					if value.mode != ParMode.EXPRESSION or value.expr != exprs[k]:
						value.expr = exprs[k]
				else:
					self._assign(value, 0)

	def ensurePars(self, comp: COMP, effect: Any) -> None:
		"""Gives an effect's COMP the parameters it lacks and leaves the values of the others."""
		key = '%s %s' % (self._libraryKey, effect.type)
		if comp.fetch('schema', '', search=False) == key:
			return
		page = self._page(comp, 'Effect')
		for p in effect.params:
			if p.type == 'layer':
				self._ensureMenu(comp, page, p.name, p.label, SOURCES, 'in2', p.help)
				self._ensureTop(comp, page, p.name)
				continue
			new = self._ensurePar(comp, page, p.name, STYLES[p.type], p.label, p.help)
			pars = [q for q in comp.customPars if q.tupletName == p.name]
			if p.type == 'menu':
				pars[0].menuNames = [menuToken(o) for o in p.options]
				pars[0].menuLabels = p.options
			for i, q in enumerate(pars):
				if p.type in ('float', 'int', 'color', 'xy', 'xyz'):
					q.normMin, q.normMax = p.low, p.high
					q.min, q.max = p.low, p.high
					q.clampMin, q.clampMax = p.clampLow, p.clampHigh
				if p.expr:
					q.defaultExpr, q.defaultMode = p.expr, ParMode.EXPRESSION
					if new:
						q.expr = p.expr
					continue
				q.defaultMode = ParMode.CONSTANT
				q.default = p.default[i] if isinstance(p.default, tuple) else \
					pars[0].menuNames[p.default] if p.type == 'menu' else p.default
				if new:
					q.val = q.default
		page = self._page(comp, 'Blending')
		self._ensureNumber(comp, page, 'Enable', 'Toggle', 'Enable', 1,
		                   'Off takes the effect out of the shaders.')
		self._ensureNumber(comp, page, 'Opacity', 'Float', 'Opacity', 1.0,
		                   'How much of the effect goes onto the image.')
		if effect.blend:
			modes = [(menuToken(m), m) for m in self.ownerComp.op('fx_compiler').module.BLEND_MODES]
			self._ensureMenu(comp, page, 'Blend', 'Blend Mode', modes, 'normal',
			                 'How the result of the effect mixes with the image it was given.')
		self._ensureMenu(comp, page, 'Masksource', 'Mask', MASKS, 'off',
		                 'Limits the effect to the bright areas of an image.')
		self._ensureTop(comp, page, 'Masksource', 'Masktop')
		self._ensureMenu(comp, page, 'Maskchannel', 'Mask Channel', CHANNELS, 'luminance',
		                 'The channel of the mask to use.')
		self._ensureNumber(comp, page, 'Maskinvert', 'Toggle', 'Invert Mask', 0,
		                   'Limits the effect to the dark areas instead.')
		page = self._page(comp, 'Info')
		self._ensurePar(comp, page, 'Fxtype', 'Str', 'Type', 'The effect of the library this is.')
		self._ensurePar(comp, page, 'Index', 'Int', 'Index', 'Place in the stack, 0 is applied first.')
		comp.par.Fxtype = effect.type
		comp.par.Fxtype.readOnly = comp.par.Index.readOnly = True
		comp.color = self.ownerComp.op('ui').ext.StackUI.categoryColor(effect.category)
		comp.store('schema', key)

	# Private

	def _onRebuildPulse(self, par: Par) -> None:
		self.Rebuild()

	def _onOpenuiPulse(self, par: Par) -> None:
		self.ownerComp.op('window').par.winopen.pulse()

	def _onSelectedValueChange(self, par: Par, prev: Any) -> None:
		if not self._pending:
			self._buildProbe()
		self._refreshUi()

	def _onBypassValueChange(self, par: Par, prev: Any) -> None:
		self._refreshUi()

	def _stack(self) -> COMP:
		return self.ownerComp.op('stack')

	def _passTops(self) -> list:
		tops = self.ownerComp.op('passes').findChildren(type=glslmultiTOP, name='pass*', maxDepth=1)
		return sorted(tops, key=lambda t: t.digits)

	def _refreshUi(self) -> None:
		self.ownerComp.op('ui').ext.StackUI.refresh()

	def _writeOrder(self, comps: list) -> None:
		for i, comp in enumerate(comps):
			comp.par.Index = i
			comp.nodeX, comp.nodeY = 0, -200 * i
		self._fitAnnotation(self._stack())

	def _createEffect(self, effect: Any, values: dict) -> COMP:
		"""The COMP of a new effect. Nothing is left of it when one of `values` cannot be set."""
		comp = self._stack().create(baseCOMP, effect.type + '1')
		try:
			self.ensurePars(comp, effect)
			self._setValues(comp, values)
		except Exception:
			comp.destroy()
			raise
		return comp

	def _setValues(self, comp: COMP, values: dict) -> None:
		for name, value in values.items():
			par = comp.par[name]
			if par is None:
				raise ValueError('%s has no parameter %s' % (comp.name, name))
			if isinstance(value, dict):
				par.bindExpr = value['bind']
			elif isinstance(value, str) and value.startswith('='):
				par.expr = value[1:]
			else:
				par.val = value

	def _plain(self, comp: COMP, value: Any) -> Any:
		if isinstance(value, OP):
			return comp.relativePath(value)
		return value if isinstance(value, (bool, int, float)) else str(value)

	def _instances(self, before: Optional[COMP] = None) -> list:
		"""The enabled effects for the compiler, all of them or those applied before one."""
		compiler, library, instances = self.ownerComp.op('fx_compiler').module, self.library(), []
		for comp in self.effectComps():
			if comp == before:
				break
			effect = library.get(comp.par.Fxtype.eval())
			if effect is None:
				raise compiler.LibraryError('%s: there is no effect %s'
				                            % (comp.name, comp.par.Fxtype.eval()))
			self.ensurePars(comp, effect)
			if comp.par.Enable.eval():
				instances.append(self._instance(compiler, comp, effect))
		return instances

	def _instance(self, compiler: Any, comp: COMP, effect: Any) -> Any:
		def source(par: Par, topName: str) -> str:
			value = par.eval()
			return 'top:%s:%s' % (comp.name, topName) if value == 'top' else value

		layers = {p.name: source(comp.par[p.name], p.name + 'top')
		          for p in effect.params if p.type == 'layer'}
		mask = source(comp.par.Masksource, 'Masktop')
		return compiler.Instance(comp.name, effect.type, layers, '' if mask == 'off' else mask)

	# Custom parameters

	def _page(self, comp: COMP, name: str) -> Any:
		for page in comp.customPages:
			if page.name == name:
				return page
		return comp.appendCustomPage(name)

	def _ensurePar(self, comp: COMP, page: Any, name: str, style: str, label: str, text: str) -> bool:
		"""True when the parameter is new. One that became another type in the library is refused,
		replacing it would lose its value."""
		pars = [q for q in comp.customPars if q.tupletName == name]
		new = not pars
		if pars and (pars[0].style, len(pars)) != GROUPS.get(style, (style, 1)):
			raise self.ownerComp.op('fx_compiler').module.LibraryError(
				'%s: %s has another type in the library now. Delete the effect and add it again.'
				% (comp.name, name))
		if new:
			getattr(page, 'append' + style)(name)
			pars = [q for q in comp.customPars if q.tupletName == name]
		for q in pars:
			q.label, q.help = label, text
		return new

	def _ensureNumber(self, comp: COMP, page: Any, name: str, style: str, label: str, default: float,
	                  text: str) -> None:
		new = self._ensurePar(comp, page, name, style, label, text)
		par = comp.par[name]
		par.default = default
		if style == 'Float':
			par.clampMin = par.clampMax = True
		if new:
			par.val = default

	def _ensureMenu(self, comp: COMP, page: Any, name: str, label: str, options: Any, default: str,
	                text: str) -> None:
		new = self._ensurePar(comp, page, name, 'Menu', label, text)
		par = comp.par[name]
		par.menuNames, par.menuLabels = [o[0] for o in options], [o[1] for o in options]
		par.default = default
		if new:
			par.val = default

	def _ensureTop(self, comp: COMP, page: Any, menu: str, name: str = '') -> None:
		name = name or menu + 'top'
		self._ensurePar(comp, page, name, 'TOP', comp.par[menu].label + ' TOP',
		                'Any TOP. Used when the menu above is set to TOP Below.')
		comp.par[name].enableExpr = "me.par.%s == 'top'" % menu

	# Passes

	def _buildPasses(self, passes: list) -> None:
		home = self.ownerComp.op('passes')
		wanted = []
		for data in passes:
			wanted += [s for s in data.inputs if s.startswith('top:') and s not in wanted]
		for old in home.findChildren(type=selectTOP, maxDepth=1):
			if old.fetch('source', '', search=False) not in wanted:
				old.destroy()
		selects = {s.fetch('source', '', search=False): s
		           for s in home.findChildren(type=selectTOP, maxDepth=1)}
		for i, source in enumerate(wanted):
			if source not in selects:
				_, name, par = source.split(':')
				top = home.create(selectTOP, 'layer_%s_%s' % (name, par.lower()))
				top.par.top.expr = "op('../stack/%s').par.%s" % (name, par)
				top.store('source', source)
				selects[source] = top
			selects[source].nodeX, selects[source].nodeY = 0, -200 * (4 + i)

		tops = self._passTops()
		for top in reversed(tops[len(passes):]):
			self._destroyPass(top)
		tops = tops[:len(passes)]
		while len(tops) < len(passes):
			tops.append(self._createPass(home, 'pass%d' % (len(tops) + 1), 400 * (len(tops) + 1), 0))

		for i, (top, data) in enumerate(zip(tops, passes)):
			self._writePass(top, data, tops[:i], selects)
			self._assign(top.par.outputresolution, 'useinput' if data.scale == 'full' else data.scale)
			top.store('effects', data.effects)
			top.comment = ', '.join(data.effects)
		out = home.op('out1')
		last = tops[-1] if tops else home.op('in1')
		if list(out.inputs) != [last]:
			out.setInputs([last])
		out.nodeX, out.nodeY = 400 * (len(tops) + 1), 0
		self._fitAnnotation(home)

	def _buildProbe(self) -> None:
		"""The image the selected effect is given, for the histogram of its editor. An effect in the
		middle of a pass never has its input in a TOP. The effects before it compile to the passes that
		are there already, except for the last one: that is the probe. Nothing cooks it while the
		editor is hidden."""
		home, selected = self.ownerComp.op('passes'), self.selectedComp()
		probe, passes = home.op('probe'), []
		try:
			effect = self.library().get(selected.par.Fxtype.eval()) if selected else None
			if effect is not None and effect.editor:
				passes = self.ownerComp.op('fx_compiler').module.compile_stack(
					self._instances(selected), self.library(), self.ownerComp.op('effects/common').text)
		except ValueError:
			return      # Rebuild() reports it
		if not passes:
			if probe is not None:
				self._destroyPass(probe)
			return
		if probe is None:
			probe = self._createPass(home, 'probe', 400, -400)
			probe.par.outputresolution = 'custom'
			probe.par.resolutionw, probe.par.resolutionh = 256, 144
			probe.comment = 'What the selected effect is given'
		selects = {s.fetch('source', '', search=False): s
		           for s in home.findChildren(type=selectTOP, maxDepth=1)}
		self._writePass(probe, passes[-1], self._passTops()[:len(passes) - 1], selects)
		self._place(probe, 400 * len(passes), -400)
		self._fitAnnotation(home)

	def _writePass(self, top: TOP, data: Any, earlier: list, selects: dict) -> None:
		"""Wires, uniforms and shader of a pass that comes after the ones in `earlier`."""
		home = self.ownerComp.op('passes')
		images = {'prev': earlier[-1] if earlier else home.op('in1'),
		          'orig': earlier[data.orig] if data.orig >= 0 else home.op('in1')}
		inputs = [images.get(s) or selects.get(s) or home.op(s) for s in data.inputs]
		if list(top.inputs) != inputs:
			top.setInputs(inputs)
		self.bindUniforms(top, data.uniforms)
		dat = top.par.pixeldat.eval()
		if dat.text != data.text:
			dat.text = data.text

	def _destroyPass(self, top: TOP) -> None:
		for dock in list(top.docked):
			dock.destroy()
		top.destroy()

	def _place(self, top: TOP, x: int, y: int) -> None:
		"""Moves a pass with its DATs in a row under it."""
		top.nodeX, top.nodeY = x, y
		for i, dock in enumerate(sorted(top.docked, key=lambda d: not d.name.endswith('_pixel'))):
			dock.nodeX = x + i * (dock.nodeWidth + 20)
			dock.nodeY = y - dock.nodeHeight - 30

	def _createPass(self, home: COMP, name: str, x: int, y: int) -> TOP:
		top = home.create(glslmultiTOP, name)
		top.par.computedat = ''
		for dock in list(top.docked):
			if dock.name.endswith('_compute'):
				dock.destroy()
		self._place(top, x, y)
		top.par.inputextenduv = 'hold'
		top.par.premultrgbbyalpha = False
		# eval(): a menu parameter given as it is passes its index, which means another format here.
		top.par.format.expr = 'parent.CompStack.par.Format.eval()'
		return top

	def _assign(self, par: Par, value: Any) -> None:
		if par.mode != ParMode.CONSTANT or par.val != value:
			par.val = value

	def _fitAnnotation(self, comp: COMP) -> None:
		"""Keeps the network's annotation around operators that come and go."""
		found = [a for a in comp.findChildren(type=annotateCOMP, maxDepth=1, includeUtility=True)
		         if not a.name.startswith('envoy_bot_')]
		ops = comp.findChildren(maxDepth=1)
		if not found or not ops:
			return
		left, low = min(o.nodeX for o in ops), min(o.nodeY for o in ops)
		note = found[0]
		note.nodeX, note.nodeY = left - 70, low - 70
		note.nodeWidth = max(max(o.nodeX + o.nodeWidth for o in ops) - left + 140, 500)
		note.nodeHeight = max(o.nodeY + o.nodeHeight for o in ops) - low + 240
