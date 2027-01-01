"""
Materials for a path tracer: what Evaluate Shaders hold, as one GLSL library for a GLSL POP.

This is the library's side of the path tracer. The other side is the Path Tracer COMP of the td-pathtracing
project, which calls these functions through op.Matx when a row of its material table names an Evaluate
Shader in its `matx` column. Any other GLSL POP that traces rays can use them the same way:

	trace = op.Matx.op('core/td_trace').module
	lib = trace.library_for([op('evaluate_gold'), op('evaluate_wood')])   # lib['numbers'] has their numbers
	trace.bind(lib, op('glsl_path'))                                      # its Samplers, Colors, Vectors pages
	op('matx_materials').text = lib['library']                            # which the compute shader includes

Bind before the shader sees the library: a GLSL POP declares its uniforms from these pages.
What the shader has to define and call is in the README (Materials for a path tracer).
"""
import re
from typing import Callable, Optional

PREFIXES = ('uMatx_', 'sMatx_')   # every uniform and sampler of a library starts with one of these


def is_evaluate_shader(comp: Optional[OP]) -> bool:
	return (comp is not None and comp.isCOMP and comp.op('in_graph') is not None
	        and comp.op('glsl_mat') is not None and comp.par['Mode'] is not None)


def library_for(comps: list) -> dict:
	"""The materials of the Evaluate Shader COMPs `comps`: codegen.generate_library()'s result, plus
	`numbers`, the material number of each COMP by path, and `problems`, why one has none. A COMP listed
	twice is one material. A COMP's Mode decides what happens to the values set on its nodes, as for its
	GLSL MAT. Called in a cook, it makes the caller depend on everything the materials are made from."""
	core = op.Matx.op('core')
	codegen, matx = core.op('codegen').module, core.op('matx').module
	snippets, lib = core.op('td_eval_callbacks').module.load_library(op.Matx.op('snippets'))
	graphs, problems = {}, {}
	for comp in comps:
		if comp.path in graphs or comp.path in problems:
			continue
		try:
			if not is_evaluate_shader(comp):
				raise ValueError('not an Evaluate Shader')
			text = comp.op('in_graph').text
			if not text.strip():
				raise ValueError('nothing is connected to it')
			graph = matx.renumber_graph(matx.parse_graph(text))
			graph = matx.edit_graph(graph) if comp.par.Mode.eval() == 'edit' else matx.baked_graph(graph, matx.read_value)
			codegen.generate_library([graph], snippets, lib)
			graphs[comp.path] = graph
		except Exception as e:
			problems[comp.path] = re.sub(r'^material \d+: ', '', str(e))
	try:
		library = codegen.generate_library(list(graphs.values()), snippets, lib)
	except codegen.MatxError:   # each is fine alone, but some read one attribute as different types
		fit = {}
		for path, graph in graphs.items():
			try:
				codegen.generate_library(list(fit.values()) + [graph], snippets, lib)
				fit[path] = graph
			except codegen.MatxError as e:
				problems[path] = re.sub(r'^material \d+: ', '', str(e))
		graphs = fit
		library = codegen.generate_library(list(graphs.values()), snippets, lib)
	return dict(library, numbers={path: i for i, path in enumerate(graphs)}, problems=problems)


def bind(library: dict, pop: glslPOP) -> None:
	"""Makes the pages of `pop` hold the library's TOPs and uniforms, after the blocks it has of its own.
	Those of an earlier library are replaced. Values are read from the nodes by expressions, so changing one
	does not need another call."""
	bind_block = op.Matx.op('core/td_eval_callbacks').module._bind_block
	first = _own_blocks(pop, 'sampler', len(library['samplers']))
	for i, (uniform, path) in enumerate(library['samplers'], first):
		top = op(path)
		pop.par['sampler%dname' % i] = uniform
		pop.par['sampler%dtop' % i] = pop.relativePath(top) if top is not None else ''
		for axis in 'uvw':   # as on a GLSL MAT
			pop.par['sampler%dextend%s' % (i, axis)] = 'repeat'
		pop.par['sampler%dfilter' % i] = 'linear'
	pages = op.Matx.op('core/td_eval_callbacks').module.UNIFORM_PAGES
	for page, (seq, suffixes, _) in pages.items():
		rows = [u for u in library['uniforms'] if u[3] == page]
		first = _own_blocks(pop, seq, len(rows))
		for i, (uniform, path, par, _, ty) in enumerate(rows, first):
			if page == 'vector':
				pop.par['%s%dtype' % (seq, i)] = ty
			bind_block(pop, '%s%d' % (seq, i), suffixes, uniform, op(path), par)


def unbind(pop: glslPOP) -> None:
	"""Takes the uniforms and samplers of a library off the pages of `pop`."""
	for seq in ('sampler', 'vec', 'color'):
		_own_blocks(pop, seq, 0)


def _own_blocks(pop: glslPOP, name: str, extra: int) -> int:
	"""Makes room for `extra` blocks after the ones `pop` has of its own in a sequence, and returns the
	index of the first. A library's blocks always come last."""
	seq = getattr(pop.seq, name)
	names = [str(pop.par['%s%dname' % (name, i)].eval()) for i in range(seq.numBlocks)]
	own = next((i for i, n in enumerate(names) if n.startswith(PREFIXES)), len(names))
	while own and not names[own - 1]:   # the blank block TouchDesigner keeps
		own -= 1
	if seq.numBlocks != max(1, own + extra):
		seq.numBlocks = max(1, own + extra)
	if own == 0 and extra == 0 and names[0]:
		pop.par['%s0name' % name] = ''
	return own


def watch(library: dict) -> Callable[[], tuple]:
	"""A function that returns what the materials look like now, apart from their shader: every uniform's value
	and how often each TOP has cooked. A renderer that averages frames calls it every frame and starts again when
	the result changes. Good until the next library: the parameters are looked up once, here."""
	matx = op.Matx.op('core/matx').module
	pars = [p for (_, path, par, _, _) in library['uniforms'] if op(path) is not None
	        for p in matx.value_pars(op(path), par)]
	tops = [op(path) for (_, path) in library['samplers'] if op(path) is not None]

	def now() -> tuple:
		return (*[p.eval() for p in pars if p.valid], *[top.totalCooks for top in tops if top.valid])
	return now
