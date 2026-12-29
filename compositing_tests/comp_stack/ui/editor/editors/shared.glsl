// What the editors draw with. Positions and distances are in pixels, y goes up. The places of the
// handles are the ones EditorExt looks for them at: change both together.
// The greys are the ones of StackUIExt. They are neutral, a tint would bias the eye.

const float PAD = 20.0;
const float HEAD = 36.0;        // the title above the editor
const vec3 BACK = vec3(0.25);
const vec3 GRAPH = vec3(0.15);
const vec3 LINE = vec3(0.24);
const vec3 INK = vec3(0.9);

uniform vec4 uHot;      // r: number of the handle under the mouse, as in the HANDLES of EditorExt

// Value from 0 to 1 at a pixel, and back
float valueAt(float x, vec2 size) { return (x - PAD) / (size.x - 2.0 * PAD); }

float xOf(float value, vec2 size) { return PAD + value * (size.x - 2.0 * PAD); }

// Coverage of a pixel from its distance to a shape, below 0 inside
float cover(float d) { return clamp(0.5 - d, 0.0, 1.0); }

float boxDistance(vec2 p, vec2 low, vec2 high) {
	vec2 q = max(low - p, p - high);
	return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
}

vec3 checker(vec2 p) {
	vec2 q = floor(p / 6.0);
	return vec3(mod(q.x + q.y, 2.0) < 1.0 ? 0.22 : 0.32);
}

// A handle from its distance: a halo when the mouse would take it, a dark edge, a light rim
vec3 handleShape(vec3 under, float d, vec3 fill, int handle) {
	if (handle == int(uHot.r)) under = mix(under, INK, 0.4 * cover(d - 5.0));
	under = mix(under, vec3(0.08), cover(d - 1.0));
	under = mix(under, INK, cover(d));
	return mix(under, fill, cover(d + 2.0));
}

// A triangle standing under `tip`, 14 high
vec3 pointer(vec3 under, vec2 p, vec2 tip, vec3 fill, int handle) {
	vec2 q = p - tip;
	float d = max((abs(q.x) * 14.0 + q.y * 8.0) / length(vec2(14.0, 8.0)), -14.0 - q.y);
	return handleShape(under, d, fill, handle);
}

vec3 knob(vec3 under, vec2 p, vec2 at, vec3 fill, int handle) {
	return handleShape(under, length(p - at) - 7.0, fill, handle);
}

// The histogram of the image the effect is given. y goes from 0 to 1 over `height` pixels.
// Channel: -1 luminance, 0 red, green and blue, 1 to 3 one of them
vec3 histogram(vec3 under, float value, float y, float height, int channel) {
#if TD_NUM_2D_INPUTS > 0
	if (value < 0.0 || value > 1.0) return under;
	vec4 h = texture(sTD2DInputs[0], vec2((value * 255.0 + 0.5) / 256.0, 0.5));
	vec4 k = clamp((h * 0.94 - y) * height + 0.5, 0.0, 1.0);
	if (channel < 0) return mix(under, vec3(0.45), k.a);
	// Where the three overlap the image is grey, so is the graph.
	if (channel == 0) return under + k.rgb * 0.36;
	vec3 color = 0.2 + 0.4 * vec3(equal(ivec3(channel), ivec3(1, 2, 3)));
	return mix(under, color, k[channel - 1]);
#else
	return under;
#endif
}
