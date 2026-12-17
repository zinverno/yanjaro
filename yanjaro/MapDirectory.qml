pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id: directory
    required property var camera
    required property var engine
    required property var travel
    required property string start
    readonly property var zone: camera.zone
    readonly property bool local: !!zone?.local
    readonly property var members: zone ? zone.members.filter(k=>camera.matches(camera.points[k])) : []
    readonly property var samples: {
        if(!zone)return []
        const keys=zone.reps.filter(k=>members.includes(k))
        for(let key of members) {
            if(keys.length>=3)break
            if(!keys.includes(key))keys.push(key)
        }
        return keys.slice(0,3)
    }
    signal inspect(string key)
    signal fromArea()
    signal endpoint(string key, bool first)
    signal cancelTrip()
    clip: true
    contentWidth: availableWidth
    onZoneChanged: contentItem.contentY=0
    ColumnLayout {
        width: directory.availableWidth-8; spacing: 7
        RowLayout {
            Label {
                text: !directory.zone ? "ПОСЛУШАТЬ ПРИМЕРЫ" : directory.local ? "НА КАРТЕ" : directory.zone.parent===undefined ? "ОБЛАСТЬ" : "ГРУППА"
                font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 1.4
                color: Theme.accent; Layout.fillWidth: true
            }
            ActionButton {
                text: "Закрыть"; symbol: "close"; iconOnly: true; visible: !!directory.zone
                objectName: "closeRegion"; onClicked: directory.camera.zone=null
            }
        }
        Label {
            visible: !directory.zone && !!directory.start; color: Theme.secondary; font.pixelSize: 13
            text: "Выберите область назначения."
            wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        ActionButton {
            text: "Отменить выбор финиша"
            visible: !directory.zone && !!directory.start
            onClicked: directory.cancelTrip()
        }
        ListView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(count*64,Math.max(175,directory.availableHeight-146))
            visible: !directory.zone
            clip: true
            reuseItems: true
            ScrollBar.vertical: ScrollBar {}
            model: directory.zone ? [] : directory.camera.world.areas || []
            delegate: ItemDelegate {
                id: choice
                required property var modelData
                required property int index
                objectName: "district"+index
                readonly property int count: directory.camera.matchCount(modelData)
                width: ListView.view.width-8
                readonly property var song: directory.camera.points[modelData.example]
                implicitHeight: 64; padding: 4
                ToolTip.visible: hovered && !example.hovered
                ToolTip.text: modelData.title + " · " + count + " тр."
                ToolTip.delay: 450
                opacity: count ? 1 : .45
                onClicked: { directory.camera.releaseCamera(); directory.camera.zone=modelData }
                onDoubleClicked: directory.camera.enterArea(modelData)
                Accessible.name: modelData.title+", "+count
                background: Rectangle { radius: 5; color: choice.hovered || choice.visualFocus ? Theme.hover : "transparent" }
                contentItem: RowLayout {
                    spacing: 9
                    ActionButton {
                        id: example
                        objectName: "example"+choice.index
                        text: "Слушать «"+(directory.camera.points[choice.modelData.example]?.title || "")+"»"
                        symbol: "play"; iconOnly: true; implicitWidth: 40; implicitHeight: 40
                        background: Item {
                            RoundSleeve { anchors.fill: parent; row: choice.song || ({}); resolution: 80 }
                            Rectangle {
                                anchors.fill: parent; color: Qt.alpha(Theme.sidebar,example.hovered?.91:.68)
                                radius: width/2; border.width: example.visualFocus?2:0; border.color: Theme.accent
                            }
                        }
                        enabled: !!directory.camera.points[choice.modelData.example]?.available &&
                                 directory.camera.matches(directory.camera.points[choice.modelData.example])
                        onClicked: directory.camera.play(choice.modelData.example)
                        ToolTip.visible: hovered || visualFocus
                        ToolTip.text: text
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                        Label {
                            Layout.fillWidth: true; text: choice.song?.title || ""; textFormat: Text.PlainText
                            font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight
                        }
                        Label {
                            Layout.fillWidth: true; text: choice.song?.artist || ""; textFormat: Text.PlainText
                            color: Theme.secondary; font.pixelSize: 12; elide: Text.ElideRight
                        }
                    }
                    Label { text: choice.count; color: Theme.secondary; font.pixelSize: 13 }
                }
            }
        }
        Label {
            visible: !directory.zone; color: Theme.secondary; font.pixelSize: 12
            text: "Близость на карте приблизительна."
            wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        ColumnLayout {
            visible: !!directory.zone
            Layout.fillWidth: true; spacing: 6
            Label {
                text: directory.local || directory.zone?.agreement ? directory.zone?.title || "" :
                      directory.camera.points[directory.zone?.example || directory.zone?.reps?.[0]]?.title || ""
                textFormat: Text.PlainText
                font.pixelSize: 23; font.weight: Font.DemiBold
                font.family: Theme.display; Layout.fillWidth: true; wrapMode: Text.Wrap
            }
            Label {
                text: (!directory.local && !directory.zone?.agreement ? "Смешанная подборка   ·   " : "")+directory.members.length+" тр."
                Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.secondary; font.pixelSize: 13
            }
            Label {
                text: directory.local ? "Все песни в момент открытия списка." : directory.zone?.evidence?.length ? directory.zone.sub+"  ·  "+directory.zone.agreement+" из "+directory.zone.members.length :
                      directory.zone ? "У песен разное звучание. Начните с примера." : ""
                visible: !!text; Layout.fillWidth: true; wrapMode: Text.Wrap
                color: Theme.secondary; font.pixelSize: 14
            }
            ActionButton {
                id: facts
                checkable: true; visible: !!directory.zone?.facts
                text: checked ? "Скрыть подробности" : "Почему вместе?"
            }
            Label {
                text: facts.checked && directory.zone?.facts ? (directory.camera.filterMask ? "Во всей области\n" : "")+directory.zone.technical+"\n"+directory.zone.facts : ""
                visible: !!text; Layout.fillWidth: true; wrapMode: Text.Wrap
                color: Theme.secondary; font.pixelSize: 12
            }
            RowLayout {
                Layout.fillWidth: true; Layout.topMargin: 3; spacing: 5
                ActionButton {
                    text: "Слушать все"; objectName: "listenRegion"; symbol: "play"; primary: true
                    enabled: directory.members.length>0
                    onClicked: directory.engine.listen(directory.members,directory.zone.title)
                }
                ActionButton {
                    visible: !directory.local; text: "Ближе"; symbol: "expand"; iconOnly: directory.width<246
                    objectName: "zoomRegion"
                    onClicked: directory.camera.enterArea(directory.zone)
                }
            }
            ActionButton {
                visible: !directory.local && !!directory.travel.intents
                objectName: "intentArea"; text: "Выбрать звучание"; symbol: "vibe"
                enabled: directory.members.length>0 && !directory.travel.busy
                onClicked: directory.fromArea()
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 4; visible: !directory.local
                ActionButton {
                    objectName: "regionStart"; visible: !directory.start; text: "Маршрут отсюда"; symbol: "map"; font.pixelSize: 13
                    enabled: directory.samples.length>0
                    onClicked: directory.endpoint(directory.samples[0],true)
                }
                ActionButton {
                    objectName: "regionFinish"; visible: !!directory.start; text: "Финиш здесь"; symbol: "forward"; font.pixelSize: 13
                    enabled: !!directory.start && directory.samples.length>0 && directory.samples[0]!==directory.start
                    onClicked: directory.endpoint(directory.samples[0],false)
                }
            }
            Label {
                text: directory.local ? "Песни в кадре" : directory.start ? "Из  "+(directory.camera.points[directory.start]?.title || "") :
                      "Песни области"
                Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 12; color: Theme.secondary
                textFormat: Text.PlainText
            }
            ListView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(count*53,Math.max(164,directory.availableHeight*.43))
                clip: true
                reuseItems: true
                ScrollBar.vertical: ScrollBar {}
                model: directory.members
                delegate: ItemDelegate {
                    id: track
                    required property string modelData
                    readonly property var song: directory.camera.points[modelData]
                    objectName: "sample"+modelData
                    implicitHeight: 53; width: ListView.view.width-9; padding: 3
                    onClicked: directory.inspect(modelData)
                    onDoubleClicked: directory.engine.play_one(modelData)
                    Accessible.name: "Показать "+(song?.title || "")
                    background: Rectangle { color: track.hovered || track.visualFocus ? Theme.hover : "transparent"; radius: 6 }
                    contentItem: RowLayout {
                        spacing: 8
                        Artwork { url: track.song?.cover || ""; label: track.song?.title || ""; Layout.preferredWidth: 34; Layout.preferredHeight: 34 }
                        ColumnLayout {
                            Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 1
                            Label { text: track.song?.title || ""; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText }
                            Label { text: track.song?.artist || ""; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight; color: Theme.secondary; textFormat: Text.PlainText }
                        }
                        ActionButton {
                            text: "Слушать "+(track.song?.title || "")
                            objectName: "hear"+track.modelData
                            iconOnly: true; symbol: "play"; implicitHeight: 32; implicitWidth: 32
                            onClicked: directory.engine.play_one(track.modelData)
                        }
                    }
                }
            }
        }
    }
}
