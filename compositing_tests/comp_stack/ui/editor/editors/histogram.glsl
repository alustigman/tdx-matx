// For any effect: the histogram, what the effect makes of the values under it, and the handles
vec3 draw(vec2 p, vec2 size) {
	float v = valueAt(p.x, size);
	vec2 low = vec2(PAD, 72.0), high = vec2(size.x - PAD, size.y - 12.0);
	vec3 g = histogram(grid(p, low, high), p, low, high, -1);
	for (int i = 0; i < HANDLES; i++) g = marker(g, p, xOf(handleValue(i), size), 0.8);
	vec3 c = well(PANEL, p, low, high, 4.0, g);

	vec4 e = effect(vec4(vec3(clamp(v, 0.0, 1.0)), 1.0));
	c = strip(c, p, vec2(PAD, 47.0), vec2(size.x - PAD, 67.0), mix(checker(p), clamp(e.rgb, 0.0, 1.0), clamp(e.a, 0.0, 1.0)));
	for (int i = 0; i < HANDLES; i++) c = pin(c, p, vec2(xOf(handleValue(i), size), 46.0), vec3(0.45), i);
	return c;
}
