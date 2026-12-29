//@effect sharpen "Sharpen" sample
//@help A 3 by 3 convolution.
//@par Amount float 0.5 [0..3 "Amount" Strength.
//@par Radius float 1 [0.25..4 "Radius" Distance to the neighbours, in pixels.
	vec4 around = tex(SRC, uv + vec2(Radius, 0.0) * PX) + tex(SRC, uv - vec2(Radius, 0.0) * PX)
	            + tex(SRC, uv + vec2(0.0, Radius) * PX) + tex(SRC, uv - vec2(0.0, Radius) * PX);
	return vec4(max(c.rgb + (4.0 * c.rgb - around.rgb) * Amount, 0.0), c.a);

//@effect unsharp_mask "Unsharp Mask" sample
//@help Sharpens by the difference with a blurred copy.
//@par Amount float 1 [0..5 "Amount" Strength.
//@par Radius float 3 [0..50 "Radius" Size of the details, in pixels.
//@par Threshold float 0 [0..1 "Threshold" Smaller differences are left alone.
//@pass
	return gauss(SRC, uv, vec2(PX.x, 0.0), Radius);
//@pass
	vec4 o = tex(ORIG, uv);
	vec3 d = o.rgb - gauss(SRC, uv, vec2(0.0, PX.y), Radius).rgb;
	d *= smoothstep(Threshold * 0.5, Threshold + 1e-4, abs(d));
	return vec4(max(o.rgb + d * Amount, 0.0), o.a);

//@effect high_pass "High Pass" sample
//@help Keeps the details on grey. Set the blend mode to Overlay to sharpen with it.
//@par Radius float 6 [0..100 "Radius" Size of the details, in pixels.
//@par Contrast float 1 [0..5 "Contrast" Strength of the details.
//@pass
	return gauss(SRC, uv, vec2(PX.x, 0.0), Radius);
//@pass
	vec4 o = tex(ORIG, uv);
	vec3 d = o.rgb - gauss(SRC, uv, vec2(0.0, PX.y), Radius).rgb;
	return vec4(d * Contrast + 0.5 * o.a, o.a);
