float curve(float v) { return effect(vec4(vec3(v), 1.0))[max(Channel - 1, 0)]; }

vec3 draw(vec2 p, vec2 size) {
	vec2 low = vec2(PAD + 12.0, 50.0), high = size - vec2(PAD, 12.0), room = high - low;
	float v = (p.x - low.x) / room.x, y = (p.y - low.y) / room.y;
	float points[5] = float[5](Blacks, Shadows, Midtones, Highlights, Whites);
	vec3 ink = Channel == 0 ? INK : mix(vec3(1.0), vec3[3](RED, GREEN, BLUE)[Channel - 1], 0.8);

	vec3 g = histogram(grid(p, low, high), p, low, high, Channel == 0 ? -1 : Channel);
	// The histogram stays behind the curve.
	g = mix(TRACK, g, 0.62);
	// The curve that changes nothing
	g = mix(g, vec3(1.0), 0.16 * cover(segment(p, low, high) - 0.3));
	for (int i = 1; i < 4; i++) {
		if (p.y < low.y + points[i] * room.y) g = marker(g, p, low.x + room.x * float(i) * 0.25, 0.14);
	}
	vec3 c = well(PANEL, p, low, high, 4.0, g);
	c = strip(c, p, vec2(low.x, low.y - 9.0), vec2(high.x, low.y - 3.0), vec3(v));
	c = strip(c, p, vec2(PAD, low.y), vec2(PAD + 6.0, high.y), vec3(y));

	if (v >= 0.0 && v <= 1.0) {
		float px = 1.0 / room.x, at = curve(v);
		float slope = (curve(min(v + px, 1.0)) - curve(max(v - px, 0.0))) * 0.5 * room.y;
		float d = abs(p.y - low.y - at * room.y) / length(vec2(1.0, slope));
		c = mix(c, vec3(0.0), 0.5 * clamp(3.2 - d, 0.0, 1.0));
		c = mix(c, ink, clamp(1.4 - d, 0.0, 1.0));
	}
	for (int i = 0; i < 5; i++)
		c = knob(c, p, low + vec2(float(i) * 0.25, points[i]) * room, ink * (0.12 + 0.2 * float(i)), i);
	return c;
}
