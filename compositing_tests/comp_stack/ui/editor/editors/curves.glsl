float curve(float v) { return effect(vec4(vec3(v), 1.0))[max(Channel - 1, 0)]; }

vec3 draw(vec2 p, vec2 size) {
	vec2 low = vec2(PAD, 50.0), high = size - vec2(PAD, HEAD + 6.0);
	float height = high.y - low.y, v = valueAt(p.x, size), y = (p.y - low.y) / height;

	vec3 g = histogram(GRAPH, v, y, height, Channel);
	vec2 grid = abs(fract(vec2(v, y) * 4.0 + 0.5) - 0.5) * 0.25 * vec2(high.x - low.x, height);
	g = mix(g, LINE, max(cover(grid.x - 0.1), cover(grid.y - 0.1)));
	// The curve that changes nothing
	float slant = (y - v) * height / length(vec2(height / (high.x - low.x), 1.0));
	g = mix(g, vec3(0.36), cover(abs(slant) - 0.1));
	vec3 c = mix(BACK, g, cover(boxDistance(p, low, high)));

	vec3 ink = Channel == 0 ? INK : 0.45 + 0.55 * vec3(equal(ivec3(Channel), ivec3(1, 2, 3)));
	if (v >= 0.0 && v <= 1.0) {
		float px = 1.0 / (high.x - low.x), at = curve(v);
		float slope = (curve(min(v + px, 1.0)) - curve(max(v - px, 0.0))) * 0.5 * height;
		float d = abs(p.y - low.y - at * height) / length(vec2(1.0, slope));
		c = mix(c, vec3(0.08), 0.6 * cover(d - 1.8));
		c = mix(c, ink, cover(d - 0.7));
	}
	float points[5] = float[5](Blacks, Shadows, Midtones, Highlights, Whites);
	for (int i = 0; i < 5; i++)
		c = knob(c, p, vec2(xOf(float(i) * 0.25, size), low.y + points[i] * height), ink * 0.4, i);
	return c;
}
