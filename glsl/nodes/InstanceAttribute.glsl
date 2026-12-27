// @type InstanceAttribute
// @category Input
// @menu slot custom_0 custom_1 custom_2 custom_3
// @out vec3 color
// @out vec3 vector
// @out float fac
// @out float alpha
// @attr instance_index
// Reads one of the Geometry COMP's custom instance attributes (Instance 3 page): four
// values of your own per copy, from any CHOP, DAT or POP. fac is the first one and alpha the last.
void matx_InstanceAttribute(int slot, out vec3 color, out vec3 vector, out float fac, out float alpha)
{
#ifdef MATX_TRACE
	vec4 value = matxInstance.custom[slot];
#else
	int i = iVert.instanceIndex;
	vec4 value = slot == MATX_INSTANCEATTRIBUTE_SLOT_CUSTOM_0 ? TDInstanceCustomAttrib0(i)
	           : slot == MATX_INSTANCEATTRIBUTE_SLOT_CUSTOM_1 ? TDInstanceCustomAttrib1(i)
	           : slot == MATX_INSTANCEATTRIBUTE_SLOT_CUSTOM_2 ? TDInstanceCustomAttrib2(i)
	           : TDInstanceCustomAttrib3(i);
#endif
	color = value.rgb;
	vector = value.xyz;
	fac = value.x;
	alpha = value.a;
}
