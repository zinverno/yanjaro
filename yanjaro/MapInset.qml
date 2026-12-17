pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Rectangle {
    id: inset
    required property var camera
    readonly property var box: camera.bounds
    readonly property real scaleX: (width-12)/Math.max(1,box[2]-box[0])
    readonly property real scaleY: (height-12)/Math.max(1,box[3]-box[1])
    readonly property real pad: camera.world.field?.pad || 0
    objectName: "mapInset"
    width: camera.localView ? Math.min(115,camera.width*.19) : camera.compact ? 100:142
    height: Math.max(60,Math.min(96,width*(box[3]-box[1])/Math.max(1,box[2]-box[0])))
    radius: 8; clip: true
    color: Qt.alpha(Theme.sidebar,.94)
    border.color: Theme.line
    Image {
        source: inset.camera.world.field?.preview || inset.camera.world.field?.source || ""
        asynchronous: true
        x: 6-inset.pad*inset.scaleX; y: 6-inset.pad*inset.scaleY
        width: inset.width-12+2*inset.pad*inset.scaleX
        height: inset.height-12+2*inset.pad*inset.scaleY
    }
    Canvas {
        id: outline
        visible: !inset.camera.world.field
        anchors.fill: parent
        onPaint: {
            let c=getContext("2d")
            c.clearRect(0,0,width,height)
            c.fillStyle=Qt.alpha(Theme.secondary,.6)
            for(let n of inset.camera.anchorsList)
                c.fillRect(6+(n.x-inset.box[0])*inset.scaleX,6+(n.y-inset.box[1])*inset.scaleY,2,2)
        }
    }
    onBoxChanged: if(outline.visible)outline.requestPaint()
    Canvas {
        id: itinerary
        visible: inset.camera.localView && inset.camera.route.length>1
        anchors.fill: parent
        onVisibleChanged: if(visible)requestPaint()
        Connections {
            target: inset.camera
            function onPathKeyChanged() { if(itinerary.visible)itinerary.requestPaint() }
            function onPastChanged() { if(itinerary.visible)itinerary.requestPaint() }
        }
        onPaint: {
            let c=getContext("2d"),map=inset.camera
            c.clearRect(0,0,width,height)
            for(let i=1;i<map.route.length;i++){
                let a=map.points[map.route[i-1].id],b=map.points[map.route[i].id]
                if(!a || !b || map.route[i].transition==null)continue
                c.beginPath()
                c.moveTo(6+(a.x-inset.box[0])*inset.scaleX,6+(a.y-inset.box[1])*inset.scaleY)
                c.lineTo(6+(b.x-inset.box[0])*inset.scaleX,6+(b.y-inset.box[1])*inset.scaleY)
                c.lineWidth=1.5
                c.strokeStyle=map.past.includes(b.id) ? Theme.secondary : Theme.accent
                c.stroke()
            }
        }
    }
    Repeater {
        model: inset.camera.localView ? [inset.camera.lensKey,...inset.camera.neighbors] : []
        Rectangle {
            required property string modelData
            required property int index
            readonly property var song: inset.camera.points[modelData]
            x: 6+((song?.x || 0)-inset.box[0])*inset.scaleX-width/2
            y: 6+((song?.y || 0)-inset.box[1])*inset.scaleY-height/2
            width: index===0 ? 13 : 5; height: width; radius: width/2
            color: index===0 ? "transparent" : Theme.ink
            border.color: index===0 ? Theme.ink : Theme.background
        }
    }
    Rectangle {
        objectName: "cameraBounds"
        visible: !inset.camera.localView
        x: 6+(inset.camera.cx-inset.box[0])*inset.scaleX-width/2
        y: 6+(inset.camera.cy-inset.box[1])*inset.scaleY-height/2
        width: Math.max(6,inset.camera.width/inset.camera.span*inset.scaleX)
        height: Math.max(6,(inset.camera.height-40)/inset.camera.span*inset.scaleY)
        color: Qt.alpha(Theme.background,.36); radius: 2; border.color: Theme.ink; border.width: 1.4
    }
    Rectangle {
        visible: !!inset.camera.now
        x: 3+((inset.camera.now?.x || 0)-inset.box[0])*inset.scaleX
        y: 3+((inset.camera.now?.y || 0)-inset.box[1])*inset.scaleY
        width: 7; height: 7; radius: 4; color: Theme.accent; border.color: Theme.background
    }
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.CrossCursor
        function pan(x,y) {
            let c=inset.camera
            c.releaseCamera(); c.automatic=false; c.lensKey=""; c.zone=null
            c.fly(Math.max(inset.box[0],Math.min(inset.box[2],inset.box[0]+(x-6)/inset.scaleX)),
                  Math.max(inset.box[1],Math.min(inset.box[3],inset.box[1]+(y-6)/inset.scaleY)),
                  c.span,0)
        }
        onPressed: mouse => { inset.camera.remember(); pan(mouse.x,mouse.y) }
        onPositionChanged: mouse => { if(pressed)pan(mouse.x,mouse.y) }
        ToolTip.visible: containsMouse && !pressed
        ToolTip.text: "Перейти к этой части карты"
        ToolTip.delay: 650
        hoverEnabled: true
    }
}
