#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140,binding = 0) uniform block {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 ink0;
    vec4 ink1;
    vec4 ink2;
    vec4 ink3;
    vec2 resolution;
    float route;
    vec3 currentA;
    vec3 currentB;
};
layout(binding = 1) uniform sampler2D source;

// These are bounded optical moments, not a pre-lit, enlarged render.
vec4 sampleField(vec2 p) {
    // Cubic B-spline reconstruction with four hardware bilinear samples.
    // Filter the premultiplied moments, never uncovered pigment.
    vec2 grid = p*resolution-.5;
    vec2 t = fract(grid), r = 1.-t;
    vec2 w0 = r*r*r/6., w3 = t*t*t/6.;
    vec2 w1 = (4.-6.*t*t+3.*t*t*t)/6.;
    vec2 group = w0+w1;
    vec2 centre = floor(grid)+.5;
    vec2 lo = (centre-w0/group)/resolution;
    vec2 hi = (centre+1.+w3/(1.-group))/resolution;
    vec4 f = mix(mix(texture(source,hi),texture(source,vec2(lo.x,hi.y)),group.x),
                 mix(texture(source,vec2(hi.x,lo.y)),texture(source,lo),group.x),group.y);
    f.xyz /= max(f.a,.025);
    f.xy = (2.*f.xy-1.)*smoothstep(.0,.13,f.a);
    return f;
}

vec2 curl(vec2 p, vec3 current) {
    vec2 d=p-current.xy;
    float turn=current.z*exp(-1.17*dot(d,d));
    return current.xy+cos(turn)*d+sin(turn)*vec2(-d.y,d.x);
}

vec2 refractField(vec2 p) {
    vec2 domain=vec2(6.4,4.8);
    vec2 q=curl(curl((p-.5)*domain,currentA),currentB);
    return .5+q/domain;
}

void main() {
    vec2 p = refractField(qt_TexCoord0);
    vec4 a = sampleField(p);
    if(a.w < .002) { fragColor = vec4(0.); return; }
    vec2 deflection = vec2(1.28*a.y+.78*a.x,(a.x-.86*a.y+.54*a.w)/.75);
    vec4 b = sampleField(p+.037*(1.-.59*route)*deflection);
    float front=sampleField(p-.037*(1.-.59*route)*deflection*vec2(.84,.93)).x;
    float passage=tanh(2.3*(front+.27*b.y-.46*b.x+.34*a.y-.23*a.x+.03));
    float turn = tanh(2.6*(.68*b.y-.44*a.y-.63*a.x+.28*b.x+.09));
    float overlap = tanh(2.7*(.72*b.x+.24*b.y-.48*a.y+.25*a.x-.12));
    float scatter = .49*b.w+.51*a.w;
    float veil = (1.-turn*turn)*(1.-turn*turn)*(.22-.12*a.x);
    float inner = (1.-overlap*overlap)*(.31+.19*a.y);
    float glint=.68*b.x+.26*b.y+.34*a.x-.52*a.y+.36*b.w-.29;
    float band=1./(1.+glint*glint*45.);
    float radiance=.13+.87*a.z+.11*turn-.085*overlap-.075*b.y;
    radiance+=(veil+inner-.21+(.059+.057*b.y)*band)*scatter;
    radiance+=(.25*(1.-passage*passage)*(.84-.52*b.y)-.105*(front-b.x))*scatter;
    float fold=tanh(1.86*(.64*a.x+.62*b.x-.53*b.y-.57*front-.11));
    radiance+=(.21*(1.-fold*fold)-.09*fold-.085)*b.w*a.w;
    float niche=tanh(2.3*(front+.57*a.x-.82*b.x-.39*a.y+.54*b.y+.39));
    radiance+=(.285*(1.-niche*niche)-.085)*scatter;
    float l=.45+.55*tanh(2.08*(radiance-.40));
    vec3 rgb = mix(ink0.rgb,ink1.rgb,clamp(l/.409,0.,1.));
    rgb = mix(rgb,ink2.rgb,clamp((l-.409)/.262,0.,1.));
    rgb = mix(rgb,ink3.rgb,clamp((l-.671)/.329,0.,1.));
    float alpha = clamp(scatter*(.96-.19*turn*overlap+.08*a.y),0.,.993);
    alpha *= smoothstep(.0,.06,a.w)*qt_Opacity;
    fragColor = vec4(rgb*alpha,alpha);
}
