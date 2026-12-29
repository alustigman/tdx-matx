// Helpers every pass gets. Colours are premultiplied between passes and in sample effects,
// straight in color effects.

const float PI = 3.14159265359;
const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

vec4 tex(sampler2D s, vec2 uv) { return textureLod(s, uv, 0.0); }

float luma(vec3 c) { return dot(c, LUMA); }

vec4 premul(vec4 c) { return vec4(c.rgb * c.a, c.a); }

vec4 unpremul(vec4 c) { return c.a > 1e-5 ? vec4(c.rgb / c.a, c.a) : vec4(0.0); }

vec4 over(vec4 top, vec4 bottom) { return top + bottom * (1.0 - top.a); }

mat2 rot2(float degrees) {
	float a = radians(degrees), s = sin(a), k = cos(a);
	return mat2(k, s, -s, k);
}

// Edge: 0 transparent, 1 hold, 2 repeat, 3 mirror
vec4 texEdge(sampler2D s, vec2 uv, int edge) {
	if (edge == 0) {
		vec2 inside = step(vec2(0.0), uv) * step(uv, vec2(1.0));
		return tex(s, uv) * inside.x * inside.y;
	}
	if (edge == 2) uv = fract(uv);
	if (edge == 3) uv = 1.0 - abs(mod(uv, 2.0) - 1.0);
	return tex(s, uv);
}

float hash21(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * 0.1031);
	q += dot(q, q.yzx + 33.33);
	return fract((q.x + q.y) * q.z);
}

vec2 hash22(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	q += dot(q, q.yzx + 33.33);
	return fract((q.xx + q.yz) * q.zy);
}

vec3 rgbToHsv(vec3 c) {
	vec4 p = c.g < c.b ? vec4(c.bg, -1.0, 2.0 / 3.0) : vec4(c.gb, 0.0, -1.0 / 3.0);
	vec4 q = c.r < p.x ? vec4(p.xyw, c.r) : vec4(c.r, p.yzx);
	float d = q.x - min(q.w, q.y);
	return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + 1e-10)), d / (q.x + 1e-10), q.x);
}

vec3 hsvToRgb(vec3 c) {
	vec3 p = abs(fract(c.xxx + vec3(1.0, 2.0 / 3.0, 1.0 / 3.0)) * 6.0 - 3.0);
	return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y);
}

vec3 toLinear(vec3 c) {
	return mix(c / 12.92, pow(max((c + 0.055) / 1.055, 0.0), vec3(2.4)), step(0.04045, c));
}

vec3 toSrgb(vec3 c) {
	return mix(c * 12.92, 1.055 * pow(max(c, 0.0), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

// Gaussian along `dir`, the size of one pixel along the axis to blur. `radius` is in pixels and
// covers two standard deviations. Above 64 pixels the samples spread out.
vec4 gauss(sampler2D s, vec2 uv, vec2 dir, float radius) {
	vec4 sum = tex(s, uv);
	if (radius < 0.05) return sum;
	float count = min(ceil(radius), 64.0), total = 1.0;
	for (int i = 1; i <= 64; i++) {
		if (float(i) > count) break;
		float x = float(i) / count;
		float w = exp(-2.0 * x * x);
		vec2 o = dir * radius * x;
		sum += w * (tex(s, uv + o) + tex(s, uv - o));
		total += 2.0 * w;
	}
	return sum / total;
}

// The highest values in a disc around the pixel, or the lowest, in two passes: discNear goes through
// a small disc pixel by pixel, discFar moves that one around in rings, close enough to leave no gap.
// The radius is in pixels, up to 32.
float discPart(float radius) { return max(min(floor(radius), 3.0), ceil(radius * 0.25)); }

vec4 discNear(sampler2D s, vec2 uv, vec2 px, float radius, bool lowest, int edge) {
	float part = min(discPart(radius), 8.0);
	vec4 r = tex(s, uv);
	for (int y = -8; y <= 8; y++) {
		for (int x = -8; x <= 8; x++) {
			vec2 o = vec2(x, y);
			if (dot(o, o) > part * part) continue;
			vec4 v = texEdge(s, uv + o * px, edge);
			r = lowest ? min(r, v) : max(r, v);
		}
	}
	return r;
}

vec4 discFar(sampler2D s, vec2 uv, vec2 px, float radius, bool lowest, int edge) {
	float rest = radius - min(discPart(radius), 8.0);
	vec4 r = tex(s, uv);
	if (rest <= 0.0) return r;
	for (int ring = 1; ring <= 3; ring++) {
		for (int i = 0; i < ring * 8; i++) {
			float t = float(i) * PI / float(ring * 4);
			vec4 v = texEdge(s, uv + vec2(cos(t), sin(t)) * rest * float(ring) / 3.0 * px, edge);
			r = lowest ? min(r, v) : max(r, v);
		}
	}
	return r;
}

// Photoshop's hue, saturation, color and luminosity modes
float lumPs(vec3 c) { return dot(c, vec3(0.3, 0.59, 0.11)); }

float satPs(vec3 c) { return max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b)); }

// Colours are clipped at white, or at their own brightest channel where that is above white already.
vec3 setLum(vec3 c, float l) {
	float top = max(1.0, max(c.r, max(c.g, c.b)));
	c += l - lumPs(c);
	float lo = min(c.r, min(c.g, c.b)), hi = max(c.r, max(c.g, c.b));
	if (lo < 0.0) c = l + (c - l) * l / max(l - lo, 1e-5);
	if (hi > top && l < top) c = l + (c - l) * (top - l) / max(hi - l, 1e-5);
	return c;
}

vec3 setSat(vec3 c, float s) {
	float lo = min(c.r, min(c.g, c.b)), hi = max(c.r, max(c.g, c.b));
	return hi > lo ? (c - lo) * s / (hi - lo) : vec3(0.0);
}

float softLight(float b, float s) {
	if (s <= 0.5) return b - (1.0 - 2.0 * s) * b * (1.0 - b);
	float d = b <= 0.25 ? ((16.0 * b - 12.0) * b + 4.0) * b : sqrt(max(b, 0.0));
	return b + (2.0 * s - 1.0) * (d - b);
}

vec3 colorBurn(vec3 b, vec3 s) {
	return mix(1.0 - min((1.0 - b) / max(s, 1e-5), 1.0), vec3(1.0), step(1.0, b));
}

vec3 colorDodge(vec3 b, vec3 s) {
	return mix(min(b / max(1.0 - s, 1e-5), 1.0), vec3(0.0), step(b, vec3(0.0)));
}

// b is what is below, s what is blended onto it. The order is BLEND_MODES of the compiler.
vec3 blendColor(vec3 b, vec3 s, int mode) {
	switch (mode) {
		case 1: return min(b, s);
		case 2: return b * s;
		case 3: return colorBurn(b, s);
		case 4: return max(b + s - 1.0, 0.0);
		case 5: return lumPs(b) < lumPs(s) ? b : s;
		case 6: return max(b, s);
		case 7: return b + s - b * s;
		case 8: return colorDodge(b, s);
		case 9: return b + s;
		case 10: return lumPs(b) > lumPs(s) ? b : s;
		case 11: return mix(2.0 * b * s, 1.0 - 2.0 * (1.0 - b) * (1.0 - s), step(0.5, b));
		case 12: return vec3(softLight(b.r, s.r), softLight(b.g, s.g), softLight(b.b, s.b));
		case 13: return mix(2.0 * b * s, 1.0 - 2.0 * (1.0 - b) * (1.0 - s), step(0.5, s));
		case 14: return mix(colorBurn(b, 2.0 * s), colorDodge(b, 2.0 * s - 1.0), step(0.5, s));
		case 15: return clamp(b + 2.0 * s - 1.0, 0.0, 1.0);
		case 16: return mix(min(b, 2.0 * s), max(b, 2.0 * s - 1.0), step(0.5, s));
		case 17: return step(1.0, b + s);
		case 18: return abs(b - s);
		case 19: return b + s - 2.0 * b * s;
		case 20: return max(b - s, 0.0);
		case 21: return min(b / max(s, 1e-5), max(b, 1.0));		// never brighter than white makes it
		case 22: return setLum(setSat(s, satPs(b)), lumPs(b));
		case 23: return setLum(setSat(b, satPs(s)), lumPs(b));
		case 24: return setLum(s, lumPs(b));
		case 25: return setLum(b, lumPs(s));
	}
	return s;
}

// How the result of an effect goes onto the image it was given. Where the two differ in alpha the
// more opaque one weighs more, which is what mixing premultiplied colours does. A blend mode only
// works on the part of the result that has image under it. Nothing keeps a colour where it is
// transparent, whether the next effect shares the pass or not.
vec4 mixStraight(vec4 a, vec4 b, int mode, float amount) {
	float under = b.a > 1e-5 ? min(a.a / b.a, 1.0) : 1.0;
	if (mode != 0) b.rgb = mix(b.rgb, blendColor(a.rgb, b.rgb, mode), under);
	float alpha = mix(a.a, b.a, amount);
	if (alpha <= 1e-5) return vec4(0.0);
	if (a.a == b.a) return vec4(mix(a.rgb, b.rgb, amount), alpha);
	return vec4(mix(a.rgb * a.a, b.rgb * b.a, amount) / alpha, alpha);
}

vec4 mixPremul(vec4 a, vec4 b, int mode, float amount) {
	if (mode == 0) return mix(a, b, amount);
	return premul(mixStraight(unpremul(a), unpremul(b), mode, amount));
}

// The image with light added to it, premultiplied. Light on a transparent image has to be opaque to
// be seen by the effects after it.
vec4 addLight(vec4 image, vec3 light) {
	float a = clamp(max(light.r, max(light.g, light.b)), 0.0, 1.0);
	return vec4(image.rgb + light, max(image.a, a));
}

// A layer composited over the image, both straight
vec4 blendLayer(vec4 b, vec4 s, int mode) {
	vec3 mixed = mix(s.rgb, blendColor(b.rgb, s.rgb, mode), b.a);
	float a = s.a + b.a * (1.0 - s.a);
	return vec4((s.a * mixed + b.a * b.rgb * (1.0 - s.a)) / max(a, 1e-5), a);
}

// Channel: 0 luminance, 1 alpha, 2 red, 3 green, 4 blue
float channelOf(vec4 c, int channel) {
	if (channel == 1) return c.a;
	if (channel == 0) return luma(c.rgb);
	return channel == 2 ? c.r : channel == 3 ? c.g : c.b;
}

float maskValue(vec4 c, int channel, bool inverted) {
	float m = clamp(channelOf(c, channel), 0.0, 1.0);
	return inverted ? 1.0 - m : m;
}

// Scales a layer's coordinates into the frame. Fit: 0 stretch, 1 fit inside, 2 fill, 3 native
vec2 layerUv(sampler2D s, vec2 uv, vec2 frame, int fit, vec2 position, float size, float angle) {
	vec2 layer = vec2(textureSize(s, 0));
	vec2 drawn = frame;
	vec2 k = frame / layer;
	if (fit == 1) drawn = layer * min(k.x, k.y);
	if (fit == 2) drawn = layer * max(k.x, k.y);
	if (fit == 3) drawn = layer;
	vec2 p = (uv - 0.5 - position) * frame;
	return rot2(-angle) * p / (drawn * max(size, 1e-4)) + 0.5;
}
