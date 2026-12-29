//@effect blend_layer "Blend Layer" color noblend
//@help Composites another input over the image with any Photoshop blend mode.
//@par Layer layer - "Layer" The image to composite.
//@par Mode menu 0 "Mode" {BLEND_MODES} How the layer mixes with what is below.
//@par Fit menu 2 "Fit" {Stretch|Fit Inside|Fill|Native Size} How the layer is sized to the frame.
//@par Position xy 0,0 -1..1 "Position" Moves the layer, in fractions of the frame.
//@par Scale float 1 [0..4 "Scale" Size of the layer.
//@par Rotate float 0 -180..180 "Rotate" Turns the layer, in degrees.
	vec4 layer = texEdge(Layer, layerUv(Layer, uv, RES, Fit, Position, Scale, Rotate), 0);
	return blendLayer(c, unpremul(layer), Mode);

//@effect color_overlay "Color Overlay" color
//@help Fills the image with a colour, keeping its alpha. Set the blend mode to tint.
//@par Color color 1,0.35,0.1 "Color" The fill colour.
	return vec4(Color, c.a);

//@effect gradient_overlay "Gradient Overlay" color
//@help Fills the image with a gradient, keeping its alpha.
//@par Start color 0.05,0.08,0.25 "Start" Colour at the start.
//@par End color 1,0.6,0.25 "End" Colour at the end.
//@par Type menu 0 "Type" {Linear|Radial|Angle} Shape of the gradient.
//@par Center xy 0.5,0.5 0..1 "Center" Middle of the gradient.
//@par Angle float 90 -180..180 "Angle" Direction in degrees. 90 goes up.
//@par Scale float 1 [0.01..4 "Scale" Length of the gradient.
	vec2 p = (uv - Center) * RES / RES.y;
	p = rot2(-Angle) * p / max(Scale, 1e-3);
	float t = Type == 0 ? p.x + 0.5 : Type == 1 ? length(p) * 2.0 : atan(p.y, p.x) / (2.0 * PI) + 0.5;
	return vec4(mix(Start, End, smoothstep(0.0, 1.0, t)), c.a);

//@effect background "Background Color" color noblend
//@help Puts a colour behind the image and makes it opaque.
//@par Color color 0,0,0 "Color" The colour behind the image.
	return vec4(mix(Color, c.rgb, c.a), 1.0);

//@effect set_alpha "Set Alpha" color noblend
//@help Takes the alpha from a channel of another input.
//@par Layer layer - "Layer" Where the alpha comes from. It is stretched to the frame.
//@par Channel menu 0 "Channel" {Luminance|Alpha|Red|Green|Blue} The channel to use.
//@par Combine menu 0 "Combine" {Replace|Multiply} Replace the alpha or multiply it.
//@par Invert toggle 0 "Invert" Swaps opaque and transparent.
	float a = clamp(channelOf(tex(Layer, uv), Channel), 0.0, 1.0);
	if (Invert) a = 1.0 - a;
	return vec4(c.rgb, Combine == 1 ? a * c.a : a);

//@effect drop_shadow "Drop Shadow" sample noblend
//@help A soft shadow behind the image's alpha. With a Distance of 0 it is an outer glow.
//@par Color color 0,0,0 "Color" Colour of the shadow.
//@par Strength float 0.7 [0..1] "Strength" Opacity of the shadow.
//@par Angle float 120 -180..180 "Light Angle" Where the light comes from, in degrees.
//@par Distance float 20 [0..200 "Distance" Offset of the shadow in pixels.
//@par Size float 20 [0..100 "Size" Softness in pixels.
//@par Spread float 0 [0..1] "Spread" Hardens the shadow's edge.
//@pass
	float a = radians(Angle);
	return gauss(SRC, uv + vec2(cos(a), sin(a)) * Distance * PX, vec2(PX.x, 0.0), Size);
//@pass
	float a = gauss(SRC, uv, vec2(0.0, PX.y), Size).a;
	a = clamp(a / max(1.0 - Spread, 0.01), 0.0, 1.0) * Strength;
	return over(tex(ORIG, uv), vec4(Color * a, a));

//@effect stroke "Stroke" sample noblend
//@help An outline around the image's alpha.
//@par Color color 1,1,1 "Color" Colour of the outline.
//@par Size float 4 [0..32 "Size" Width in pixels.
//@par Position menu 0 "Position" {Outside|Inside|Center} Side of the edge it is drawn on.
//@pass
	float reach = Position == 2 ? Size * 0.5 : Size;
	float most = Position == 1 ? c.a : discNear(SRC, uv, PX, reach, false, 0).a;
	float least = Position == 0 ? c.a : discNear(SRC, uv, PX, reach, true, 0).a;
	return vec4(most, least, 0.0, 1.0);
//@pass
	float reach = Position == 2 ? Size * 0.5 : Size;
	vec4 o = tex(ORIG, uv);
	float outside = Position == 1 ? 0.0 : max(discFar(SRC, uv, PX, reach, false, 0).r - o.a, 0.0);
	float inside = Position == 0 ? 0.0 : max(o.a - discFar(SRC, uv, PX, reach, true, 0).g, 0.0);
	return over(vec4(Color, 1.0) * inside, o) + vec4(Color, 1.0) * outside;
