pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: picker
    objectName: "sourcePicker"
    required property var sources
    required property bool signedIn
    signal chosen(string key)
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(440, parent.width-36)
    height: Math.min(400, parent.height-24)
    padding: 18
    modal: true
    background: Rectangle { radius: 15; color: Theme.sidebar; border.color: Theme.line }
    header: RowLayout {
        Label {
            leftPadding: 20; topPadding: 15; bottomPadding: 5
            text: "Источник музыки"; color: Theme.text; font.weight: Font.DemiBold
            font.pixelSize: 24; Layout.fillWidth: true
        }
        ActionButton {
            text: "Закрыть"; symbol: "close"; iconOnly: true
            Layout.topMargin: 9; Layout.rightMargin: 12
            onClicked: picker.close()
        }
    }
    contentItem: ColumnLayout {
        spacing: 4
        Repeater {
            model: picker.visible && picker.sources ? picker.sources.options : []
            ItemDelegate {
                id: choice
                required property var modelData
                objectName: "source-"+modelData.key
                readonly property bool current: picker.signedIn && picker.sources?.selected===modelData.key
                Layout.fillWidth: true; Layout.fillHeight: true
                enabled: modelData.available
                Accessible.name: modelData.title+" · "+modelData.detail
                background: Rectangle {
                    color: choice.current ? Theme.selected : choice.hovered ? Theme.hover : "transparent"
                    radius: 8; border.color: Theme.accent; border.width: choice.visualFocus ? 2 : 0
                }
                padding: 9
                contentItem: RowLayout {
                    ColumnLayout {
                        spacing: 1
                        Label {
                            text: choice.modelData.title; color: choice.current ? Theme.accent : Theme.text
                            font.pixelSize: Theme.body; font.weight: Font.DemiBold
                        }
                        Label {
                            text: choice.modelData.detail; color: Theme.secondary
                            font.pixelSize: Theme.caption
                        }
                    }
                    Item { Layout.fillWidth: true }
                    Label { text: choice.current ? "✓" : choice.enabled ? "→" : ""; color: Theme.accent }
                }
                onClicked: {
                    const key=modelData.key
                    picker.close()
                    picker.chosen(key)
                }
            }
        }
        Label {
            Layout.fillWidth: true; topPadding: 7; color: Theme.secondary
            font.pixelSize: Theme.caption; wrapMode: Text.Wrap
            text: "При смене источника музыка остановится на паузе. Можно вернуться к очереди до выхода из приложения."
        }
    }
}
