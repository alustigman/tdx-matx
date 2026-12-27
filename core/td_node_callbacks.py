"""
Shared Script DAT callbacks for every generated node COMP (see td_builder.py).

The node COMP carries its type in the read-only `Nodetype` parameter; the Script DAT is named
`graph_<output socket>` (or `graph` for a node without outputs). The node's sockets come from
its snippet in op.Matx's `snippets` COMP, so editing a .glsl header re-cooks every node of that
type. A Custom GLSL node has its own snippet, in its `code` DAT, and sends it along in the graph.
"""


def onCook(scriptOp: scriptDAT) -> None:
	core = op.Matx.op('core')
	matx = core.op('matx').module
	codegen = core.op('codegen').module
	comp = scriptOp.parent()
	node_type = comp.par.Nodetype.eval()
	own = comp.op('code')
	snippet = own if own is not None else op.Matx.op('snippets').op(node_type)
	if snippet is None:
		raise ValueError('no snippet DAT for node type %r' % node_type)
	try:
		spec = matx.spec_from_snippet(codegen.parse_snippet_cached(snippet.text))
	except codegen.MatxError as e:   # only what the user writes can get here
		scriptOp.addError(str(e))
		graph = dict(matx.empty_graph(), error='%s: %s' % (comp.path, e))
		scriptOp.clear()
		scriptOp.textFormat = True
		scriptOp.text = matx.dump_graph(graph)
		return
	if own is not None:
		spec['code'] = own.text
	name = scriptOp.name
	out_socket = name[len('graph_'):] if name.startswith('graph_') else None
	matx.build_node(scriptOp, spec, out_socket)
