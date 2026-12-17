pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    required property var host
    readonly property var song: host.chosen
    readonly property var edit: host.edit
    readonly property var line: host.line
    readonly property int index: song.entryId ? line.findIndex(r=>r.entryId===song.entryId) : -1
    readonly property bool waiting: !!edit.target
    readonly property bool ready: waiting && !!edit.rows.length
    readonly property bool playing: index>=0 && index===host.indexNow
    readonly property bool narrow: host.width<935
    // Both queues share the current song, its successor and possibly more.
    readonly property int common: {
        let n=0
        while(n<edit.rows.length && line[host.indexNow+2+n]?.id===edit.rows[n].id)n++
        return n
    }
    readonly property int removed: Math.max(0,line.length-host.indexNow-2-common)
    readonly property int added: edit.rows.length-common
    readonly property real remaining: {
        if(!ready)return 0
        const fixed=line.slice(host.indexNow,host.indexNow+2)
        return Math.max(0,[...fixed,...edit.rows].reduce((s,r)=>s+r.duration,0)-host.music.position)
    }
    function status() {
        if (playing) return "В плеере"
        if(index<0)return "Вне очереди"
        if(index<host.indexNow)return "Ранее в очереди"
        const lead=line.slice(host.indexNow,index)
        if(lead.some(r=>!r.duration))return "В очереди · "+(index+1)
        return (index===host.indexNow+1 ? "Дальше" : "№ "+(index+1))+" · через "+
                Theme.clock(Math.max(0,lead.reduce((s,r)=>s+r.duration,0)-host.music.position))
    }
    function request() {
        if(via.visible && via.enabled && song.id && !waiting) host.live.preview(song.id)
    }
    opacity: song.id || edit.undo ? 1:0
    visible: opacity>0 && host.visible
    enabled: !!song.id || !!edit.undo
    Behavior on opacity { enabled: Theme.motion; NumberAnimation { duration: 125 } }
    color: Theme.sidebar; radius: 19; border.color: Theme.line
    width: Math.min(host.width,song.id ? 850:380)
    height: !song.id ? 48:68
    Rectangle {
        anchors.right: parent.right
        width: Math.min(parent.width,panel.host.width*.57); height: 65; radius: 18
        anchors.bottom: parent.top; anchors.bottomMargin: 4
        visible: panel.waiting
        color: Theme.sidebar; border.color: Theme.line
        Column {
            anchors.fill: parent; anchors.margins: 11; spacing: 4
            Label {
                width: parent.width; textFormat: Text.PlainText
                elide: Text.ElideRight; font.weight: Font.DemiBold
                text: panel.edit.loading ? "Ищем путь · очередь играет без изменений" :
                      !panel.ready ? panel.edit.note || "Подходящий путь не найден" :
                      "Осталось "+Theme.clock(panel.remaining)+"   ·   Заменим "+panel.removed+" на "+panel.added+
                      "   ·   Финиш — "+panel.song.title
            }
            Label {
                width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight
                color: Theme.secondary; font.pixelSize: 13
                text: panel.ready ? "После «"+panel.line[Math.min(panel.line.length-1,panel.host.indexNow+1+panel.common)]?.title+"»"+
                      (panel.added ? "   →   "+panel.edit.rows.slice(panel.common,panel.common+3).map(r=>r.title).join("   →   ")+(panel.added>3 ? "   →   …" : "") : panel.removed ? " — финиш" : " порядок тот же") :
                      "Текущая песня, очередь и пауза сохраняются"
            }
        }
    }
    RowLayout {
        anchors.fill: parent; anchors.margins: 9; spacing: 6
        visible: !!panel.song.id
        RoundSleeve {
            row: panel.song; resolution: 80
            Layout.preferredHeight: 44; Layout.preferredWidth: 44
        }
        ColumnLayout {
            spacing: 0
            Layout.fillWidth: true; Layout.minimumWidth: 0
            Label { text: panel.visible ? panel.status()+(panel.song.reason ? panel.song.mutual ? "  ·  Echo и Atlas":"  ·  Echo":"") : ""; color: Theme.accent; font.pixelSize: 11 }
            Label {
                Layout.fillWidth: true; font.weight: Font.Bold; textFormat: Text.PlainText; elide: Text.ElideRight
                text: panel.song.title || ""
            }
            Label {
                Layout.fillWidth: true; font.pixelSize: 12; color: Theme.secondary; elide: Text.ElideRight
                textFormat: Text.PlainText; text: panel.song.artist || ""
            }
        }
        ActionButton {
            objectName: "choicePlay"; text: "Играть"; symbol: "play"; primary: true
            enabled: !!panel.song.available; iconOnly: panel.narrow
            onClicked: panel.host.playItem(panel.song)
        }
        ActionButton {
            objectName: "choiceNext"; text: "Следующей"; symbol: "up-next"
            visible: !panel.playing && panel.host.indexNow>=0
            enabled: !!panel.song.available && panel.index!==panel.host.indexNow+1 && !panel.host.travel.busy
            onClicked: panel.host.live.next(panel.song.id,panel.song.entryId || "")
        }
        ActionButton {
            objectName: "choiceNear"; text: "Похожие"; symbol: "vibe"
            visible: panel.host.studio.resonance && (panel.host.modeIndex!==1 || panel.host.focusKey!==panel.song.id)
            iconOnly: panel.narrow
            onClicked: panel.host.similar(panel.song)
        }
        ActionButton {
            id: pile
            objectName: "overlap"
            readonly property var others: panel.host.modeIndex===2 && panel.song.id && !panel.host.camera.manualInput ?
                                               panel.host.camera.underneath(panel.song.id) : []
            visible: others.length>0
            text: "Ещё "+others.length+" здесь"
            onClicked: {
                const camera=panel.host.camera
                const n=camera.points[panel.song.id]
                overlay.rows=[n,...others]
                camera.remember()
                camera.releaseCamera()
                camera.automatic=false
                camera.fly(n.x,n.y,Math.min(Math.max(260,camera.fitScale*8),camera.span*2),230)
                overlay.open()
            }
            Popup {
                id: overlay
                property var rows: []
                width: 276; height: Math.min(290, rows.length*46+56)
                y: -height-6; x: -width/2+pile.width/2
                margins: 10; padding: 10
                background: Rectangle { radius: 16; color: Theme.sidebar }
                ColumnLayout {
                    anchors.fill: parent
                    Label { text: "В этой точке карты"; font.weight: Font.DemiBold }
                    ListView {
                        Layout.fillWidth:true; Layout.fillHeight:true
                        clip:true; model:overlay.rows
                        ScrollBar.vertical: ScrollBar {}
                        delegate: ItemDelegate {
                            id: clusterSong
                            required property var modelData
                            width:ListView.view.width; height:46
                            text: modelData.title+" · "+modelData.artist
                            contentItem: Label {text:clusterSong.text; elide:Text.ElideRight; textFormat:Text.PlainText}
                            onClicked: {
                                overlay.close()
                                panel.host.center(modelData)
                                panel.host.choose(modelData)
                            }
                        }
                    }
                }
            }
        }
        ActionButton {
            objectName: "choiceMap"; visible: panel.host.modeIndex===1
            text: "На карте"; symbol: "map"; iconOnly: true
            onClicked: panel.host.locateChoice()
        }
        ActionButton {
            id: via
            objectName: "steer"
            Layout.preferredWidth: iconOnly ? Theme.button : 140
            text: panel.edit.loading ? "Подбор…" : panel.ready ? "Применить" : "Вести сюда"
            symbol: "map"; iconOnly: panel.host.width<700
            visible: panel.host.modeIndex!==1 && !panel.playing && panel.host.indexNow>=0 &&
                     panel.host.travel.boundaries && panel.index!==panel.host.indexNow+1
            enabled: !!panel.song.available && !panel.host.travel.busy && (!panel.ready || panel.added+panel.removed>0)
            onHoveredChanged: if(hovered)panel.request()
            onVisualFocusChanged: if(visualFocus)panel.request()
            onClicked: {
                if(panel.ready)panel.host.live.accept()
                else panel.request()
            }
        }
        ActionButton { objectName: "clearChoice"; text: "Снять выбор"; iconOnly: true; symbol: "close"; onClicked: panel.host.clearChoice() }
    }
    RowLayout {
        anchors.centerIn: parent; visible: !panel.song.id && !!panel.edit.undo
        Label { text: "Продолжение изменено"; font.pixelSize: 13 }
        ActionButton { objectName: "undoQueue"; text: "Отменить"; symbol: "back"; onClicked: panel.host.live.undo() }
        ActionButton { text: "Закрыть"; symbol: "close"; iconOnly: true; onClicked: panel.host.live.forgetUndo() }
    }
}
