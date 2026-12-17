pragma ComponentBehavior: Bound
import QtQuick

// The third print keeps both sides of an interrupted fade alive. No paint per frame.
Item {
    id: field
    objectName: "lightField"
    readonly property var scene: Theme.scene
    readonly property string signature: JSON.stringify(scene)
    property int front: 0

    function printLatest() {
        if (!visible || !scene.base || layers.count!==3) return
        let duration=Theme.motion ? Theme.duration : 0
        let spare=layers.itemAt(front) as Print
        if (!spare || (duration && spare.key===signature)) return
        for(let i=0;i<layers.count;i++) {
            let plate=layers.itemAt(i) as Print
            if (plate.key===signature) { spare=plate; break }
            if (plate.opacity<spare.opacity) spare=plate
        }
        // On a fourth quick skip, retire only the faintest tail before reusing its texture.
        if (duration && spare.key!==signature && spare.opacity>0) {
            spare.fade(0,160)
            return
        }
        if (spare.key!==signature) {
            spare.profile=scene
            spare.key=signature
            spare.requestPaint()
        }
        front=spare.index
        for(let i=0;i<layers.count;i++)
            (layers.itemAt(i) as Print).fade(i===front ? 1:0,duration)
    }
    onSignatureChanged: Qt.callLater(printLatest)
    onVisibleChanged: if(visible) Qt.callLater(printLatest)
    Connections {
        target: Theme
        function onMotionChanged() { if (!Theme.motion) Qt.callLater(field.printLatest) }
    }
    Component.onCompleted: Qt.callLater(printLatest)

    Repeater {
        id: layers
        model: 3
        Print {}
    }
    component Print: Canvas {
        id: plate
        required property int index
        objectName: "fieldPrint"+index
        property string key: ""
        property var profile
        width: field.width>1600 ? 720:512
        height: width*.625
        renderStrategy: Canvas.Threaded
        transform: Scale { xScale: field.width/plate.width; yScale: field.height/plate.height }
        opacity: 0
        function fade(value: real, ms: int) {
            dissolve.stop()
            if (!ms || opacity===value) { opacity=value; return }
            dissolve.duration=ms
            dissolve.to=value
            dissolve.start()
        }
        NumberAnimation {
            id: dissolve
            target: plate; property: "opacity"; easing.type: Easing.InOutSine
            onFinished: if (plate.opacity===0 && (layers.itemAt(field.front) as Print)?.key!==field.signature)
                            Qt.callLater(field.printLatest)
        }
        onPaint: {
            let p=profile
            if (!p?.base) return
            let c=getContext("2d")
            c.clearRect(0,0,width,height)
            function light(x,y,rx,ry,angle,color,power) {
                c.save()
                c.translate(x*width,y*height)
                c.rotate(angle)
                c.scale(rx*width,ry*height)
                let g=c.createRadialGradient(0,0,0,0,0,1)
                for(let i=0;i<=10;i++) {
                    let t=1-i*i*.01
                    g.addColorStop(i*.1,Qt.alpha(color,power*t*t*t))
                }
                c.fillStyle=g
                c.fillRect(-1,-1,2,2)
                c.restore()
            }
            let spread=p.spread, tilt=p.tilt-.5, arc=p.phase, progress=p.progress || 0
            let y=.30+.27*arc+.09*progress
            let angle=-.46+1.15*tilt+.24*progress
            let shine=p.day ? "#fffdf1" : p.accent
            light(.57,.43,.89,.93,angle*.32,p.silk,p.day?.41:.52)
            light(.91,.18+.18*tilt,.59,.79,angle,p.flare,p.day?.51:.74)
            light(.62,.67,.51,.47,.18,p.shade,p.day?.54:.64)
            light(.84,y,.58+.21*spread,.57,-.09,p.silk,p.day?.49:.81)
            light(.53+.19*tilt,.36,.43+.17*spread,.37,angle,p.flare,.64)
            // A caustic near the exposed rim. Its width and bend follow the profile.
            let band=.063+.135*spread
            for (let i=0;i<8;i++) {
                let u=i/7, x=.36+.74*u
                let v=y+.036+(.5-u)*tilt+.147*p.amplitude*Math.cos(4*u+2*arc)
                let slope=Math.atan((-.588*p.amplitude*Math.sin(4*u+2*arc)-tilt)*.85)
                light(x,v+.096,.285,band*1.72,slope,p.flare,.40)
                light(x,v,.26,band,slope,shine,(.14+.26*p.amplitude)*(.48+.52*u))
            }
            light(.53,.26+.36*arc,.38,.16+.15*spread,angle,shine,p.day?.68:.27)
            // Keep the text, navigation and favorite rail on quiet paper.
            function feather(g,stops) {
                for(let [t,a] of stops)g.addColorStop(t,Qt.alpha(p.base,a))
                c.fillStyle=g
                c.fillRect(0,0,width,height)
            }
            c.globalCompositeOperation="destination-out"
            feather(c.createLinearGradient(0,0,width,0),[[0,.95],[.28,.82],[.43,.68],[.57,.14],[.68,0],[1,0]])
            feather(c.createLinearGradient(0,0,0,height),[[0,.83],[.11,.69],[.29,0],[.54,0],[.74,.65],[.9,.8],[1,.93]])
            c.globalCompositeOperation="source-over"
        }
    }
    Image {
        anchors.fill: parent
        source: "icons/grain.png"
        // A nearly transparent tiled layer still costs a full composite during map gestures.
        visible: field.opacity>.2
        fillMode: Image.Tile
        opacity: .021+.02*Theme.grain
    }
}
