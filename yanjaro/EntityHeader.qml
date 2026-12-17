pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
RowLayout {
    id: header
    required property var music
    required property var viewState
    property var info: visible ? music.content.meta : ({})
    property bool artist: viewState.entityKind === "artist"
    property bool shortView: Window.height < 630
    spacing: shortView ? 16 : 28
    Artwork {
        label: header.info.title || "Sareo"
        url: header.info.cover || ""
        Layout.preferredWidth: header.shortView ? 104 : Window.width < 950 ? 150 : 208
        Layout.preferredHeight: Layout.preferredWidth
    }
    ColumnLayout {
        Layout.fillWidth: true; Layout.minimumWidth: 0
        spacing: header.shortView ? 5 : 12
        Label {
            text: header.artist ? "ИСПОЛНИТЕЛЬ" : ["АЛЬБОМ", header.info.artist || "", header.info.year || ""].filter(Boolean).join("   /   ")
            color: Theme.accent; font.pixelSize: 12; font.letterSpacing: 1.4
            textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true
        }
        Label {
            text: header.info.title || ""; font.pixelSize: header.shortView ? 28 : Window.width < 950 ? 36 : 54
            font.weight: Font.DemiBold; font.letterSpacing: -1
            textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true
        }
        RowLayout {
            ActionButton { text: "Слушать"; symbol: "play"; primary: true; enabled: header.visible && header.music.content.rows.some(r => r.kind === "track" && r.available); onClicked: header.music.play_page() }
            ActionButton { visible: header.artist; text: "Все альбомы"; enabled: !!header.info.id; onClicked: header.music.open_entity("artist-albums", header.info.id) }
        }
        ListView {
            visible: !header.shortView && count > 0
            Layout.fillWidth: true; implicitHeight: 40
            orientation: ListView.Horizontal
            clip: true; spacing: 16
            model: header.info.albums || []
            delegate: ItemDelegate {
                id: release
                required property var modelData
                width: 184; height: 40; padding: 2; text: modelData.title
                contentItem: RowLayout {
                    Artwork { label: release.modelData.title; url: release.modelData.cover || ""; Layout.preferredWidth: 36; Layout.preferredHeight: 36 }
                    Label { text: release.text; elide: Text.ElideRight; Layout.fillWidth: true; textFormat: Text.PlainText }
                }
                onClicked: header.music.open_entity("album", modelData.id)
            }
        }
    }
}
