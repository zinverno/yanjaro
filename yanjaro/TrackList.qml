pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
ListView {
    id: list
    required property var music
    required property var viewState
    signal explore(var row)
    property bool localInfo: false
    signal songInfo(string key)
    property string pageKey: viewState.pageKey
    readonly property var favoriteSnapshot: music.likesState
    property bool restoring: false
    objectName: "tracksList"
    clip: true
    reuseItems: true
    cacheBuffer: 0
    model: visible ? music.trackModel : null
    currentIndex: -1
    ScrollBar.vertical: ScrollBar {}
    function restore() {
        restoring = true
        Qt.callLater(function() {
            list.contentY = Math.max(0, Math.min(list.viewState.pageScroll, Math.max(0, list.contentHeight - list.height)))
            list.restoring = false
        })
    }
    onMovementEnded: if (visible && !restoring) music.save_scroll(contentY)
    onVisibleChanged: if (visible) restore()
    onContentYChanged: {
        if (!restoring && visible && moving) music.save_scroll(contentY)
        if (!restoring && moving && contentY + height > contentHeight - Theme.track * 5)
            music.more()
    }
    signal mapTrack(string key)
    function activate(row) {
        music.save_scroll(contentY)
        if (row.kind === "track") { if (row.available) music.play(row.id) }
        else music.open_entity(row.kind, row.id)
    }
    Dialog {
        id: evidence
        objectName: "routeEvidence"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(540, parent.width - 30)
        title: "Почему этот трек"
        padding: 18
        background: Rectangle { radius: 8; color: Theme.sidebar }
        header: Label { padding: 18; text: evidence.title; font.pixelSize: 22; font.weight: Font.DemiBold }
        modal: true
        property string explanation: ""
        property bool expanded: false
        onOpened: expanded=false
        readonly property var paragraphs: explanation.split("\n\n")
        height: Math.min(parent.height-26,header.height+footer.height+2*padding+body.implicitHeight)
        ScrollView {
            anchors.fill: parent; contentWidth: availableWidth; clip: true
            ColumnLayout {
                id: body; width: parent.width-12
                Label {
                    Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: Theme.reason(evidence.paragraphs[0])
                }
                ActionButton {
                    text: evidence.expanded ? "Скрыть подробности" : "Подробности подбора"
                    visible: evidence.paragraphs.length>1
                    onClicked: evidence.expanded=!evidence.expanded
                }
                Label {
                    visible: evidence.expanded
                    Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: evidence.paragraphs.slice(1).join("\n\n")
                }
            }
        }
        footer: DialogButtonBox { ActionButton { text: "Готово"; onClicked: evidence.close() } }
    }
    function explain(text: string) { evidence.explanation = text; evidence.open() }
    onPageKeyChanged: { evidence.close(); restore() }
    Keys.onReturnPressed: if (currentItem) activate(music.trackModel.at(currentIndex))
    Keys.onPressed: event => {
        if (currentItem && (event.key===Qt.Key_Menu || (event.key===Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier)))) {
            const delegate = currentItem as TrackRow
            if (delegate) delegate.menu()
            event.accepted=true
        }
    }
    Keys.onEnterPressed: if (currentItem) activate(music.trackModel.at(currentIndex))
    section.property: "section"
    section.delegate: Label { required property string section; text: section; height: section ? 38 : 0; font.bold: true; color: Theme.secondary; verticalAlignment: Text.AlignVCenter }

    delegate: TrackRow {}
    component TrackRow: ItemDelegate {
        id: row
        required property var entry
        readonly property var modelData: entry
        required property int index
        objectName: "trackRow" + index
        property bool currentTrack: modelData.kind === "track" && list.viewState.currentId === String(modelData.id).split(":")[0]
        width: ListView.view.width
        height: Theme.track + (modelData.reason ? 20 : 0)
        padding: Theme.small
        Accessible.name: modelData.title + ", " + modelData.detail + (currentTrack ? ", текущий трек" : "") + (modelData.reason ? ", " + modelData.reason : "")
        function menu() { if (modelData.kind==="track") trackMenu.popup() }
        onClicked: { list.currentIndex = index; list.forceActiveFocus(); list.activate(modelData) }
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: { if (row.modelData.kind === "track") trackMenu.popup() }
        }
        SongMenu {
            id: trackMenu
            objectName: "trackMenu"
            viewState: list.viewState
            onShowAlbum: list.music.open_entity("album", String(song.albumId))
            music: list.music; song: row.modelData; localInfo: list.localInfo
            onExplore: list.explore(song)
            onLocate: list.mapTrack(song.id)
            onInfo: list.songInfo(song.id)
        }
        background: Rectangle {
            color: row.currentTrack ? Theme.selected : row.hovered ? Theme.hover : "transparent"
            radius: Theme.radius / 2
            border.width: (row.ListView.isCurrentItem && list.activeFocus) ? 2 : 0
            border.color: Theme.accent

        }
        contentItem: RowLayout {
            spacing: Theme.gap
            Artwork {
                url: row.modelData.cover || ""; label: row.modelData.title || ""
                Layout.preferredWidth: 44; Layout.preferredHeight: 44
                Rectangle {
                    anchors.fill: parent; color: "#77000000"
                    visible: row.modelData.kind==="track" && !!row.modelData.available &&
                             (row.hovered || (row.ListView.isCurrentItem && list.activeFocus))
                    Label { anchors.centerIn: parent; color: "white"; text: "▶"; font.pixelSize: 18 }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                spacing: 3
                Label { text: row.modelData.title || ""; color: row.currentTrack ? Theme.accent : Theme.text; font.bold: row.currentTrack; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
                Label { visible: Boolean(row.modelData.reason); text: Theme.reason(row.modelData.reason); color: Theme.secondary; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true; textFormat: Text.PlainText
                    ToolTip.visible: reasonTip.hovered && truncated; ToolTip.text: text; HoverHandler { id: reasonTip }
                }
                EntityLinks { visible: row.modelData.kind === "track" && row.modelData.available; music: list.music; rowData: row.modelData; Layout.fillWidth: true }
                Label { visible: row.modelData.kind !== "track" || !row.modelData.available; text: (row.modelData.available ? "" : "Недоступен · ") + row.modelData.detail; color: Theme.secondary; font.pixelSize: Theme.caption; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
            }
            Button {
                id: release
                visible: list.width > 760 && !!row.modelData.albumTitle && !row.modelData.reason && list.viewState.entityKind !== "album"
                Layout.preferredWidth: list.width*.27
                flat: true
                enabled: !!row.modelData.albumId
                Accessible.name: "Альбом " + row.modelData.albumTitle
                contentItem: Label { text: row.modelData.albumTitle || ""; color: release.hovered ? Theme.accent : Theme.secondary; font.pixelSize: Theme.caption; elide: Text.ElideRight; textFormat: Text.PlainText; verticalAlignment: Text.AlignVCenter }
                background: Rectangle { color: "transparent"; border.width: release.visualFocus ? 1 : 0; border.color: Theme.accent }
                onClicked: list.music.open_entity("album", row.modelData.albumId)
            }
            Label {
                visible: row.currentTrack
                text: Theme.playbackLabel(list.viewState.playbackStatus)
                color: Theme.secondary
                font.pixelSize: Theme.caption
            }
            ActionButton {
                objectName: "whyButton"
                text: "Почему"
                visible: !!row.modelData.explanation
                onClicked: { evidence.explanation = row.modelData.explanation; evidence.open() }
            }
            ActionButton {
                visible: list.viewState.view === "resonance"
                text: "Найти похожие отсюда"; symbol: "vibe"; iconOnly: list.width<1140
                onClicked: list.explore(row.modelData)
            }
            LikeButton {
                snapshot: list.favoriteSnapshot
                music: list.music
                trackId: String(row.modelData.id || "")
                albumId: String(row.modelData.albumId || "")
                visible: row.modelData.kind === "track"
                Layout.preferredWidth: 36
                Layout.preferredHeight: 36
            }
            Rectangle {
                visible: list.width > 650 && row.modelData.level != null
                implicitWidth: 70; implicitHeight: 4; radius: 2; color: Theme.line
                Rectangle { width: parent.width*(row.modelData.level || 0); height: 4; radius: 2; color: Theme.accent }
                Accessible.name: "Энергия " + Math.round(100*(row.modelData.level || 0))
            }
            Label { visible: list.width > 520 && row.modelData.kind === "track"; text: row.modelData.available ? Theme.clock(row.modelData.duration) : "Недоступен"; color: Theme.secondary }
            ActionButton {
                objectName: "trackMenuButton"; symbol: "menu"; iconOnly: true; text: "Действия с треком"
                visible: row.modelData.kind === "track"
                onClicked: trackMenu.popup()
            }
        }
    }
    footer: Item {
        width: list.width
        height: list.viewState.more || list.viewState.pageStatus === "loading" ? 56 : 0
        ActionButton {
            anchors.centerIn: parent
            visible: list.viewState.more
            text: list.viewState.pageStatus === "loading" ? "Загружаем…" : "Показать ещё"
            enabled: list.viewState.pageStatus === "ready"
            onClicked: list.music.more()
        }
    }
}
