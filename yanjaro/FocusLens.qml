pragma ComponentBehavior: Bound
import QtQuick

// A display transform only. The reciprocal edge list, world coordinates and
// distances never depend on viewport geometry or the active page.
Item {
    id: lens
    required property var camera
    readonly property var center: camera.points[camera.lensKey]
    readonly property int capacity: width<450 || height<270 ? 2 : width<610 || height<380 ? 4 : 6
    readonly property int pages: Math.max(1,Math.ceil(camera.links.length/capacity))
    property int page: 0
    property bool context: true
    readonly property int offset: Math.min(page,pages-1)*capacity
    readonly property var frame: layout()
    property real dragX: 0
    property real dragY: 0
    property real startX: 0
    property real startY: 0
    readonly property real progress: unfold.running ? unfold.t : 1
    readonly property real dx: dragX+startX*(1-progress)
    readonly property real dy: dragY+startY*(1-progress)
    property real magnification: 1
    property real initial: .68
    readonly property real spread: magnification*(initial+(1-initial)*progress)
    function pan(x,y) {
        dragX=Math.min(width*.35,Math.max(-width*.35,x))
        dragY=Math.min(height*.35,Math.max(-height*.35,y))
    }
    onMagnificationChanged: camera.redraw()
    readonly property real midY: height*.5-Math.min(18,height*.045)

    function enter(x,y,diameter=0) {
        unfold.stop()
        magnification=1
        dragX=dragY=0
        initial=diameter ? Math.max(.18,Math.min(1,diameter/Math.max(1,frame[center.id]?.d || 0))) : .68
        startX=Math.max(-width/2,Math.min(width/2,x-width/2))
        startY=Math.max(-midY,Math.min(height-midY,y-midY))
        if(Theme.motion && camera.visible)unfold.start()
    }
    NumberAnimation {
        id: unfold
        property real t: 1
        target: unfold; property: "t"; from: 0; to: 1
        duration: 330; easing.type: Easing.InOutCubic
    }
    Connections {
        target: Theme
        function onMotionChanged() { if(!Theme.motion)unfold.complete() }
    }
    onProgressChanged: camera.redraw()
    onDragXChanged: camera.redraw()
    onDragYChanged: camera.redraw()
    onCapacityChanged: { magnification=1; page=0; dragX=dragY=0 }
    onFrameChanged: camera.redraw()

    function layout() {
        if(!center)return {}
        const seats={}, keys=camera.neighbors, count=keys.length, turn=2*Math.PI
        const base=Math.min(122,height*.236,width*.20)
        seats[center.id]={x:0,y:0,d:base}
        // Preserve the cyclic order of the original bearings. Assign distinct
        // slots with the least angular displacement, even for coincident bearings.
        let ordered=[]
        for(let i=0;i<count;i++) {
            let n=camera.points[keys[i]]
            if(n)ordered.push({id:n.id,rank:i+offset,a:Math.atan2(n.y-center.y,n.x-center.x)})
        }
        ordered.sort((u,v)=>u.a-v.a)
        let phase=count===4 ? Math.PI/4 : 0
        let shift=0,best=-Infinity
        for(let i=0;i<count;i++) {
            let score=0
            for(let j=0;j<ordered.length;j++)score+=Math.cos(ordered[j].a-phase-(i+j)*turn/count)
            if(score>best){best=score;shift=i}
        }
        for(let i=0;i<ordered.length;i++) {
            let node=ordered[i],theta=phase+(i+shift)*turn/count
            let rx=Math.min(width*.35,372),ry=Math.min(height*(count===4?.38:.335),270)
            if(count===1)theta=Math.cos(ordered[0].a)<0 ? Math.PI : 0
            let r=.94+.015*node.rank
            seats[node.id]={x:r*rx*Math.cos(theta),y:r*ry*Math.sin(theta),
                            d:base*(.73-.022*node.rank)}
        }
        return seats
    }

    // Compress peripheral landmarks by their bearing and projected radius.
    // These are non-interactive group locations, not additional recommendations.
    readonly property var landmarks: {
        if(!visible || !context || !center)return []
        const list=[], unit=camera.fitScale
        const groups=camera.world.groups || camera.anchorsList.filter(n=>n.groupSize>1)
        for(let n of groups.slice(0,320)) {
            if(n.id===center.id || camera.links.includes(n.id))continue
            let x=(n.x-center.x)*unit/width,y=(n.y-center.y)*unit/height,d=Math.hypot(x,y)
            if(!d)continue
            let r=.20+.38*(4*d)/(1+4*d)
            list.push({x:x*r*width/d,y:y*r*height/d,
                       ink:n.color || n.tint || Theme.secondary,
                       size:Math.min(5,1.7+Math.sqrt(n.groupSize || n.members.length)*.52)})
        }
        return list
    }
    // Offer a few exits in the actual direction of region anchors. Never place
    // them on a record, a caption or either corner control.
    function exits() {
        if(!visible || !context || !center || width<620 || height<375 ||
           progress<1 || camera.scrolling || camera.drawing)return []
        const blocked=[], result=[]
        for(let key in frame) {
            let p=frame[key]
            blocked.push({x:width/2+dx+p.x*spread,y:midY+dy+p.y*spread,
                          w:Math.max(p.d*spread/2+18,84),h:p.d*spread/2+60})
        }
        for(let a of camera.world.areas || []) {
            if(a.id===camera.location?.id)continue
            let dx=(a.x-center.x)/width,dy=(a.y-center.y)/height
            let d=Math.max(Math.abs(dx),Math.abs(dy))
            if(!d)continue
            let x=width/2+(width/2-82)*dx/d,y=height/2+(height/2-24)*dy/d
            if(y>height-112 && (x<208 || x>width-184))continue
            if(blocked.some(p=>Math.abs(p.x-x)<p.w+76 && Math.abs(p.y-y)<p.h+17))continue
            result.push({area:a,x:x,y:y})
            blocked.push({x:x,y:y,w:78,h:21})
            if(result.length===3)break
        }
        return result
    }
    onLandmarksChanged: field.requestPaint()
    Canvas {
        id: field
        visible: lens.context
        anchors.fill: parent
        opacity: .8*lens.progress
        transform: Translate { x: lens.dx; y: lens.dy }
        onVisibleChanged: if(visible)requestPaint()
        onPaint: {
            let c=getContext("2d")
            c.clearRect(0,0,width,height)
            for(let p of lens.landmarks) {
                let x=width/2+p.x,y=lens.midY+p.y
                let r=p.size*18
                let bloom=c.createRadialGradient(x,y,0,x,y,r)
                bloom.addColorStop(0,Qt.alpha(p.ink,.17))
                bloom.addColorStop(1,Qt.alpha(p.ink,0))
                c.fillStyle=bloom
                c.fillRect(x-r,y-r,2*r,2*r)
                c.beginPath();c.arc(x,y,p.size,0,Math.PI*2)
                c.fillStyle=Qt.alpha(p.ink,.77);c.fill()
            }
        }
    }
}
