pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
RowLayout {
    id: links
    required property var music
    required property var rowData
    property bool showAlbum: false
    property int typeSize: Theme.caption
    readonly property bool menuOpen: artists.visible
    spacing: Theme.small
    Button {
        id: artist
        focusPolicy: Qt.TabFocus
        objectName: "artistLink"
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.maximumWidth: implicitContentWidth+2
        implicitHeight: Math.max(22,links.typeSize*1.35)
        padding: 0
        flat: true
        text: links.rowData.artist || links.rowData.detail || ""
        ToolTip.visible: hovered && text.length>0
        ToolTip.delay: 600
        ToolTip.text: text
        enabled: (links.rowData.artists || []).length > 0
        Accessible.name: "Открыть исполнителя: " + text
        contentItem: Label { text: artist.text; color: artist.hovered ? Theme.accent : Theme.secondary; font.underline: artist.hovered; font.pixelSize: links.typeSize; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText }
        background: Rectangle { color: "transparent"; border.width: artist.visualFocus ? 1 : 0; border.color: Theme.accent; radius: 3 }
        onClicked: {
            if (links.rowData.artists.length === 1) links.music.open_entity("artist", links.rowData.artists[0].id)
            else artists.open()
        }
        Menu {
            id: artists
            Repeater {
                // A single credit opens directly. Build the choices only for an open menu.
                model: artists.visible ? links.rowData.artists || [] : null
                MenuItem { required property var modelData; text: modelData.title; onTriggered: links.music.open_entity("artist", modelData.id) }
            }
        }
    }
    Label { visible: album.visible; text: "·"; color: Theme.secondary; font.pixelSize: links.typeSize }
    Button {
        id: album
        focusPolicy: Qt.TabFocus
        objectName: "albumLink"
        visible: links.showAlbum && Boolean(links.rowData.albumId) && links.width > 280
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.maximumWidth: implicitContentWidth+2
        implicitHeight: artist.implicitHeight
        padding: 0
        flat: true
        text: links.rowData.albumTitle || "Альбом"
        Accessible.name: "Открыть альбом: " + text
        ToolTip.visible: hovered; ToolTip.text: text; ToolTip.delay: 600
        contentItem: Label { text: album.text; color: album.hovered ? Theme.accent : Theme.secondary; font.underline: album.hovered; font.pixelSize: links.typeSize; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText }
        background: Rectangle { color: "transparent"; border.width: album.visualFocus ? 1 : 0; border.color: Theme.accent; radius: 3 }
        onClicked: links.music.open_entity("album", links.rowData.albumId)
    }
    Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }
}
