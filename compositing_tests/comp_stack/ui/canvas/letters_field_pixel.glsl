// The distance of every pixel to the outline of the letters, in pixels, positive inside. Drawn once.
layout(location = 0) out vec4 fragColor;
const int REACH = 8;

void main() {
	ivec2 at = ivec2(gl_FragCoord.xy), last = textureSize(sTD2DInputs[0], 0) - 1;
	float here = texelFetch(sTD2DInputs[0], at, 0).a, best = float(REACH);
	bool inside = here > 0.5;
	for (int y = -REACH; y <= REACH; y++) for (int x = -REACH; x <= REACH; x++) {
		float a = texelFetch(sTD2DInputs[0], clamp(at + ivec2(x, y), ivec2(0), last), 0).a;
		if ((a > 0.5) != inside) {
			// How far the outline is into the pixel on the other side
			float into = inside ? a : 1.0 - a;
			best = min(best, length(vec2(x, y)) - 0.5 + into);
		}
	}
	// On the outline itself the coverage says where it runs.
	if (here > 0.02 && here < 0.98) best = min(best, abs(here - 0.5));
	fragColor = vec4(inside ? best : -best);
}
