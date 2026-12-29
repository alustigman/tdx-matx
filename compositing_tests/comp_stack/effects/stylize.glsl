//@effect filter "Filter Kernel" sample
//@help The kernels of Blender's Filter node.
//@par Type menu 4 "Type" {Soften|Box Sharpen|Diamond Sharpen|Laplace|Sobel|Prewitt|Kirsch|Shadow} The kernel.
//@par Invert toggle 0 "Invert" Negative of the result. Sobel inverted is Photoshop's Find Edges.
	vec3 v[9];
	// From the bottom row up, as Blender applies them: Kirsch and Shadow are not symmetric.
	for (int i = 0; i < 9; i++) v[i] = tex(SRC, uv + vec2(i % 3 - 1, i / 3 - 1) * PX).rgb;
	vec3 cross4 = v[1] + v[3] + v[5] + v[7], corners = v[0] + v[2] + v[6] + v[8];
	vec3 r = v[4];
	if (Type == 0) r = (4.0 * v[4] + 2.0 * cross4 + corners) / 16.0;
	else if (Type == 1) r = 9.0 * v[4] - cross4 - corners;
	else if (Type == 2) r = 5.0 * v[4] - cross4;
	else if (Type == 3) r = sqrt(2.0) * abs(v[4] - (cross4 + corners) / 8.0);
	else if (Type == 7) r = v[4] + v[0] + 2.0 * v[1] + v[2] - v[6] - 2.0 * v[7] - v[8];
	else {
		// Weights of the three columns, then the same for the rows. Sobel counts the middle twice.
		vec3 k = Type == 6 ? vec3(5.0, -3.0, -2.0) : vec3(1.0, 0.0, -1.0);
		float m = Type == 4 ? 2.0 : 1.0;
		vec3 gx = k.x * (v[0] + m * v[3] + v[6]) + k.y * (v[1] + m * v[4] + v[7]) + k.z * (v[2] + m * v[5] + v[8]);
		vec3 gy = k.x * (v[0] + m * v[1] + v[2]) + k.y * (v[3] + m * v[4] + v[5]) + k.z * (v[6] + m * v[7] + v[8]);
		r = sqrt(gx * gx + gy * gy);
	}
	return vec4(max(Invert ? c.a - r : r, 0.0), c.a);

//@effect emboss "Emboss" sample
//@help Relief lit from one side, on grey.
//@par Angle float 135 -180..180 "Light Angle" Where the light comes from, in degrees.
//@par Height float 2 [0..20 "Height" Depth of the relief, in pixels.
//@par Amount float 1 [0..5 "Amount" Strength.
//@par Color toggle 0 "Keep Color" Off gives a grey relief.
	vec2 d = vec2(cos(radians(Angle)), sin(radians(Angle))) * Height * 0.5 * PX;
	vec3 k = (tex(SRC, uv - d).rgb - tex(SRC, uv + d).rgb) * Amount;
	return vec4(max(Color ? c.rgb + luma(k) : vec3(luma(k) + 0.5) * c.a, 0.0), c.a);

//@effect glow "Glow" sample noblend
//@help Light spilling from the bright areas, like Blender's Bloom.
//@par Threshold float 0.7 [0..2 "Threshold" Brightness that starts to glow.
//@par Knee float 0.2 [0..1 "Knee" Softness of the threshold.
//@par Size float 60 [0..240 "Size" Spread in pixels.
//@par Intensity float 1 [0..5 "Intensity" Strength of the glow.
//@par Tint color 1,1,1 "Tint" Colour of the glow.
//@pass quarter
	vec4 s = vec4(0.0);
	for (int i = 0; i < 4; i++) s += tex(SRC, uv + (vec2(i % 2, i / 2) * 2.0 - 1.0) * PX);
	s *= 0.25;
	float l = max(s.r, max(s.g, s.b));
	return s * smoothstep(Threshold - Knee, Threshold + Knee + 1e-4, l);
//@pass quarter
	return gauss(SRC, uv, vec2(PX.x * 4.0, 0.0), Size * 0.25);
//@pass quarter
	return gauss(SRC, uv, vec2(0.0, PX.y * 4.0), Size * 0.25);
//@pass
	return addLight(tex(ORIG, uv), tex(SRC, uv).rgb * Tint * Intensity);

//@effect streaks "Streaks" sample noblend
//@help Star shaped flares on the bright areas, like Blender's Glare.
//@par Threshold float 0.8 [0..2 "Threshold" Brightness that starts to flare.
//@par Count int 4 [1..8] "Streaks" Number of rays.
//@par Angle float 45 -180..180 "Angle" Turns the rays, in degrees.
//@par Length float 160 [0..600 "Length" In pixels.
//@par Intensity float 1 [0..5 "Intensity" Strength of the flare.
//@pass half
	float l = max(c.r, max(c.g, c.b));
	return c * smoothstep(Threshold, Threshold + 0.1, l);
//@pass half
	vec4 sum = vec4(0.0);
	float jitter = hash21(uv * RES);
	for (int k = 0; k < 8; k++) {
		if (k >= Count) break;
		float a = radians(Angle) + 2.0 * PI * float(k) / float(Count);
		for (int i = 0; i < 32; i++) {
			float t = (float(i) + jitter) / 32.0;
			sum += tex(SRC, uv + vec2(cos(a), sin(a)) * t * Length * PX) * (1.0 - t) * (1.0 - t);
		}
	}
	return sum / 8.0;
//@pass
	return addLight(tex(ORIG, uv), tex(SRC, uv).rgb * Intensity);

//@effect sun_beams "Sun Beams" sample noblend
//@help Rays of light from a point.
//@par Source xy 0.5,0.9 0..1 "Source" Where the rays come from.
//@par Threshold float 0.6 [0..2 "Threshold" Brightness that gives rays.
//@par Length float 0.5 [0..1] "Length" Reach of the rays.
//@par Intensity float 1 [0..5 "Intensity" Strength of the rays.
	vec3 sum = vec3(0.0);
	float jitter = hash21(uv * RES);
	for (int i = 0; i < 64; i++) {
		float t = (float(i) + jitter) / 64.0;
		vec3 s = tex(SRC, mix(uv, Source, t * Length)).rgb;
		sum += s * smoothstep(Threshold, Threshold + 0.2, luma(s)) * (1.0 - t);
	}
	return addLight(c, sum / 32.0 * Intensity);

//@effect chromatic_aberration "Chromatic Aberration" sample
//@help Colour fringes, stronger towards the borders.
//@par Amount float 6 -40..40 "Amount" Shift at the corners, in pixels.
//@par Center xy 0.5,0.5 0..1 "Center" The point without fringes.
	vec2 d = (uv - Center) * 2.0 * Amount * PX;
	vec4 r = tex(SRC, uv + d), b = tex(SRC, uv - d);
	return vec4(r.r, c.g, b.b, max(c.a, max(r.a, b.a)));

//@effect vignette "Vignette" color
//@help Darkens the borders.
//@par Color color 0,0,0 "Color" Colour of the borders.
//@par Amount float 0.6 [0..1] "Amount" Strength.
//@par Size float 0.6 [0..2 "Size" Where it starts.
//@par Softness float 0.7 [0.01..2 "Softness" Width of the transition.
//@par Roundness float 0 [0..1] "Roundness" 0 follows the frame, 1 is a circle.
//@par Center xy 0.5,0.5 0..1 "Center" The middle of the clear area.
	vec2 p = (uv - Center) * 2.0;
	p.x *= mix(1.0, RES.x / RES.y, Roundness);
	float k = smoothstep(Size, Size + max(Softness, 1e-3), length(p)) * Amount;
	return vec4(mix(c.rgb, Color, k), c.a);

//@effect grain "Film Grain" color
//@help Noise. Seed changes it every frame, set it to a number to freeze it.
//@par Amount float 0.08 [0..1 "Amount" Strength.
//@par Size float 1 [1..8 "Size" Size of a grain, in pixels.
//@par Color toggle 0 "Color" A different noise per channel.
//@par Midtones float 0.5 [0..1] "Midtones Only" Keeps the grain out of black and white.
//@par Seed float =absTime.frame%1024 0..1024 "Seed" Changes the pattern.
	vec2 p = floor(uv * RES / max(Size, 1.0)) + Seed * vec2(17.13, 31.71);
	vec3 n = vec3(hash21(p), hash21(p + 101.3), hash21(p + 223.7));
	vec3 m = vec3(hash21(p + 311.1), hash21(p + 419.9), hash21(p + 523.3));
	n = n + m - 1.0;
	if (!Color) n = n.rrr;
	float l = clamp(luma(c.rgb), 0.0, 1.0);
	n *= Amount * mix(1.0, 4.0 * l * (1.0 - l), Midtones);
	return vec4(max(c.rgb + n, min(c.rgb, 0.0)), c.a);

//@effect halftone "Halftone" sample
//@help Printed dots.
//@par Size float 8 [2..64 "Size" Distance between dots, in pixels.
//@par Angle float 45 -180..180 "Angle" Turns the screen, in degrees.
//@par Mode menu 0 "Mode" {Black and White|Color CMY} One screen, or one per ink.
//@par Softness float 0.15 [0.01..1] "Softness" Blur of the dots' edges.
	vec2 p = uv * RES;
	vec3 ink = vec3(0.0);
	for (int k = 0; k < 3; k++) {
		mat2 m = rot2(-(Angle + (Mode == 1 ? float(k) * 30.0 : 0.0)));
		vec2 q = m * p / Size, cell = floor(q) + 0.5;
		vec4 s = tex(SRC, (transpose(m) * cell * Size) / RES);
		float dark = 1.0 - clamp(Mode == 1 ? s[k] : luma(s.rgb), 0.0, 1.0);
		// The dots of a solid black reach the corners of their cells with their edge outside.
		float r = sqrt(dark) * mix(0.75, max(0.75, 0.7072 + Softness), dark * dark);
		ink[k] = 1.0 - smoothstep(r - Softness, r + Softness, length(q - cell));
		ink[k] *= smoothstep(0.0, 0.02, dark);
	}
	return vec4((1.0 - ink) * c.a, c.a);

//@effect pixelate "Pixelate" sample
//@help Mosaic of squares.
//@par Size float 12 [1..128 "Size" Side of a square, in pixels.
	vec2 cell = max(Size, 1.0) * PX, corner = floor(uv / cell) * cell;
	vec4 sum = vec4(0.0);
	for (int i = 0; i < 16; i++) sum += tex(SRC, corner + (vec2(i % 4, i / 4) + 0.5) * 0.25 * cell);
	return sum / 16.0;

//@effect crystallize "Crystallize" sample
//@help Mosaic of irregular cells.
//@par Size float 24 [2..200 "Size" Size of a cell, in pixels.
//@par Seed float 0 0..100 "Seed" Changes the cells.
	vec2 p = uv * RES / max(Size, 1.0), cell = floor(p), best = p;
	float least = 1e9;
	for (int i = 0; i < 9; i++) {
		vec2 g = cell + vec2(i % 3 - 1, i / 3 - 1);
		vec2 q = g + hash22(g + Seed * 7.31);
		float d = dot(q - p, q - p);
		if (d < least) { least = d; best = q; }
	}
	return tex(SRC, best * max(Size, 1.0) * PX);

//@effect kuwahara "Kuwahara" sample
//@help Paint strokes, like Blender's Kuwahara and Photoshop's Oil Paint.
//@par Size int 5 [1..10] "Size" Radius of the strokes, in pixels.
	vec4 best = c;
	float least = 1e9;
	for (int k = 0; k < 4; k++) {
		vec2 side = vec2(k % 2, k / 2) * 2.0 - 1.0;
		vec4 mean = vec4(0.0);
		vec3 square = vec3(0.0);
		float n = 0.0;
		for (int y = 0; y <= 10; y++) {
			if (y > Size) break;
			for (int x = 0; x <= 10; x++) {
				if (x > Size) break;
				vec4 s = tex(SRC, uv + vec2(x, y) * side * PX);
				mean += s;
				square += s.rgb * s.rgb;
				n += 1.0;
			}
		}
		mean /= n;
		vec3 v = abs(square / n - mean.rgb * mean.rgb);
		if (v.r + v.g + v.b < least) { least = v.r + v.g + v.b; best = mean; }
	}
	return best;

//@effect dilate_erode "Dilate / Erode" sample
//@help Grows the bright areas, or shrinks them.
//@par Distance float 4 -32..32 "Distance" In pixels. Below 0 it erodes.
//@par Channel menu 0 "Channel" {Color and Alpha|Alpha Only} What grows.
//@pass
	return discNear(SRC, uv, PX, abs(Distance), Distance < 0.0, 1);
//@pass
	vec4 r = discFar(SRC, uv, PX, abs(Distance), Distance < 0.0, 1);
	if (Channel == 1) return vec4(unpremul(tex(ORIG, uv)).rgb * r.a, r.a);
	return r;
