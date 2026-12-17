pragma ComponentBehavior: Bound
import QtQuick
import "Flight.js" as Flight

Item {
    id: anchor
    objectName: "reliefRecord"
    // Home supplies an Item. Atlas targets expose goalX, goalY and goalSize.
    required property var targetItem
    required property int view
    required property string identity
    required property bool interacting
    required property bool waiting
    required property bool active
    readonly property var destination: {
        const m=targetItem
        const w=[0,0,0,0]
        if(view>=0)w[view]=1
        if(m && m.parent) {
            let sx=view===0 ? m.x+m.width/2 : m.goalX
            let sy=view===0 ? m.y+m.height/2 : m.goalY
            let size=view===0 ? m.width : m.goalSize
            for(let item=m.parent;item && item!==Window.window.contentItem;item=item.parent) {
                sx+=item.x; sy+=item.y
            }
            if(size>0 && isFinite(sx+sy+size))
                return [sx,sy,size,...w,m.offscreen?0:1]
        }
        return null
    }
    property var pose: [0,0,0,1,0,0,0,0]
    readonly property var idle: [0,0,0,0,0,0,0,0]
    property var velocity: idle
    property var start: pose
    property var tangent: idle
    property var end: null
    property real fraction: 1
    property real duration: .78
    required property var clock
    property real requested: 0
    property real origin: 0
    property var reroute: null
    property int generation: 0
    property int settledView: -1
    property string settledId: ""
    property bool dirty: true
    readonly property bool moving: fraction<1
    readonly property var views: [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    readonly property var weights: moving ? pose.slice(3,7).map(Flight.clamp) : views[Math.max(settledView,0)]
    readonly property var shown: !moving && view===3 && settledView===3 && destination ? destination : pose
    readonly property real centerX: shown[0]
    readonly property real centerY: shown[1]
    width: Math.max(0,shown[2]); height: width
    x: centerX-width/2; y: centerY-width/2
    // Keep the pose for Back, but never paint over a list or the standalone Echo page.
    visible: active && view>=0 && width>0 && opacity>0
    opacity: Flight.clamp(shown[7]*(targetItem?.offscreen ? 1.65:1))
    required property bool playing
    Rectangle {
        anchors.fill: parent; radius: width/2
        visible: opacity>0
        opacity: Math.max(0,1-anchor.weights[0]*1.65)
        color: "#eaf0ff"
        border.width: 1; border.color: "#1b203c"
        Rectangle {
            anchors.centerIn: parent; width: parent.width*.74; height: width; radius: width/2
            color: "#1b203c"
            Row {
                anchors.centerIn: parent
                spacing: parent.width*.05
                Repeater {
                    model: [0.18,.32,.49,.25,.37]
                    Rectangle {
                        required property real modelData
                        color: "#f6f7ff"; width: parent.parent.width*.043; radius: width/2
                        height: parent.parent.height*(anchor.playing ? modelData : .22)
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }
        }
    }
    function redraw() { dirty=true }
    onDestinationChanged: redraw()
    onIdentityChanged: redraw()
    onViewChanged: { requested=clock?.navigationTime() || 0; redraw() }
    onWaitingChanged: redraw()
    onActiveChanged: redraw()
    onInteractingChanged: redraw()
    Connections {
        target: Theme
        function onMotionChanged(){anchor.redraw()}
    }
    // Never use the zero geometry of an item between two ColumnLayout passes.
    function resolve(now) {
        dirty=false
        if(view<0 || !active) {fraction=1;velocity=idle;return}
        const w=[0,0,0,0]
        w[view]=1
        // Layout may deliver the actual landing a frame later. Leave immediately
        // using the displayed centre, never (0,0) or an old view weight.
        const goal=destination || [pose[0],pose[1],pose[2],...w,waiting ? pose[7]:0]
        if(settledView!==view)generation++
        const changed=settledView!==view || settledId!==identity
        const camera=view===3 && settledView===3
        if(!end || pose[2]<=0 || !Theme.motion || interacting || (!changed && !moving && camera) ||
                (!changed && !moving && !pose[7])) {
            pose=goal;velocity=idle;fraction=1
        } else if(settledView!==view || (!moving && (changed || (!camera && goal.some((x,i)=>Math.abs(end[i]-x)>.01))))) {
            start=pose.slice()
            // Once the point has left the viewport, enter from the same edge.
            // Keep the actual target outside. Never invent an in-bounds map point.
            if(camera===false && settledView===3 && !moving) {
                start[0]=Math.max(-width,Math.min(parent.width+width,start[0]))
                start[1]=Math.max(-width,Math.min(parent.height+width,start[1]))
            }
            tangent=velocity.slice()
            duration=settledView!==view ? .78 : .43
            origin=settledView!==view && requested ? requested : now
            reroute=null
            fraction=0
        } else if(moving && changed) {
            // A new playing occurrence can move the landing, never the view clock.
            reroute={pose,velocity,fraction}
        } else if(!moving)pose=goal
        end=goal;settledView=view;settledId=identity
    }
    FrameAnimation {
        running: anchor.active && anchor.view>=0 && (anchor.dirty || anchor.moving)
        onTriggered: {
            // One monotonic timeline, independent of arrivals from the audio worker.
            const now=anchor.clock.navigationTime()
            if(anchor.dirty)anchor.resolve(now)
            if(!anchor.moving)return
            anchor.fraction=Flight.clamp((now-anchor.origin)/anchor.duration)
            const f=Flight.travel(anchor.start,anchor.end,anchor.tangent,anchor.fraction,anchor.duration,anchor.parent.height)
            const r=anchor.reroute
            if(r) {
                const b=Flight.travel(r.pose,anchor.end,r.velocity,(anchor.fraction-r.fraction)/(1-r.fraction),
                                    anchor.duration*(1-r.fraction),anchor.parent.height)
                for(let i of [0,1,2,7]) { f[0][i]=b[0][i]; f[1][i]=b[1][i] }
            }
            anchor.pose=f[0];anchor.velocity=f[1]
        }
    }
}
