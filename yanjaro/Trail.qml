pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: trail
    required property var tracks
    required property int current
    required property real elapsed
    property int highlight: -1
    property bool segmented: false
    property bool compact: false
    property bool summary: false
    property bool withQueue: false
    property int picked: -1
    signal choose(int step)
    signal play(int step)
    signal queue()
    readonly property int hoveredStep: pointer.containsMouse ? at(pointer.mouseX) : -1
    readonly property int activeStep: hoveredStep>=0 ? hoveredStep : highlight>=0 ? highlight :
                                      strip.activeFocus ? strip.cursor : picked
    readonly property int shown: activeStep>=0 ? activeStep : Math.max(0,current)
    readonly property var song: tracks[shown] || ({})
    readonly property var times: {
        let t=[0]
        for (let r of tracks) t.push(t[t.length-1]+Math.max(0,Number(r.duration)||0))
        return t
    }
    readonly property real total: times[tracks.length] || 0
    readonly property bool timed: tracks.length>0 && tracks.every(r=>r.duration>0)
    readonly property real clockTime: current<0 ? 0 : Math.min(total,(times[current]||0)+elapsed)
    property bool details: false
    readonly property var playing: tracks[Math.max(0,current)]
    readonly property var next: tracks[Math.max(0,current)+1]
    readonly property var anchor: playing?.character
    readonly property bool turn: !!next?.character && next.character.intent!==anchor?.intent
    readonly property string name: {
        const c = turn ? next?.character : anchor
        if (!c) return "К песне «"+(tracks[tracks.length-1]?.title || "")+"»"
        if (c.intent==="Собраться") return "Для работы · бодрое начало"
        if (c.intent==="До финиша") return "Сохранить звучание"
        return c.intent
    }
    readonly property string stage: {
        if (turn) return "после этой песни"
        if (!anchor || anchor.phase==="Сразу" || !phases.includes("→")) return ""
        return anchor.phase
    }
    readonly property bool guided: tracks.some(r=>r.character)
    readonly property real extent: {
        let v=.44
        for(let r of tracks)if(r.character) {
            v=Math.max(v,Math.abs(r.character.value))
            for(let pair of r.character.line)v=Math.max(v,Math.abs(pair[1]))
        }
        return v
    }
    readonly property string dimension: {
        let axes=new Set()
        for(let r of tracks)if(r.character)axes.add(r.character.axis)
        return axes.size>1 ? "Разные цели" : axes.has("valence") ? "Окраска" : "Активность"
    }
    readonly property string phases: {
        let result=[]
        for(let r of tracks) {
            let s=r.character?.phase
            if(s && s!==result[result.length-1])result.push(s)
        }
        return result.join("  →  ")
    }
    onTracksChanged: { picked=-1; strip.cursor=Math.max(0,current); if(details)plot.requestPaint() }
    onVisibleChanged: if(!visible) details=false
    onCurrentChanged: { picked=-1; if(strip.activeFocus)strip.cursor=Math.max(0,current) }
    visible: segmented || (tracks.length>1 && total>0)
    spacing: 2
    function stamp(t) {
        let s=Math.max(0,Math.floor(t||0))
        return (s>=3600 ? Math.floor(s/3600)+":" : "")+Theme.clock(s%3600).padStart(s>=3600 ? 5 : 4,"0")
    }
    function at(x) {
        let i=times.findIndex(t=>t>x/Math.max(1,strip.width)*total)
        return i<0 ? tracks.length-1 : Math.max(0,i-1)
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 7
        Label {
            text: trail.segmented ? (trail.playing?.title || "")+(trail.next ? "    →    "+trail.next.title : "") : (trail.current<0 ? "План  ·  " : "")+trail.name+(trail.stage ? "   /   "+trail.stage : "")
            font.weight: Font.DemiBold; font.pixelSize: trail.summary && trail.width>440 ? 16 : trail.compact ? 13 : 16
            color: Theme.accent; textFormat: Text.PlainText
            elide: Text.ElideRight; Layout.fillWidth: true; Layout.minimumWidth: 0
        }
        Label {
            visible: !trail.compact && trail.current>=0
            text: qsTr("Прошло"); color: Theme.secondary; font.pixelSize: Theme.caption
        }
        StableClock {
            visible: trail.current>=0 && (!trail.compact || trail.width>360)
            description: qsTr("Прошло")
            seconds: trail.timed ? Math.floor(trail.clockTime) : -1
        }
        Label {
            visible: trail.current>=0
            text: qsTr("Осталось"); color: Theme.secondary; font.pixelSize: Theme.caption
        }
        StableClock {
            objectName: "remainingClock"
            description: trail.current<0 ? qsTr("Длительность") : qsTr("Осталось")
            seconds: trail.timed ? Math.floor(trail.total-trail.clockTime) : -1
        }
        ActionButton {
            visible: !trail.summary && (!trail.segmented || trail.guided)
            objectName: "trailDetails"
            text: trail.details ? "Скрыть график" : "График"
            symbol: "activity"; iconOnly: trail.compact; implicitHeight: 28
            selected: trail.details
            onClicked: trail.details=!trail.details
        }
        ActionButton {
            visible: trail.withQueue; objectName: "timeQueue"
            text: "Очередь"; iconOnly: true; symbol: "queue"; implicitHeight: 28; implicitWidth: 32
            onClicked: trail.queue()
        }
    }
    Rectangle {
        visible: trail.summary
        Layout.fillWidth: true
        implicitHeight: 2; radius: 1; color: Theme.line
        Rectangle {
            height: parent.height; radius: 1; color: Theme.accent
            width: parent.width*Math.max(0,trail.clockTime)/Math.max(1,trail.total)
        }
    }
    Item {
        id: strip
        visible: !trail.summary
        objectName: "timeStrip"
        Layout.fillWidth: true; implicitHeight: trail.details ? (trail.guided ? (trail.compact ? 35 : 52) : 26) : 20
        property int cursor: 0
        activeFocusOnTab: true
        onActiveFocusChanged: if(activeFocus) cursor=Math.max(0,trail.current)
        // Claim Space only while this control has focus, before the global play/pause shortcut.
        Keys.onShortcutOverride: event => { if (event.key===Qt.Key_Space) event.accepted=true }
        Keys.onLeftPressed: cursor=Math.max(0,cursor-1)
        Keys.onRightPressed: cursor=Math.min(trail.tracks.length-1,cursor+1)
        Keys.onReturnPressed: trail.play(cursor)
        Keys.onSpacePressed: { trail.picked=cursor; trail.choose(cursor) }
        Accessible.role: Accessible.Slider
        Accessible.name: "Ход Passage. "+(trail.song.title||"")+" · "+trail.stamp(trail.times[trail.shown])
        Accessible.description: "Стрелки для выбора. Пробел показывает на карте, Enter запускает трек."
        Rectangle {
            visible: trail.activeStep>=0
            x: (trail.times[trail.shown]||0)*strip.width/Math.max(1,trail.total)
            height: parent.height
            width: Math.max(2,(trail.song.duration||0)*strip.width/Math.max(1,trail.total))
            color: Theme.selected; border.width: 1; border.color: Theme.accent; radius: 3
        }
        Canvas {
            id: plot
            visible: trail.details
            anchors.fill: parent
            readonly property color ink: Theme.text
            readonly property color accent: Theme.accent
            onInkChanged: if(visible)requestPaint()
            onAccentChanged: if(visible)requestPaint()
            onVisibleChanged: if(visible)requestPaint()
            onPaint: {
                const ctx=getContext("2d")
                ctx.reset()
                if(!trail.visible || !width || !trail.total)return
                const px=width/trail.total, lane=(height-9)*.5, y=v=>2+lane*(.5-.39*v/trail.extent)
                const rows=trail.tracks, times=trail.times
                let dense=rows.length>Math.min(48,width/10)
                let x0=0, area=0, span=0
                for(let i=0;i<rows.length;i++) {
                    let a=times[i]*px, b=times[i+1]*px, c=rows[i].character
                    const split=c?.phase!==rows[i+1]?.character?.phase || c?.axis!==rows[i+1]?.character?.axis
                    if(c) {
                        if(!span)x0=a
                        span+=b-a
                        area+=c.value*(b-a)
                        if(!dense || span>=10 || split) {
                            ctx.fillStyle=ink
                            const actual=lane+y(area/span)
                            ctx.fillRect(x0,actual-1,Math.max(1,b-x0-1.6),2)
                            if(span>=12) {
                                ctx.beginPath(); ctx.arc((x0+b)/2,actual,2.4,0,Math.PI*2); ctx.fill()
                            }
                            area=0; span=0
                        }
                    }
                    if(i<rows.length-1 && (!dense || split)) {
                        ctx.fillStyle=Qt.alpha(ink,split ? .38:.16)
                        ctx.fillRect(b-1,split ? 0:height-9,1,split ? height:9)
                    }
                    if(rows[i].routeStop) {
                        ctx.fillStyle=accent
                        ctx.beginPath(); ctx.arc(a,height-5,3,0,Math.PI*2); ctx.fill()
                    }
                }
                if(!trail.guided)return
                ctx.lineWidth=1.6; ctx.strokeStyle=accent
                ctx.beginPath()
                for(let i=0;i<rows.length;i++) {
                    let line=rows[i].character?.line
                    if(!line)continue
                    for(let j=1;j<line.length;j++) {
                        let [a,v]=line[j-1], [b,w]=line[j]
                        let x=(times[i]+a)*px, end=(times[i]+b)*px
                        for(let t=x;t<end;t+=7) {
                            let s=Math.min(t+4,end)
                            ctx.moveTo(t,y(v+(w-v)*(t-x)/(end-x)))
                            ctx.lineTo(s,y(v+(w-v)*(s-x)/(end-x)))
                        }
                    }
                }
                ctx.stroke()
            }
        }
        Rectangle {
            width: parent.width; height: trail.details ? 2 : 5; radius: 3; y: trail.details ? parent.height-5 : 8
            color: Theme.line
            Rectangle {
                height: parent.height; radius: 3; width: parent.width*trail.clockTime/Math.max(1,trail.total)
                color: Theme.accent
                Rectangle {
                    visible: trail.current>=0; x: Math.max(0,Math.min(strip.width-width,parent.width-width/2))
                    anchors.verticalCenter: parent.verticalCenter
                    width: 11; height: 11; radius: 6; color: Theme.accent
                }
            }
        }
        Rectangle {
            visible: trail.details && trail.current>=0
            x: Math.min(strip.width-2,strip.width*trail.clockTime/Math.max(1,trail.total))
            width: 2; height: parent.height-4; color: Theme.accent
        }
        Repeater {
            model: {
                if(!trail.segmented || !trail.total || !strip.visible)return []
                let bars=[], last=0
                for(const t of trail.times) {
                    const x=t*strip.width/trail.total
                    if(x-last>=14 && x<strip.width-5){bars.push(x);last=x}
                }
                return bars
            }
            Rectangle {
                required property real modelData
                x: modelData-1; y: trail.details ? strip.height-5:8
                width: 3; height: 5; color: Theme.sidebar
            }
        }
        MouseArea {
            id: pointer
            anchors.fill: parent; hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: m=>{trail.picked=trail.at(m.x); trail.choose(trail.picked)}
            onDoubleClicked: m=>trail.play(trail.at(m.x))
            ToolTip.visible: containsMouse && (!trail.details || !!trail.song.character)
            ToolTip.delay: trail.details ? 900 : 200
            ToolTip.text: {
                if (!trail.details) return String(trail.song.title || "").replace(/</g,"‹")+"  ·  "+trail.stamp(trail.times[trail.shown])
                const c=trail.song.character
                if(!c)return ""
                const axis=c.axis==="valence" ? "Окраска" : "Активность"
                return axis+" песни ≈ "+c.value.toFixed(2)+"   (−1 … 1)"+
                       "\nОриентир ошибки на DEAM ±"+c.radius.toFixed(2)+" для 80% оценок"+
                       (c.caution?"\nДанные ограничены":"")+
                       (c.instrumental?"\nИнструментальная по метке FMA":"\nВокал неизвестен")
            }
        }
    }
    RowLayout {
        visible: !trail.segmented
        Layout.fillWidth: true; spacing: 12
        Label {
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.minimumWidth: 0
            visible: !trail.summary || trail.width>=440
            text: (trail.current<0 ? "Старт" : "Сейчас")+"   "+(trail.playing?.title || "")
            textFormat: Text.PlainText; elide: Text.ElideRight
            font.pixelSize: trail.compact ? 12 : 14; font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.minimumWidth: 0
            text: trail.next ? "Далее   "+trail.next.title : "Последняя песня"
            color: Theme.secondary; textFormat: Text.PlainText; elide: Text.ElideRight
            font.pixelSize: trail.compact ? 12 : 14
        }
        Label {
            visible: !trail.details && (strip.activeFocus || trail.picked>=0) && trail.activeStep>=0 && trail.activeStep!==trail.current
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.minimumWidth: 0
            text: "Выбор   "+(trail.song.title||"")
            color: Theme.accent; textFormat: Text.PlainText; elide: Text.ElideRight
            font.pixelSize: trail.compact ? 12 : 14
        }
    }
    RowLayout {
        visible: trail.details
        Layout.fillWidth: true
        Label {
            color: Theme.secondary; font.pixelSize: 12
            textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight
            text: trail.activeStep>=0 ?
                  "Выбрано   "+(trail.song.title||"")+"    "+trail.stamp(trail.times[trail.shown])+"    "+(trail.song.artist||"") :
                  trail.guided ? (trail.width>560 ? trail.phases : (trail.anchor?.phase || "Этапы")) :
                  trail.current<0 ? "Предпросмотр маршрута" : "Ход Passage"
        }
        Label {
            color: Theme.secondary; font.pixelSize: 12
            text: trail.activeStep>=0 ? "Двойной щелчок — слушать" :
                  trail.guided ? trail.dimension+"     ┄ План    ━●━ Песни" :
                  "Всего  "+trail.stamp(trail.total)
        }
    }
}
