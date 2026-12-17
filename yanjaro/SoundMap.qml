pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Stream.js" as Stream

Item {
    id: map
    required property var courier
    signal showRegions()
    signal similarRequest()
    signal showInspector()
    signal showSounds()
    signal list()
    readonly property bool inFrame: !!target && bearing.goalX>=28 && bearing.goalX<=width-49 &&
                                    bearing.goalY>=28 && bearing.goalY<=frameHeight-28
    readonly property real scaleRatio: span/Math.max(.001,fitScale)
    readonly property alias viewportItem: viewport
    required property var nodes
    required property var route
    // Resolve each song once per route, then project once per camera change.
    readonly property var routeNodes: route.map(r=>points[r.id]).filter(Boolean)
    readonly property var routePins: (now ? [now,...routeNodes] : routeNodes).map(n=>({x:px(n),y:py(n)}))
    property var alternate: []
    onAlternateChanged: if(visible)marks.requestPaint()
    property int inspected: -1
    property real frameHeight: height
    property real transportInset: 0
    onFrameHeightChanged: if(framedPath)refit()
    readonly property int pathCenter: inspected>=0 ? inspected : Math.max(0,past.length-1)
    readonly property int reach: route.length<=12 ? 12 : 2+Math.round(3*groupMix+6*songMix)
    onPathCenterChanged: marks.requestPaint()
    onReachChanged: marks.requestPaint()
    required property var selected
    required property string current
    required property var stops
    required property var past
    required property var links
    readonly property var neighbors: localView ? links.slice(lens.offset,lens.offset+lens.capacity) : links
    readonly property bool withContext: localView && lens.context
    required property var selection
    required property bool canDraw
    required property bool playing
    required property bool previewArea
    signal pick(var node)
    signal play(string key)
    signal toggle(var node)
    signal sketch(var keys)
    signal selectedByUser(var node)
    signal context(var node, real x, real y)
    signal clearSelection()
    required property var world
    required property int filterMask
    property var zone: null
    property var trail: []
    property string lensKey: ""
    property string centerKey: ""
    readonly property string hoveredZone: gesture.zoneKey
    readonly property bool spatial: !!world.areas?.length
    readonly property bool localView: !!lensKey && !!points[lensKey]
    readonly property var district: {
        let regions={}
        for(let z of world.areas || [])for(let k of z.members)regions[k]=z
        return regions
    }
    readonly property var location: zone || district[localView?lensKey:centerKey]
    readonly property string level: localView ? "Фокус" : distant ? "Мир" : overview ? "Область" : "На карте"
    property real span: 90
    property real cx: 0
    property real cy: 0
    property var visibleNodes: []
    property bool grouped: false
    property bool showingExamples: false
    property var points: ({})
    property var bins: ({})
    property var anchorsList: []
    property var bounds: [0,0,0,0]
    property bool automatic: true
    property bool browsing: true
    property bool drawing: false
    property bool tracking: false
    property bool located: false
    readonly property var now: points[current]
    readonly property string focusKey: localView ? lensKey : (tracking || located) && now ? current : selected.id || ""
    // Zoom controls detail continuously. Only picking and label priority need a discrete decision.
    readonly property real areaScale: spatial ? fitScale*1.72 : 15
    readonly property real areaMix: 1-blend(span/areaScale,.72,1.28)
    readonly property real songMix: spatial ? blend(scaleRatio,1.9,3.8) : blend(span,32,63)
    property bool populated: false
    property int capacity: 0
    // Changing a numeric Repeater model recreates all the covers, even for
    // 31 -> 32. Grow by insertion so the displayed objects keep their images.
    ListModel { id: markerPool }
    onCapacityChanged: {
        if(markerPool.count>capacity)markerPool.remove(capacity,markerPool.count-capacity)
        while(markerPool.count<capacity)markerPool.append({slot:markerPool.count})
    }
    onVisibleNodesChanged: {
        capacity=Math.max(capacity,visibleNodes.length)
        marks.requestPaint()
    }
    readonly property real groupMix: (1-areaMix)*(1-songMix)
    property bool showAreas: true
    property bool showGroups: true
    readonly property bool distant: !localView && showAreas
    function blend(x,a,b) {
        let v=Math.max(0,Math.min(1,(x-a)/(b-a)))
        return v*v*(3-2*v)
    }
    function priorities() {
        populated=songMix>(populated?.13:.26)
        showAreas=span < areaScale*(showAreas?1.06:.94)
        showGroups=spatial ? scaleRatio<(showGroups?2.95:2.70) : span < (showGroups?48:44)
    }
    onAreaScaleChanged: priorities()
    readonly property bool detailed: localView || (spatial ? scaleRatio>4 : span >= 110)
    readonly property bool compact: width < 710
    readonly property string hovered: gesture.hoverKey
    // During a gesture keep the cover geometry live, defer broad text layout.
    readonly property var captioned: captions()
    property var stroke: []
    property var coreBox: bounds
    property int outside: 0
    property int condensed: 0
    readonly property var basins: spatial ? Stream.geography(points,world,bins) : []
    function inside() {
        return region(cx,cy,width/2/span,frameHeight/2/span)
    }
    function fitFor(box) {
        const dx=box[2]-box[0], dy=box[3]-box[1]
        if(!dx && !dy)return 1
        // Centred camera. Reserve the toolbar and half a large cover on each axis.
        return Math.max(.001,Math.min(dx>0 ? (width-160)/dx : Infinity,
                                      dy>0 ? (frameHeight-144)/dy : Infinity))
    }
    readonly property real fitScale: fitFor(bounds)
    readonly property real coreScale: fitFor(coreBox)
    function fitCore() {
        remember();releaseCamera()
        zone=null;automatic=false;lensKey=""
        fly((coreBox[0]+coreBox[2])/2,(coreBox[1]+coreBox[3])/2,coreScale,310)
    }
    // Screen occupancy only. Never used by Echo, neighbours or Passage.
    function underneath(key) {
        const n=points[key]
        if(!n || localView || !spatial)return []
        const r=(diameter(true,key)/2+diameter(false)/2+4)/span
        return region(n.x,n.y,r,r).filter(p=>p.id!==key && matches(p) &&
            Math.hypot(n.x-p.x,n.y-p.y)<r && !visibleNodes.includes(p))
    }
    readonly property bool manualInput: scroll.running || gesture.dragMode && gesture.pressed
    readonly property Item target: now && (!localView || lens.frame[current]) ? bearing : null
    readonly property Item landing: !target || inFrame ? target : guide
    readonly property bool overview: !localView && showGroups
    readonly property real originX: width*.5-cx*span
    readonly property real originY: frameHeight*.5-cy*span
    clip: true
    activeFocusOnTab: true
    Accessible.name: "Музыкальная карта. Стрелки перемещают, плюс и минус меняют масштаб. Enter играет выбранный трек. Меню открывает действия."
    Keys.onPressed: event => {
        if(event.key===Qt.Key_Return && selected.id) play(selected.id)
        else if(event.key===Qt.Key_Plus || event.key===Qt.Key_Equal) zoom(1.35,width/2,viewport.height/2)
        else if(event.key===Qt.Key_Minus) zoom(.74,width/2,viewport.height/2)
        else if(event.key===Qt.Key_Home) { remember(); fit() }
        else if(event.key===Qt.Key_Backspace) goBack()
        else if(event.key===Qt.Key_Escape) cancelGesture()
        else if(event.key===Qt.Key_Menu && selected.id) context(selected,px(selected),py(selected)+viewport.y)
        else if([Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down].includes(event.key)) {
            releaseCamera(); automatic=false
            let dx=event.key===Qt.Key_Left ? -90 : event.key===Qt.Key_Right ? 90 : 0
            let dy=event.key===Qt.Key_Up ? -90 : event.key===Qt.Key_Down ? 90 : 0
            if(localView)lens.pan(lens.dragX-dx,lens.dragY-dy)
            else fly(cx+dx/span,cy+dy/span,span,145)
        } else return
        event.accepted=true
    }
    NumberAnimation {
        id: zoomMotion
        property real t: 1
        property real ax
        property real ay
        property real before
        property real bx
        property real by
        property real after
        target: zoomMotion; property: "t"; from: 0; to: 1
        easing.type: Easing.InOutSine
        onTChanged: {
            // Interpolate projected offsets. Interpolating world positions directly
            // sends a distant target out of view during a large change of scale.
            let z=before*(1-t)+after*t
            if (z<=0) return
            map.cx=t===1 ? bx : (ax*before*(1-t)+bx*after*t)/z
            map.cy=t===1 ? by : (ay*before*(1-t)+by*after*t)/z
            map.span=z
        }
        onFinished: map.redraw()
    }
    function fly(x,y,z,ms) {
        scroll.stop()
        zoomMotion.stop()
        gesture.hoverKey=""
        if (!Theme.motion || !visible || !ms) {
            cx=x; cy=y; span=z
            return
        }
        zoomMotion.ax=cx; zoomMotion.ay=cy; zoomMotion.before=span
        zoomMotion.bx=x; zoomMotion.by=y; zoomMotion.after=z
        zoomMotion.duration=ms
        zoomMotion.start()
    }
    property var rhythms: ({})
    function matches(n) {
        let bands=filterMask & 16383
        return !filterMask || ((n?.bands & bands)===bands && (!(filterMask & 16384) || !!rhythms[n?.id]))
    }
    function matchCount(z) {
        if(!filterMask)return z.members.length
        let count=0
        for(let k of z.members)if(matches(points[k]))count++
        return count
    }
    function remember() {
        let state={x:cx,y:cy,z:span,fit:automatic,browsing:browsing,local:lensKey,page:lens.page,context:lens.context,magnification:lens.magnification,dx:lens.dragX,dy:lens.dragY,area:zone,focus:selected.id}
        let prev=trail[trail.length-1]
        if(prev && prev.x===cx && prev.y===cy && prev.z===span && prev.local===lensKey &&
           prev.area===zone && prev.browsing===browsing && prev.magnification===lens.magnification && prev.page===lens.page && prev.dx===lens.dragX && prev.dy===lens.dragY && prev.focus===selected.id)return
        trail=[...trail.slice(-19),state]
    }
    function goBack() {
        if(!trail.length) return
        let state=trail[trail.length-1]
        trail=trail.slice(0,-1)
        releaseCamera()
        if(points[state.focus])pick(points[state.focus])
        if(state.fit)fit()
        else {
            automatic=false
            lensKey=state.local; lens.page=state.page; lens.context=state.context
            lens.magnification=state.magnification
            lens.dragX=state.dx; lens.dragY=state.dy
            fly(state.x,state.y,state.z,220)
        }
        zone=state.area; browsing=state.browsing
    }
    function enterArea(z) {
        remember(); releaseCamera(); automatic=false
        lensKey=""; zone=z
        if(z.parent!==undefined) {
            let n=points[z.id]
            if(n){ pick(n); moveTo(n) }
        } else fly(z.x,z.y,Math.max(span*1.15,fitScale*2.26),290)
    }
    function openLens(n) {
        let x=px(n),y=py(n),d=diameter(true,n.id)
        scroll.stop()
        // Changing lensKey adjusts the timeline inset synchronously. A still
        // active overview or route fit would clear the new center mid-binding.
        automatic=false
        framedPath=""
        lens.page=0
        lensKey=n.measured ? n.id : ""
        if(localView)lens.enter(x===-9999?width/2:x,y===-9999?viewport.height/2:y,d)
        zone=null
        moveTo(n)
    }
    function around(n) {
        if(!n)return
        remember();releaseCamera()
        pick(n)
        openLens(n)
    }
    function px(n) {
        if(!localView)return originX+n.x*span
        let pos=lens.frame[n.id]
        return pos ? width/2+lens.dx+pos.x*lens.spread : -9999
    }
    function py(n) {
        if(!localView)return originY+n.y*span
        let pos=lens.frame[n.id]
        return pos ? lens.midY+lens.dy+pos.y*lens.spread : -9999
    }
    function releaseCamera() {
        scroll.stop()
        framedPath=""
        tracking=false
        located=false
    }
    function focusNode(n) {
        if (!n) return
        remember(); releaseCamera()
        zone=null; lensKey=""
        moveTo(n)
    }
    function moveTo(n) {
        if (!n) return
        framedPath=""
        browsing=false; automatic=false
        fly(n.x,n.y,Math.max(146,fitScale*3.5),localView ? 248 : located ? 350 : 285)
    }
    function locate() {
        if (visible && now) {
            zone=null; located=true
            if(spatial || localView)openLens(now)
            else moveTo(now)
        }
    }
    function cancelGesture() {
        if(drawing || gesture.sketching) {
            drawing=false;stroke=[];gesture.sketching=false;gesture.dragMode=true
        } else if (zone) zone=null
        else if (previewArea) clearSelection()
        else if (localView) focusNode(points[lensKey])
        else tracking=false
    }
    property string framedPath: ""
    function refit() {
        if(framedPath && framedPath===pathKey && visible)fitRoute(true)
    }
    function fitRoute(resize=false) {
        if (tracking || !visible || width<=114 || frameHeight<=96) return
        located=false
        let rows=routeNodes
        if(rows.length<2) return
        let x=rows.map(n=>n.x), y=rows.map(n=>n.y)
        let a=Math.min(...x),b=Math.min(...y),c=Math.max(...x),d=Math.max(...y)
        if(!resize)remember()
        browsing=false; automatic=false;zone=null;lensKey="";framedPath=pathKey
        fly((a+c)*.5,(b+d)*.5,Math.min(155,(width-114)/(c-a+1.5),(frameHeight-96)/(d-b+1.5)),resize?0:235)
    }
    function fit(preserve=false) {
        releaseCamera(); lensKey=""
        if(!preserve){zone=null; browsing=true}
        let [a,b,c,d]=bounds
        fly((a+c)*.5,(b+d)*.5,fitScale,automatic ? 0 : 280)
        automatic=true
        gesture.hoverKey=""
        redraw()
    }
    // Retarget one clock. Integrate in log scale so a notch means the same
    // fraction at either end. Every frame keeps the world point under the cursor.
    FrameAnimation {
        id: scroll
        property real goal
        property real limit: 0
        property real x
        property real y
        function step(fraction) {
            let z=map.localView ? lens.magnification : map.span
            let last=Math.abs(Math.log(goal/z))<.001 || fraction===1
            const delta=Math.log(goal/z)*fraction
            let next=last ? goal : z*Math.exp(Math.min(limit,Math.max(-limit,delta)))
            if(map.localView) {
                let ratio=next/z
                lens.pan(lens.dragX*ratio+(x-map.width/2)*(1-ratio),
                         lens.dragY*ratio+(y-lens.midY)*(1-ratio))
                lens.magnification=next
            } else {
                // Equivalent to mixing screen offsets by (next-z)/(goal-z).
                // Never interpolate world centres using the log-time fraction.
                map.cx+=(x-map.width/2)*(1/z-1/next)
                map.cy+=(y-map.frameHeight/2)*(1/z-1/next)
                map.span=next
            }
            if(last)stop()
        }
        onTriggered: {
            const dt=Math.max(.001,Math.min(frameTime,1/30))
            limit=3.3*dt
            step(1-Math.exp(-16.4*dt))
        }
        onRunningChanged: if(!running)map.redraw()
    }
    readonly property bool scrolling: scroll.running
    function zoom(factor,x,y) {
        if(factor===1 || !(factor>0) || !isFinite(x+y+factor))return
        let z=localView ? lens.magnification : span
        let pending=scroll.running ? scroll.goal : z
        if((pending-z)*(factor-1)<0)pending=z
        let next=Math.max(localView?.74:fitScale,Math.min(localView?1.58:Math.max(260,fitScale*8),pending*factor))
        // At the limit discard unconsumed wheel travel. Only Overview recenters.
        if(next===z) { scroll.stop();tracking=false;return }
        if(!wheelIdle.running)remember()
        wheelIdle.restart()
        if(localView)zoomMotion.complete()
        else zoomMotion.stop()
        framedPath=""; tracking=false; located=false; automatic=false
        gesture.hoverKey=""; gesture.zoneKey=""
        scroll.x=x; scroll.y=y; scroll.goal=next
        if(!Theme.motion)scroll.step(1)
        else if(!scroll.running)scroll.start()
    }
    Timer { id: wheelIdle; interval: 350 }
    onLensKeyChanged: { gesture.hoverKey=""; redraw() }
    onFilterMaskChanged: redraw()
    function redraw() {
        if (!visible) return
        if (!update.running) update.start()
        if (marks.visible) marks.requestPaint()
    }
    // Populate off-screen alongside each JSON page, then publish atomically.
    function emptyIndex() {
        return {points:{},bins:{},anchors:[],box:[Infinity,Infinity,-Infinity,-Infinity]}
    }
    function indexPage(cache,batch) {
        const m=cache.points, buckets=cache.bins, main=cache.anchors, box=cache.box
        for(let n of batch) {
            box[0]=Math.min(box[0],n.x); box[1]=Math.min(box[1],n.y)
            box[2]=Math.max(box[2],n.x); box[3]=Math.max(box[3],n.y)
            m[n.id]=n
            let cell=Math.floor(n.x/5)+":"+Math.floor(n.y/5)
            if(!buckets[cell]) buckets[cell]=[]
            buckets[cell].push(n)
            if (n.groupSize) main.push(n)
        }
    }
    function publishIndex(cache) {
        let initial=automatic || !Object.keys(points).length
        zone=null; trail=[]
        if(!cache.points[lensKey])lensKey=""
        visibleNodes=[]; points=cache.points; bins=cache.bins
        anchorsList=cache.anchors.sort((u,v)=>v.groupSize-u.groupSize)
        bounds=nodes.length ? cache.box : [0,0,0,0]
        coreBox=bounds
        if(nodes.length>=24 && spatial) {
            // Optional inner deciles. Never used on entry or while navigating.
            const x=nodes.map(n=>n.x).sort((a,b)=>a-b), y=nodes.map(n=>n.y).sort((a,b)=>a-b)
            const a=Math.floor(x.length*.1),b=x.length-1-a
            if(x[b]>x[a] && y[b]>y[a])coreBox=[x[a],y[a],x[b],y[b]]
        }
        if(tracking && now) locate()
        else if(initial) fit()
        else redraw()
        sky.requestPaint()
    }
    function region(x,y,rx,ry) {
        let out=[]
        if(rx*ry>10000){
            for(const p of nodes)if(Math.abs(p.x-x)<rx && Math.abs(p.y-y)<ry)out.push(p)
            return out
        }
        for(let a=Math.floor((x-rx)/5);a<=Math.floor((x+rx)/5);a++)
            for(let b=Math.floor((y-ry)/5);b<=Math.floor((y+ry)/5);b++) {
                let items=bins[a+":"+b]
                if (items) for(let n of items)
                    if(Math.abs(n.x-x)<rx && Math.abs(n.y-y)<ry) out.push(n)
            }
        return out
    }
    function zoneAt(x,y) {
        if(!spatial || localView || !overview)return null
        if (distant) return areas.hit(x,y)
        return land.opacity >= .25 ? land.hit(x,y) : null
    }
    function hit(x,y) {
        if(target && Math.hypot(x-bearing.goalX,y-bearing.goalY)<=bearing.width/2+2)return now
        if(spatial || overview || localView) {
            for(let i=0;i<covers.count;i++) {
                let item=covers.itemAt(i) as Marker
                if(item?.visible && item.opacity>=.35 && item.containsMarker(x,y)) return item.song
            }
            if(localView || (spatial && !drawing && !gesture.sketching))return null
            for(let n of [now,selected])
                if(n?.id && Math.hypot(x-px(n),y-py(n))<12) return n
        }
        let best=null, nearest=overview ? Math.max(9/span,.43) : (diameter(true)/2+4)/span
        let a=(x-originX)/span,b=(y-originY)/span
        for(let n of region(a,b,nearest,nearest)) {
            if (distant && !n.groupSize && !route.some(r=>r.id===n.id) &&
                !selection.includes(n.id) && !stops.includes(n.id)) continue
            let d=Math.hypot(n.x-a,n.y-b)
            if(!overview && d*span>diameter(n.id===current || n.id===selected.id)/2+5)continue
            if(d<nearest){ nearest=d;best=n }
        }
        return best
    }
    function diameter(active,key) {
        if (localView) return (lens.frame[key]?.d || 0)*lens.spread
        let d=Math.max(active?44:32, Math.min(active?88:68,span*(active?.77:.62)))
        return (active?49:38)*(1-songMix)-9*areaMix+d*songMix
    }
    function overInset(x,y,w,h) {
        function overlaps(item) {
            return item.visible && x<item.x+item.width+4 && x+w>item.x-4 &&
                   y<item.y+item.height+4 && y+h>item.y-4
        }
        return overlaps(localList) || overlaps(inset) || overlaps(allPoints) || overlaps(mainArea)
    }
    function captions() {
        // Prevent labels from obscuring a target. Priority labels can also move above or beside their node.
        let result={}
        if(overview || manualInput || zoomMotion.running || (localView && lens.progress<1) || !visibleNodes.length) return result
        const occupied=[{x:commands.width*.5,y:20,w:commands.width*.5+12,h:26},
                        {x:width-24,y:frameHeight*.5,w:32,h:bar.height*.5+22}], names=localView ? [lensKey,...neighbors] : [selected.id,current,hovered,...neighbors]
        if(pager.visible)occupied.push({x:pager.x+pager.width/2,y:pager.y+pager.height/2,w:pager.width/2+4,h:pager.height/2+4})
        const h=detailed?41:21, w=localView ? Math.max(82,Math.min(154,width*.185)) : detailed?138:114
        for(let n of visibleNodes) {
            let r=diameter(n.id===current || n.id===selected.id,n.id)/2
            occupied.push({x:px(n),y:py(n),w:r+6,h:r+7})
        }
        let count=0
        for(let key of (detailed || (spatial && songMix>.5)) ? names.concat(visibleNodes.map(n=>n.id)) : names) {
            let n=points[key]
            if(!key || !n || result[key])continue
            let x=px(n),y=py(n),r=diameter(key===current || key===selected.id,key)/2+12
            if (x<0 || y<0 || x>width || y>frameHeight)continue
            let slots=[[0,r+h/2]]
            if(names.includes(key) || spatial)slots.push([0,-r-h/2],[-r-w/2,0],[r+w/2,0])
            for(let [dx,dy] of slots) {
                let u=x+dx,v=y+dy
                if(u<w/2 || v<h/2 || u>width-w/2 || v>frameHeight-h/2)continue
                if(overInset(u-w/2,v-h/2,w,h))continue
                if(occupied.some(b=>Math.abs(b.x-u)<b.w+w/2 && Math.abs(b.y-v)<b.h+h/2))continue
                occupied.push({x:u,y:v,w:w/2+3,h:h/2+3})
                result[key]={x:dx-w/2,y:dy-h/2,width:w}
                count++
                break
            }
            if(count>=(detailed?18:8)) break
        }
        return result
    }
    onVisibleChanged: {
        if (visible) { if(tracking) locate(); else if(automatic) fit(true); else refit(); redraw(); sky.requestPaint() }
        else { scroll.stop(); zoomMotion.complete(); drawing=false; stroke=[]; gesture.hoverKey=""; update.stop() }
    }
    onManualInputChanged: if(!manualInput)redraw()
    onFitScaleChanged: {
        // Closing the lens restores the timeline on the next layout pass.
        // Retarget the flight instead of snapping to its newly measured end.
        if(automatic && zoomMotion.running) zoomMotion.after=fitScale
        else if(automatic) fit(true)
        else redraw()
        sky.requestPaint()
    }
    onSpanChanged: { priorities();redraw() }
    onOriginXChanged: redraw()
    onOriginYChanged: redraw()
    property string pathKey: route.map(r=>r.id).join(",")
    onPathKeyChanged: { if(pathKey && framedPath!==pathKey)framedPath=""; redraw() }
    onPastChanged: redraw()
    onSelectedChanged: redraw()

    onStopsChanged: redraw()
    onSelectionChanged: redraw()
    onCurrentChanged: {
        located=false
        if(visible && tracking) Qt.callLater(followLatest)
        redraw()
    }
    function followLatest() { if (tracking) locate() }
    onFocusKeyChanged: redraw()
    onDrawingChanged: if(drawing) releaseCamera()
    onNeighborsChanged: redraw()
    onStrokeChanged: marks.requestPaint()
    onCanDrawChanged: if(!canDraw) drawing=false
    Connections {
        target: Theme
        enabled: map.visible
        function onMotionChanged() { if (!Theme.motion) { zoomMotion.complete(); if(scroll.running)scroll.step(1) } }
        function onSceneChanged() { sky.requestPaint(); map.redraw() }
        function onDayChanged() { sky.requestPaint(); marks.requestPaint() }
        function onFractionChanged() { if (Theme.fraction===1) { sky.requestPaint(); map.redraw() } }
    }
    Timer {
        id: update; interval: 42
        onTriggered: {
            if (!map.visible) return
            if (zoomMotion.running && map.grouped===map.overview && map.visibleNodes.length && !map.localView) { restart();return }
            // Keep the prepared layer attached to its world coordinates while
            // the wheel is moving. Refill a sparse viewport or a new LOD now.
            if(map.manualInput && map.spatial && !map.localView &&
                    map.showingExamples===!map.populated && map.visibleNodes.length) {
                let inside=0
                for(const n of map.visibleNodes) {
                    const x=map.px(n), y=map.py(n)
                    if(x>0 && x<map.width && y>0 && y<viewport.height && ++inside>=6)return
                }
            }
            let next=[]
            if (map.localView) map.centerKey=map.lensKey
            else if (!map.automatic && map.spatial) {
                let closest=null,dist=Infinity
                for(let n of map.region(map.cx,map.cy,8,8)){
                    let d=(n.x-map.cx)**2+(n.y-map.cy)**2
                    if(d<dist){dist=d;closest=n}
                }
                map.centerKey=closest?.id || ""
            } else map.centerKey=""
            if (map.localView) {
                next=[map.points[map.lensKey],...map.neighbors.map(k=>map.points[k])].filter(Boolean)
            } else if (map.spatial && !map.populated) {
                // Sampling order is stable. A thumbnail is never displaced from its point.
                const ids=new Set([map.current, map.selected.id,...map.selection,...map.stops,
                                   ...map.route.slice(map.pathCenter,map.pathCenter+4).map(n=>n.id)])
                for (const z of [...map.world.areas,...map.world.groups])
                    for (const k of z.reps || [])ids.add(k)
                // Keep the existing samples when the wheel starts. A full query
                // is deferred, but switching to representatives alone emptied the view.
                if(map.manualInput) {
                    for(const n of map.visibleNodes)ids.add(n.id)
                    for(const n of map.anchorsList.slice(0,96))ids.add(n.id)
                } else {
                    for(const n of map.region(map.cx,map.cy,map.width/2/map.span,map.frameHeight/2/map.span))
                        ids.add(n.id)
                }
                const captions=[]
                for(const layer of [areas,land]) {
                    if((layer.far ? map.areaMix : land.opacity)<.25)continue
                    for(const p of layer.places)
                        captions.push([p.x-23,p.y-22,p.x+layer.pinWidth+23,p.y+layer.pinHeight+22])
                }
                const dots=[]
                const count=Math.max(14,Math.min(48,Math.floor(map.width*map.frameHeight/22000)))
                for(const key of ids){
                    const n=map.points[key]
                    if(!n || (!map.matches(n) && key!==map.current && key!==map.selected.id))continue
                    const x=map.px(n),y=map.py(n)
                    if(x<0 || x>map.width || y<0 || y>viewport.height)continue
                    if(key!==map.current && map.now && Math.hypot(map.px(map.now)-x,map.py(map.now)-y)<(bearing.width+map.diameter(false))/2+8)continue
                    if(key!==map.current && key!==map.selected.id) {
                        if(map.overInset(x-24,y-24,48,48) || (x<commands.width+36 && y<70) || x>map.width-72)continue
                        if(captions.some(p=>x>=p[0] && y>=p[1] && x<p[2] && y<p[3]))continue
                        if(dots.some(p=>(p[0]-x)**2+(p[1]-y)**2<p[2]))continue
                    }
                    dots.push([x,y,(key===map.current?80:60)**2])
                    next.push(n)
                    if(next.length>=count)break
                }
            } else if (map.spatial || !map.overview) {
                next=map.region(map.cx,map.cy,map.width/2/map.span+1,(viewport.height-map.frameHeight/2)/map.span+1)
                // Bound both delegate churn and overlap. Never silently hit a
                // culled cover. Include the current song and chosen targets first.
                if (map.spatial) {
                    const important=new Set([map.current,map.selected.id,map.hovered,...map.selection,...map.stops])
                    let occupied=[],rest=[]
                    const d=map.diameter(false), r=d/2+4, pad=d/map.span
                    const prev=new Set(map.visibleNodes.map(n=>n.id))
                    for(let n of next) {
                        if(map.now && ![map.current,map.selected.id].includes(n.id) && Math.hypot(n.x-map.now.x,n.y-map.now.y)<(bearing.width+map.diameter(false)+10)/(map.span*2))continue
                        if(important.has(n.id))occupied.push(n)
                        else rest.push(n)
                    }
                    // Give each occupied part of the window a turn before filling
                    // dense areas. Stable world cells only decide what is drawn.
                    const step=Math.pow(2,Math.round(Math.log2(Math.max(map.width/7,map.frameHeight/4)/map.span)))
                    const cells=new Set()
                    const weighted=[]
                    for(let n of rest) {
                        const x=map.px(n), y=map.py(n)
                        if(x<r || y<r || x>map.width-72 || y>viewport.height-r ||
                            map.overInset(x-r,y-r,2*r,2*r) || (x<commands.width+36 && y<70))continue
                        const a=Math.round(n.x/step), b=Math.round(n.y/step)
                        weighted.push([n,(prev.has(n.id)?0:step)+Math.abs(n.x-a*step)+Math.abs(n.y-b*step),a+":"+b])
                    }
                    weighted.sort((a,b)=>a[1]-b[1])
                    for(let fill of [false,true]) for(let [n,score,cell] of weighted) {
                        if(occupied.length>=32)break
                        if(!fill && cells.has(cell))continue
                        if(occupied.some(m=>Math.abs(m.x-n.x)<pad && Math.abs(m.y-n.y)<pad))continue
                        cells.add(cell)
                        occupied.push(n)
                    }
                    next=occupied
                } else if (next.length>85) {
                    let important=new Set([map.current,map.selected.id,map.hovered,...map.selection,...map.neighbors,...map.route.map(r=>r.id)])
                    let rank=n=>important.has(n.id)?0:Math.hypot(n.x-map.cx,n.y-map.cy)
                    next=next.sort((a,b)=>rank(a)-rank(b)).slice(0,85)
                }
            } else if (!gesture.pressed || !map.visibleNodes.length) {
                // Pick real representatives, keeping a clear patch for the playing song.
                // Sparse libraries also expose individual songs, without a group count.
                let cap=Math.min(map.distant ? 10 : 16,Math.max(3,Math.floor(map.width*viewport.height/39000)))
                function show(n,priority) {
                    if(!n?.id) return
                    let x=map.px(n),y=map.py(n)
                    let pad=priority ? 4 : 68
                    if(x<pad || x>map.width-pad || y<21 || y>viewport.height-(priority ? 8:52))return
                    if(next.some(v=>Math.abs(v.x-n.x)*map.span<141 && Math.abs(v.y-n.y)*map.span<91))return
                    next.push(n)
                }
                show(map.now,true)
                show(map.selected,true)
                if (!map.route.length) for(let n of map.anchorsList) {
                    show(n,false)
                    if(next.length>=cap)break
                }
            } else return
            map.showingExamples=map.spatial && !map.localView && !map.populated
            map.grouped=map.overview
            // Keep each still visible cover in its delegate during a pan.
            let visibleSet=new Set(next),fresh=new Set(next)
            for(let old of map.visibleNodes.slice(0,next.length)) fresh.delete(old)
            let free=Array.from(fresh)
            for(let i=0;i<next.length;i++) {
                let old=map.visibleNodes[i]
                next[i]=old && visibleSet.has(old) ? old:free.pop()
            }
            if(!map.manualInput && !zoomMotion.running && !map.localView && map.spatial && map.nodes.length) {
                const here=map.automatic?map.nodes:map.inside()
                map.outside=map.nodes.length-here.length
                map.condensed=here.filter(n=>map.matches(n) && !visibleSet.has(n) && n.id!==map.current).length
            }
            if (next.length!==map.visibleNodes.length || next.some((n,i)=>n!==map.visibleNodes[i]))
                map.visibleNodes=next
        }
    }

    Item {
        id: viewport
        objectName: "mapViewport"
        // Fit against the actual drawable rectangle, even mid-resize.
        onWidthChanged: if(map.framedPath)map.refit()
        onHeightChanged: map.redraw()
        anchors.fill: parent; anchors.bottomMargin: map.transportInset; clip: true
        MapLand {
            id: areas
            anchors.fill: parent; camera: map; world: map.world; far: true
            visible: !!map.world.field && opacity>0
            opacity: map.localView ? 0 : 1
            Behavior on opacity { enabled: Theme.motion && !map.scrolling; NumberAnimation { duration: 185 } }
        }
        MapLand {
            id: land
            anchors.fill: parent; camera: map; world: map.world; far: false
            visible: map.spatial && opacity>0
            // Withdraw before the earliest switch to individual cover placement.
            opacity: map.localView ? 0 : map.groupMix*(1-map.blend(map.scaleRatio,2.35,2.70))
            Behavior on opacity { enabled: Theme.motion && !map.scrolling; NumberAnimation { duration: 145 } }
        }
        FocusLens {
            id: lens
            objectName: "focusLens"
            visible: map.localView
            anchors.fill: parent; camera: map
        }
        MapInset {
            id: inset
            camera: map
            anchors.left: parent.left; anchors.margins: 6
            readonly property bool moveUp: visible && !map.localView &&
                                           map.routePins.some(p=>p.x<186 && p.y>viewport.height-135)
            y: moveUp ? 52 : map.frameHeight-height-6
            visible: !map.automatic && map.nodes.length>1 && (map.localView ? viewport.height>230 : map.span>map.fitScale*1.1)
            z: 10
        }
        Repeater {
            model: lens.exits()
            MapTool {
                required property var modelData
                objectName: "toward"+modelData.area.id
                z: 9
                x: modelData.x-width/2; y: modelData.y-height/2
                text: modelData.area.title+"  ›"
                width: Math.min(150,implicitContentWidth+32)
                leftPadding: 18
                Accessible.name: "Перейти в область "+modelData.area.title
                ToolTip.visible: hovered
                ToolTip.text: "Открыть область · "+modelData.area.members.length+" тр."
                onClicked: map.enterArea(modelData.area)
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter; x: 4
                    width: 8; height: 8; radius: 4; color: parent.modelData.area.color
                }
            }
        }
        MapTool {
            id: pager
            objectName: "lensPage"; z: 10
            anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 6
            visible: map.localView && lens.pages>1
            text: (lens.offset+1)+"–"+(lens.offset+map.neighbors.length)+" из "+map.links.length+"   ›"
            Accessible.name: "Следующие соседи, "+text
            onClicked: {lens.page=(Math.floor(lens.offset/lens.capacity)+1)%lens.pages;lens.enter(map.width/2,lens.midY)}
        }
        // Metadata-only collections use cached layers. Wheel events blend them without
        // asking the canvas to walk the entire catalogue on every frame.
        Item {
            id: sky
            visible: !map.spatial && !map.localView
            function requestPaint() {
                if (groups.visible) groups.requestPaint()
                if (dots.visible) dots.requestPaint()
            }
            CatalogueLayer {
                id: groups
                objectName: "catalogueGroups"
                areasOnly: true
                opacity: map.areaMix
            }
            CatalogueLayer {
                id: dots
                objectName: "catalogueDots"
                areasOnly: false
                opacity: (1-map.areaMix)*(map.visibleNodes.length>=85 || !map.visibleNodes.length ? 1 : 1-map.songMix)
            }
        }
        component CatalogueLayer: Canvas {
            required property bool areasOnly
            readonly property real unit: Math.max(map.fitScale,Math.min(14,1500/Math.max(1,map.bounds[2]-map.bounds[0],map.bounds[3]-map.bounds[1])))
            width: Math.ceil((map.bounds[2]-map.bounds[0]+2)*unit)
            height: Math.ceil((map.bounds[3]-map.bounds[1]+2)*unit)
            x: map.originX+(map.bounds[0]-1)*map.span
            y: map.originY+(map.bounds[1]-1)*map.span
            transformOrigin: Item.TopLeft
            scale: map.span/unit
            visible: opacity>0
            onVisibleChanged: if(visible) requestPaint()
            renderStrategy: Canvas.Threaded
            onPaint: {
                if (!visible)return
                let c=getContext("2d"), u=unit, a=map.bounds[0]-1,b=map.bounds[1]-1
                c.clearRect(0,0,width,height)
                let r=Math.max(1.75,Math.min(7,u*.18))
                let all=areasOnly ? map.anchorsList : map.nodes
                c.lineWidth=Math.max(.95,r*.34)
                let soft=Qt.alpha(Theme.silk,areasOnly?.135:.072), ring=Qt.alpha(Theme.secondary,.64)
                c.strokeStyle=ring
                // Open catalogue groups and solid sound neighborhoods have distinct
                // marks. Radius encodes the member count, never a similarity score.
                for (let n of all) {
                    let x=(n.x-a)*u,y=(n.y-b)*u
                    let size=n.groupSize>1 ? Math.min(4.4,.48*Math.sqrt(n.groupSize))*u : 0
                    if(size) {
                        c.fillStyle=soft
                        if(n.tint) {
                            let bloom=c.createRadialGradient(x,y,0,x,y,size*1.9)
                            bloom.addColorStop(0,Qt.alpha(n.tint,.54))
                            bloom.addColorStop(1,Qt.alpha(n.tint,0))
                            c.fillStyle=bloom
                        }
                        c.beginPath();c.arc(x,y,size*(n.tint?1.9:1.2),0,Math.PI*2);c.fill()
                    }
                    c.fillStyle=n.measured ? (n.tint || Theme.accent) : soft
                    c.beginPath()
                    c.arc(x,y,areasOnly && size ? Math.max(r,size*.71) : r,0,Math.PI*2)
                    c.fill()
                    if(!n.measured)c.stroke()
                }
            }
        }
        Canvas {
            id: marks
            opacity: map.blend(map.courier.weights[3],.65,.99)
            anchors.fill: parent
            visible: !!(map.alternate.length || map.route.length || map.stops.length || map.selection.length || map.stroke.length ||
                      (map.detailed && map.neighbors.length) || (map.overview && map.selected.id!==map.current))
            onVisibleChanged: if(visible) requestPaint()
            onPaint: {
                let c=getContext("2d"),s=map.span,p=map.points,active=map.selected || {}
                c.clearRect(0,0,width,height)
                function dot(n,r,ink,outline) {
                    c.beginPath(); c.arc(map.px(n),map.py(n),r,0,Math.PI*2)
                    if(outline) { c.strokeStyle=ink;c.lineWidth=outline;c.stroke() }
                    else { c.fillStyle=ink;c.fill() }
                }
                function link(a,b,color,weight,done=false,arrow=false) {
                    let x=map.px(a),y=map.py(a),u=map.px(b),v=map.py(b)
                    c.setLineDash(done?[5,5]:[])
                    c.strokeStyle=color; c.lineWidth=weight;c.beginPath(); c.moveTo(x,y)
                    c.quadraticCurveTo((x+u)/2+(v-y)*.12,(y+v)/2-(u-x)*.12,u,v); c.stroke()
                    if(done)c.setLineDash([])
                    if(arrow && Math.hypot(u-x,v-y)>28) {
                        c.save()
                        c.translate((x+u)/2+(v-y)*.06,(y+v)/2-(u-x)*.06)
                        c.rotate(Math.atan2(v-y,u-x))
                        c.fillStyle=color; c.beginPath()
                        c.moveTo(6,0); c.lineTo(-5,-5); c.lineTo(-5,5)
                        c.closePath(); c.fill(); c.restore()
                    }
                }
                function inView(n) {
                    return n?.id && map.px(n)>0 && map.py(n)>0 && map.px(n)<width && map.py(n)<height
                }
                let focus=p[map.focusKey]
                if(map.detailed && inView(focus) && (map.localView || (!map.route.length && !map.selection.length))) {
                    for(let key of map.neighbors) if(inView(p[key])) {
                        if(focus.measured) link(focus,p[key],Qt.alpha(Theme.accent,.34),1.6)
                        if(!map.localView)dot(p[key],map.diameter(false,key)/2+6,Qt.alpha(Theme.accent,.32),2)
                    }
                }
                // Show consecutive edges only. Never join two distant stops across a hidden span.
                const mid=map.pathCenter, end=Math.min(map.route.length-1,mid+map.reach)
                for(let i=Math.max(1,mid-map.reach+1);i<=end;i++){
                    let a=p[map.route[i-1].id],b=p[map.route[i].id]
                    if(a && b && (!map.localView || (inView(a) && inView(b))) && map.route[i].transition!=null) {
                        let done=i<map.past.length
                        let lead=i===mid || i===mid+1
                        link(a,b,Qt.alpha(done ? Theme.text : Theme.accent,lead?1:.5),
                             lead?2.8:1.6,done,lead)
                    }
                }
                for(let i=1;i<map.alternate.length;i++) {
                    const a=p[map.alternate[i-1].id], b=p[map.alternate[i].id]
                    if(!a || !b || (map.localView && (!inView(a) || !inView(b))))continue
                    link(a,b,"#55271e",4,true)
                    link(a,b,"#ffbe53",2.5,true,true)
                    if(i===map.alternate.length-1)dot(b,19,"#ffa830",4)
                }
                for(let i=0;i<map.route.length;i++) {
                    const r=map.route[i],n=p[r.id]
                    if(!inView(n)) continue
                    let important=i===mid || i===map.past.length-1, near=Math.abs(i-mid)<=map.reach
                    let ink=i<map.past.length-1 ? Theme.secondary : Theme.accent
                    if(map.overview) {
                        const size=important ? 6 : near || r.routeStop ? 3.8 : 2
                        dot(n,size+1.5,Qt.alpha(Theme.background,near?1:.56),0)
                        dot(n,size,Qt.alpha(ink,near || important ? 1:.55),0)
                    }
                    if(important || r.routeStop) {
                        const radius=map.overview ? 10 : map.diameter(n.id===map.current || n.id===active.id,n.id)/2+6
                        dot(n,radius,Theme.accent,2)
                        if(r.routeStop) {
                            c.save(); c.translate(map.px(n),map.py(n)-radius); c.rotate(.7854)
                            c.fillStyle=Theme.accent; c.fillRect(-4,-4,8,8); c.restore()
                        }
                    }
                }
                let keys=map.stroke
                for(let i=1;i<keys.length;i++)
                    if(p[keys[i-1]] && p[keys[i]] && (!map.localView || (inView(p[keys[i-1]]) && inView(p[keys[i]])))) link(p[keys[i-1]],p[keys[i]],Theme.secondary,1.4)
                for(let k of [...map.selection,...keys]) if(p[k]) {
                    let radius=map.overview?8:map.diameter(false,k)/2+9
                    dot(p[k],radius+5,Qt.alpha(Theme.accent,.15),0)
                    dot(p[k],radius,Theme.accent,1.7)
                }
                for(let k of new Set([...(map.overview && map.spatial ? [] : [active.id]),...map.stops])){
                    if(!p[k] || k===map.current) continue
                    let radius=map.overview ? 10 : map.diameter(k===active.id,k)/2+5
                    if(map.overview) dot(p[k],radius,Theme.background,0)
                    dot(p[k],radius,Theme.accent,1.5)
                    if(map.overview)dot(p[k],3,Theme.accent,0)
                }
            }
        }
        Item {
            id: bearing
            objectName: "currentHalo"
            readonly property real goalX: map.now ? map.px(map.now) : 0
            readonly property real goalY: map.now ? map.py(map.now) : 0
            readonly property real goalSize: map.now ? Math.max(map.localView?1:54,map.diameter(true,map.current)+map.areaMix*25) : 0
            width: goalSize; height: width; x: goalX-width/2; y: goalY-height/2
        }
        Repeater {
            id: covers
            model: markerPool
            delegate: Marker {}
            component Marker: Item {
                id: node
                required property int index
                readonly property var song: map.visibleNodes[index] || ({id:"",x:0,y:0})
                readonly property bool current: song.id===map.current
                readonly property bool active: song.id===map.selected.id || current
                readonly property bool hover: song.id===map.hovered
                readonly property int step: map.route.length ? map.route.findIndex(r=>r.id===song.id) : map.stops.indexOf(song.id)
                readonly property int chosen: map.selection.indexOf(song.id)
                readonly property bool done: step>=0 && !current && map.past.includes(song.id)
                readonly property bool terminal: map.route.length>1 && (step===0 || step===map.route.length-1)
                readonly property real distantDot: map.spatial && !map.localView && !current && !active && !hover && !terminal && step<0 && chosen<0 ? map.areaMix : 0
                Rectangle {
                    anchors.centerIn: parent
                    width: 10; height: width; radius: width/2
                    border.color: Theme.sidebar; border.width: 1.4
                    color: Theme.ink; opacity: node.distantDot
                }
                function containsMarker(px,py) {
                    if (Math.hypot(px-x-width/2,py-y-height/2)<=width/2+3) return true
                    return (areaLabel.visible && areaLabel.contains(areaLabel.mapFromItem(viewport,px,py))) ||
                           (caption.visible && caption.contains(caption.mapFromItem(viewport,px,py)))
                }
                objectName: song.id ? "node"+song.id:""
                width: map.diameter(active,song.id)+(map.spatial && !map.localView ? map.areaMix*(current?21:10) : 0); height: width
                x: map.px(song)-width/2; y: map.py(song)-width/2
                z: hover ? 5 : active ? 4 : step>=0 || chosen>=0 ? 2 : 1
                visible: !!song.id && width>0 && (map.spatial || map.grouped===map.overview)
                readonly property real clearance: {
                    if(current || !map.courier.moving || !map.courier.visible)return 1
                    const center=viewport.mapFromItem(null,map.courier.centerX,map.courier.centerY)
                    return map.blend(Math.hypot(center.x-x-width/2,center.y-y-height/2)-(width+map.courier.width)/2,0,22)
                }
                readonly property real detail: map.localView ? (song.id===map.lensKey ? 1 : lens.progress) :
                    !map.spatial ? (active ? 1 : map.overview ? 1-map.blend(map.span,35,44) : map.blend(map.span,48,57)) :
                    active ? 1 :
                    Math.max(.66,map.areaMix,map.groupMix,map.songMix)
                opacity: clearance*detail*(!song.available ? .43 : active || hover || song.id===map.lensKey ? 1 : !map.matches(song) ? .18 :
                         (map.selection.length && chosen<0) || (map.route.length && step<0) ? (map.showingExamples ? .76:.45) : step>=0 && Math.abs(step-map.pathCenter)>map.reach && !terminal && !map.route[step]?.routeStop ? .55 : done ? .68 : 1)
                Behavior on opacity { enabled: Theme.motion && !map.courier.moving && !map.scrolling && !map.localView; NumberAnimation { duration: 125 } }
                Rectangle {
                    anchors.fill: parent; radius: width/2
                    visible: !node.current
                    opacity: node.distantDot>0 ? 1-node.distantDot : map.detailed && map.located && map.neighbors.length && !map.route.length &&
                             !node.active && !node.hover && !map.selection.length && !map.neighbors.includes(node.song.id) ? .58 : 1
                    Behavior on opacity { enabled: Theme.motion; NumberAnimation { duration: 150 } }
                    scale: node.hover && Theme.motion ? 1.075 : 1
                    Behavior on scale { enabled: Theme.motion; NumberAnimation { duration: 130; easing.type: Easing.OutQuad } }
                    color: Theme.sidebar
                    Rectangle {
                        anchors.fill: parent; anchors.margins: -2; radius: width/2
                        border.color: node.hover || node.active || node.chosen>=0 ? Theme.accent : Theme.line
                        border.width: node.chosen>=0 ? 2.5 : node.hover || node.active ? 2 : 1; color: "transparent"
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: !printCover.ready && fast.status!==Image.Ready
                        text: map.overview && !node.active && node.song.groupSize>1 ? node.song.groupSize : Array.from(node.song.title || "♪")[0]
                        font.pixelSize: Math.max(12,node.width*.4); width: parent.width-3; height: parent.height
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        fontSizeMode: Text.Fit; minimumPixelSize: 9
                        textFormat: Text.PlainText; font.weight: Font.DemiBold; color: Theme.secondary
                    }
                    Image {
                        id: fast
                        anchors.fill: parent
                        asynchronous: true
                        property string loadedKey: ""
                        // A finer decode may replace its own preview, never another song.
                        retainWhileLoading: loadedKey===node.song.id && !!loadedKey
                        onStatusChanged: if(status===Image.Ready)loadedKey=node.song.id
                        property int tier: 110
                        function settle(){
                            if(!map.manualInput)tier=map.localView ? 156 : 110
                        }
                        Component.onCompleted: settle()
                        Connections {
                            target: map
                            function onManualInputChanged(){fast.settle()}
                            function onLocalViewChanged(){fast.settle()}
                        }
                        readonly property real ratio: Screen.devicePixelRatio
                        sourceSize: Qt.size(tier*ratio,tier*ratio)
                        source: node.song.cover?.startsWith("image://sound/") ?
                            "image://sound/round/"+tier+"-"+ratio+"/"+node.song.id : ""
                    }
                    Canvas {
                        // Load the provider thumbnail once, without a second Image decode or a shader.
                        id: printCover
                        visible: !!url
                        objectName: "roundPrint"
                        readonly property string url: fast.source.toString() ? "" : (node.song.cover || "")
                        property string requested: ""
                        property bool ready: false
                        width: 120; height: 120
                        transformOrigin: Item.TopLeft
                        scale: parent.width/width
                        function refresh() {
                            if(!available)return
                            if(requested!==url) {
                                ready=false
                                if(requested)unloadImage(requested)
                                requested=url
                                if(requested)loadImage(requested)
                            }
                            requestPaint()
                        }
                        onUrlChanged: refresh()
                        onAvailableChanged: refresh()
                        onImageLoaded: requestPaint()
                        onPaint: {
                            let ctx=getContext("2d")
                            ctx.clearRect(0,0,width,height)
                            ready=!!url && isImageLoaded(url)
                            if(!ready)return
                            ctx.save();ctx.beginPath()
                            ctx.arc(60,60,60,0,Math.PI*2);ctx.clip()
                            ctx.drawImage(url,0,0,120,120)
                            ctx.restore()
                        }
                    }
                }
                Rectangle {
                    visible: !map.spatial && !map.localView && !node.terminal && node.step<0 && node.chosen<0 && !node.current
                    width: 9; height: 9; radius: 5; x: node.width*.1-3; y: node.height*.14-2
                    color: node.song.measured ? Theme.accent : Theme.background
                    border.width: 1.35; border.color: node.song.measured ? Theme.background : Theme.secondary
                }
                Label {
                    id: areaLabel
                    visible: (map.spatial ? map.overview && map.showingExamples && !map.localView && (node.hover || node.current || node.active) : map.overview) && !map.route.length && !zoomMotion.running
                    x: Math.max(-node.x,Math.min((parent.width-width)/2,viewport.width-width-node.x))
                    y: parent.height+6
                    width: Math.min(node.song.tint ? 150 : 132,implicitWidth)
                    text: map.spatial || node.active || node.song.groupSize<=1 ? node.song.title || "" :
                          (node.song.measured ? "≈ " : "") + node.song.groupTitle + (printCover.ready ? "  ·  " + node.song.groupSize : "")
                    elide: Text.ElideRight; font.pixelSize: 12; font.weight: Font.DemiBold
                    textFormat: Text.PlainText; padding: 4; leftPadding: 8; rightPadding: 8
                    color: Theme.text
                    background: Rectangle { radius: 9; color: Qt.alpha(Theme.sidebar,.84) }
                }
                Column {
                    id: caption
                    objectName: "caption"+node.song.id
                    readonly property var slot: map.captioned[node.song.id]
                    visible: !!slot && !zoomMotion.running
                    opacity: node.active || node.hover || map.localView ? 1 : map.spatial ? map.songMix : map.blend(map.span,54,76)
                    x: parent.width/2+(slot?.x || 0)
                    y: parent.height/2+(slot?.y || 0)
                    width: slot?.width || 114
                    Label {
                        width: parent.width; padding: 2
                        text: node.song.title || ""; horizontalAlignment: Text.AlignHCenter
                        font.pixelSize: map.lensKey===node.song.id ? 15 : 13
                        font.weight: Font.DemiBold; elide: Text.ElideRight; textFormat: Text.PlainText
                        style: Text.Outline; styleColor: Qt.alpha(Theme.background,.75)
                    }
                    Label {
                        visible: map.detailed; width: parent.width; text: node.song.artist || ""
                        horizontalAlignment: Text.AlignHCenter; font.pixelSize: 12; color: Theme.secondary
                        elide: Text.ElideRight; textFormat: Text.PlainText
                        style: Text.Outline; styleColor: Qt.alpha(Theme.background,.75)
                    }
                }
                Label {
                    x: parent.width*.82-3; y: node.terminal ? parent.height*.51 : -3
                    visible: !node.current && ((!node.terminal && node.step>=0) || node.chosen>=0)
                    text: node.current ? (map.playing?"▶":"Ⅱ") : node.done ? "✓" : String((node.chosen>=0?node.chosen:node.step)+1)
                    width: Math.max(20,implicitWidth+4); height: 20; font.pixelSize: 11; font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    color: node.current ? Theme.accentText : Theme.accent
                    background: Rectangle {
                        color: node.current ? Theme.accent : Theme.background; radius: 10
                        border.color: Theme.accent; border.width: 1
                    }
                }
            }
        }
        // A long journey can fit entirely below the cover zoom threshold.
        Repeater {
            model: map.route.length>1 ? 2 : 0
            Label {
                required property int index
                readonly property var song: map.points[map.route[index ? map.route.length-1 : 0]?.id]
                readonly property real tx: song ? map.px(song) : -1
                readonly property real ty: song ? map.py(song) : -1
                readonly property real r: map.overview ? (map.spatial ? 33:12) : map.diameter(song?.id===map.current || song?.id===map.selected.id,song?.id)/2
                visible: tx>=0 && ty>=0 && tx<=viewport.width && ty<=viewport.height
                x: Math.max(0,Math.min(tx-width/2,viewport.width-width))
                y: ty<r+height*.74 || (map.overview && !index && ty+r+height<=viewport.height) ?
                   ty+r-height*.26 : ty-r-height*.74
                text: index ? "Финиш" : "Старт"
                objectName: index ? "routeFinish" : "routeStart"
                z: 6
                font.pixelSize: 11; font.weight: Font.DemiBold; color: Theme.accentText
                padding: 3; leftPadding: 8; rightPadding: 8
                background: Rectangle { color: Theme.accent; radius: height/2 }
            }
        }
        MouseArea {
            id: gesture
            anchors.fill: parent
            z: 8
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            property real ox
            property real oy
            property real startX
            property real startY
            property bool dragMode: false
            property bool sketching: false
            property string hoverKey: ""
            property string zoneKey: ""
            hoverEnabled: true
            ToolTip.visible: (map.overview || (map.localView && hoverKey!==map.selected.id)) &&
                             containsMouse && !pressed && !!map.points[hoverKey]
            ToolTip.delay: map.localView ? 950 : 380
            ToolTip.text: (map.points[hoverKey]?.title || "")+" · "+(map.points[hoverKey]?.artist || "")
            cursorShape: map.drawing || sketching ? Qt.CrossCursor : pressed ? Qt.ClosedHandCursor : hoverKey || zoneKey ? Qt.PointingHandCursor : Qt.OpenHandCursor
            function sample(x,y) {
                let n=map.hit(x,y)
                if(n && n.measured && n.available && !map.stroke.includes(n.id) && map.stroke.length<8)
                    map.stroke=[...map.stroke,n.id]
            }
            onExited: { hoverKey=""; zoneKey="" }
            onPressed: mouse => {
                map.forceActiveFocus()
                scroll.stop()
                if(map.localView)zoomMotion.complete()
                else zoomMotion.stop()
                ox=map.localView ? lens.dragX : map.cx; oy=map.localView ? lens.dragY : map.cy; startX=mouse.x;startY=mouse.y;dragMode=false
                if(mouse.button===Qt.RightButton) return
                sketching=map.canDraw && (map.drawing || (mouse.modifiers & Qt.ShiftModifier)!==0)
                if(sketching) { map.releaseCamera(); map.stroke=[]; sample(mouse.x,mouse.y) }
            }
            onPositionChanged: mouse => {
                if (!pressed) {
                    zoneKey=map.zoneAt(mouse.x,mouse.y)?.id || ""
                    hoverKey=map.hit(mouse.x,mouse.y)?.id || ""
                    if(!map.overview && map.visibleNodes.length===85 && hoverKey) map.redraw()
                    return
                }
                if(!(pressedButtons & Qt.LeftButton)) return
                if (sketching) { sample(mouse.x,mouse.y);return }
                if (!dragMode && Math.hypot(mouse.x-startX,mouse.y-startY)>4) {
                    map.remember(); map.zone=null; dragMode=true
                }
                if (dragMode) {
                    hoverKey="";map.releaseCamera();map.automatic=false
                    if(map.localView) {
                        lens.pan(ox+mouse.x-startX,oy+mouse.y-startY)
                    } else {
                        map.cx=ox-(mouse.x-startX)/map.span; map.cy=oy-(mouse.y-startY)/map.span
                    }
                }
            }
            onReleased: mouse => {
                if(sketching) {
                    sample(mouse.x,mouse.y)
                    if(map.stroke.length>1) map.sketch(map.stroke)
                    map.stroke=[];map.drawing=false;dragMode=true;sketching=false
                }
                map.redraw()
            }
            onCanceled: { sketching=false; map.stroke=[]; map.drawing=false }
            onClicked: mouse => {
                if(dragMode) return
                let z=map.zoneAt(mouse.x,mouse.y)
                if(z){
                    const example=areas.audition(mouse.x,mouse.y)
                    if(mouse.button===Qt.LeftButton && example)map.play(example)
                    else { map.releaseCamera();map.zone=z }
                    return
                }
                map.zone=null
                let n=map.hit(mouse.x,mouse.y)
                if(n) {
                    if(mouse.button===Qt.RightButton) { map.context(n,mouse.x,mouse.y+viewport.y);return }
                    if(n.id!==map.current && !map.localView)map.releaseCamera()
                    if(mouse.modifiers & (Qt.ControlModifier|Qt.MetaModifier)) map.toggle(n)
                    else { map.pick(n); map.selectedByUser(n) }
                } else if(mouse.button===Qt.LeftButton && map.previewArea) map.clearSelection()
            }
            onDoubleClicked: mouse => {
                if(mouse.button!==Qt.LeftButton || map.drawing || dragMode ||
                   mouse.modifiers & (Qt.ControlModifier|Qt.MetaModifier|Qt.ShiftModifier))return
                let z=map.zoneAt(mouse.x,mouse.y)
                if(z){if(!areas.audition(mouse.x,mouse.y))map.enterArea(z);return}
                let n=map.hit(mouse.x,mouse.y)
                if(n?.available) { map.pick(n);map.play(n.id) }
            }
            onWheel: wheel => {
                let dy=wheel.pixelDelta.y
                let steps=dy || wheel.pixelDelta.x ? dy/100 : wheel.angleDelta.y/120
                if(!pressed && steps) map.zoom(Math.exp(.155*Math.max(-2,Math.min(2,steps))),wheel.x,wheel.y)
            }
        }
    }
    // Intersection with the safe rectangle along the ray to the real point.
    // A direction, never a new song position or an extra map hit target.
    Item {
        id: guide
        objectName: "directionToSong"
        readonly property bool offscreen: true
        readonly property real dx: bearing.goalX-map.width/2
        readonly property real dy: bearing.goalY-map.frameHeight/2
        readonly property real along: Math.max(0,Math.min(
            (map.width/2-(dx>0?72:22))/Math.max(.001,Math.abs(dx)),
            (map.frameHeight/2-(dy<0?62:27))/Math.max(.001,Math.abs(dy))))
        readonly property real goalX: map.width/2+dx*along
        readonly property real goalY: map.frameHeight/2+dy*along
        readonly property real goalSize: 24
        x: goalX-width/2; y: goalY-height/2
        width: goalSize; height: width; z: 3
        visible: map.landing===guide
        rotation: Math.atan2(dy,dx)*180/Math.PI
        opacity: map.blend(map.courier.weights[3],.62,.98)
        Rectangle {
            anchors.fill: parent; radius: width/2; color: Theme.ink
            Repeater {
                model: [-1,1]
                delegate: Rectangle {
                    required property int modelData
                    x: 8; y: 10.6+modelData*3
                    width: 10; height: 2.8; radius: 1.4
                    rotation: -modelData*42; color: Theme.background
                }
            }
        }
        TapHandler { onTapped: {map.remember();map.locate()} }
    }
    Rectangle {
        width: commands.width+10; height: commands.height
        x: 3; y: 3; radius: 19; color: Qt.alpha(Theme.sidebar,.86)
    }
    Row {
        id: commands
        x: 8; y: 3; spacing: 2
        ActionButton { objectName: "regions"; text: "Области"; symbol:"library"; visible: map.spatial; onClicked: map.showRegions() }
        ActionButton { objectName:"atlasSimilar"; text:"Найти похожие"; symbol:"vibe"; visible: !map.spatial && !!map.selected.available; onClicked: map.similarRequest() }
        ActionButton { objectName: "soundPicker"; text: "По звучанию"; symbol:"tune"; iconOnly: map.compact; visible: map.spatial; onClicked: map.showSounds() }
        ActionButton { objectName: "showInspector"; text: "Составить путь"; symbol:"wave"; iconOnly: map.compact; onClicked: map.showInspector() }
        ActionButton { objectName: "atlasList"; text: "Списком"; iconOnly:true; symbol:"queue"; onClicked: map.list() }
        ActionButton {
            objectName:"backToSong"; text:"К песне"; symbol:"music"; primary:true
            visible: !!map.now && !map.inFrame; onClicked:{map.remember();map.locate()}
        }
        ActionButton {
            text:"Показать соседей"; visible: map.detailed && !map.localView && !!map.points[map.centerKey]?.measured &&
                    map.visibleNodes.length===1 && !map.compact
            onClicked: map.around(map.points[map.centerKey])
        }
    }
    ActionButton {
        id: mainArea
        objectName:"fitCore"; x:4; y:map.frameHeight-height
        visible: map.spatial && !map.localView && map.nodes.length>=24 && map.coreScale>1.16*map.fitScale &&
                 !inset.visible && map.automatic
        text:"К основной области"; symbol:"expand"
        onClicked:map.fitCore()
    }
    ActionButton {
        id: allPoints
        objectName:"allPoints"; x:inset.x+inset.width+6; y:map.frameHeight-height
        visible: !map.localView && map.spatial && !map.automatic && map.outside>0 && !map.compact
        text:"Показать всё · за кадром "+map.outside
        onClicked:{map.remember();map.fit()}
    }
    ActionButton {
        id: localList
        objectName: "localList"
        visible: map.spatial && !map.localView && map.condensed>0 && !map.compact
        x: mainArea.visible ? mainArea.x+mainArea.width+8 :
           allPoints.visible ? allPoints.x+allPoints.width+8 : inset.visible ? inset.x+inset.width+6 : 6
        y: map.frameHeight-height
        text: "Сгруппировано · "+map.condensed
        symbol: "queue"
        onClicked: {
            const members=map.inside().filter(n=>map.matches(n)).map(n=>n.id)
            map.releaseCamera()
            map.zone={local:true,title:"В этом кадре", members,reps:[]}
        }
    }
    component MapTool: ActionButton {
        implicitHeight: Math.min(34,Math.max(22,(map.frameHeight-48)/12))
        implicitWidth: 34
        iconOnly: !!symbol
        font.pixelSize: Theme.caption
    }
    Rectangle {
        anchors.right: parent.right; anchors.rightMargin: 3
        y: Math.max(2,(map.frameHeight-height)/2)
        width: 44; height: bar.implicitHeight+12; radius: 22
        color: Qt.alpha(Theme.sidebar,.76)
        ColumnLayout {
            id: bar
            anchors.centerIn: parent; spacing: 1
            MapTool { objectName: "mapBack"; text: "Предыдущий вид"; symbol: "back"; iconOnly: true; enabled: map.trail.length>0; onClicked: map.goBack() }
            MapTool { text: "+"; Accessible.name: "Приблизить"; onClicked: map.zoom(1.28,map.width/2,map.frameHeight/2) }
            Label {
                Layout.alignment: Qt.AlignHCenter; font.pixelSize: 10
                text: Math.round(100*(map.localView ? lens.magnification : map.scaleRatio))+"%"
            }
            MapTool { text: "−"; Accessible.name: "Отдалить"; onClicked: map.zoom(.78,map.width/2,map.frameHeight/2) }
            MapTool {
                visible: map.routeNodes.length>1
                text: "Весь путь"; objectName: "fitPassage"; symbol: "wave"
                onClicked: { map.tracking=false; map.fitRoute() }
            }
            MapTool { objectName: "fitMap"; text: "Показать всё"; symbol: "map"; selected: map.automatic; iconOnly: true; onClicked: { map.remember();map.fit() } }
            MapTool {
                objectName: "mapGroups"; symbol:"library"; text: map.spatial?"Ближе":"Группы"
                visible: !map.spatial && map.fitScale<38 && map.width>=535 && !map.localView
                selected: map.overview && !map.distant && !map.automatic
                onClicked: {
                    let n=map.zone || (map.spatial ? map.district[map.current] || map.world.areas[0] : map.points[map.focusKey])
                    map.remember();map.tracking=false;map.framedPath="";map.lensKey="";map.automatic=false
                    map.fly(n?.x ?? map.cx,n?.y ?? map.cy,29,260)
                }
            }
            MapTool {
                objectName: "mapSongs"; symbol:"map"; text: map.localView ? "На карту" : map.spatial?"Окружение":"Песни"
                visible: (!map.spatial && map.width>=535) || map.localView; selected: map.localView || (!map.spatial && !map.overview && !map.automatic)
                enabled: !!map.selected.id
                onClicked: {
                    let n=map.points[map.zone?.id || map.focusKey]
                    if(map.localView)map.focusNode(n)
                    else if(map.spatial && n?.measured)map.around(n)
                    else if(map.zone && n){map.pick(n);map.focusNode(n)}
                    else {map.remember();map.tracking=false;map.moveTo(n)}
                }
            }
            MapTool {
                visible: map.localView
                objectName: "lensContext"
                text: "Области вокруг"; symbol: "map"; iconOnly: true
                selected: lens.context; onClicked: lens.context=!lens.context
                ToolTip.visible: hovered; ToolTip.text: "Показать области вокруг фокуса"
            }
            MapTool {
                objectName: "locateCurrent"; text: "К песне"; symbol: "music"; iconOnly: true
                selected: map.located
                enabled: !!map.now
                ToolTip.visible: hovered && (!enabled || iconOnly)
                ToolTip.text: enabled ? text : "Текущей песни нет на карте"
                onClicked: {map.remember();map.locate()}
            }
            MapTool {
                objectName: "followCurrent"; text: map.tracking ? "Не следить" : "Следить"
                iconOnly: true; symbol: "pin"; selected: map.tracking
                enabled: map.tracking || !!map.now
                ToolTip.visible: hovered
                ToolTip.text: map.tracking && !map.now ? "Вернёмся к слежению, когда песня будет на карте" : map.tracking ? "Перестать следить за песней" : "Следить за текущей песней до ручного перемещения карты"
                onClicked: { map.tracking=!map.tracking; if(map.tracking) map.locate() }
            }
            MapTool {
                objectName: "drawPath"; text: map.drawing?"Отмена":"Рисовать"; visible: map.canDraw
                iconOnly: true; symbol: "activity"
                selected: map.drawing; onClicked: map.drawing=!map.drawing
            }
            MapTool {
                objectName: "clearArea"; text: "Снять выбор"; iconOnly: true; symbol: "close"
                visible: map.previewArea; onClicked: map.clearSelection()
            }
        }
    }
}
