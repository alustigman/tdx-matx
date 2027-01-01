// @type EmissionShader
// @category Shader
// @in vec3 emissionColor = 1.0
// @in float strength = 1.0 [0 10]
// @out closure bsdf
// @emission emissionColor strength
// Unlit colour: the surface emits emissionColor * strength whatever the lights are.
void matx_EmissionShader(vec3 emissionColor, float strength, out MatxClosure bsdf)
{
#ifdef MATX_TRACE
	bsdf = MatxClosure(vec3(0.0), 0.0, 1.0, 0.0, matxGeometricNormal, emissionColor * strength, 0.0, 1.0);
#else
	bsdf.radiance = emissionColor * strength;
	bsdf.alpha = 1.0;
#endif
}
