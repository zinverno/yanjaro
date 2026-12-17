pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes

Item {
    id: stage
    required property var host
    readonly property bool nearby: host.modeIndex===1
    readonly property var rows: host.line
    readonly property var neighbors: visible && nearby ? host.live.neighbors : []
    readonly property var center: {
        if(!nearby || !host.focusKey)return {}
        const row=host.nodes.length ? host.engine.song(host.focusKey) : {}
        return row.id ? row : host.entryFor(host.focusKey) || {}
    }
    readonly property var current: host.now
    readonly property int indexNow: visible ? host.indexNow : -1
    readonly property bool playing: visible && host.viewState.playbackStatus==="playing"
    readonly property bool compact: width<910 || height<455
    readonly property bool motion: visible && Theme.motion && Window.visibility!==Window.Minimized && Window.visibility!==Window.Hidden
    readonly property int bottomSpace: rail.visible ? rail.height+10 : 0
    readonly property real remaining: !visible ? 0 : rows.slice(Math.max(indexNow,0)).reduce((acc,r)=>acc+(r.duration||0),0)
    readonly property int count: compact ? 4 : 5
    readonly property int start: manual ? Math.max(0,rows.findIndex(r=>r.entryId===manual)) : Math.max(0,indexNow)
    readonly property int first: manual ? start : Math.max(0,Math.min(rows.length-count,start-2))
    readonly property var stations: {
        if(!visible || nearby)return []
        const off=sky.mapToItem(null,0,0)
        return visibleSongs.map(dot=>({x:dot.x+off.x,y:dot.y+off.y,id:dot.song.id,
                                      entry:dot.song.entryId,now:dot.now,past:dot.past}))
    }
    property string manual: ""
    property var visibleSongs: []
    property var dragging: null
    property point pointer
    readonly property bool acceptDrop: !!dragging && Math.abs(pointer.x-width/2)<130 && Math.abs(pointer.y-drop.y-drop.height/2)<38
    function browse(i) {
        manual=rows[i]?.entryId || ""
        host.clearChoice()
    }
    function reflow() {
        if(!visible || !pool.count)return
        const seen=new Set(), active=[]
        const items=nearby ? [center,...neighbors] : rows.slice(first,first+count)
        // Retarget the same items. Slots with old artwork can fade out independently.
        const match=items.map((s,i)=>{
            if(!s?.id)return null
            for(let k=0;k<pool.count;k++) {
                const b=pool.itemAt(k)
                if(!seen.has(b) && b.song?.id===s.id && (nearby || !b.song.entryId || b.song.entryId===s.entryId)) {
                    seen.add(b)
                    return b
                }
            }
            return null
        })
        for(let i=0;i<items.length;i++) {
            const song=items[i]
            if(!song?.id)continue
            let dot=match[i]
            if(!dot) {
                for(let k=0;k<pool.count;k++) {
                    const b=pool.itemAt(k)
                    if(!seen.has(b) && (!dot || b.opacity<dot.opacity))dot=b
                }
                seen.add(dot)
                dot.placed=false
            }
            dot.song=song
            dot.slot=i
            dot.shown=true
            dot.placed=true
            active.push(dot)
        }
        for(let k=0;k<pool.count;k++)if(!seen.has(pool.itemAt(k)))pool.itemAt(k).shown=false
        visibleSongs=active
    }
    function schedule() { Qt.callLater(reflow) }
    onFirstChanged: schedule()
    onCenterChanged: schedule()
    onCountChanged: schedule()
    onRowsChanged: {
        if(visible && manual && !rows.some(r=>r.entryId===manual))manual=""
        schedule()
    }
    onNeighborsChanged: schedule()
    onNearbyChanged: schedule()
    onVisibleChanged: { dragging=null; schedule() }
    Component.onCompleted: schedule()

    RowLayout {
        id: commands
        anchors.top: parent.top; anchors.right: parent.right; spacing: 4
        ActionButton {
            objectName: "backCenter"; visible: stage.host.canReturn
            symbol: "back"; text: "Назад"; onClicked: stage.host.previousCenter()
        }
        ActionButton {
            objectName: "openEcho"; visible: stage.nearby && stage.host.studio.resonance
            symbol: "tune"; text: "Открыть Echo"
            onClicked: stage.host.echo(stage.center.id ? stage.center : (stage.host.viewState.currentRow || {}))
        }
        ActionButton {
            objectName: "savedRoutes"; visible: !stage.nearby && stage.host.travel.saved.length>0
            symbol: "pin"; text: "Сохранённые"; iconOnly: stage.compact
            onClicked: stage.host.openSaved()
        }
        ActionButton {
            objectName: "saveRoute"; visible: !stage.nearby && stage.host.traveling
            symbol: "pin"; text: "Сохранить"; iconOnly: stage.compact
            onClicked: {
                stage.host.engine.inspect_active()
                stage.host.engine.save_route()
                stage.host.music.notice(stage.host.engine.state.note)
            }
        }
        ActionButton {
            objectName: "leavePassage"; visible: !stage.nearby && stage.host.traveling
            symbol: "close"; text: "Завершить"; iconOnly: stage.compact
            onClicked: stage.host.engine.leave()
        }
        ActionButton {
            objectName: "stageQueue"; symbol: "queue"; text: "Очередь"; selected: true
            onClicked: stage.host.openQueue()
        }
    }
    Column {
        id: heading
        width: Math.min(parent.width*(stage.nearby?.33:.54),commands.x-8)
        spacing: stage.compact ? 2:5
        Row {
            spacing: 8
            Label {
                id: title
                width: Math.min(implicitWidth,Math.max(0,heading.width-46))
                text: stage.nearby ? "Похожие" : stage.host.traveling ? trail.name : "Мой путь"
                textFormat: Text.PlainText
                elide: Text.ElideRight
                readonly property int titleSize: Math.min(stage.nearby ? 46 : 57,Math.max(26,stage.height*.082))
                font.family: "Cormorant Garamond"; font.pixelSize: titleSize*1.16; font.weight: Font.Medium; font.letterSpacing: -titleSize*.035
            }
            ActionButton {
                objectName: "newDirection"; visible: !stage.nearby && stage.host.travel.intents
                anchors.verticalCenter: title.verticalCenter
                text: stage.host.traveling ? "Сменить направление" : "Начать путешествие"
                symbol: "vibe"; iconOnly: true; selected: true
                onClicked: stage.host.openSounds(stage.host.traveling ? "current":"auto")
            }
        }
        Label {
            width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight
            font.pixelSize: stage.compact ? 12:15; color: Theme.text
            text: stage.nearby ? stage.host.edit.searching ? "Ищем похожее звучание…" :
                  stage.center.id===stage.current.id ? "Вокруг текущей песни" : "В центре интереса · "+(stage.center.title || "") :
                  stage.manual ? "Просмотр очереди" : stage.host.traveling ?
                  (trail.stage || "Финиш · "+(stage.rows[stage.rows.length-1]?.title || "")) :
                  stage.rows.length ? (stage.indexNow+1)+" из "+stage.rows.length+"   ·   Осталось "+Theme.clock(Math.max(0,stage.remaining-stage.host.music.position)) : ""
        }
    }
    Item {
        id: sky
        anchors.fill: parent; anchors.bottomMargin: stage.bottomSpace
        readonly property real diameter: Math.min(184,width*.142,height*.275)
        readonly property var path: [[.052,.55,1],[.286,.427,1],[.575,.494,1],[.778,.388,1],[.946,.503,1]]
        readonly property var shortPath: [[.14,.55,1],[.413,.446,.72],[.656,.547,.6],[.887,.46,.49]]
        readonly property real lower: Math.max(.60,Math.min(.725,1-(127+diameter*.27)/height))
        readonly property var ring: [[.50,.47,1.04],[.15,.46,.55],[.373,.218,.54],[.704,.23,.62],[.865,.47,.53],[.704,lower,.54],[.29,lower,.51]]

        Repeater {
            model: stage.visible ? Math.max(0,stage.visibleSongs.length-1) : 0
            Item {
                id: leg
                required property int index
                readonly property var a: stage.visibleSongs[stage.nearby ? 0:index]
                readonly property var b: stage.visibleSongs[index+1]
                readonly property bool signalLeg: !!a?.now && !!b?.upNext
                readonly property bool edge: !stage.nearby || !!b?.song.mutual || !!b?.song.reason
                visible: stage.nearby && edge && !!a && !!b
                opacity: signalLeg ? 1: stage.nearby ? .33 : b?.past ? .35:.82
                readonly property real ax: a?.x || 0
                readonly property real ay: a?.y || 0
                readonly property real bx: b?.x || 0
                readonly property real by: b?.y || 0
                readonly property real mid: (ax+bx)/2
                anchors.fill: parent
                Shape {
                    anchors.fill: parent
                    ShapePath {
                        strokeColor: "#9212292a"; strokeWidth: leg.signalLeg ? 5:3
                        fillColor: "transparent"
                        startX: leg.ax; startY: leg.ay
                        PathCubic {
                            control1X: leg.mid; control1Y: leg.ay; control2X: leg.mid; control2Y: leg.by
                            x: leg.bx; y: leg.by
                        }
                    }
                    ShapePath {
                        strokeColor: leg.signalLeg ? "#fff6c8":"#ffffff"
                        strokeWidth: leg.signalLeg ? 3:1.55
                        strokeStyle: (stage.nearby && !leg.signalLeg) || !!leg.b?.past ? ShapePath.DashLine : ShapePath.SolidLine
                        dashPattern: [3,4]; fillColor: "transparent"
                        startX: leg.ax; startY: leg.ay
                        PathCubic {
                            control1X: leg.mid; control1Y: leg.ay; control2X: leg.mid; control2Y: leg.by
                            x: leg.bx; y: leg.by
                        }
                    }
                }
                Rectangle {
                    visible: leg.signalLeg
                    width: 10; height: width; radius: 5; color: "#ffbf45"; border.color: "#fff5db"
                    property real t: stage.motion && leg.signalLeg ? .12+.79*((Theme.playhead/2.38)%1):.54
                    readonly property real u: 1-t
                    x: leg.ax*u*u*u+3*leg.mid*u*t+leg.bx*t*t*t-5
                    y: leg.ay*u*u*(1+2*t)+leg.by*t*t*(1+2*u)-5

                }
            }
        }
        Repeater {
            id: pool
            model: 14
            Item {
                id: dot
                property var song: ({})
                property bool shown: false
                property bool placed: false
                property int slot: 0
                readonly property bool now: stage.nearby ? song.id===stage.current.id : !!song.entryId && song.entryId===stage.current.entryId
                readonly property bool upNext: stage.nearby ? song.id===stage.host.next.id : !!song.entryId && song.entryId===stage.host.next.entryId
                readonly property bool past: !stage.nearby && stage.first+slot<stage.indexNow
                readonly property bool focusSong: stage.nearby ? slot===0 : now
                readonly property var slotData: (stage.nearby ? sky.ring : stage.compact ? sky.shortPath : sky.path)[slot] || [1.12,.5,.4]
                readonly property bool highlighted: pick.containsMouse || activeFocus || (!stage.nearby && song.entryId===stage.manual) ||
                    (stage.nearby ? song.id===stage.host.chosen.id || song.id===stage.host.queueHover :
                    song.entryId===stage.host.chosen.entryId || song.entryId===stage.host.queueEntry) ||
                    (trail.hoveredStep>=0 && (stage.nearby ? song.id===stage.rows[trail.hoveredStep]?.id : stage.first+slot===trail.hoveredStep))
                objectName: shown ? "livingNode"+slot : ""
                // Both the hit target and the shared disc animate to this destination once.
                readonly property real goalX: slotData[0]*sky.width
                readonly property real goalY: slotData[1]*sky.height
                x: goalX
                y: goalY
                property real size: goalSize
                readonly property real goalSize: stage.nearby ? sky.diameter*slotData[2] : Math.min(1.35,Math.max(.82,sky.width/1410))*(now ? 66 : 38)
                property real vinyl: now ? 1:0
                Behavior on x { enabled: dot.placed && stage.motion; NumberAnimation { duration: 430; easing.type: Easing.InOutCubic } }
                Behavior on y { enabled: dot.placed && stage.motion; NumberAnimation { duration: 430; easing.type: Easing.InOutCubic } }
                Behavior on size { enabled: dot.placed && stage.motion; NumberAnimation { duration: 430; easing.type: Easing.InOutCubic } }
                Behavior on vinyl { enabled: dot.placed && stage.motion; NumberAnimation { duration: 390; easing.type: Easing.OutCubic } }
                readonly property real arrival: {
                    const record=stage.host.courier
                    if(!record.moving || !stage.visible)return 1
                    const mix=record.weights[stage.nearby?2:1]
                    if(now)return stage.host.camera.blend(mix,.62,.94)
                    const center=sky.mapFromItem(null,record.centerX,record.centerY)
                    const gap=Math.hypot(center.x-x,center.y-y)-(record.width+size)/2
                    return stage.host.camera.blend(mix,.05+.08*slot,.55+.07*slot)*stage.host.camera.blend(gap,0,25)
                }
                opacity: shown ? arrival*(past && !highlighted ? .59:1):0
                Behavior on opacity { enabled: stage.motion && !stage.host.courier.moving; NumberAnimation { duration: 195 } }
                visible: opacity>0
                z: highlighted ? 6 : focusSong ? 4:2
                activeFocusOnTab: shown
                Accessible.role: Accessible.Button
                Accessible.name: badge.text+" "+(song.title || "")+" "+(song.artist || "")
                Accessible.onPressAction: stage.host.choose(song)
                Keys.onSpacePressed: stage.host.choose(song)
                Keys.onReturnPressed: stage.host.playItem(song)
                RoundSleeve {
                    anchors.centerIn: parent
                    width: dot.size; height: width
                    visible: !dot.now && stage.nearby
                    row: dot.visible ? dot.song : ({})
                    hot: dot.highlighted
                    vinyl: dot.vinyl; turning: stage.motion && stage.playing && dot.now
                    progress: dot.now && stage.visible && stage.host.viewState.duration>0 ? stage.host.music.position/stage.host.viewState.duration : 0
                }
                Rectangle {
                    visible: !dot.now && !stage.nearby
                    anchors.centerIn: parent
                    width: dot.size; height: width; radius: width/2
                    border.color: "#1b203c"; color: dot.highlighted ? "white":"#eaf0ff"
                    Image { anchors.centerIn: parent; source: "icons/play.svg"; width: parent.width*.48; height: width }
                }
                MouseArea {
                    id: pick
                    anchors.centerIn: parent
                    width: dot.size+6; height: width
                    enabled: dot.shown
                    cursorShape: Qt.PointingHandCursor
                    hoverEnabled: true
                    onEntered: stage.host.highlightEntry=dot.song.entryId || stage.host.entryFor(dot.song.id)?.entryId || ""
                    onExited: stage.host.highlightEntry=""
                    property point down
                    onPressed: m=>down=mapToItem(stage,m.x,m.y)
                    onPositionChanged: m=>{
                        if(!pressed || dot.now || stage.indexNow<0 || !dot.song.available)return
                        const pt=mapToItem(stage,m.x,m.y)
                        if(Math.hypot(pt.x-down.x,pt.y-down.y)>10)stage.dragging=dot.song
                        stage.pointer=pt
                    }
                    onReleased: {
                        if(stage.acceptDrop)stage.host.live.next(dot.song.id,dot.song.entryId || "")
                        stage.dragging=null
                    }
                    onCanceled: stage.dragging=null
                    onClicked: m=>{
                        const pt=mapToItem(stage,m.x,m.y)
                        if(Math.hypot(pt.x-down.x,pt.y-down.y)<=10) {
                            stage.forceActiveFocus(Qt.MouseFocusReason)
                            if(!stage.nearby && !dot.now && Math.hypot(m.x-width/2,m.y-height/2)<dot.size*.28)
                                stage.host.playItem(dot.song)
                            else stage.host.choose(dot.song)
                        }
                    }
                    onDoubleClicked: m=>{
                        if(stage.nearby || Math.hypot(m.x-width/2,m.y-height/2)>=dot.size*.28)
                            stage.host.playItem(dot.song)
                    }
                }
                readonly property bool above: !stage.nearby && !now && (upNext || slot%2===1)
                readonly property real leader: Math.max(25,Math.min(sky.height*.19,142))
                Rectangle {
                    visible: !stage.nearby; width: 1
                    height: dot.leader; color: Qt.alpha(Theme.text,.55)
                    y: dot.above ? -height-dot.size/2 : dot.size/2
                }
                Column {
                    y: stage.nearby ? dot.size/2+7 : dot.above ? -height-dot.size/2-dot.leader-9 : dot.size/2+dot.leader+9
                    width: sky.width*(stage.nearby ? .205 : stage.compact ? .228 : dot.slot<2 ? .226:.166)
                    x: Math.max(-dot.x,Math.min(-width/2,sky.width-dot.x-width))
                    spacing: 1
                    visible: dot.shown
                    TapHandler {
                        onTapped: stage.host.choose(dot.song)
                        onDoubleTapped: stage.host.playItem(dot.song)
                    }
                    component White: Label {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter; textFormat: Text.PlainText
                        color: Theme.day ? "#161124":"#fffdf7"; elide: Text.ElideRight
                        style: stage.nearby ? Text.Outline:Text.Normal; styleColor: Theme.day ? "#cdfff5ed":"#ca150e20"
                    }
                    White {
                        id: badge
                        font.pixelSize: 10; font.letterSpacing: 1.25; font.weight: Font.Bold
                        visible: !!text
                        text: dot.now ? stage.playing ? "▶  СЕЙЧАС":"В ПЛЕЕРЕ" :
                              dot.upNext ? "ДАЛЬШЕ" : stage.nearby ? !dot.slot ? "В ЦЕНТРЕ" :
                              "" :
                              dot.past ? "РАНЬШЕ" : stage.first+dot.slot===stage.rows.length-1 ? "ФИНИШ" : dot.song.stop ? "ОСТАНОВКА":""
                    }
                    White {
                        text: dot.song.title || ""; font.weight: Font.Bold
                        font.pixelSize: dot.focusSong ? Math.min(26,Math.max(17,sky.width*.019)) : stage.compact ? 13:15
                    }
                    White {
                        visible: dot.focusSong || sky.height>420
                        text: dot.song.artist || ""; font.pixelSize: dot.focusSong ? 14:12
                    }
                }
            }
        }
    }
    RowLayout {
        visible: !stage.nearby && !!stage.rows.length
        anchors.right: parent.right; anchors.bottom: rail.top; anchors.bottomMargin: 2
        spacing: 7
        ActionButton {
            visible: !!stage.manual; objectName: "returnNow"; text: "К текущей"; symbol: "music"; primary: true
            onClicked: stage.browse(-1)
        }
        ActionButton {
            objectName: "previousPage"; text: "Раньше"; symbol: "back"; iconOnly: true
            enabled: stage.start>0; onClicked: stage.browse(stage.start-1)
        }
        Label { text: (stage.start+1)+" / "+stage.rows.length; color: Theme.text; font.weight: Font.DemiBold }
        ActionButton {
            objectName: "nextPage"; text: "Дальше"; symbol: "forward"; iconOnly: true
            enabled: stage.start<stage.rows.length-1; onClicked: stage.browse(stage.start+1)
        }
    }
    Column {
        anchors.centerIn: sky; spacing: 12
        visible: !stage.nearby ? !stage.rows.length : !stage.center.id
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: stage.host.travel.busy ? "Собираем карту…" : stage.nearby ? "Выберите песню для исследования" :
                  stage.host.viewState.waveActive ? "У станции свой порядок песен" : "С чего начнём?"
            font.pixelSize: 24; color: "white"; style: Text.Outline; styleColor: "#98143131"
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            ActionButton {
                visible: !!stage.host.selected.available && !stage.rows.length
                text: "Играть · "+(stage.host.selected.title || "").slice(0,30); primary: true
                onClicked: stage.host.playItem(stage.host.selected)
            }
            ActionButton { text: "Выбрать на карте"; selected: true; primary: true; onClicked: stage.host.switchMode(2) }
        }
    }
    Label {
        anchors.centerIn: sky; anchors.verticalCenterOffset: -sky.diameter*.84
        visible: stage.nearby && !!stage.center.id && !stage.host.edit.searching && !stage.neighbors.length
        width: parent.width*.56; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
        text: !stage.host.studio.resonance ? "Поиск похожих песен выключен в настройках." :
              "Нет подтверждённых соседей. В Echo можно искать по исполнителю и альбому."
        color: "white"; style: Text.Outline; styleColor: "#b3152935"
    }
    Rectangle {
        id: rail
        anchors.bottom: parent.bottom
        width: parent.width; radius: 16
        color: Qt.alpha(Theme.sidebar,.97)
        height: visible ? trail.implicitHeight+12:0
        visible: stage.host.traveling && stage.rows.length>0
        Trail {
            id: trail
            anchors.centerIn: parent; width: parent.width-32
            compact: true; segmented: true
            tracks: stage.host.traveling && stage.visible ? stage.host.music.activeRoute : []
            current: tracks.length ? stage.indexNow : -1
            elapsed: visible ? stage.host.music.position : 0
            highlight: !rail.visible || !(stage.host.queueEntry || stage.host.highlightEntry) ? -1 :
                       stage.rows.findIndex(r=>r.entryId===(stage.host.queueEntry || stage.host.highlightEntry))
            onChoose: i=>stage.host.inspectQueue(i)
            onPlay: i=>stage.host.playItem(stage.rows[i])
        }
    }
    ActionButton {
        anchors.right: parent.right; anchors.top: commands.bottom; anchors.topMargin: 6
        visible: stage.nearby && !!stage.current.id && stage.current.id!==stage.host.focusKey
        objectName: "returnCenter"
        primary: true; symbol: "music"; text: "К текущей"
        onClicked: stage.host.near(stage.current.id,true)
    }
    Rectangle {
        id: drop
        objectName: "dropNext"
        visible: !!stage.dragging; color: stage.acceptDrop ? Theme.accent : Theme.sidebar; radius: 24; z: 15
        anchors.horizontalCenter: parent.horizontalCenter; y: parent.height*.61
        width: 245; height: 48
        Label { anchors.centerIn: parent; color: stage.acceptDrop ? Theme.accentText:Theme.text; text: "Поставить следующей" }
    }
    RoundSleeve {
        visible: !!stage.dragging; row: stage.dragging || ({}); resolution: 80; z: 18
        x: stage.pointer.x-25; y: stage.pointer.y-46; width: 50; height: width; opacity: .8
    }
}
