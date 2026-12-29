vec3 draw(vec2 p, vec2 size) {
	vec3 c = BACK;
	float v = valueAt(p.x, size);

	vec2 low = vec2(PAD, 94.0), high = vec2(size.x - PAD, size.y - HEAD);
	vec3 g = histogram(GRAPH, v, (p.y - low.y) / (high.y - low.y), high.y - low.y, 0);
	// What gets clipped is dimmed.
	if (v < Inblack || v > Inwhite) g *= 0.45;
	c = mix(c, g, cover(boxDistance(p, low, high)));

	float middle = mix(Inblack, Inwhite, pow(0.5, Gamma));
	c = pointer(c, p, vec2(xOf(middle, size), 93.0), vec3(0.5), 1);
	c = pointer(c, p, vec2(xOf(Inblack, size), 93.0), vec3(0.0), 0);
	c = pointer(c, p, vec2(xOf(Inwhite, size), 93.0), vec3(1.0), 2);

	c = mix(c, vec3(v), cover(boxDistance(p, vec2(PAD, 42.0), vec2(size.x - PAD, 52.0))));
	c = pointer(c, p, vec2(xOf(Outblack, size), 41.0), vec3(0.0), 3);
	return pointer(c, p, vec2(xOf(Outwhite, size), 41.0), vec3(1.0), 4);
}
