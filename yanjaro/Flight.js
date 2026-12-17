.pragma library

// Movement.js from the owner's R08.9 study. The extra basis preserves velocity
// on interruption and contributes zero position and velocity at arrival.
function clamp(x) { return Math.min(1,Math.max(0,x)) }

function travel(a,b,velocity,t,duration,h) {
    const p=t*t*(3-2*t)
    const speed=6*t*(1-t)/duration
    const lift=Math.min(.10*Math.abs(b[0]-a[0]),.054*h,Math.max(0,Math.min(a[1],b[1])-120))
    const pose=[],v=[]
    for(let i=0;i<a.length;i++) {
        const d=b[i]-a[i], arc=i===1 ? lift : 0
        pose.push(a[i]+d*p-4*p*(1-p)*arc+velocity[i]*duration*t*Math.pow(1-t,5))
        v.push((d-4*(1-2*p)*arc)*speed+velocity[i]*(1-6*t)*Math.pow(1-t,4))
    }
    return [pose,v]
}
