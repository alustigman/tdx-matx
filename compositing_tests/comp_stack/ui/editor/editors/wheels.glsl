// A wheel moves the three channels apart, the slider under it moves them together.
const float STRENGTH = 0.5;

vec3 wheel(vec3 c, vec2 p, vec2 center, float radius, vec3 color, int handle) {
	vec2 q = p - center;
	float r = length(q), inner = radius - 9.0;
	float hue = atan(q.y, q.x) / (2.0 * PI) + 1.0;
	c = shaded(c, length(q + vec2(0.0, 2.0)) - radius);
	c = mix(c, vec3(0.03), cover(r - radius));
	c = mix(c, hsvToRgb(vec3(hue, 0.7, 0.8)), cover(r - radius + 1.5) * cover(inner + 1.0 - r));
	// Grey in the middle, where nothing changes. The colour is strongest at the rim.
	vec3 face = mix(vec3(0.13), hsvToRgb(vec3(hue, 0.62, 0.42)), smoothstep(0.0, 1.0, r / inner));
	vec2 cross = floor(center) + 0.5;
	face = mix(face, vec3(1.0), 0.1 * max(cover(abs(p.x - cross.x) - 0.01), cover(abs(p.y - cross.y) - 0.01)));
	face = mix(face, vec3(1.0), 0.07 * cover(abs(r - inner * 0.5) - 0.3));

	float level = (color.r + color.g + color.b) / 3.0;
	vec3 apart = (color - level) / STRENGTH;
	const float s = 0.8660254;
	vec2 at = (apart.r * vec2(1.0, 0.0) + apart.g * vec2(-0.5, s) + apart.b * vec2(-0.5, -s)) * 2.0 / 3.0;
	at = at / max(length(at), 1.0) * (inner - 5.0);
	face = mix(face, vec3(1.0), 0.6 * cover(segment(p, center, center + at) - 0.7));
	c = mix(c, face, cover(r - inner));

	// The slider, 1 in its middle, with marks like the scale of a lens
	float reach = radius + 16.0;
	vec2 low = vec2(center.x - reach, 33.0), high = vec2(center.x + reach, 39.0);
	c = well(c, p, low, high, 3.0, TRACK * 0.8);
	float x = center.x + (clamp(level, 0.0, 2.0) - 1.0) * (reach - 5.0);
	c = mix(c, vec3(0.62), cover(roundBox(p, vec2(min(x, center.x), 34.5), vec2(max(x, center.x), 37.5), 0.0)));
	for (int i = 0; i <= 20; i++) {
		float tick = floor(center.x + (float(i) * 0.1 - 1.0) * (reach - 5.0)) + 0.5;
		bool main = i % 5 == 0;
		c = mix(c, vec3(1.0), (main ? 0.36 : 0.17) * cover(abs(p.x - tick) - 0.01) * step(main ? 25.0 : 27.0, p.y) * step(p.y, 30.0));
	}
	c = slide(c, p, vec2(x, 36.0), handle + 1);
	return knob(c, p, center + at, clamp(color * 0.5, 0.0, 1.0), handle);
}

vec3 draw(vec2 p, vec2 size) {
	float column = size.x / 3.0, radius = min((size.y - 60.0) * 0.5, column * 0.5 - 30.0);
	int i = clamp(int(p.x / column), 0, 2);
	vec2 center = vec2((float(i) + 0.5) * column, size.y * 0.5 + 20.0);
	vec3 c = PANEL;
	for (int k = 1; k < 3; k++) {
		float line = floor(column * float(k)) + 0.5, inside = step(12.0, p.y) * step(p.y, size.y - 12.0);
		c = mix(c, vec3(0.06), inside * cover(abs(p.x - line) - 0.01));
		c = mix(c, vec3(1.0), 0.045 * inside * cover(abs(p.x - line - 1.0) - 0.01));
	}
	return wheel(c, p, center, radius, i == 0 ? Lift : i == 1 ? Gamma : Gain, i * 2);
}
