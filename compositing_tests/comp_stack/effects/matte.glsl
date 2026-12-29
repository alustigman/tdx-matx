//@effect chroma_key "Chroma Key" color noblend
//@help Makes a screen colour transparent, and removes its spill.
//@par Key color 0.1,0.75,0.2 "Key" Colour of the screen.
//@par Tolerance float 0.15 [0..1 "Tolerance" Colours this close are transparent.
//@par Softness float 0.1 [0..1 "Softness" Width of the transition.
//@par Despill float 0.8 [0..1] "Despill" Removes the screen's colour from the edges.
	const mat3 toYcc = mat3(0.299, -0.169, 0.5, 0.587, -0.331, -0.419, 0.114, 0.5, -0.081);
	vec3 a = toYcc * c.rgb, k = toYcc * Key;
	float m = smoothstep(Tolerance, Tolerance + max(Softness, 1e-3), distance(a.yz, k.yz));
	vec2 kd = normalize(k.yz + 1e-5);
	float spill = max(dot(a.yz, kd), 0.0) * Despill;
	a.yz -= kd * spill;
	vec3 v = vec3(a.x + 1.402 * a.z, a.x - 0.344 * a.y - 0.714 * a.z, a.x + 1.772 * a.y);
	return vec4(max(v, 0.0), c.a * m);

//@effect luma_key "Luminance Key" color noblend
//@help Makes the dark areas transparent.
//@editor histogram Low High
//@par Low float 0.1 0..1 "Low" Transparent at or below this.
//@par High float 0.3 0..1 "High" Opaque at or above this.
//@par Invert toggle 0 "Invert" Makes the bright areas transparent instead.
	float m = clamp((luma(c.rgb) - Low) / max(High - Low, 1e-4), 0.0, 1.0);
	return vec4(c.rgb, c.a * (Invert ? 1.0 - m : m));

//@effect color_key "Color Key" color noblend
//@help Makes the pixels close to a colour transparent, by hue, saturation and value.
//@par Key color 0,0,1 "Key" The colour to remove.
//@par Hue float 0.1 [0..0.5] "Hue" Largest difference of hue.
//@par Saturation float 0.3 [0..1] "Saturation" Largest difference of saturation.
//@par Value float 0.5 [0..1] "Value" Largest difference of value.
	vec3 a = rgbToHsv(max(c.rgb, 0.0)), k = rgbToHsv(Key);
	vec3 d = abs(a - k);
	d.x = min(d.x, 1.0 - d.x);
	return vec4(c.rgb, all(lessThanEqual(d, vec3(Hue, Saturation, Value))) ? 0.0 : c.a);

//@effect difference_key "Difference Key" color noblend
//@help Keeps what differs from a clean plate.
//@par Layer layer - "Clean Plate" The same image without the subject.
//@par Tolerance float 0.08 [0..1 "Tolerance" Smaller differences are transparent.
//@par Softness float 0.1 [0..1 "Softness" Width of the transition.
	float d = distance(c.rgb, unpremul(tex(Layer, uv)).rgb);
	return vec4(c.rgb, c.a * smoothstep(Tolerance, Tolerance + max(Softness, 1e-3), d));

//@effect color_spill "Color Spill" color
//@help Removes the light of a coloured screen from the subject.
//@par Channel menu 1 "Channel" {Red|Green|Blue} Colour of the screen.
//@par Amount float 1 [0..1] "Amount" Strength.
	vec3 v = c.rgb;
	float limit = Channel == 0 ? (v.g + v.b) * 0.5 : Channel == 1 ? (v.r + v.b) * 0.5 : (v.r + v.g) * 0.5;
	for (int i = 0; i < 3; i++) if (i == Channel) v[i] = mix(v[i], min(v[i], limit), Amount);
	return vec4(v, c.a);

//@effect shape_mask "Shape Mask" color noblend
//@help Keeps an ellipse or a box, like Blender's mask nodes.
//@par Shape menu 0 "Shape" {Ellipse|Box} The shape.
//@par Center xy 0.5,0.5 0..1 "Center" Middle of the shape.
//@par Size xy 0.6,0.6 0..2 "Size" Width and height, in fractions of the frame.
//@par Rotate float 0 -180..180 "Rotate" In degrees.
//@par Feather float 0.1 [0..1 "Feather" Softness, in fractions of the shape.
//@par Invert toggle 0 "Invert" Keeps the outside.
	vec2 p = rot2(-Rotate) * ((uv - Center) * RES) / max(Size * RES * 0.5, vec2(1e-3));
	float d = Shape == 0 ? length(p) : max(abs(p.x), abs(p.y));
	float m = 1.0 - smoothstep(1.0 - Feather, 1.0 + 1e-3, d);
	return vec4(c.rgb, c.a * (Invert ? 1.0 - m : m));
