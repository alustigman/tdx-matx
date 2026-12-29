// The hues before the effect on top, after it at the bottom, and how much of it each gets between
float weight(float hue, float target) {
	return 1.0 - smoothstep(Range * 0.5, Range, abs(fract(hue - target + 0.5) - 0.5) * 360.0);
}

vec3 draw(vec2 p, vec2 size) {
	vec3 c = BACK;
	float v = valueAt(p.x, size), target = rgbToHsv(Target).x;
	vec3 pure = hsvToRgb(vec3(v, 0.85, 0.9));
	float head = size.y - HEAD;
	c = mix(c, pure, cover(boxDistance(p, vec2(PAD, head - 20.0), vec2(size.x - PAD, head))));
	c = mix(c, effect(vec4(pure, 1.0)).rgb, cover(boxDistance(p, vec2(PAD, 30.0), vec2(size.x - PAD, 50.0))));

	float bottom = 66.0, height = head - 36.0 - bottom;
	float graph = cover(boxDistance(p, vec2(PAD, 54.0), vec2(size.x - PAD, head - 24.0)));
	float w = weight(v, target);
	float px = 1.0 / (size.x - 2.0 * PAD);
	float slope = (weight(v + px, target) - weight(v - px, target)) * 0.5 * height;
	vec3 g = mix(GRAPH, pure * 0.45, cover(p.y - bottom - w * height));
	g = mix(g, INK, cover(abs(p.y - bottom - w * height) / length(vec2(1.0, slope)) - 0.7));
	c = mix(c, g, graph);

	float reach = Range / 360.0;
	c = knob(c, p, vec2(xOf(fract(target - reach), size), bottom), vec3(0.3), 1);
	c = knob(c, p, vec2(xOf(fract(target + reach), size), bottom), vec3(0.3), 1);
	return knob(c, p, vec2(xOf(target, size), bottom + height), hsvToRgb(vec3(target, 0.85, 0.9)), 0);
}
