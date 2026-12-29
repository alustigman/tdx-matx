//@effect gaussian_blur "Gaussian Blur" sample
//@help Smooth blur.
//@par Radius float 10 [0..100 "Radius" In pixels.
//@par Aspect float 0 [-1..1] "Direction" -1 blurs only vertically, 1 only horizontally.
//@pass
	return gauss(SRC, uv, vec2(PX.x, 0.0), Radius * min(1.0 + Aspect, 1.0));
//@pass
	return gauss(SRC, uv, vec2(0.0, PX.y), Radius * min(1.0 - Aspect, 1.0));

//@effect motion_blur "Motion Blur" sample
//@help Blur along a direction.
//@par Angle float 0 -180..180 "Angle" In degrees.
//@par Distance float 40 [0..300 "Distance" Length in pixels.
	vec2 d = vec2(cos(radians(Angle)), sin(radians(Angle))) * Distance * PX;
	vec4 sum = vec4(0.0);
	for (int i = 0; i < 48; i++) sum += tex(SRC, uv + d * ((float(i) + 0.5) / 48.0 - 0.5));
	return sum / 48.0;

//@effect radial_blur "Radial Blur" sample
//@help Spins or zooms around a point.
//@par Method menu 0 "Method" {Zoom|Spin} The movement.
//@par Amount float 0.15 [0..1 "Amount" Length of the zoom, or of the turn.
//@par Center xy 0.5,0.5 0..1 "Center" The point that stays sharp.
	vec2 p = (uv - Center) * RES;
	vec4 sum = vec4(0.0);
	float jitter = hash21(uv * RES);
	for (int i = 0; i < 48; i++) {
		float t = (float(i) + jitter) / 48.0 - 0.5;
		vec2 q = Method == 0 ? p * (1.0 + t * Amount) : rot2(t * Amount * 90.0) * p;
		sum += tex(SRC, q / RES + Center);
	}
	return sum / 48.0;

//@effect bokeh_blur "Bokeh Blur" sample
//@help Lens blur with the shape of an iris.
//@par Radius float 16 [0..64 "Radius" In pixels.
//@par Blades int 6 [0..12] "Blades" Sides of the iris. Below 3 it is round.
//@par Rotate float 0 -180..180 "Rotate" Turns the iris, in degrees.
//@par Boost float 1 [0..8 "Highlights" Gives bright points more weight.
	vec4 sum = vec4(0.0);
	float total = 0.0;
	for (int i = 0; i < 160; i++) {
		float r = sqrt((float(i) + 0.5) / 160.0), t = float(i) * 2.39996323;
		if (Blades >= 3) {
			float side = 2.0 * PI / float(Blades);
			r *= cos(side * 0.5) / cos(mod(t, side) - side * 0.5);
		}
		t += radians(Rotate);
		vec4 s = tex(SRC, uv + vec2(cos(t), sin(t)) * r * Radius * PX);
		float w = 1.0 + Boost * pow(clamp(luma(s.rgb), 0.0, 4.0), 4.0);
		sum += s * w;
		total += w;
	}
	return sum / total;

//@effect defocus "Defocus" sample noblend
//@help Blurs by a depth image, like Blender's Defocus.
//@par Layer layer - "Depth" Image holding the depth in red. It is stretched to the frame.
//@par Focus float 0.5 0..1 "Focus" The depth that is sharp.
//@par Range float 0.1 [0..1 "Range" Depth around the focus that stays sharp.
//@par Radius float 16 [0..64 "Radius" Largest blur in pixels.
	float here = max(abs(tex(Layer, uv).r - Focus) - Range, 0.0);
	vec4 sum = c;
	float total = 1.0;
	for (int i = 0; i < 96; i++) {
		float r = sqrt((float(i) + 0.5) / 96.0), t = float(i) * 2.39996323;
		vec2 q = uv + vec2(cos(t), sin(t)) * r * Radius * PX;
		float there = max(abs(tex(Layer, q).r - Focus) - Range, 0.0);
		// A pixel only spreads as far as its own blur reaches, so sharp things do not bleed.
		float w = smoothstep(r - 0.1, r + 0.1, clamp(min(here, there) * 3.0, 0.0, 1.0));
		sum += tex(SRC, q) * w;
		total += w;
	}
	return sum / total;

//@effect tilt_shift "Tilt Shift" sample
//@help Sharp along a band, blurred away from it.
//@par Center xy 0.5,0.5 0..1 "Center" A point of the sharp band.
//@par Angle float 0 -180..180 "Angle" Direction of the band, in degrees.
//@par Width float 0.1 [0..1 "Width" Half the height of the sharp band.
//@par Falloff float 0.25 [0.01..1 "Falloff" How fast the blur grows.
//@par Radius float 20 [0..100 "Radius" Largest blur in pixels.
//@pass
	float d = abs((rot2(-Angle) * ((uv - Center) * RES / RES.y)).y);
	return gauss(SRC, uv, vec2(PX.x, 0.0), Radius * smoothstep(Width, Width + max(Falloff, 1e-3), d));
//@pass
	float d = abs((rot2(-Angle) * ((uv - Center) * RES / RES.y)).y);
	return gauss(SRC, uv, vec2(0.0, PX.y), Radius * smoothstep(Width, Width + max(Falloff, 1e-3), d));

//@effect surface_blur "Surface Blur" sample
//@help Blurs flat areas and keeps the edges, like Blender's Bilateral Blur.
//@par Radius float 8 [0..32 "Radius" In pixels.
//@par Threshold float 0.15 [0.001..1 "Threshold" Differences above this count as an edge.
	vec4 sum = c;
	float total = 1.0;
	for (int i = 0; i < 96; i++) {
		float r = sqrt((float(i) + 0.5) / 96.0), t = float(i) * 2.39996323;
		vec4 s = tex(SRC, uv + vec2(cos(t), sin(t)) * r * Radius * PX);
		vec3 d = (s.rgb - c.rgb) / max(Threshold, 1e-3);
		float w = exp(-2.0 * r * r - dot(d, d));
		sum += s * w;
		total += w;
	}
	return sum / total;

//@effect median "Median" sample
//@help Removes specks and noise, like Blender's Despeckle.
//@par Size float 1 [0..8 "Size" Distance between the nine samples, in pixels.
	vec4 v[9];
	for (int i = 0; i < 9; i++) v[i] = tex(SRC, uv + vec2(i % 3 - 1, i / 3 - 1) * Size * PX);
	for (int i = 0; i < 5; i++) {
		for (int j = i + 1; j < 9; j++) {
			vec4 lo = min(v[i], v[j]);
			v[j] = max(v[i], v[j]);
			v[i] = lo;
		}
	}
	return v[4];
