//@effect brightness_contrast "Brightness / Contrast" color
//@help Shifts and stretches the values around middle grey.
//@par Brightness float 0 -1..1 "Brightness" Added to the image.
//@par Contrast float 0 [-1..1] "Contrast" -1 is flat grey, 1 is a threshold.
	float k = Contrast < 0.0 ? 1.0 + Contrast : 1.0 / max(1.0 - Contrast, 1e-3);
	return vec4((c.rgb - 0.5) * k + 0.5 + Brightness, c.a);

//@effect exposure "Exposure" color
//@help Exposure in stops, offset and gamma.
//@par Exposure float 0 -5..5 "Exposure" In stops: 1 doubles the light.
//@par Offset float 0 -0.5..0.5 "Offset" Added after the exposure. Moves the shadows most.
//@par Gamma float 1 [0.01..4 "Gamma" Above 1 brightens the midtones.
	vec3 v = c.rgb * exp2(Exposure) + Offset;
	return vec4(pow(max(v, 0.0), vec3(1.0 / max(Gamma, 1e-3))), c.a);

//@effect levels "Levels" color
//@help Black point, white point and gamma, like Photoshop's Levels.
//@editor levels
//@par Inblack float 0 0..1 "Input Black" Values at or below this become Output Black.
//@par Gamma float 1 [0.1..4 "Midtones" Above 1 brightens the midtones.
//@par Inwhite float 1 0..1 "Input White" This value becomes Output White. Brighter ones go above it, so no highlight is lost.
//@par Outblack float 0 0..1 "Output Black" What black becomes.
//@par Outwhite float 1 0..1 "Output White" What white becomes.
	float range = Inwhite - Inblack;
	vec3 v = max((c.rgb - Inblack) / (abs(range) < 1e-4 ? 1e-4 : range), 0.0);
	return vec4(mix(vec3(Outblack), vec3(Outwhite), pow(v, vec3(1.0 / max(Gamma, 1e-3)))), c.a);

//@effect curves "Curves" color
//@help A tone curve through five points, on all channels or one.
//@editor curves
//@par Channel menu 0 "Channel" {RGB|Red|Green|Blue} What the curve changes.
//@par Blacks float 0 0..1 "Blacks" Output at 0.
//@par Shadows float 0.25 0..1 "Shadows" Output at 0.25.
//@par Midtones float 0.5 0..1 "Midtones" Output at 0.5.
//@par Highlights float 0.75 0..1 "Highlights" Output at 0.75.
//@par Whites float 1 0..1 "Whites" Output at 1.
	float y[7] = float[7](2.0 * Blacks - Shadows, Blacks, Shadows, Midtones, Highlights, Whites,
	                      2.0 * Whites - Highlights);
	vec3 v = c.rgb;
	for (int k = 0; k < 3; k++) {
		if (Channel != 0 && Channel != k + 1) continue;
		float x = clamp(v[k], 0.0, 1.0) * 4.0;
		int i = clamp(int(x), 0, 3);
		float t = x - float(i);
		float a = y[i], b = y[i + 1], d = y[i + 2], e = y[i + 3];
		float m0 = (d - a) * 0.5, m1 = (e - b) * 0.5;
		float t2 = t * t, t3 = t2 * t;
		// Between two points far apart the curve would swing past black and white.
		float curve = (2.0 * t3 - 3.0 * t2 + 1.0) * b + (t3 - 2.0 * t2 + t) * m0
		            + (3.0 * t2 - 2.0 * t3) * d + (t3 - t2) * m1;
		v[k] = clamp(curve, 0.0, 1.0) + max(v[k] - 1.0, 0.0);
	}
	return vec4(v, c.a);

//@effect shadows_highlights "Shadows / Highlights" color
//@help Opens the shadows and recovers the highlights.
//@par Shadows float 0.3 [-1..1] "Shadows" Above 0 brightens the dark areas.
//@par Highlights float 0 [-1..1] "Highlights" Above 0 darkens the bright areas.
//@par Width float 0.5 [0.05..1] "Tonal Width" How far into the midtones both reach.
	float l = clamp(luma(c.rgb), 0.0, 1.0);
	float s = 1.0 - smoothstep(0.0, Width, l), h = smoothstep(1.0 - Width, 1.0, l);
	float gain = exp2(Shadows * s * 2.0 - Highlights * h * 1.5);
	return vec4(c.rgb * gain, c.a);

//@effect hue_saturation "Hue / Saturation" color
//@help Turns the hue, scales the saturation, moves the lightness.
//@par Hue float 0 -180..180 "Hue" Turn around the colour wheel, in degrees.
//@par Saturation float 0 [-1..1 "Saturation" -1 is grey, 1 doubles it.
//@par Lightness float 0 [-1..1] "Lightness" Towards black below 0, towards white above.
//@par Colorize toggle 0 "Colorize" Gives everything the hue above, keeping the luminance.
	vec3 v = c.rgb;
	if (Colorize) {
		v = setLum(hsvToRgb(vec3(Hue / 360.0, clamp(0.5 + 0.5 * Saturation, 0.0, 1.0), 1.0)), lumPs(v));
	} else {
		vec3 h = rgbToHsv(v);
		v = hsvToRgb(vec3(h.x + Hue / 360.0, clamp(h.y * (1.0 + Saturation), 0.0, 1.0), h.z));
	}
	return vec4(Lightness < 0.0 ? v * (1.0 + Lightness) : mix(v, vec3(1.0), Lightness), c.a);

//@effect vibrance "Vibrance" color
//@help Saturates the dull colours more than the vivid ones.
//@par Vibrance float 0.4 -1..1 "Vibrance" Strongest on dull colours.
//@par Saturation float 0 -1..1 "Saturation" The same on every colour.
	float l = luma(c.rgb), s = rgbToHsv(max(c.rgb, 0.0)).y;
	float k = max((1.0 + Vibrance * (1.0 - s)) * (1.0 + Saturation), 0.0);
	return vec4(mix(vec3(l), c.rgb, k), c.a);

//@effect selective_color "Selective Color" color
//@help Changes the colours around one hue only, like Blender's Hue Correct.
//@editor hue
//@par Target color 1,0,0 "Target" The colour to change. Only its hue counts.
//@par Range float 40 [1..180] "Range" How far around the hue, in degrees.
//@par Hue float 0 -180..180 "Hue Shift" Turn of the hue, in degrees.
//@par Saturation float 0 [-1..1 "Saturation" -1 is grey.
//@par Value float 0 [-1..1 "Value" -1 is black.
	vec3 h = rgbToHsv(max(c.rgb, 0.0));
	float away = abs(fract(h.x - rgbToHsv(Target).x + 0.5) - 0.5) * 360.0;
	float k = (1.0 - smoothstep(Range * 0.5, Range, away)) * smoothstep(0.0, 0.15, h.y);
	h = vec3(h.x + Hue / 360.0 * k, clamp(h.y * (1.0 + Saturation * k), 0.0, 1.0), h.z * (1.0 + Value * k));
	return vec4(hsvToRgb(h), c.a);

//@effect color_balance "Color Balance" color
//@help Lift, gamma and gain, like Blender's Color Balance.
//@editor wheels
//@par Lift color 1,1,1 0..2 "Lift" Colour of the shadows. White changes nothing.
//@par Gamma color 1,1,1 0..2 "Gamma" Colour of the midtones.
//@par Gain color 1,1,1 0..2 "Gain" Colour of the highlights.
	vec3 v = max(((c.rgb - 1.0) * (2.0 - Lift) + 1.0) * Gain, 0.0);
	return vec4(pow(v, 1.0 / max(Gamma, 1e-3)), c.a);

//@effect white_balance "White Balance" color
//@help Warmer or cooler, greener or more magenta.
//@par Temperature float 0 -1..1 "Temperature" Below 0 is cooler, above is warmer.
//@par Tint float 0 -1..1 "Tint" Below 0 is greener, above is more magenta.
	vec3 k = exp2(vec3(Temperature * 0.5 + Tint * 0.2, -Tint * 0.4, -Temperature * 0.7 + Tint * 0.2));
	return vec4(c.rgb * k / luma(k), c.a);

//@effect photo_filter "Photo Filter" color
//@help A coloured filter in front of the lens.
//@par Color color 0.93,0.54,0 "Color" Colour of the filter.
//@par Density float 0.25 [0..1] "Density" Strength of the filter.
//@par Preserve toggle 1 "Preserve Luminosity" Keeps the image as bright as it was.
	vec3 v = c.rgb * mix(vec3(1.0), Color, Density);
	return vec4(Preserve ? setLum(v, lumPs(c.rgb)) : v, c.a);

//@effect channel_mixer "Channel Mixer" color
//@help Makes each output channel from the three input channels.
//@par Red xyz 1,0,0 -2..2 "Red Output" How much red, green and blue go into red.
//@par Green xyz 0,1,0 -2..2 "Green Output" How much red, green and blue go into green.
//@par Blue xyz 0,0,1 -2..2 "Blue Output" How much red, green and blue go into blue.
	return vec4(dot(c.rgb, Red), dot(c.rgb, Green), dot(c.rgb, Blue), c.a);

//@effect black_white "Black & White" color
//@help Grey, with the brightness each colour gets.
//@par Reds float 0.4 -1..2 "Reds" Brightness of the reds.
//@par Yellows float 0.6 -1..2 "Yellows" Brightness of the yellows.
//@par Greens float 0.4 -1..2 "Greens" Brightness of the greens.
//@par Cyans float 0.6 -1..2 "Cyans" Brightness of the cyans.
//@par Blues float 0.2 -1..2 "Blues" Brightness of the blues.
//@par Magentas float 0.8 -1..2 "Magentas" Brightness of the magentas.
	float hi = max(c.r, max(c.g, c.b)), lo = min(c.r, min(c.g, c.b));
	float mid = c.r + c.g + c.b - hi - lo;
	float primary = c.r >= hi ? Reds : c.g >= hi ? Greens : Blues;
	float secondary = c.b <= lo ? Yellows : c.r <= lo ? Cyans : Magentas;
	return vec4(vec3(lo + (hi - mid) * primary + (mid - lo) * secondary), c.a);

//@effect gradient_map "Gradient Map" color
//@help Replaces the values with a gradient of three colours.
//@editor histogram Midpoint
//@par Shadows color 0.05,0.03,0.2 "Shadows" Colour of black.
//@par Midtones color 0.85,0.25,0.35 "Midtones" Colour of the middle.
//@par Highlights color 1,0.92,0.7 "Highlights" Colour of white.
//@par Midpoint float 0.5 [0.01..0.99] "Midpoint" The value that gets the middle colour.
	float l = clamp(luma(c.rgb), 0.0, 1.0);
	return vec4(l < Midpoint ? mix(Shadows, Midtones, l / Midpoint)
	                         : mix(Midtones, Highlights, (l - Midpoint) / (1.0 - Midpoint)), c.a);

//@effect invert "Invert" color
//@help Negative of the image.
//@par Color toggle 1 "Color" Inverts the colours.
//@par Alpha toggle 0 "Alpha" Inverts the alpha.
	return vec4(Color ? 1.0 - c.rgb : c.rgb, Alpha ? 1.0 - c.a : c.a);

//@effect posterize "Posterize" color
//@help Fewer values per channel.
//@par Steps int 4 [2..32 "Steps" Values per channel.
	float n = float(max(Steps, 2));
	return vec4(min(floor(max(c.rgb, 0.0) * n), n - 1.0) / (n - 1.0), c.a);

//@effect threshold "Threshold" color
//@help White from the level up, black below it.
//@editor histogram Level
//@par Level float 0.5 0..1 "Level" Where black turns into white.
//@par Softness float 0 [0..1] "Softness" Width of the transition.
	float l = luma(c.rgb), w = Softness * 0.5;
	// A value right on the level counts as above it, also after rounding.
	return vec4(vec3(w < 1e-4 ? step(Level - 1e-4, l) : smoothstep(Level - w, Level + w, l)), c.a);

//@effect tone_map "Tone Map" color
//@help Brings values above 1 back into range. Expects linear light, gives linear light.
//@par Curve menu 2 "Curve" {Reinhard|Filmic|ACES} The shape of the shoulder.
//@par Exposure float 0 -5..5 "Exposure" In stops, before the curve.
	vec3 v = max(c.rgb * exp2(Exposure), 0.0);
	if (Curve == 0) v = v / (1.0 + v);
	else if (Curve == 1) {
		vec3 a = v * 2.0, w = vec3(11.2);
		a = (a * (0.15 * a + 0.05) + 0.004) / (a * (0.15 * a + 0.5) + 0.06) - 0.02 / 0.3;
		w = (w * (0.15 * w + 0.05) + 0.004) / (w * (0.15 * w + 0.5) + 0.06) - 0.02 / 0.3;
		v = a / w;
	} else v = clamp(v * (2.51 * v + 0.03) / (v * (2.43 * v + 0.59) + 0.14), 0.0, 1.0);
	return vec4(v, c.a);

//@effect color_space "Convert Color Space" color noblend
//@help Between sRGB and linear light. Blender composites in linear, Photoshop in sRGB.
//@par Convert menu 0 "Convert" {sRGB to Linear|Linear to sRGB} Direction of the conversion.
	return vec4(Convert == 0 ? toLinear(c.rgb) : toSrgb(c.rgb), c.a);
