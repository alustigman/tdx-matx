// Adds up the strips of `count`. The second pass smooths the counts, 8-bit images leave gaps between
// them, and scales them to 0-1. The first and the last value stay out of both: clipped images have
// most of their pixels there.
layout(location = 0) out vec4 fragColor;
const int STRIPS = 36;

vec4 smoothed(int bin) {
	if (bin < 1 || bin > 254) return texelFetch(sTD2DInputs[0], ivec2(bin, 0), 0);
	vec4 sum = vec4(0.0);
	float total = 0.0;
	for (int i = -5; i <= 5; i++) {
		if (bin + i < 1 || bin + i > 254) continue;
		float w = exp(-float(i * i) / 8.0);
		sum += w * texelFetch(sTD2DInputs[0], ivec2(bin + i, 0), 0);
		total += w;
	}
	return sum / total;
}

void main() {
	int bin = int(gl_FragCoord.x);
	vec4 n = vec4(0.0);
	if (uTDPass == 0) {
		for (int y = 0; y < STRIPS; y++) n += texelFetch(sTD2DInputs[0], ivec2(bin, y), 0);
	} else {
		vec4 most = vec4(1e-6);
		for (int i = 1; i < 255; i++) most = max(most, smoothed(i));
		most.rgb = vec3(max(most.r, max(most.g, most.b)));
		n = min(smoothed(bin) / most, 1.0);
	}
	fragColor = TDOutputSwizzle(n);
}
