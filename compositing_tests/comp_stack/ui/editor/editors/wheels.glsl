// A wheel moves the three channels apart, the slider next to it moves them together.
const float STRENGTH = 0.5;
const vec3 TRACK = vec3(0.15);

vec3 wheel(vec3 c, vec2 p, vec2 center, float radius, vec3 color, int handle) {
	vec2 q = (p - center) / radius;
	float r = length(q);
	vec3 tone = hsvToRgb(vec3(atan(q.y, q.x) / (2.0 * PI) + 1.0, 1.0, 1.0));
	float disc = cover((r - 1.0) * radius);
	// Grey in the middle, where nothing changes. The colour is strongest at the rim.
	c = mix(c, TRACK, cover((r - 1.0) * radius - 2.0));
	c = mix(c, mix(vec3(0.22), tone * 0.62, smoothstep(0.0, 1.0, r)), disc);
	c = mix(c, vec3(0.0), 0.3 * disc * max(cover(abs(p.x - center.x) - 0.1), cover(abs(p.y - center.y) - 0.1)));

	float level = (color.r + color.g + color.b) / 3.0;
	vec3 apart = (color - level) / STRENGTH;
	const float s = 0.8660254;
	vec2 at = (apart.r * vec2(1.0, 0.0) + apart.g * vec2(-0.5, s) + apart.b * vec2(-0.5, -s)) * 2.0 / 3.0;
	at /= max(length(at), 1.0);

	float x = center.x + radius + 22.0;
	c = mix(c, TRACK, cover(boxDistance(p, vec2(x - 2.0, center.y - radius), vec2(x + 2.0, center.y + radius))));
	c = mix(c, TRACK, cover(boxDistance(p, vec2(x - 7.0, center.y - 0.5), vec2(x + 7.0, center.y + 0.5))));
	c = knob(c, p, vec2(x, center.y + (clamp(level, 0.0, 2.0) - 1.0) * radius), vec3(0.45), handle + 1);
	return knob(c, p, center + at * radius, clamp(color * 0.5, 0.0, 1.0), handle);
}

vec3 draw(vec2 p, vec2 size) {
	float column = size.x / 3.0, room = size.y - HEAD - 34.0;
	float radius = min(room * 0.5 - 6.0, column * 0.5 - 30.0);
	int i = clamp(int(p.x / column), 0, 2);
	vec2 center = vec2((float(i) + 0.5) * column - 14.0, 34.0 + room * 0.5);
	return wheel(BACK, p, center, radius, i == 0 ? Lift : i == 1 ? Gamma : Gain, i * 2);
}
