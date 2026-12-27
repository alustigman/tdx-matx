// @type AmbientOcclusion
// @category Input
// @sampler sampler2D depth raster
// @menu quality low medium high
// @in float radius = 0.5 [0 2]
// @in vec3 normal = world_normal
// @out float ao
// @requires view hash
// How open the surface's surroundings are: 1 in the open, darker in corners and where things nearly
// touch, up to radius away. Connect it to the PBR's Ambient Occlusion, or use it as a mask for dirt.
// A GLSL MAT cannot trace rays, so it looks in a depth image: Depth takes a Depth TOP of a second
// Render TOP with the same camera and geometry, and any material as its Override Material. What
// that camera does not see does not darken. A path tracer traces real rays instead.
void matx_AmbientOcclusion(
#ifndef MATX_TRACE
                           sampler2D depth,
#endif
                           int quality, float radius, vec3 normal, out float ao)
{
	vec3 N = matx_shading_normal(normal);
	radius = max(radius, 0.0001);
#ifdef MATX_TRACE
	ao = matxOcclusion(iVert.worldSpacePos.xyz, N, radius);
#else
	const int STEPS = 4;
	int count = quality == MATX_AMBIENTOCCLUSION_QUALITY_LOW ? 8
	          : quality == MATX_AMBIENTOCCLUSION_QUALITY_MEDIUM ? 16 : 32;
	int cam = iVert.cameraIndex;
	vec3 tangent = normalize(cross(N, abs(N.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0)));
	vec3 bitangent = cross(N, tangent);
	vec3 start = iVert.worldSpacePos.xyz + N * 0.02 * radius;
	vec4 random = matx_hash_float(vec4(gl_FragCoord.xy, 0.0, 0.0));   // another pattern on every pixel
	float occluded = 0.0;
	for (int i = 0; i < count; i++)
	{
		// a direction around the normal, spread by the cosine, followed in a few steps
		float u = (float(i) + random.x) / float(count);
		float angle = 6.28318530718 * fract(float(i) * 0.61803398875 + random.y);
		float offset = fract(float(i) * 0.75487766625 + random.z);
		vec3 dir = sqrt(u) * (cos(angle) * tangent + sin(angle) * bitangent) + sqrt(1.0 - u) * N;
		for (int k = 0; k < STEPS; k++)
		{
			vec3 p = start + dir * radius * (float(k) + offset) / float(STEPS);
			vec4 clip = uTDMats[cam].camProj * vec4(p, 1.0);
			vec2 uv = clip.xy / clip.w * 0.5 + 0.5;
			if (clip.w <= 0.0 || any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0))))
				break;
			// is something in front of that point, and near enough to be what surrounds it?
			vec4 seen = uTDMats[cam].camProjInverse * vec4(uv * 2.0 - 1.0, textureLod(depth, uv, 0.0).r, 1.0);
			float behind = (uTDMats[cam].cam * vec4(seen.xyz / seen.w, 1.0)).z - (uTDMats[cam].cam * vec4(p, 1.0)).z;
			if (behind > 0.02 * radius && behind < 2.0 * radius)
			{
				occluded += 1.0;
				break;
			}
		}
	}
	ao = 1.0 - occluded / float(count);
#endif
}
