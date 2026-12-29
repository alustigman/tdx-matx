float mapped(float v) { return clamp(effect(vec4(vec3(v), 1.0)).g, 0.0, 1.0); }

vec3 draw(vec2 p, vec2 size) {
	vec3 c = PANEL;
	float v = valueAt(p.x, size);

	vec2 low = vec2(PAD, 84.0), high = vec2(size.x - PAD, size.y - 12.0);
	vec3 g = histogram(grid(p, low, high), p, low, high, 0);
	// What gets clipped is dimmed.
	if (v < Inblack || v > Inwhite) g = mix(g, PANEL * 0.82, 0.76);
	g = marker(marker(g, p, xOf(Inblack, size), 0.7), p, xOf(Inwhite, size), 0.7);
	// What the effect makes of the values
	float px = 1.0 / (size.x - 2.0 * PAD), height = high.y - low.y - 6.0, o = mapped(clamp(v, 0.0, 1.0));
	float slope = (mapped(min(v + px, 1.0)) - mapped(max(v - px, 0.0))) * 0.5 * height;
	g = mix(g, vec3(0.95), 0.55 * clamp(1.2 - abs(p.y - low.y - 3.0 - o * height) / length(vec2(1.0, slope)), 0.0, 1.0));
	c = well(c, p, low, high, 4.0, g);

	float middle = mix(Inblack, Inwhite, pow(0.5, Gamma));
	c = pin(c, p, vec2(xOf(middle, size), 82.0), vec3(0.5), 1);
	c = pin(c, p, vec2(xOf(Inblack, size), 82.0), vec3(0.05), 0);
	c = pin(c, p, vec2(xOf(Inwhite, size), 82.0), vec3(0.98), 2);

	c = strip(c, p, vec2(PAD, 33.0), vec2(size.x - PAD, 43.0), vec3(v));
	c = pin(c, p, vec2(xOf(Outblack, size), 32.0), vec3(0.05), 3);
	return pin(c, p, vec2(xOf(Outwhite, size), 32.0), vec3(0.98), 4);
}
