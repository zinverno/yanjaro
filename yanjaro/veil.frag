#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140,binding = 0) uniform block {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 sizeTime;
    vec4 signalA;
    vec4 stage;
    vec4 lens;
    vec4 deck;
    vec4 style;
    vec4 groupA;
    vec4 groupB;
};
// Inputs in logical coordinates, y grows down. All optical detail is evaluated
// at the destination pixel. Never stretch a pre-rasterised grain layer.
#define SAT(x) clamp(x,0.,1.)
#define S(a,b,c) smoothstep(a,b,c)
#define PI 3.14159265359
float bell(float f){return exp(-f*f);}
float haze(vec2 a){return exp(-dot(a,a));}
float hash(vec2 p){
 vec3 p3=fract(p.xyx*vec3(.1031,.1030,.0973));
 p3+=dot(p3,p3.yzx+33.33);
 return fract((p3.x+p3.y)*p3.z);
}
float noise(vec2 p){
 vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);
}
float mist(vec2 p){
 float v=0.;
 mat2 m=mat2(1.62,1.24,-1.24,1.62);
 for(int j=0;j<4;j++){v=.5*v;v+=noise(p);p=m*p;}
 return v*.53;
}
vec2 rotate2(vec2 v,float a){return vec2(v.x*cos(a)-v.y*sin(a),v.x*sin(a)+v.y*cos(a));}
vec3 silk(vec3 clr, float u, float ph, float k, vec3 blue, vec3 rose, vec3 hi, float dark, float weight){
 float dx=max(k,.001);
 float a=clamp(.53+.45*sin(ph+2.35*u)+.25*sin(2.45*ph-u*3.),0.,1.);
 vec3 tint=mix(blue,rose,a);
 float edge=bell((u+.012)*19.);
 float lit=S(-.024,.019,u)*bell(u*1.4);
 float pool=bell((u-.17)*3.9);
 float lobe=bell((u+.12)*7.);
 float r=2.+1.9*sin(ph+1.5*u);
 float glow=bell(u*(2.5+r*.4));
 vec3 base=mix(clr,tint,(.33*lit+.35*pool+.15*lobe+.20*glow)*weight);
 float grain=sin(u*64.+ph+2.3*sin(7.*u+ph))*.5+.5;
 base=mix(base,hi,weight*(.27*edge+.27*lobe+.11*glow+grain*.048*pool));
 float crest=1.-S(.002,.003+dx*1.55,abs(u));
 float line=bell((u+.065)*35.);
 float hairs=(1.-S(.01,.012+min(.45,dx*5.),abs(fract(u*10.+.24*sin(ph+u*5.))-.5)))*bell((u-.08)*3.);
 float detail=.45*S(.2,.8,sin(.7*ph)*.5+.5);
 base+=mix(vec3(.32,.23,.17),vec3(.61,.39,.2),dark)*weight*(.18*line+crest*(detail+.22)+hairs*.24);
 return base;
}
vec3 scene(vec2 uv) {
 vec2 res=sizeTime.xy;
 float t=sizeTime.z, dark=sizeTime.w;
 float heart=signalA.x, mid=signalA.y, high=signalA.z, warmth=signalA.w;
 float home=stage.x, path=stage.y, nearView=stage.z, world=stage.w;
 float asp=res.x/res.y;
 vec2 p=uv;
 vec2 w=(uv-lens.xy)/lens.z;
 p=mix(p,w,world*.79);
 float gain=(.6+warmth*.5);
 float speed=.26*t;
 float x=p.x,y=p.y,gh=.5+.5*sin(.3*t+style.x);
 float glow=.43+.19*warmth;
 vec3 ink=mix(vec3(.75,.846,1.),vec3(.047,.063,.17),dark);
 vec3 light=mix(vec3(1.,.959,.911),vec3(.157,.165,.357),dark);
 vec3 ice=mix(vec3(.33,.715,.98),vec3(.045,.53,.78),dark);
 vec3 iris=mix(vec3(.445,.34,.986),vec3(.36,.14,.82),dark);
 vec3 rose=mix(vec3(1.,.54,.675),vec3(.989,.24,.53),dark);
 vec3 peach=mix(vec3(1.,.706,.42),vec3(.939,.406,.224),dark);
 vec3 cream=mix(vec3(1.,.99,1.),vec3(.72,.755,1.),dark);
 float tilt=.5+.5*sin(style.x*1.6);
 vec3 first=mix(ice,iris,.18+tilt*.35);
 vec3 second=mix(rose,peach,.25+warmth*.62);
 vec3 color=mix(ink,light,.59+.37*sin(5.*x-4.*y+speed*.28));
 float cloud=mist(p*vec2(1.5,1.9)+vec2(speed*.048,.02*sin(speed)));
 color=mix(color,iris,.34*haze((p-vec2(.85,.16))*vec2(2.9,3.8))+.18*(cloud-.28));
 float opal=haze((p-vec2(.45+sin(.1*t)*.2,.52))*vec2(1.95,2.4));
 color=mix(color,light,.54*opal);
 color=mix(color,first,.50*haze((p-vec2(.17,.95))*vec2(2.3,4.)));
 color=mix(color,second,(.52+.22*warmth)*haze((p-vec2(.83,.65))*vec2(3.35,3.)));
 color+=.12*mix(vec3(.84,.59,.56),vec3(.33,.31,.52),dark)*haze((uv-.5)*vec2(.9,1.9));
 // The sheets are continuous across views. Bends migrate with the record.
 vec2 q=vec2(x,y);
 vec2 center=vec2(.733-.21*nearView-.23*path,.476+.02*sin(speed));
 vec2 delta=(q-center)*vec2(asp,1.);
 float bend=(.48+.38*home+.21*sin(speed*.67))*haze(delta*1.57);
 q=center+rotate2(delta,-bend)/vec2(asp,1.);
 float s=q.x;
 float fluid=sin(5.*s-speed*.41+.14*sin(y*5.+speed*.27));
 float ripple=sin(s*10.+.72*speed+.55*sin(6.*s-.58*speed));
 float sw=sin(4.5*s+speed*.36);
 float d=(q.y-.53-.125*home+.142*fluid-.071*ripple-.085*sw-.08*sin(speed*.75+3.1*s+style.x)-.021*mid*cos(13.*s+t*.25));
 d+=.019*sin(q.y*13.+s*19.+.22*speed)+.012*sin(q.y*4.+s*11.-speed*.32);
 float f=.19+.068*sin(s*7.+.7*speed)+.021*heart;
 float ph=s*6.-t*.21+style.x;
 float fade=mix(1.,.52+.34*S(.27,.58,uv.x),home)*(1.-.49*world);
 float dp=1./res.y;
 vec2 z=rotate2((p-vec2(.66,.485))*vec2(asp,1.),-.18);
 float highD=z.y+.22-.18*cos(z.x*3.1-speed*.24)-.115*sin(z.x*3.7+.56*speed)+.08*sin(z.x*7.+speed*.51+.4);
 color=silk(color,highD/.37,ph-1.42,dp/.37,iris,ice,cream,dark,(.24+.38*S(.25,.78,x))*(1.-world*.68));
 color=silk(color,d/f,ph+1.42,dp/f,first,rose,cream,dark,.95*fade);
 float d2=d+.18*sin(s*4.+.39*speed-.62)+.1*cos(s*10.+.35*speed+3.)+.029*heart;
 color=silk(color,d2/(.24+.04*sw),ph-.64,dp/.24,iris,second,cream,dark,.91*fade);
 float front=(y-.76-.049*home-.095*sin(6.*x+speed*.47)+.27*sin(4.6*x-.4+sin(.17*t)*.39)+.054*sin(10.*x+speed*.52));
 color=silk(color,front/.27,ph+2.7,dp/.27,ice,rose,cream,dark,(.29+.48*home)*(.7+.3*S(.1,.8,x))*(1.-.76*world));
 // Local coloured currents are computed from the same world coordinates as
 // their names and songs. No frequency detail is stored in the overview.
 if(world>.00001){
  vec2 aa=w;
  aa+=.019*vec2(sin(aa.y*11.+aa.x*5.+speed*.19),sin(aa.x*12.-.31*speed+aa.y*3.));
  for(int l=0;l<4;l++){
   vec2 base=l==0?groupA.xy:l==1?groupA.zw:l==2?groupB.xy:groupB.zw;
   float n=float(l);
   vec2 rel=rotate2((aa-base)*vec2(asp,1.),cos(n*1.53)*.39);
   float j=length(rel*vec2(2.1,3.4))+.09*sin(rel.x*14.+n+.4*speed)+.08*sin(rel.y*14.-n+.26*speed);
   vec3 tint=l==0?vec3(.091,.76,.811):l==1?vec3(.47,.35,.98):l==2?vec3(1.,.452,.49):vec3(1.,.685,.23);
   float ambient=bell(j*.88);
   color=mix(color,tint,world*ambient*(.67-.11*dark)*(.87+.16*sqrt(SAT(heart))));
   float u=(j-.73-.14*cos(ph+n*1.6))*(1.+.32*log(lens.z));
   float rings=sin(28.*u+speed*.37+n*4.)*.5+.5;
   color+=world*bell(u*2.)*cream*(.034*rings*rings+.087*bell(u*10.));
  }
  color=mix(color,light,.21*world*haze((uv-.5)*vec2(.92,1.55)));
 }
 // negative space belongs to the text and the margins
 float pad=haze((uv-vec2(.19,.438))*vec2(2.86,3.31))*home;
 color=mix(color,mix(vec3(.994,.984,.96),vec3(.042,.056,.145),dark),.72*pad);
 float edge=smoothstep(.22,.51,abs(uv.y-.499));
 color=mix(color,mix(vec3(.965,.978,1.),vec3(.047,.054,.135),dark),edge*(.5+.21*path));
 vec2 v=(uv-deck.xy)*res/max(1.,deck.z);
 float rad=length(v);
 float hazeR=bell((rad-1.12)*2.);
 color+=deck.w*vec3(.98,.73,.60)*hazeR*(.1+.125*heart);
 color+=.18*bell((d2+.02)*25.)*vec3(.8,.56,.47)*fade*high;
 color=mix(color,vec3(color.b,color.r,color.g),.22*style.y+.08*sin(style.x+.25*speed));
 if(deck.w>.0001 && rad<1.53){
   float px=max(1./max(1.,deck.z),.001),a=atan(v.y,v.x)+.038*sin(.42*t);
   float shadow=haze((v-vec2(.036,.103))*.97);
   color=mix(color,vec3(.119,.093,.267),deck.w*.58*shadow*(1.-S(1.03,1.53,rad)));
   float angle=a+.96+.07*sin(.35*t);
   float grain=.5+.5*cos(angle*2.);
   float gloss=pow(grain,6.);
   float plane=.5+.5*cos(2.*a-.41);
   float pearl=.5+.5*cos(5.3*rad+3.1*sin(angle*2.)+2.*rad*rad*sin(3.*angle+.32*t));
   vec3 op=vec3(.65,.665,.845);
   op=mix(op,vec3(.565,.756,.983),plane);
   op=mix(op,vec3(.99,.74,.72),pearl*.74);
   op=mix(op,vec3(.98,.96,1.),.3+.64*gloss);
   vec3 shiny=.5+.5*cos(vec3(0.,2.2,4.3)+rad*10.+sin(angle*2.)*5.6+.3*sin(t*.4));
   op+=.095*(shiny-.3)*(.5+grain);
   op=mix(op,color,.135+.16*grain);
   vec3 noct=vec3(.068,.076,.152)+.26*op*gloss+.07*shiny;
   op=mix(op,noct,dark);
   float groove=rad*min(deck.z/3.6,88.);
   float rings=.5+.5*cos(groove*6.283185);
   op*=.942+.079*rings+.031*cos(rad*52.)+.026*cos(rad*126.);
   op+=pow(grain,30.)*.154+pow(.5+.5*cos(2.*a-1.27),39.)*.098;
   op+=.19*bell((rad-.974)*152.)+.31*bell((rad-.999)*224.)+.19*bell((rad-.485)*151.);
   op*=1.-.15*bell((rad-.987)*112.)-.21*bell((rad-.465)*106.);
   color=mix(color,op,deck.w*(1.-S(1.-px,1.+px,rad)));
 }
 // Static, sub-pixel dither in physical device pixels, independent of the lens.
 color+=vec3((hash(floor(gl_FragCoord.xy))-.5)*.011);
 return color;
}

void main(){fragColor = qt_Opacity * vec4(scene(qt_TexCoord0),1.0);}
