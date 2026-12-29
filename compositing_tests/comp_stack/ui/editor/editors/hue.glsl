// The hues before the effect on top, after it at the bottom, and between them how much of the effect
// each gets. Red is in the middle, cyan at both ends.
float weight(float hue, float target) {
	return 1.0 - smoothstep(Range * 0.5, Range, abs(fract(hue - target + 0.5) - 0.5) * 360.0);
}

float hueX(float hue, vec2 size) { return xOf(fract(hue + 0.5), size); }

vec3 draw(vec2 p, vec2 size) {
	vec3 c = PANEL;
	float v = valueAt(p.x, size), hue = fract(v + 0.5), target = rgbToHsv(Target).x;
	vec3 pure = hsvToRgb(vec3(hue, 0.8, 0.86));
	c = strip(c, p, vec2(PAD, size.y - 26.0), vec2(size.x - PAD, size.y - 12.0), pure);
	c = strip(c, p, vec2(PAD, 36.0), vec2(size.x - PAD, 50.0), clamp(effect(vec4(pure, 1.0)).rgb, 0.0, 1.0));

	vec2 low = vec2(PAD, 56.0), high = vec2(size.x - PAD, size.y - 32.0);
	float height = high.y - low.y - 14.0, w = weight(hue, target), px = 1.0 / (size.x - 2.0 * PAD);
	float slope = (weight(hue + px, target) - weight(hue - px, target)) * 0.5 * height;
	float d = p.y - low.y - 1.0 - w * height;
	vec3 g = grid(p, low, high);
	g = mix(g, pure * mix(0.3, 0.72, clamp((p.y - low.y) / height, 0.0, 1.0)), 0.9 * cover(d));
	g = marker(g, p, hueX(target, size), 0.25);
	g = mix(g, INK, clamp(1.4 - abs(d) / length(vec2(1.0, slope)), 0.0, 1.0));
	c = well(c, p, low, high, 4.0, g);

	float reach = min(Range / 360.0, 0.4999);
	c = knob(c, p, vec2(hueX(target - reach, size), low.y + 1.0), vec3(0.35), 1);
	c = knob(c, p, vec2(hueX(target + reach, size), low.y + 1.0), vec3(0.35), 1);
	return knob(c, p, vec2(hueX(target, size), low.y + 1.0 + height), hsvToRgb(vec3(target, 0.8, 0.86)), 0);
}
