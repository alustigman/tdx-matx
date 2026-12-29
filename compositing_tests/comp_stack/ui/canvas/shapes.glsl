// Draws the panel: one quad per row of the draw list, in its order, later ones on top. painter.py
// writes the rows, seven texels each:
//   0 rectangle x0 y0 x1 y1, in pixels from the top left corner
//   1 kind, radius, border width, extra
//   2 colour at the top   3 colour at the bottom   4 colour of the border   5 clip rectangle
//   6 four values whose meaning depends on the kind
// Every edge gets its coverage from a distance, so nothing needs antialiasing by the renderer.
#define BOX 0
#define GLYPH 1
#define LINE 2
#define IMAGE 3
#define SHADOW 4
#define SATURATION 5
#define HUES 6
#define CHECKER 7
#define TEXELS 7

uniform vec4 uSize;                 // width and height of the panel
uniform sampler2D sList;

#ifdef TD_VERTEX_SHADER
flat out int vRow;
out vec2 vPixel;

void main() {
	int row = int(TDPos().z + 0.5);                 // the quads are copies, one after the other in z
	vec4 rect = texelFetch(sList, ivec2(0, row), 0), shape = texelFetch(sList, ivec2(1, row), 0);
	// Room for soft edges, for the lines around a shadow and nothing for rows that are not used
	float room = rect.z > rect.x ? 1.0 + (int(shape.x) == SHADOW ? shape.w : 0.0) : 0.0;
	vec2 corner = TDPos().xy + 0.5;
	vPixel = mix(rect.xy - room, rect.zw + room, corner);
	vRow = row;
	gl_Position = TDWorldToProj(vec4(vPixel.x - uSize.x * 0.5, uSize.y * 0.5 - vPixel.y, 0.0, 1.0));
}
#endif

#ifdef TD_PIXEL_SHADER
uniform sampler2D sGlyphs, sThumbs, sResult, sOriginal, sGraph;
flat in int vRow;
in vec2 vPixel;
layout(location = 0) out vec4 fragColor;

float cover(float d) { return clamp(0.5 - d, 0.0, 1.0); }

float roundBox(vec2 p, vec4 rect, float radius) {
	vec2 q = abs(p - (rect.xy + rect.zw) * 0.5) - (rect.zw - rect.xy) * 0.5 + radius;
	return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - radius;
}

vec3 hueColor(float h) { return clamp(abs(fract(h + vec3(0.0, 2.0, 1.0) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }

// An image drawn smaller than it is gets averaged, one drawn much larger shows its pixels.
vec4 picture(sampler2D image, vec2 uv, vec2 perPixel) {
	vec2 size = vec2(textureSize(image, 0));
	float scale = max(perPixel.x * size.x, perPixel.y * size.y);
	if (scale < 0.5) return texelFetch(image, clamp(ivec2(uv * size), ivec2(0), ivec2(size) - 1), 0);
	int n = clamp(int(ceil(scale)), 1, 4);
	vec4 sum = vec4(0.0);
	for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) {
		if (x >= n || y >= n) continue;
		vec2 at = uv + ((vec2(x, y) + 0.5) / float(n) - 0.5) * perPixel;
		sum += texture(image, clamp(at, 0.5 / size, 1.0 - 0.5 / size));
	}
	return sum / float(n * n);
}

vec3 checker(vec2 p) {
	vec2 q = floor(p / 8.0);
	return vec3(mod(q.x + q.y, 2.0) < 1.0 ? 0.17 : 0.26);
}

void main() {
	TDCheckDiscard();
	vec4 rect = texelFetch(sList, ivec2(0, vRow), 0), shape = texelFetch(sList, ivec2(1, vRow), 0);
	vec4 top = texelFetch(sList, ivec2(2, vRow), 0), bottom = texelFetch(sList, ivec2(3, vRow), 0);
	vec4 border = texelFetch(sList, ivec2(4, vRow), 0), clip = texelFetch(sList, ivec2(5, vRow), 0);
	vec4 more = texelFetch(sList, ivec2(6, vRow), 0);
	vec2 p = vPixel;
	if (p.x < clip.x || p.y < clip.y || p.x > clip.z || p.y > clip.w) discard;
	int kind = int(shape.x);
	vec2 at = (p - rect.xy) / (rect.zw - rect.xy);
	vec4 c = mix(top, bottom, clamp(at.y, 0.0, 1.0));

	if (kind == GLYPH) {
		// The field holds the distance to the outline in its own pixels, positive inside. Moving the
		// threshold makes the strokes bolder or lighter.
		float inside = 0.0;
		vec2 size = vec2(textureSize(sGlyphs, 0));
		for (int y = 0; y < 3; y++) for (int x = 0; x < 3; x++) {
			vec2 q = p + (vec2(x, y) - 1.0) / 3.0 - rect.xy;
			float d = texture(sGlyphs, (more.xy + q * more.zw) / size).r + shape.y;
			inside += clamp(0.5 + d * 3.0 / abs(more.w), 0.0, 1.0);
		}
		c.a *= inside / 9.0;
	} else if (kind == LINE) {
		vec2 a = more.xy, b = more.zw, along = b - a;
		float t = clamp(dot(p - a, along) / max(dot(along, along), 1e-6), 0.0, 1.0);
		c.a *= cover(length(p - a - along * t) - shape.z * 0.5);
	} else if (kind == SHADOW) {
		float d = roundBox(p, rect, shape.y);
		float k = clamp(0.5 - d / (2.0 * shape.w), 0.0, 1.0);
		c.a *= k * k * (3.0 - 2.0 * k);
	} else {
		float d = roundBox(p, rect, min(shape.y, 0.5 * min(rect.z - rect.x, rect.w - rect.y)));
		if (kind == IMAGE) {
			vec2 uv = mix(more.xy, more.zw, at), perPixel = abs(more.zw - more.xy) / (rect.zw - rect.xy);
			uv.y = 1.0 - uv.y;
			int image = int(shape.w);
			vec4 i = image == 0 ? picture(sThumbs, uv, perPixel) : image == 1 ? picture(sResult, uv, perPixel) :
				image == 2 ? picture(sOriginal, uv, perPixel) : texelFetch(sGraph, ivec2(p.x - rect.x, rect.w - p.y), 0);
			vec3 under = image == 1 || image == 2 ? checker(p - rect.xy) : vec3(0.0);
			c.rgb = clamp(i.rgb, 0.0, 1.0) + under * (1.0 - clamp(i.a, 0.0, 1.0));
		} else if (kind == SATURATION) {
			c.rgb = mix(vec3(1.0), hueColor(more.x), clamp(at.x, 0.0, 1.0)) * (1.0 - clamp(at.y, 0.0, 1.0));
		} else if (kind == HUES) {
			c.rgb = hueColor(clamp(at.x, 0.0, 1.0));
		} else if (kind == CHECKER) {
			c.rgb = checker(p - rect.xy);
		}
		if (shape.z > 0.0) {
			float line = cover(-d - shape.z) * border.a;
			c = vec4(mix(c.rgb * c.a, border.rgb, line), c.a + line * (1.0 - c.a));
			c.rgb /= max(c.a, 1e-5);
		}
		c.a *= cover(d);
	}
	fragColor = TDOutputSwizzle(vec4(c.rgb * c.a, c.a));
}
#endif
