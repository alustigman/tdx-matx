// @type TransparentBSDF
// @category Shader
// @in vec3 color = 1.0
// @out closure bsdf
// @alpha color
// See-through surface: white is fully transparent, black is opaque black. Mix it with another
// shader to cut holes. The GLSL MAT needs Blending on (Common page) for alpha to show.
void matx_TransparentBSDF(vec3 color, out MatxClosure bsdf)
{
#ifdef MATX_TRACE
	float alpha = 1.0 - clamp(dot(color, vec3(0.2126, 0.7152, 0.0722)), 0.0, 1.0);
	bsdf = MatxClosure(vec3(0.0), 0.0, 1.0, 0.0, matxGeometricNormal, vec3(0.0), 0.0, alpha);
#else
	bsdf.radiance = vec3(0.0);
	bsdf.alpha = 1.0 - clamp(dot(color, vec3(0.2126, 0.7152, 0.0722)), 0.0, 1.0);
#endif
}
