pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

// Labels refer to acoustic sets. Thumbnail thinning only affects the display.
Item {
    id: land
    required property var camera
    required property var world
    required property bool far
    readonly property bool compact: width<660 || height<405
    readonly property real pinWidth: far ? (compact ? 153 : Math.min(326,Math.max(231,width*.215))) : 146
    readonly property real pinHeight: far ? 59 : 39
    readonly property var places: {
        if (!visible || (far && !camera.areaMix)) return []
        const pins=camera.routePins, halfW=pinWidth/2, halfH=pinHeight/2
        const options=far ? world.areas : world.groups
        let result=[]
        const cap=Math.min(far?8:7,Math.max(7,Math.floor(width*height/(pinWidth*pinHeight))))
        for (const zone of options || []) {
            if(result.length>=cap)break
            let tx=camera.originX+zone.x*camera.span,ty=camera.originY+zone.y*camera.span
            if (tx < -8 || tx > width+8 || ty < -10 || ty > height+10) continue
            let x=Math.max(0,Math.min(width-pinWidth,tx-pinWidth/2))
            const offsets=far ? [0,-1,1,-2,2,-3,3] : [0]
            for (let offset of offsets) {
                let y=Math.max(2,Math.min(height-pinHeight-2,ty-pinHeight/2+offset*(pinHeight+4)))
                if((y<45 && x<500) || x+pinWidth>width-50)continue
                if(camera.overInset(x,y,pinWidth,pinHeight))continue
                if(result.some(p=>Math.abs(p.x-x)<pinWidth+4 && Math.abs(p.y-y)<pinHeight+3))continue
                if(pins.some(p=>Math.abs(p.x-x-halfW)<halfW+32 && Math.abs(p.y-y-halfH)<halfH+32))continue
                if(camera.selected?.id && Math.abs(camera.px(camera.selected)-x-halfW)<halfW+67 &&
                        Math.abs(camera.py(camera.selected)-y-halfH)<halfH+36)continue
                if(camera.now && Math.abs(camera.px(camera.now)-x-pinWidth/2)<pinWidth/2+56 &&
                        Math.abs(camera.py(camera.now)-y-pinHeight/2)<pinHeight/2+55)continue
                result.push({zone,x,y})
                break
            }
        }
        return result
    }
    function hit(x,y) {
        if (!visible) return null
        for(let p of places) {
            if(x>=p.x && y>=p.y && x<p.x+pinWidth && y<p.y+pinHeight)return p.zone
        }
        return null
    }
    function audition(x,y) {
        if(!far || !camera.distant)return ""
        const mark=places.find(p=>x>=p.x && y>=p.y && x<p.x+40 && y<p.y+pinHeight)
        const key=mark?.zone.example
        const n=camera.points[key]
        return n?.available && camera.matches(n) ? key:""
    }
    // A group-to-group line requires a real cross-core edge. No links between world labels.
    Canvas {
        id: lines
        anchors.fill: parent
        visible: !land.far && !land.camera.scrolling
        onVisibleChanged: if(visible) requestPaint()
        Connections {
            target: land
            function onPlacesChanged() { if(lines.visible)lines.requestPaint() }
        }
        onPaint: {
            let ctx=getContext('2d')
            ctx.clearRect(0,0,width,height)
            let seen=new Set()
            ctx.lineWidth=1.6
            ctx.strokeStyle=Qt.alpha(Theme.text,.42)
            for(let a of land.places) {
                for(let id of a.zone.links || []) {
                    let b=land.places.find(p=>p.zone.id===id)
                    if(!b || seen.has(id+":"+a.zone.id))continue
                    seen.add(a.zone.id+":"+id)
                    ctx.beginPath()
                    ctx.moveTo(a.x+land.pinWidth/2,a.y+22)
                    ctx.lineTo(b.x+land.pinWidth/2,b.y+22)
                    ctx.stroke()
                }
            }
        }
    }
    Repeater {
        id: marks
        model: land.visible ? 12 : 0
        Item {
            id: marker
            required property int index
            readonly property var pos: land.places[index]
            visible: !!pos
            readonly property var zone: pos?.zone
            readonly property bool hot: !!zone && (land.camera.hoveredZone===zone.id || land.camera.zone?.id===zone.id)
            readonly property int count: zone ? land.camera.matchCount(zone) : 0
            objectName: "landmark"+(zone?.id || "")
            x: pos?.x || 0; y: pos?.y || 0
            width: land.pinWidth; height: land.pinHeight
            opacity: (!count ? .30 : 1)*(land.far ? land.camera.areaMix : 1)
            Behavior on opacity { enabled: Theme.motion && !land.camera.scrolling; NumberAnimation { duration: 110 } }
            readonly property var sample: land.camera.points[zone?.example || zone?.reps?.[0]]
            readonly property string total: count+" "+(count%100>=11 && count%100<=14?"треков":
                        count%10===1?"трек":count%10>=2 && count%10<=4?"трека":"треков")
            readonly property bool named: !!zone?.agreement
            // A soft patch of paper under the two lines, not a stroke on each glyph.
            Canvas {
                anchors.centerIn: parent
                width: parent.width*1.56; height: parent.height*2.35
                property color paper: Theme.background
                onPaperChanged: requestPaint()
                onPaint: {
                    const c=getContext("2d")
                    c.reset()
                    c.scale(width/2,height/2)
                    const g=c.createRadialGradient(1,1,0,1,1,1)
                    g.addColorStop(0,Qt.alpha(paper,.74))
                    g.addColorStop(.45,Qt.alpha(paper,.55))
                    g.addColorStop(.84,Qt.alpha(paper,.055))
                    g.addColorStop(1,Qt.alpha(paper,0))
                    c.fillStyle=g
                    c.fillRect(0,0,2,2)
                }
            }
            Rectangle {
                visible: land.far && !!marker.zone?.example
                x: 6; anchors.verticalCenter: parent.verticalCenter
                width: 29; height: width; radius: width/2
                color: marker.hot ? Theme.accent : Qt.alpha(Theme.sidebar,.72)
                opacity: land.camera.matches(marker.sample) ? 1:.24
                Label { anchors.centerIn: parent; text: "▶"; color: marker.hot ? Theme.accentText : Theme.text }
            }
            Column {
                anchors.verticalCenter: parent.verticalCenter
                x: land.far ? 42:4; width: parent.width-x-5
                Label {
                    width: parent.width; horizontalAlignment: land.far ? Text.AlignLeft : Text.AlignHCenter
                    text: marker.named ? marker.zone?.title || "" : marker.total
                    textFormat: Text.PlainText; elide: Text.ElideRight
                    font.family: "Cormorant Garamond"; font.pixelSize: land.far ? (marker.named ? 31 : 25):18; font.weight: Font.DemiBold
                    color: marker.hot ? Theme.accent : Theme.text
                }
                Label {
                    width:parent.width; horizontalAlignment: land.far ? Text.AlignLeft : Text.AlignHCenter
                    text: marker.named ? marker.total+" · "+(marker.zone?.sub || "") :
                          marker.sample ? "Пример · "+marker.sample.title+" — "+marker.sample.artist : ""
                    textFormat: Text.PlainText; elide: Text.ElideRight
                    font.pixelSize: 13; font.weight: Font.Medium
                }
            }
        }
    }
}
