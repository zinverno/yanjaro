pragma ComponentBehavior: Bound
import QtQuick

// One paint per cover, including on the Qt software backend. Scale the texture in motion.
Item {
    id: sleeve
    required property var row
    property int resolution: 200
    property real labelFraction: 1-.59*vinyl
    property real lightTurn: 0
    property bool nativeDisc: true
    property real vinyl: 0
    property bool hot: false
    property bool turning: false
    property real progress: 0
    readonly property string url: row?.cover || ""
    readonly property color ink: "#f8fff9"
    Rectangle {
        anchors.fill: parent; radius: width/2
        color: sleeve.vinyl ? "transparent" : "#10222a"; border.width: sleeve.hot ? 3 : 1.5
        border.color: sleeve.hot ? "#ffc55a" : sleeve.ink
    }
    Loader {
        anchors.fill: parent
        active: sleeve.vinyl>0 && sleeve.nativeDisc
        opacity: sleeve.vinyl
        sourceComponent: Item { Grooves { rotation: sleeve.lightTurn } }
    }
    Item {
        anchors.centerIn: parent
        width: sleeve.resolution; height: width
        objectName: sleeve.vinyl>0 ? "vinyl":""
        rotation: sleeve.turning ? Theme.phase : 0
        scale: Math.max(0,sleeve.width*sleeve.labelFraction-4)/width
        Rectangle {
            anchors.fill: parent; radius: width/2
            color: Theme.accent
            Text {
                anchors.centerIn: parent
                text: Array.from(sleeve.row?.title || "♪")[0] || "♪"
                color: Theme.accentText; font.pixelSize: parent.width*.42
            }
        }
        Canvas {
            id: sleeveCanvas
            property string loaded: ""
            anchors.fill: parent
            property bool ready: false
            opacity: ready ? 1:0
            function refresh() {
                if(!available)return
                if(loaded && loaded!==sleeve.url)unloadImage(loaded)
                loaded=sleeve.url
                ready=false
                if(loaded) {
                    loadImage(loaded)
                    if(isImageLoaded(loaded))requestPaint()
                }
            }
            onAvailableChanged: refresh()
            Connections { target: sleeve; function onUrlChanged() { sleeveCanvas.refresh() } }
            onImageLoaded: requestPaint()
            onPaint: {
                if(!loaded || !isImageLoaded(loaded))return
                const c=getContext("2d")
                c.reset()
                c.save()
                c.beginPath()
                c.arc(width/2,height/2,width/2,0,Math.PI*2)
                c.clip()
                c.drawImage(loaded,0,0,width,height)
                c.restore()
                ready=true
            }
        }
    }
    Rectangle {
        visible: sleeve.hot || sleeve.vinyl>0
        anchors.fill: parent; anchors.margins: -6
        radius: width/2; color: "transparent"
        border.width: sleeve.hot ? 2 : 1; border.color: sleeve.hot ? "#ffcd76" : "#66ffffff"
    }
    Rectangle {
        anchors.centerIn: parent
        visible: sleeve.vinyl>0
        width: Math.max(5,sleeve.width*.028); height: width; radius: width/2
        color: "#161321"; border.width: 1; border.color: "#ccfff0db"
    }
    Canvas {
        anchors.centerIn: parent
        width: 222; height: width
        scale: (sleeve.width+18)/width
        visible: sleeve.vinyl>0 && sleeve.progress>0
        property int arc: Math.floor(sleeve.progress*720)
        onArcChanged: if(visible)requestPaint()
        onVisibleChanged: if(visible)requestPaint()
        onPaint: {
            const c=getContext("2d")
            c.reset()
            c.beginPath()
            c.arc(111,111,108,-Math.PI/2,Math.PI*(Math.min(720,arc)/360-.5))
            c.lineWidth=4
            c.strokeStyle=Theme.day ? "#704428" : "#fff7c0"
            c.lineCap="round"
            c.stroke()
        }
    }
}
