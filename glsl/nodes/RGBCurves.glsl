// @type RGBCurves
// @category Color
// @in float fac = 1.0
// @in vec3 color = 0.5
// @in vec3 black = 0.0
// @in vec3 shadows = 0.25
// @in vec3 midtones = 0.5
// @in vec3 highlights = 0.75
// @in vec3 white = 1.0
// @out vec3 result
// One smooth curve per channel, through what it gives for 0, 0.25, 0.5, 0.75 and 1: change red,
// green and blue together for contrast, separately for a colour grade. The curve never overshoots
// its points, and goes on straight below 0 and above 1. fac blends the result in. For a curve drawn
// by hand, use a Color Ramp per channel with a CHOP to TOP.
float matx_curve(float x, float y[5])
{
	float d[4];   // the slopes between the points, a quarter apart
	for (int i = 0; i < 4; i++)
		d[i] = (y[i + 1] - y[i]) * 4.0;
	if (x <= 0.0)
		return y[0] + d[0] * x;
	if (x >= 1.0)
		return y[4] + d[3] * (x - 1.0);
	int k = min(int(x * 4.0), 3);
	// the slope at a point: the harmonic mean of its two sides, or flat where the curve turns around
	float m0 = d[k];
	float m1 = d[k];
	if (k > 0)
		m0 = d[k - 1] * d[k] > 0.0 ? 2.0 * d[k - 1] * d[k] / (d[k - 1] + d[k]) : 0.0;
	if (k < 3)
		m1 = d[k] * d[k + 1] > 0.0 ? 2.0 * d[k] * d[k + 1] / (d[k] + d[k + 1]) : 0.0;
	float t = x * 4.0 - float(k);
	float t2 = t * t;
	float t3 = t2 * t;
	return (2.0 * t3 - 3.0 * t2 + 1.0) * y[k] + (3.0 * t2 - 2.0 * t3) * y[k + 1]
	       + 0.25 * ((t3 - 2.0 * t2 + t) * m0 + (t3 - t2) * m1);
}

void matx_RGBCurves(float fac, vec3 color, vec3 black, vec3 shadows, vec3 midtones, vec3 highlights, vec3 white,
                    out vec3 result)
{
	vec3 curved;
	for (int c = 0; c < 3; c++)
		curved[c] = matx_curve(color[c], float[5](black[c], shadows[c], midtones[c], highlights[c], white[c]));
	result = mix(color, curved, clamp(fac, 0.0, 1.0));
}
