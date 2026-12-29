// For any effect: the histogram, what the effect makes of the values under it, and the handles
vec3 draw(vec2 p, vec2 size) {
	float v = valueAt(p.x, size);
	vec2 low = vec2(PAD, 74.0), high = vec2(size.x - PAD, size.y - HEAD);
	vec3 g = histogram(GRAPH, v, (p.y - low.y) / (high.y - low.y), high.y - low.y, -1);
	for (int i = 0; i < HANDLES; i++) g = mix(g, INK, 0.8 * cover(abs(p.x - xOf(handleValue(i), size)) - 0.2));
	vec3 c = mix(BACK, g, cover(boxDistance(p, low, high)));

	vec4 e = effect(vec4(vec3(v), 1.0));
	c = mix(c, mix(checker(p), e.rgb, e.a), cover(boxDistance(p, vec2(PAD, 44.0), vec2(size.x - PAD, 70.0))));
	for (int i = 0; i < HANDLES; i++) c = pointer(c, p, vec2(xOf(handleValue(i), size), 43.0), vec3(0.5), i);
	return c;
}
