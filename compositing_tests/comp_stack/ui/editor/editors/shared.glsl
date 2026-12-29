// What the editors draw with. Positions and distances are in pixels from the bottom left corner. The
// places of the handles are the ones EditorExt looks for them at: change both together.
// EditorExt puts the greys and colours of theme.json before this, as PANEL, TRACK, INK, RED and so on.

const float PAD = 20.0;

uniform vec4 uHot;      // r: number of the handle under the mouse, as in the HANDLES of EditorExt

// Value from 0 to 1 at a pixel, and back
float valueAt(float x, vec2 size) { return (x - PAD) / (size.x - 2.0 * PAD); }

float xOf(float value, vec2 size) { return PAD + value * (size.x - 2.0 * PAD); }

// Coverage of a pixel from its distance to a shape, below 0 inside
float cover(float d) { return clamp(0.5 - d, 0.0, 1.0); }

float roundBox(vec2 p, vec2 low, vec2 high, float r) {
	vec2 q = abs(p - (low + high) * 0.5) - (high - low) * 0.5 + r;
	return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float segment(vec2 p, vec2 a, vec2 b) {
	vec2 along = b - a;
	return length(p - a - along * clamp(dot(p - a, along) / max(dot(along, along), 1e-6), 0.0, 1.0));
}

vec3 checker(vec2 p) {
	vec2 q = floor(p / 6.0);
	return vec3(mod(q.x + q.y, 2.0) < 1.0 ? 0.15 : 0.24);
}

// A sunken place for a graph: light catches its lower edge. `inside` is what it shows.
vec3 well(vec3 under, vec2 p, vec2 low, vec2 high, float r, vec3 inside) {
	under = mix(under, vec3(1.0), 0.05 * cover(roundBox(p, low - vec2(0.0, 1.0), high - vec2(0.0, 1.0), r)));
	float d = roundBox(p, low, high, r);
	under = mix(under, vec3(0.03), cover(d));
	return mix(under, inside, cover(d + 1.0));
}

// The background of a graph, with lines at every quarter
vec3 grid(vec2 p, vec2 low, vec2 high) {
	vec3 c = TRACK;
	for (int i = 1; i < 4; i++) {
		vec2 at = floor(mix(low, high, float(i) * 0.25)) + 0.5;
		c = mix(c, vec3(1.0), 0.055 * max(cover(abs(p.x - at.x) - 0.01), cover(abs(p.y - at.y) - 0.01)));
	}
	return c;
}

// A strip that shows colours
vec3 strip(vec3 under, vec2 p, vec2 low, vec2 high, vec3 color) { return well(under, p, low, high, 2.0, color); }

// A soft shadow under a handle, from its distance
vec3 shaded(vec3 under, float d) {
	float k = clamp(1.0 - (d + 1.0) / 5.0, 0.0, 1.0);
	return mix(under, vec3(0.0), 0.45 * k * k);
}

vec3 handleShape(vec3 under, float d, float shadow, vec3 fill, float top, int handle) {
	bool hot = handle == int(uHot.r);
	under = shaded(under, shadow);
	if (hot) under = mix(under, vec3(1.0), 0.22 * cover(d - 4.5));
	under = mix(under, vec3(0.03), cover(d - 1.0));
	under = mix(under, (hot ? vec3(1.0) : INK * 0.97) * mix(0.88, 1.0, top), cover(d));
	return mix(under, fill, cover(d + 1.8));
}

// A mark like the index of a lens barrel, its tip at `tip`, 14 high
vec3 pin(vec3 under, vec2 p, vec2 tip, vec3 fill, int handle) {
	vec2 q = vec2(abs(p.x - tip.x), p.y - tip.y);
	float body = max(max(q.x - 5.5, -13.5 - q.y), (q.x * 6.0 + q.y * 5.5) / length(vec2(6.0, 5.5)));
	float round = body < -1.0 ? body : length(max(vec2(q.x - 4.5, -12.5 - q.y), 0.0)) - 1.0;
	float d = max(body, min(round, q.y < -6.0 ? round : body));
	return handleShape(under, d, d + (q.y > -6.0 ? 0.5 : 0.0), fill, clamp((q.y + 13.0) / 13.0, 0.0, 1.0), handle);
}

vec3 knob(vec3 under, vec2 p, vec2 at, vec3 fill, int handle) {
	float d = length(p - at) - 6.0;
	return handleShape(under, d, length(p - at + vec2(0.0, 1.0)) - 6.0, fill, clamp((p.y - at.y + 6.0) / 12.0, 0.0, 1.0), handle);
}

// The thumb of a slider
vec3 slide(vec3 under, vec2 p, vec2 at, int handle) {
	at.x = floor(at.x) + 0.5;
	float d = roundBox(p, at - vec2(4.0, 6.0), at + vec2(4.0, 6.0), 2.0);
	under = shaded(under, d);
	bool hot = handle == int(uHot.r);
	if (hot) under = mix(under, vec3(1.0), 0.2 * cover(d - 4.0));
	under = mix(under, vec3(0.03), cover(d - 1.0));
	under = mix(under, (hot ? vec3(1.0) : INK * 0.97) * mix(0.88, 1.0, (p.y - at.y + 6.0) / 12.0), cover(d));
	return mix(under, vec3(0.3), cover(abs(p.x - at.x) - 0.01) * cover(abs(p.y - at.y) - 3.0));
}

// A thin line where a handle stands
vec3 marker(vec3 under, vec2 p, float x, float strength) {
	return mix(under, vec3(1.0), strength * cover(abs(p.x - floor(x) - 0.5) - 0.01));
}

vec4 histogramAt(float value) {
#if TD_NUM_2D_INPUTS > 0
	return texture(sTD2DInputs[0], vec2((clamp(value, 0.0, 1.0) * 255.0 + 0.5) / 256.0, 0.5)) * 0.93;
#else
	return vec4(0.0);
#endif
}

// The histogram of the image the effect is given, in the box of a graph. A line runs along the top.
// channel: -1 luminance, 0 red, green and blue, 1 to 3 one of them
vec3 histogram(vec3 under, vec2 p, vec2 low, vec2 high, int channel) {
	float width = high.x - low.x, height = high.y - low.y, v = (p.x - low.x) / width, y = (p.y - low.y) / height;
	vec4 h = histogramAt(v), slope = (histogramAt(v + 1.0 / width) - histogramAt(v - 1.0 / width)) * 0.5 * height;
	vec4 d = (y - h) * height, edge = abs(d) / sqrt(1.0 + slope * slope);
	vec4 area = clamp(0.5 - d, 0.0, 1.0) * mix(0.55, 1.0, clamp(y, 0.0, 1.0));
	vec4 line = clamp(1.1 - edge, 0.0, 1.0) * step(0.004, h);
	if (channel < 0) return mix(mix(under, vec3(0.5), 0.55 * area.a), vec3(0.78), 0.9 * line.a);
	vec3 colors[3] = vec3[3](RED, GREEN, BLUE);
	for (int i = 0; i < 3; i++) {
		if (channel > 0 && channel != i + 1) continue;
		// Light adds up: where the three overlap the image is grey, and so is the graph.
		under += colors[i] * (0.42 * area[i] + 0.5 * line[i]);
	}
	return min(under, 1.0);
}
