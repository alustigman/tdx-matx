// @type CustomGLSL
// @category Converter
// @menu pattern stripes checks
// @in vec3 vector = uv
// @in float scale = 4.0 [0 20]
// @in vec3 color_a = 0.1
// @in vec3 color_b = 0.9
// @out vec3 color
// @out float fac
// Your own GLSL. The lines above declare the node: @in and @out are its sockets, with their default and
// slider range, @menu a menu, @sampler sampler2D <name> a TOP. Edit Shader opens this code; when it is
// saved, the sockets and parameters follow. The function takes the samplers, menus, inputs and
// outputs in the order they are declared.
void matx_CustomGLSL(int pattern, vec3 vector, float scale, vec3 color_a, vec3 color_b, out vec3 color, out float fac)
{
	vec2 cell = floor(vector.xy * scale);
	if (pattern == MATX_CUSTOMGLSL_PATTERN_STRIPES)
		cell.y = 0.0;
	fac = mod(cell.x + cell.y, 2.0);
	color = mix(color_a, color_b, fac);
}
