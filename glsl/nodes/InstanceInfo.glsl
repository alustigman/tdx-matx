// @type InstanceInfo
// @category Input
// @in float seed = 0.0 [0 100]
// @out float random
// @out float index
// @out vec3 location
// @out vec3 color
// @out float alpha
// @attr instance_index instance_location
// @requires hash
// What tells one copy of an instanced geometry from another, to vary a single material over all of
// them. random is a value from 0 to 1 per copy; another seed gives other ones. index counts the
// copies from 0, location is where the copy's origin is in world space, and color and alpha are its
// instance colour (white when the Geometry COMP sets none). Without instancing there is one copy.
void matx_InstanceInfo(float seed, out float random, out float index, out vec3 location, out vec3 color,
                       out float alpha)
{
#ifdef MATX_TRACE
	int i = matxInstance.index;
	vec4 c = matxInstance.color;
	location = matxInstance.location;
#else
	int i = iVert.instanceIndex;
	vec4 c = TDInstanceColor(i, vec4(1.0));
	location = iVert.instanceLocation;
#endif
	index = float(i);
	random = matx_hash_float(vec4(index, seed, 0.0, 0.0)).x;
	color = c.rgb;
	alpha = c.a;
}
