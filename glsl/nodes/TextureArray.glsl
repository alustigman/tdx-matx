// @type TextureArray
// @category Texture
// @sampler sampler2DArray image
// @menu interpolation linear closest
// @menu extension repeat extend
// @in vec3 vector = uv
// @in float layer = 0.0 [0 16]
// @out vec3 color
// @out float alpha
// Samples one image of a set: a Texture 3D TOP with Type at 2D Texture Array, which can hold a movie's
// frames or different pictures. layer counts from 0: drive it with Time to play the set, or with
// Instance Info's index to give every copy its own image. Linear blends the two nearest layers,
// Closest shows one. Past the last layer, Repeat starts again and Extend stays on it.
void matx_TextureArray(sampler2DArray image, int interpolation, int extension, vec3 vector, float layer,
                       out vec3 color, out float alpha)
{
	float count = float(textureSize(image, 0).z);
	if (interpolation == MATX_TEXTUREARRAY_INTERPOLATION_CLOSEST)
		layer = floor(layer + 0.5);
	float first = floor(layer);
	float next = first + 1.0;
	if (extension == MATX_TEXTUREARRAY_EXTENSION_REPEAT)
	{
		next = mod(next, count);
		first = mod(first, count);
	}
	else
	{
		next = clamp(next, 0.0, count - 1.0);
		first = clamp(first, 0.0, count - 1.0);
	}
	vec4 c = mix(texture(image, vec3(vector.xy, first)), texture(image, vec3(vector.xy, next)), fract(layer));
	color = c.rgb;
	alpha = c.a;
}
