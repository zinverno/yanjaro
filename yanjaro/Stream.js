.pragma library

// All rates are in seconds of the libmpv clock. The light is transported by
// measured onsets, never by wall time, queue position or track identifiers.
function still() {
    return {bass:.28, trail:.4, heat:.46, height:.4, depth:.58, drive:.21,
            impulse:0, speed:0, distance:0, density:0, velocity:0}
}
function unit(x) { return Math.min(1,Math.max(0,x)) }
function mix(a,b,x) { return a+(b-a)*x }
function follow(a,b,dt,tau) { return mix(b,a,Math.exp(-dt/tau)) }
// No page yet (e.g. moving back in the queue). Let only the energy already
// on screen run out. No second decoder, invented attack or zero-valued profile.
function release(s,dt) {
    const tau=.35, q=Math.exp(-dt/tau), travel=tau*(1-q)
    return {tone:s.tone,drift:s.drift,current:s.current?.map(x=>x*q),field:s.field?.map(x=>x*q),form:s.form,rate:s.rate,held:s.held,bass:s.bass,trail:s.trail,height:s.height,heat:s.heat,
            distance:s.distance+s.speed*travel, speed:s.speed*q,
            depth:unit(s.depth+s.velocity*travel), velocity:s.velocity*q,
            impulse:s.impulse*Math.exp(-dt/.28), density:s.density*q,
            drive:follow(s.drive,.21,dt,.85)}
}
// Live renderer. The score already carries position, velocity and pigment.
// Only the transport and the slow colour family need state on the GUI side.
function transport(s,f,dt,inherit,seek) {
    const m=character(s,f,dt,inherit,false,seek)
    const {tone,drift}=tint(s,f,m.form,dt)
    const bass=follow(s.bass,f[1],dt,.28)
    const speed=follow(s.speed, f[7]*(.026+.085*f[2]+.16*f[3]),dt,.16)
    return {tone,drift,bass,speed,distance:s.distance+dt*speed,form:m.form,goal:m.goal,
            rate:m.rate,held:m.held,media:f[0]}
}

// Frozen optical functions below remain callable by the Afterglow tests.
function evolve(s,f,dt,inherit,seek) {
    const low=f[1], held=f[2], attack=f[3], level=f[7]
    const slow=1+2*inherit
    const density=follow(seek?0:s.density,attack,dt,.55)
    const bass=follow(s.bass,low,dt,(low>s.bass?.22:.5)*slow)
    const trail=follow(s.trail,held,dt,(held>s.trail?.37:1.26)*slow)
    const heat=follow(s.heat,f[6]*.76+f[8]*.24,dt,2.4)
    const height=follow(s.height,held>.09?f[5]:s.height,dt,.65*slow)
    const impulse=follow(seek?0:s.impulse,Math.max(attack,f[4]),dt,attack>s.impulse?.046:.28)
    const speed=follow(seek?0:s.speed,level*(.025+.085*held+.64*density+.13*attack),dt,.16)
    const drive=follow(s.drive,unit(.07*level+density*1.72+.35*bass+.09*heat),dt,.57*slow)
    // Damped, bounded phrase motion. The prior derivative survives a track change.
    const target=unit(.14*level+.52*bass+.29*trail+.4*density+.16*heat)
    const k=3.9/slow, delta=s.depth-target, v=s.velocity+k*delta, decay=Math.exp(-k*dt)
    const depth=unit(target+(delta+v*dt)*decay)
    const m=character(s,f,dt,inherit,false,seek)
    // The local fields already include the measured attack, travel and
    // release at the requested time. Do not feed them back into the springs.
    const measured=f.length>=51
    const confidence=measured ? f[9] : 0
    const field=[]
    for(let j=0;j<15;j++) {
        const to=measured ? confidence*f[36+j] : 0
        const prev=s.field?.[j] || 0
        // Only crossfade while taking over from a different song or a page miss.
        const tau=!measured ? .32 : Math.max(0,inherit-.91)*.85
        field.push(seek || !tau ? to : follow(prev,to,dt,tau))
    }
    const current=[]
    for(let i=0;i<4;i++) {
        const aim=f.length>=55?f[51+i]*confidence:0
        const lag=!measured?.36:Math.max(0,inherit-.91)*1.3
        current.push(seek || !lag ? aim : follow(s.current?.[i]||0,aim,dt,lag))
    }
    const {tone,drift}=tint(s,f,m.form,dt)
    const accent=expose(s,f,m,dt,seek)
    return {tone,drift,current,field,accent,media:f[0],goal:m.goal,bass,trail,heat,height,depth,drive,impulse,speed,density,form:m.form,rate:m.rate,held:m.held,
            distance:s.distance+dt*speed,velocity:(s.velocity-v*k*dt)*decay}
}

// A material index is invariant under rotation and the two camera flights.
// Order along the front is continuous (see separate), unlike a screen-space
// eigenvector whose sign is ambiguous. Lock the origin on first admission.
function expose(s,f,m,dt,seek) {
    if(seek || f.length<59 || f[9]<.26 || f[57]<=0)return null
    const age=f[0]-f[56]
    if(age<0 || age>=.49)return null
    if(s.accent && s.accent.time===f[56])return s.accent
    if(age>dt+.001)return null
    const place=unit(.49+.55*(f[58]-.46)+.085*m.form[13]+.18*m.rate[11])
    return {time:f[56],site:Math.round(9+6*place),strength:unit(f[57]*f[9])}
}
function ease(v) {
    const x=unit(v)
    return x*x*(3-2*x)
}
function exposure(age) {
    if(age<=0 || age>=.35)return 0
    return ease(age/.041)*(.71*(1-ease((age-.041)/.118))+.29*(1-ease((age-.041)/.309)))
}

// The front tangent follows increasing material coordinates. The five
// transmitting areas overlap, but each has its own delay and optical depth.
function illuminate(g,event,now) {
    if(!event || now<event.time || now-event.time>=.486)return []
    const {edge,back,knots,route,atlas,scale}=g
    const lights=[]
    const focus=knots[12]
    for(let j=0;j<5;j++) {
        const i=event.site+j-2, t=j/4
        const a=edge[i], b=back[i], l=edge[i-2], r=edge[i+2]
        const rho=unit((knots[i][2]+knots[i][3])/(scale*.19))
        if(!rho)continue
        const reach=Math.min(scale*.18,Math.hypot(b[0]-a[0],b[1]-a[1]))
        const tilt=Math.atan2(r[1]-l[1],r[0]-l[0])
        const rise=exposure(now-event.time-.136*t)
        const x=mix(a[0],b[0],.065+.22*t)
        const y=mix(a[1],b[1],.065+.22*t)+scale*(.052-.08*t)
        const weight=Math.sin(Math.PI*t)
        const size=scale*(.049+.062*rho)*(.86+.14*weight)
        const dx=(j-2)*.041*scale
        const window=route+atlas
        const sign=mix(tilt-.25,-.53,atlas)
        const transmittance=.78+.22*unit(reach/(.16*scale))
        lights.push({x:mix(x,focus[0]+dx,window),y:mix(y,focus[1]-dx*.53,window),
                     r:size,angle:sign,
                     v:rise*event.strength*unit(rho+.25*atlas)*(.82+.18*weight)*transmittance})
    }
    return lights
}

// Fixed track controls (see relief.signature), then the phrase and delayed
// event samples (motion.build). Each spring inherits its displayed velocity.
function character(s,f,dt,inherit,instant,seek) {
    const fixed=f.length>=20
    const a=fixed ? f.slice(10,20) : [0,0,0,0,0,0,0,0,0,0]
    const voice=f.length>20 && f[24]>.035
    const target=a.concat(voice ?
        [(f[20]-.46)*2,(f[21]-.48)*2,f[22],f[23]*2,(f[24]-.75)*2,
         (f[25]-.11)*4,f[26]] : [0,0,0,0,0,0,0])
    // Preserve the last successful phrase through silence and page misses.
    if(!voice && s.form && f.length>20 && !instant)
        for(let i=10;i<17;i++)target[i]=s.form[i]
    // HPSS legitimately rejects soft pitched note onsets as nonpercussive.
    // Send their positive sustained-band flux down the rim independently.
    const level=voice?f[2]:0
    const prior=(seek || s.held===undefined)?level:s.held
    const swell=unit((level-prior)*3.35-.055)
    const held=follow(prior,level,dt,.084)
    for(let i=0;i<9 && f.length<51;i++) {
        const after=i===0?swell:s.form && !seek?s.form[16+i]*.84:0
        target.push(voice?Math.max(f[27+i],after):0)
    }
    const form=[], rate=[]
    for(let i=0;i<target.length;i++) {
        const old=s.form?.[i] || 0
        const speed=s.rate?.[i] || 0
        // Propagate from the leading flank to the other side, including on a cut.
        const k=i>=17 ? 24 : (i>=10 ? 4.25:5.2)/(1+inherit*(i%4)*.48)
        // Integrate slow targets at the midpoint. The fast field is sampled
        // directly, so a dropped frame never enqueues stale impacts.
        const to=i<17 && !seek && s.goal ? (target[i]+s.goal[i])*.5 : target[i]
        const d=old-to, v=speed+k*d, decay=instant?0:Math.exp(-k*dt)
        form.push(to+(d+v*dt)*decay)
        rate.push((speed-v*k*dt)*decay)
    }
    return {form,rate,held,goal:target}
}
function quiet(f) {
    const m=character({},f,0,0,true)
    return Object.assign(still(),m,tint({},f,m.form,0))
}

// Owner's inner minor, outer major and Itten references. Positive = major.
// A single decision per indexed recording, never recalculated from one chord.
var inner = ["#A1ECB4", "#E1F3B9", "#F8F8BC", "#FAE5B6", "#FAD6B4", "#FCC1AF", "#FBA6AD", "#F0A3D1", "#D1A5E2", "#ACA6E2", "#A3C6E4", "#9CE8E8"]
var outer = ["#3DD96E", "#C5E779", "#F4EE80", "#F5CD75", "#F7AD6C", "#FA8661", "#F5485C", "#E145A6", "#A249C7", "#5B4DC8", "#488CCB", "#35CED3"]
var itten = ["#F4E500", "#FDC60B", "#F18E1C", "#EA621F", "#E32322", "#C4037D", "#6D398B", "#444E99", "#2A71B0", "#0696BB", "#008E5B", "#8CBB26"]

// Oklab matrices by Björn Ottosson, public domain.
// https://bottosson.github.io/posts/oklab/
function linear(x) {
    x /= 255
    return x <= 0.04045 ? x/12.92 : Math.pow((x+0.055)/1.055, 2.4)
}
function lab(hex) {
    if (typeof hex !== "string" || !/^#[0-9A-Fa-f]{6}$/.test(hex)) return null
    var n = parseInt(hex.slice(1),16)
    var r = linear(n>>16), g = linear((n>>8)&255), b = linear(n&255)
    var l = Math.pow(.4122214708*r + .5363325363*g + .0514459929*b,1/3)
    var m = Math.pow(.2119034982*r + .6806995451*g + .1073969566*b,1/3)
    var s = Math.pow(.0883024619*r + .2817188376*g + .6299787005*b,1/3)
    return [.2104542553*l + .793617785*m - .0040720468*s,
            1.9779984951*l - 2.428592205*m + .4505937099*s,
            .0259040371*l + .7827717662*m - .808675766*s]
}

var circle = [null]
for (let i=0; i<12; ++i) {
    circle[i+1]=lab(outer[i])
    circle[-i-1]=lab(inner[i])
}
var hues = itten.map(hex=>{const c=lab(hex);return Math.atan2(c[2],c[1])})

function tint(s,f,form,dt) {
    const key=f.length>=56?f[55]:0
    const base=circle[key]
    const drift=follow(s.drift||0,form[12]||0,dt,2.1)
    let L=.735, A, B
    if(base) {
        const h=Math.atan2(base[2],base[1])
        const adj=hues[(Math.abs(key)+9+(drift<0?-1:1))%12]
        const arc=Math.atan2(Math.sin(adj-h),Math.cos(adj-h))
        const turn=h+Math.abs(drift)*Math.max(-.09,Math.min(.09,.19*arc))
        const sat=Math.hypot(base[1],base[2])
        L=base[0];A=sat*Math.cos(turn);B=sat*Math.sin(turn)
    } else {
        // Restrained timbral fallback. No artist IDs, genre, level or wall clock.
        const u=.46*form[0]-.43*form[1]+.48*form[5]-.55*form[8]+.52*form[2]+.36*form[9]
        const angle=-1.38+1.94*Math.tanh(u)
        const chroma=.042+.071*unit(f[9]||0)
        A=chroma*Math.cos(angle)
        B=chroma*Math.sin(angle)
    }
    const tone=[]
    for(let i=0;i<6;i++) {
        const target=i%3===0?L:i%3===1?A:B
        tone.push(s.tone ? follow(s.tone[i],target,dt,i<3?.54:1.55):target)
    }
    return {tone,drift}
}

// Coordinates along the material. The front fold and the rear pool have
// independent centres and thicknesses. Neither is a cutout in the other.
function lobe(x,center,width) {
    const z=(x-center)/width
    return Math.exp(-z*z)
}
function shape(s,zoom,alone) {
    const f=s.form || new Array(26).fill(0)
    const [air,low,pace,range,pulse,hiss,change,tilt,focus,scatter,
           foot,held,light,rise,fill,rush,shift]=f
    const peak=.51+.105*low-.08*tilt+.046*rise+.048*light
    const lean=.34*tilt+.19*pace-.195*low+.08*rise
    const bend=.117*focus-.087*hiss+.066*rise+.065*held-.104*light
    const hook=.142*change+.097*scatter-.075*pulse+.044*shift
    const reach=unit(.46+.54*pace-.38*range-.31*low+.19*foot)
    const start=.337+.029*scatter
    const span=.495+.31*reach
    const open=unit(.28+.33*range+.18*pulse-.16*held-.13*light+.25*shift)
    const roll=unit(.29-.53*pace+.38*range+.25*held-.21*rush+.17*shift)
    const tone=s.tone || [.72,0,-.045,.72,0,-.045]
    const stereo=s.current?.[3] || 0
    const knots=[]
    for(let j=0;j<=24;j++) {
        const t=j/24
        const a=lobe(t,peak,.245+.045*range)
        const b=lobe(t,.23+.06*scatter,.173+.032*pulse)
        const d=lobe(t,.74+.04*pulse,.188+.041*hiss)
        const taper=16*t*t*(1-t)*(1-t)
        const x=start+span*t
        const front=.49+.309*Math.tanh(3.2*((t-.5)*lean+a*bend-b*hook+
                        d*(.128*air-.082*low-.076*rise)+.038*foot-.027*light))
        const pool=.5+.298*Math.tanh(3.38*((t-.48)*(.42*lean-.24*range+.24*light)
                   -.19*a*open+.13*b*(air-change)+d*(.105*low-.17*focus)-.054*held))
        const back=mix(front,pool,.19+.64*open)
        const radius=(.12+.071*scatter+.037*fill)*taper+.073*d+.08*b+.04*a
        const width=(.103+.051*low+.03*foot)*taper+(.084+.059*pulse)*a+.09*b+.05*d
        const u=(1+.3*alone)*(4*t*(1-t))
        knots.push([.655+(x-.655)*(1+.34*alone)-.16*alone,.5+(front-.5)*(1+.22*alone),
                    radius*u,width*u,.5+(back-.5)*(1+.22*alone),0])
    }
    return {knots,roll,peak,x:knots[12][0],y:knots[12][1],
            scaleY:zoom*(.8+.36*s.bass),length:735*(1+s.trail*.24),
            // The broad axes of the two flows. All coordinates in material space.
            stereo,lean,open,
            // A sustained low register, not the instantaneous opening detector.
            aperture:unit(.09+.65*foot+.16*shift+.14*rise+.1*fill),
            support:unit(.47+.39*held+.13*fill),
            swirl:Math.tanh(1.45*hook+1.05*rise-.62*held+.3*low+.45*tilt),
            sweep:Math.tanh((shift+.4*light-.67*range+.52*foot)*1.4),
            depth:tone[0],violet:tone[1],amber:tone[2],surface:tone[3],
            red:tone[4]+tilt*.007,gold:tone[5]+air*.007}
}

// OKLab to sRGB. Reduce chroma along the same ray before encoding.
function pigment(light,red,gold) {
    let lo=0, hi=1, best
    for(let i=0;i<9;i++) {
        const t=i===0?1:(lo+hi)*.5
        const a=t*red, b=t*gold
        const l=Math.pow(light+.39633778*a+.21580376*b,3)
        const m=Math.pow(light-.10556135*a-.06385417*b,3)
        const s=Math.pow(light-.08948418*a-1.29148555*b,3)
        const rgb=[4.076742*l-3.307712*m+.230970*s,
                  -1.268438*l+2.609757*m-.341319*s,
                  -.004196*l-.703419*m+1.707615*s]
        if(Math.max(...rgb)>1 || Math.min(...rgb)<0){hi=t;continue}
        lo=t;best=rgb
        if(i===0)break
    }
    if(best) {
        return best.map(v=>v<.0031308?v*12.92:1.055*Math.pow(v,1/2.4)-.055)
    }
    return [light,light,light]
}
function palette(g,dark) {
    const r=g.red,b=g.gold,x=g.violet,y=g.amber
    const l=g.surface-.72, deep=g.depth-.72
    return [pigment(.393+.29*deep-.025*dark,1.3*x+.72*y,1.27*y-.78*x-.025),
            pigment(.601+.34*deep+.055*dark,1.34*x+.19*y,1.31*y-.19*x),
            pigment(.776+.32*l-.016*dark,1.04*r-.65*b,1.04*b+.65*r+.038),
            pigment(.935-.076*dark,r*.29,b*.31+.008)]
}

// Projection only. Each ellipse comes from the covariance of actual world
// coordinates. The last tier is spatial density, never a similarity edge.
function geography(points,world,bins) {
    function cell(members) {
        if(members.length<2)return null
        let cx=0,cy=0,xx=0,xy=0,yy=0
        for(const n of members){cx+=n.x;cy+=n.y}
        cx/=members.length;cy/=members.length
        for(const n of members) {
            const x=n.x-cx,y=n.y-cy
            xx+=x*x;xy+=x*y;yy+=y*y
        }
        const angle=.5*Math.atan2(2*xy,xx-yy)
        const gap=Math.hypot(xx-yy,2*xy)
        const size=members.length
        const major=Math.sqrt(Math.max(0,(xx+yy+gap)/(2*size)))
        const minor=Math.sqrt(Math.max(0,(xx+yy-gap)/(2*size)))
        let curve=0
        const c=Math.cos(angle),s=Math.sin(angle)
        for(const n of members) {
            const x=n.x-cx,y=n.y-cy
            curve+=(c*x+s*y)**2*(c*y-s*x)
        }
        return {cx,cy,angle,major,minor,size,
                curve:Math.tanh(curve/(size*major*major*minor+.001))}
    }
    function clusters(groups) {
        return groups.map(g=>cell(g.members.map(k=>points[k]).filter(Boolean))).filter(Boolean)
    }
    return [clusters(world.areas),clusters(world.groups||[]),
            Object.keys(bins).map(k=>cell(bins[k])).filter(Boolean)]
}


// Adapted from the owner's Edge study. A quadratic lies in its control hull.
// Keep a minimum distance in the tangent direction of the turning plane.
// Work outwards from the focus so a fold never moves the playing anchor.
function separate(edge,band,step,angle) {
    const dx=Math.cos(angle), dy=Math.sin(angle)
    for(let sign of [-1,1]) {
        for(let i=12+sign;i>=0 && i<edge.length;i+=sign) {
            const a=edge[i-sign],b=edge[i]
            const room=sign*((b[0]-a[0])*dx+(b[1]-a[1])*dy)
            if(room<step) {
                const push=(step-room)*sign
                b[0]+=push*dx;b[1]+=push*dy
                band[i][0]+=push*dx;band[i][1]+=push*dy
            }
        }
    }
}

function bounds(front,back,w,h,dpr,old) {
    const b={x0:Infinity,x1:-Infinity,y0:Infinity,y1:-Infinity,valid:true}
    for(const line of [front,back])
        for(let i=5;i<=19;i++)point(b,line[i][0],line[i][1])
    return fit(b,w,h,dpr,8*h/768,old)
}
function point(b, x, y) {
    if (!isFinite(x) || !isFinite(y)) { b.valid = false; return }
    b.x0 = Math.min(b.x0, x); b.y0 = Math.min(b.y0, y)
    b.x1 = Math.max(b.x1, x); b.y1 = Math.max(b.y1, y)
}

function _grid(dpr) {
    // Keep an integer logical origin that also falls on a device pixel.
    for (var s = 1; s <= 64; ++s)
        if (Math.abs(s*dpr - Math.round(s*dpr)) < 1e-8) return s
    return 0
}

function _axis(lo, hi, size, grid, oldStart, oldWidth) {
    var unit = Math.ceil(32 / grid) * grid
    var reserve = Math.ceil(16 / grid) * grid
    var need = hi - lo
    // Keep the entire old allocation when possible. Never grow per subpixel.
    if (oldWidth > 0 && oldStart <= lo && hi <= oldStart + oldWidth)
        return [oldStart, oldWidth]
    var length = oldWidth >= need + grid ? oldWidth :
            Math.min(size, Math.ceil((need + 2*reserve + grid) / unit) * unit)
    var left = Math.max(0, Math.ceil((hi - length) / grid) * grid)
    var right = Math.floor(Math.min(lo, size - length) / grid) * grid
    if (left > right) {
        // At an odd viewport edge an aligned origin can require a few
        // extra pixels. Anchor the far edge and round the origin outward.
        var start = Math.max(0, Math.floor((size - length) / grid) * grid)
        return [start, size - start]
    }
    var center = Math.round(((lo + hi - length) * .5) / grid) * grid
    return [Math.max(left, Math.min(center, right)), length]
}

function _box(x, y, w, h, vw, vh, scale) {
    return { x: x, y: y, width: w, height: h,
             viewW: vw, viewH: vh, dpr: scale, empty: !w || !h }
}

// padding = maximum rendered extent beyond the path, including any stroke,
// miter, offset and glow. Add actual filled shapes and caps to b as well.
// Pass null for previous after settling on a new view to allow shrinking.
function fit(b, vw, vh, dpr, padding, previous) {
    var w = Math.ceil(vw), h = Math.ceil(vh)
    if (!(w > 0 && h > 0 && isFinite(w) && isFinite(h)))
        return _box(0, 0, 0, 0, 0, 0, dpr)
    var grid = (dpr > 0 && isFinite(dpr)) ? _grid(dpr) : 0
    if (!grid || !b || !b.valid || !(padding >= 0 && isFinite(padding)))
        return _box(0, 0, w, h, w, h, dpr)
    var margin = padding + 2/dpr
    var x0 = Math.max(0, Math.floor(b.x0 - margin))
    var x1 = Math.min(w, Math.ceil(b.x1 + margin))
    var y0 = Math.max(0, Math.floor(b.y0 - margin))
    var y1 = Math.min(h, Math.ceil(b.y1 + margin))
    if (x1 <= x0 || y1 <= y0) return _box(0, 0, 0, 0, w, h, dpr)
    var reuse = previous && !previous.empty && previous.viewW === w &&
                previous.viewH === h && previous.dpr === dpr
    if (reuse && previous.x <= x0 && previous.x + previous.width >= x1 &&
                 previous.y <= y0 && previous.y + previous.height >= y1)
        return previous
    // With a fractional outer dimension, Qt can resample one axis of the
    // full texture. Preserve its original extent and sampling on that axis.
    var xx = w % grid ? [0, w] : _axis(x0, x1, w, grid, reuse ? previous.x : 0, reuse ? previous.width : 0)
    var yy = h % grid ? [0, h] : _axis(y0, y1, h, grid, reuse ? previous.y : 0, reuse ? previous.height : 0)
    return _box(xx[0], yy[0], xx[1], yy[1], w, h, dpr)
}
