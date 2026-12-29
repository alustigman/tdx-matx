//@effect transform "Transform" sample
//@help Moves, scales and turns the image.
//@par Position xy 0,0 -1..1 "Position" In fractions of the frame.
//@par Scale xy 1,1 0..4 "Scale" Width and height. Below 0 mirrors.
//@par Rotate float 0 -180..180 "Rotate" In degrees.
//@par Pivot xy 0.5,0.5 0..1 "Pivot" The point it scales and turns around.
//@par Edge menu 0 "Outside" {Transparent|Hold|Repeat|Mirror} What is outside the image.
	vec2 k = mix(Scale, vec2(1e-4), lessThan(abs(Scale), vec2(1e-4)));
	vec2 p = rot2(-Rotate) * ((uv - Pivot - Position) * RES) / k;
	return texEdge(SRC, p / RES + Pivot, Edge);

//@effect crop "Crop" color noblend
//@help Makes the borders transparent.
//@par Left float 0 [0..1] "Left" In fractions of the frame.
//@par Right float 0 [0..1] "Right" In fractions of the frame.
//@par Bottom float 0 [0..1] "Bottom" In fractions of the frame.
//@par Top float 0 [0..1] "Top" In fractions of the frame.
//@par Feather float 0 [0..200 "Feather" Softness in pixels.
	vec4 d = vec4(uv - vec2(Left, Bottom), vec2(1.0 - Right, 1.0 - Top) - uv) * RES.xyxy;
	float a = min(min(d.x, d.y), min(d.z, d.w));
	return vec4(c.rgb, c.a * clamp(a / max(Feather, 1e-3), 0.0, 1.0));

//@effect flip "Flip" sample
//@help Mirrors the image.
//@par Horizontal toggle 1 "Horizontal" Swaps left and right.
//@par Vertical toggle 0 "Vertical" Swaps top and bottom.
	return tex(SRC, vec2(Horizontal ? 1.0 - uv.x : uv.x, Vertical ? 1.0 - uv.y : uv.y));

//@effect corner_pin "Corner Pin" sample
//@help Pulls the four corners, with perspective.
//@par Topleft xy 0,1 0..1 "Top Left" Where the top left corner goes.
//@par Topright xy 1,1 0..1 "Top Right" Where the top right corner goes.
//@par Bottomleft xy 0,0 0..1 "Bottom Left" Where the bottom left corner goes.
//@par Bottomright xy 1,0 0..1 "Bottom Right" Where the bottom right corner goes.
	vec2 a = Bottomleft, d1 = Bottomright - Topright, d2 = Topleft - Topright;
	vec2 s = Bottomleft - Bottomright + Topright - Topleft;
	float den = d1.x * d2.y - d2.x * d1.y;
	den = abs(den) < 1e-6 ? 1e-6 : den;
	float g = (s.x * d2.y - d2.x * s.y) / den, h = (d1.x * s.y - s.x * d1.y) / den;
	mat3 m = mat3(vec3(Bottomright - a + g * Bottomright, g), vec3(Topleft - a + h * Topleft, h), vec3(a, 1.0));
	if (abs(determinant(m)) < 1e-9) return vec4(0.0);
	vec3 p = inverse(m) * vec3(uv, 1.0);
	return texEdge(SRC, p.xy / p.z, 0);

//@effect lens_distortion "Lens Distortion" sample
//@help Barrel or pincushion distortion, with colour dispersion.
//@par Distortion float 0.2 [-0.9..1 "Distortion" Above 0 bulges out, below 0 pinches in.
//@par Dispersion float 0.02 [0..1 "Dispersion" Splits the colours.
//@par Fit toggle 1 "Fit" Zooms so that no border shows.
//@par Edge menu 0 "Outside" {Transparent|Hold|Repeat|Mirror} What is outside the image.
	vec2 p = (uv - 0.5) * 2.0;
	vec4 r = vec4(0.0);
	for (int i = 0; i < 3; i++) {
		float k = Distortion + float(i - 1) * Dispersion;
		float zoom = Fit ? 1.0 / (1.0 + max(Distortion + Dispersion, 0.0) * 2.0 * 0.5) : 1.0;
		// The two are alike near 0. Below it the first would turn back before the corners.
		float b = min(-k, 0.98) * dot(p, p) * 0.5;
		float bend = k > 0.0 ? 1.0 - b : 1.0 / (1.0 + b);
		vec4 s = texEdge(SRC, p * bend * zoom * 0.5 + 0.5, Edge);
		r[i] = s[i];
		r.a = max(r.a, s.a);
	}
	return r;

//@effect twirl "Twirl" sample
//@help Turns the image more at the center.
//@par Angle float 120 -720..720 "Angle" Turn at the center, in degrees.
//@par Radius float 0.5 [0.01..1 "Radius" Reach, in fractions of the height.
//@par Center xy 0.5,0.5 0..1 "Center" Middle of the twirl.
	vec2 p = (uv - Center) * RES / RES.y;
	float k = max(1.0 - length(p) / max(Radius, 1e-3), 0.0);
	p = rot2(-Angle * k * k) * p;
	return tex(SRC, p * RES.y / RES + Center);

//@effect pinch_bulge "Pinch / Bulge" sample
//@help Pulls the image in or pushes it out.
//@par Amount float 0.5 [-1..1] "Amount" Above 0 bulges, below 0 pinches.
//@par Radius float 0.5 [0.01..1 "Radius" Reach, in fractions of the height.
//@par Center xy 0.5,0.5 0..1 "Center" Middle of the effect.
	vec2 p = (uv - Center) * RES / RES.y;
	float d = clamp(length(p) / max(Radius, 1e-3), 0.0, 1.0);
	p *= pow(max(d, 1e-4), Amount);
	return tex(SRC, p * RES.y / RES + Center);

//@effect wave "Wave" sample
//@help Moves rows and columns like a wave.
//@par Amplitude xy 10,0 0..100 "Amplitude" In pixels: x moves rows, y moves columns.
//@par Length float 120 [2..1000 "Wavelength" In pixels.
//@par Phase float 0 0..1 "Phase" One turn is 1. Drive it with time to animate.
//@par Edge menu 1 "Outside" {Transparent|Hold|Repeat|Mirror} What is outside the image.
	vec2 p = uv * RES;
	vec2 w = sin((p.yx / max(Length, 1.0) + Phase) * 2.0 * PI) * Amplitude;
	return texEdge(SRC, uv + w * PX, Edge);

//@effect displace "Displace" sample
//@help Moves pixels by the red and green of another input.
//@par Layer layer - "Map" Image holding the movement. It is stretched to the frame.
//@par Amount xy 40,40 -200..200 "Amount" Largest movement in pixels.
//@par Midlevel float 0.5 0..1 "Midlevel" The value that does not move.
//@par Edge menu 1 "Outside" {Transparent|Hold|Repeat|Mirror} What is outside the image.
	return texEdge(SRC, uv + (tex(Layer, uv).rg - Midlevel) * 2.0 * Amount * PX, Edge);

//@effect map_uv "Map UV" sample
//@help Reads the image at the coordinates held in another input.
//@par Layer layer - "UV" Image holding coordinates in red and green. Its alpha is kept.
//@par Edge menu 0 "Outside" {Transparent|Hold|Repeat|Mirror} What is outside the image.
	vec4 m = tex(Layer, uv);
	return texEdge(SRC, m.rg, Edge) * m.a;

//@effect polar "Polar Coordinates" sample
//@help Wraps the image into a disc, or unwraps it.
//@par Convert menu 0 "Convert" {Rectangular to Polar|Polar to Rectangular} Direction.
//@par Rotate float 0 -180..180 "Rotate" Turns the disc, in degrees.
	vec2 aspect = RES / RES.y;
	if (Convert == 0) {
		vec2 p = (uv - 0.5) * aspect;
		float a = atan(p.x, p.y) / (2.0 * PI) + Rotate / 360.0;
		return tex(SRC, vec2(fract(a), 1.0 - clamp(length(p) * 2.0, 0.0, 1.0)));
	}
	float a = (uv.x - Rotate / 360.0) * 2.0 * PI;
	return tex(SRC, vec2(sin(a), cos(a)) * (1.0 - uv.y) * 0.5 / aspect + 0.5);

//@effect kaleidoscope "Kaleidoscope" sample
//@help Repeats a slice of the image around a point.
//@par Segments int 6 [1..24 "Segments" Number of slices.
//@par Angle float 0 -180..180 "Angle" Turns the result, in degrees.
//@par Source float 0 -180..180 "Source Angle" Which slice is used, in degrees.
//@par Center xy 0.5,0.5 0..1 "Center" The point it repeats around.
	vec2 p = (uv - 0.5) * RES / RES.y;
	float slice = 2.0 * PI / float(max(Segments, 1));
	float a = mod(atan(p.y, p.x) - radians(Angle), slice);
	a = abs(a - slice * 0.5) + radians(Source);
	return texEdge(SRC, vec2(cos(a), sin(a)) * length(p) * RES.y / RES + Center, 3);
