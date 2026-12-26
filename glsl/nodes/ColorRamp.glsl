// @type ColorRamp
// @category Converter
// @sampler sampler2D ramp
// @in float fac = 0.5
// @out vec3 color
// @out float alpha
// Maps fac (0-1) to a colour by reading a TOP from left to right: set a Ramp TOP on the node
// and edit its keys. Any TOP works as a lookup (a gradient image, a CHOP to TOP).
void matx_ColorRamp(sampler2D ramp, float fac, out vec3 color, out float alpha)
{
	// Between the centres of the first and last pixels: past them a repeating sampler blends the two
	// ends of the ramp together. Level 0, because a mipmap would blend them (and the keys) as well.
	float inset = 0.5 / float(textureSize(ramp, 0).x);
	vec4 c = textureLod(ramp, vec2(clamp(fac, inset, 1.0 - inset), 0.5), 0.0);
	color = c.rgb;
	alpha = c.a;
}
