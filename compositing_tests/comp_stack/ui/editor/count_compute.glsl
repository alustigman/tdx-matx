// Counts the values of the image: red, green, blue and luminance, one pixel per value. Every row of
// the output holds the counts of one strip of the image.
layout(local_size_x = 256, local_size_y = 1) in;
const ivec2 SAMPLES = ivec2(256, 144);
const int STRIP = SAMPLES.y / 36;
shared uint counts[1024];

void main() {
	int x = int(gl_LocalInvocationID.x), row = int(gl_WorkGroupID.y);
	for (int k = 0; k < 4; k++) counts[x * 4 + k] = 0u;
	memoryBarrierShared();
	barrier();
	for (int i = 0; i < STRIP; i++) {
		vec4 c = textureLod(sTD2DInputs[0], (vec2(x, row * STRIP + i) + 0.5) / vec2(SAMPLES), 0.0);
		if (c.a < 0.01) continue;
		vec3 v = c.rgb / c.a;
		ivec4 bin = ivec4(clamp(vec4(v, dot(v, vec3(0.2126, 0.7152, 0.0722))), 0.0, 1.0) * 255.0 + 0.5);
		for (int k = 0; k < 4; k++) atomicAdd(counts[bin[k] * 4 + k], 1u);
	}
	memoryBarrierShared();
	barrier();
	vec4 n = vec4(counts[x * 4], counts[x * 4 + 1], counts[x * 4 + 2], counts[x * 4 + 3]);
	TDImageStoreOutput(0, ivec3(x, row, 0), n);
}
