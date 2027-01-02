"""
Graph JSON helpers shared by every node's Script DAT.

Only `build_node` and `read_graph_dat` touch TouchDesigner objects; everything else
is plain Python and unit tested in tests/.

A node COMP is expected to contain:
  - an In DAT named `in_<socket>` per input socket (JSON text, empty if unconnected)
  - one Script DAT per output socket, calling build_node(scriptOp, NODE, out_socket)
and to carry one custom parameter per literal input, named after the socket with
underscores removed and capitalised (`base_color` -> `Basecolor`; vectors use TD
tuplets, e.g. Basecolorr/g/b), plus one TOP parameter per sampler and one Menu parameter per
@menu (holding the item name), named the same way.
The graph does not hold the parameters' values but where they are: `pars` maps an input to its COMP
path and parameter name. Whoever generates a shader chooses what becomes of them, for a GLSL MAT and
for a path tracer alike:
  - edit_graph() makes every one a uniform, so changing a value neither recooks the graph nor
    recompiles the shader;
  - baked_graph() reads the values and compiles them in, which gives the fastest shader.
Inputs that stay uniforms in a baked shader are recorded as `uniforms` instead of `pars`: the @uniform
inputs of a node whose `Asuniform` toggle is on, and driven ones (`@uniform time = <expression>`).
Each @attrib has a Str parameter holding the geometry attribute's name, and a `<Name>type` Menu
when the snippet lets the node choose the attribute's size (`typed`).
"""
import json
import re

VERSION = 1


class MatxError(Exception):
	pass


def empty_graph():
	return {'version': VERSION, 'nodes': {}, 'output': None}


def parse_graph(text):
	text = (text or '').strip()
	if not text:
		return empty_graph()
	g = json.loads(text)
	if g.get('version') != VERSION:
		raise MatxError('unsupported graph version %r' % g.get('version'))
	g.setdefault('nodes', {})
	return g


def dump_graph(graph):
	"""Compact single-line JSON (Script DAT .text strips newlines)."""
	return json.dumps(graph, separators=(',', ':'), sort_keys=True)


def merge_graphs(graphs):
	"""Union of the nodes of several graphs. Same id must mean same node."""
	merged = empty_graph()
	for g in graphs:
		for nid, node in g['nodes'].items():
			if nid in merged['nodes'] and merged['nodes'][nid] != node:
				raise MatxError('node id %r appears twice with different contents' % nid)
			merged['nodes'][nid] = node
	return merged


def renumber_graph(graph):
	"""The part of graph its output depends on, with the node ids replaced by n1, n2, ... in the order
	the nodes are reached. A node's id comes from its operator id, which TouchDesigner assigns anew
	when a project is opened and when a COMP is copied or loaded; numbered this way, the same graph
	always generates the same shader and the same uniform names. A graph with an error or without an
	output is returned as is."""
	out = graph.get('output')
	if graph.get('error') or not out or out[0] not in graph['nodes']:
		return graph
	ids = {}

	def links(node):
		return [(s, v) for s, v in sorted(node.get('inputs', {}).items())
		        if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)]

	def visit(nid):
		if nid in ids or nid not in graph['nodes']:   # a missing node is reported by codegen
			return
		ids[nid] = 'n%d' % (len(ids) + 1)
		for _, v in links(graph['nodes'][nid]):
			visit(v[0])

	visit(out[0])
	nodes = {}
	for nid, new in ids.items():
		node = graph['nodes'][nid]
		inputs = dict(node.get('inputs', {}))
		inputs.update({s: [ids.get(v[0], v[0]), v[1]] for s, v in links(node)})
		nodes[new] = dict(node, inputs=inputs)
	return dict(graph, nodes=nodes, output=[ids[out[0]], out[1]])


def edit_graph(graph):
	"""graph with every value held by a parameter as a uniform. Nodes with such values are renamed after
	their COMP (n_<name>), so their uniforms keep their names when the graph around them changes: the
	previous shader, shown until the new one has compiled, stays right."""
	if graph.get('error'):
		return graph
	ids, nodes = {}, {}
	for nid, node in graph['nodes'].items():
		refs = dict(node.get('uniforms', {}), **node.get('pars', {}))
		new = nid
		if refs:
			# no double underscore, which GLSL reserves
			new = base = 'n_' + re.sub(r'[\W_]+', '_', sorted(refs.values())[0][0].split('/')[-1]).strip('_')
			k = 1
			while new in ids.values():   # same name in another network
				k += 1
				new = '%s_%d' % (base, k)
			node = {key: v for key, v in node.items() if key != 'pars'}
			node['uniforms'] = refs
		ids[nid] = new
		nodes[new] = node
	return _rename_nodes(dict(graph, nodes=nodes), ids)


def baked_graph(graph, read):
	"""graph with the values held by parameters as literals. read(COMP path, parameter name) returns one."""
	nodes = {}
	for nid, node in graph['nodes'].items():
		if node.get('pars'):
			values = {socket: read(*ref) for socket, ref in node['pars'].items()}
			node = {key: v for key, v in node.items() if key != 'pars'}
			node['inputs'] = dict(node.get('inputs', {}), **values)
		nodes[nid] = node
	return dict(graph, nodes=nodes)


def _rename_nodes(graph, ids):
	"""graph, whose nodes already have their new ids, with its links following ids {old: new}."""
	def link(v):
		return [ids.get(v[0], v[0]), v[1]] if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) else v
	nodes = {nid: dict(node, inputs={s: link(v) for s, v in node.get('inputs', {}).items()})
	         for nid, node in graph['nodes'].items()}
	return dict(graph, nodes=nodes, output=link(graph.get('output')))


def spec_from_snippet(snip):
	"""Node spec (see make_node) from a codegen.parse_snippet result."""
	return {'type': snip['type'],
	        'inputs': {name: t for (t, name, _) in snip['ins']},
	        'geometry': [name for (_, name, default) in snip['ins'] if isinstance(default, str)],
	        'outputs': {name: t for (t, name) in snip['outs']},
	        'samplers': {name: t for (t, name) in snip['samplers']},
	        'menus': {name: list(items) for (name, items) in snip.get('menus', [])},
	        'uniforms': list(snip.get('uniforms', [])),
	        'driven': list(snip.get('driven', {})),
	        'attribs': {name: (t, default, flavor) for (t, name, default, flavor) in snip.get('attribs', [])}}


def make_node(spec, node_id, literals, upstream, out_socket=None, samplers=None, uniforms=None,
              menus=None, attribs=None, pars=None):
	"""
	spec:      {'code': the node's own snippet text (optional), 'type': str, 'inputs': {socket: type}, 'outputs': {socket: type},
	            'samplers': {name: type}, 'menus': {name: [items]} (both optional)}
	literals:  {socket: value} known now
	pars:      {socket: [op path, par name]} for values held by the COMP's parameters
	upstream:  {socket: graph} parsed graph of each connected input (absent/empty = unconnected)
	samplers:  {name: TOP path} for the spec's samplers; unset ones are left out
	uniforms:  {socket: [op path, par name]} for unconnected inputs bound to a uniform; they
	           replace the literal (a connected input stays a link)
	menus:     {name: item} for the spec's menus (not sockets: compile-time constants)
	attribs:   {name: [geometry attribute, type]} for the spec's attribs; unset ones use the default
	Returns the graph including this node, with `output` -> [node_id, out_socket].
	"""
	outputs = list(spec.get('outputs', {}))
	if out_socket is None:
		out_socket = outputs[0] if outputs else None
	elif out_socket not in outputs:
		raise MatxError('%s has no output %r' % (spec['type'], out_socket))

	graphs, inputs, errors, node_uniforms, node_pars = [], {}, [], {}, {}
	for socket in spec['inputs']:
		g = upstream.get(socket)
		if g is not None and g.get('error'):
			errors.append(g['error'])
		elif g is not None and g.get('output'):
			graphs.append(g)
			src_id, src_sock = g['output']
			if src_sock is None:
				raise MatxError('%s.%s connected to a node without outputs' % (spec['type'], socket))
			inputs[socket] = [src_id, src_sock]
		elif socket in (uniforms or {}):
			node_uniforms[socket] = list(uniforms[socket])
		elif socket in (pars or {}):
			node_pars[socket] = list(pars[socket])
		elif socket in literals:
			inputs[socket] = literals[socket]
	merged = merge_graphs(graphs)
	merged['nodes'][node_id] = {'type': spec['type'], 'inputs': inputs}
	if spec.get('code'):
		merged['nodes'][node_id]['code'] = spec['code']
	if node_uniforms:
		merged['nodes'][node_id]['uniforms'] = node_uniforms
	if node_pars:
		merged['nodes'][node_id]['pars'] = node_pars
	if spec.get('samplers'):
		merged['nodes'][node_id]['samplers'] = {
			name: path for name, path in (samplers or {}).items() if name in spec['samplers'] and path}
	if spec.get('menus'):
		merged['nodes'][node_id]['menus'] = {
			name: item for name, item in (menus or {}).items() if name in spec['menus']}
	if spec.get('attribs'):
		merged['nodes'][node_id]['attribs'] = {
			name: list(a) for name, a in (attribs or {}).items() if name in spec['attribs'] and a[0]}
	merged['output'] = [node_id, out_socket]
	if errors:
		merged['error'] = errors[0]   # first upstream failure wins; Evaluate Shader reports it
	return merged


# --------------------------------------------------------------------------
# TouchDesigner adapters
# --------------------------------------------------------------------------

def par_name(socket):
	return socket.replace('_', '').capitalize()


def value_pars(comp, name):
	"""The Pars of a node COMP's parameter `name`, in component order; [] if it has none."""
	pars = [p for p in comp.pars(name + '*') if p.name == name or p.tupletName == name]
	return sorted(pars, key=lambda p: p.vecIndex)


def read_value(path, name):
	"""The value of a parameter a graph refers to (baked_graph's `read`): a number, or a list."""
	comp = op(path)
	pars = value_pars(comp, name) if comp is not None else []
	if not pars:
		raise MatxError('%s has no parameter %s' % (path, name))
	vals = [p.eval() for p in pars]
	return vals[0] if len(vals) == 1 else vals


def read_attrib(comp, name, type_, flavor):
	"""[geometry attribute, type] from a node COMP's attribute-name parameter (and its type menu
	when the attrib is `typed`); None when the name is blank, so the snippet's default applies."""
	par = comp.par[par_name(name)]
	attr = str(par.eval()).strip() if par is not None else ''
	if not attr:
		return None
	type_par = comp.par[par_name(name) + 'type'] if flavor == 'typed' else None
	return [attr, str(type_par.eval()) if type_par is not None else type_]


def read_top_path(comp, name):
	"""Path of the TOP set in a node COMP's sampler parameter, or None."""
	par = comp.par[par_name(name)]
	top = par.eval() if par is not None else None
	return top.path if top is not None and getattr(top, 'isTOP', False) else None


def build_node(scriptOp, spec, out_socket=None):
	"""Standard onCook body for a node's Script DAT."""
	comp = scriptOp.parent()
	upstream, uniforms, pars = {}, {}, {}
	# read the toggle, never a parameter's value: changing one must not recook the graph
	as_uniform = bool(spec.get('uniforms')) and comp.par['Asuniform'] is not None and comp.par.Asuniform.eval()
	for socket, type_ in spec['inputs'].items():
		if socket in spec['uniforms'] and (as_uniform or socket in spec.get('driven', ())):
			uniforms[socket] = [comp.path, par_name(socket)]
		elif socket in spec.get('geometry', ()):   # reads an attribute such as uv, whatever old parameter is left
			continue
		elif type_ != 'closure' and value_pars(comp, par_name(socket)):   # without one the default applies
			pars[socket] = [comp.path, par_name(socket)]
	samplers = {name: read_top_path(comp, name) for name in spec.get('samplers', {})}
	menus = {name: str(comp.par[par_name(name)].eval()) for name in spec.get('menus', {})
	         if comp.par[par_name(name)] is not None}
	attribs = {name: read_attrib(comp, name, t, flavor)
	           for name, (t, _, flavor) in spec.get('attribs', {}).items()}
	attribs = {name: a for name, a in attribs.items() if a}
	try:
		for socket in spec['inputs']:
			d = comp.op('in_' + socket)
			upstream[socket] = parse_graph(d.text) if d is not None and d.text.strip() else None
		g = make_node(spec, 'n%d' % comp.id, {}, upstream, out_socket, samplers, uniforms, menus, attribs,
		              pars)
	except (MatxError, ValueError) as e:
		g = empty_graph()
		g['error'] = '%s: %s' % (comp.path, e)
	scriptOp.clear()
	scriptOp.textFormat = True   # before .text: a table-mode DAT splits the text into cells
	scriptOp.text = dump_graph(g)
