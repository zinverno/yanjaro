pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Menu {
    id: menu
    required property var music
    required property var viewState
    // Delegates can be recycled or replaced while a queue advances.
    property string openedFor: ""
    onAboutToShow: openedFor=song.id || ""
    onSongChanged: if (visible && song.id!==openedFor) close()
    signal showAlbum()
    required property var song
    required property bool localInfo
    signal explore()
    signal locate()
    signal info()
    readonly property bool editable: !!song.available && viewState.finiteQueue && !viewState.onJourney
    component Entry: MenuItem {
        height: visible ? implicitHeight : 0
    }
    Entry {
        text: "Перейти к альбому"; visible: !!menu.song.albumId
        enabled: visible
        onTriggered: menu.showAlbum()
    }
    Entry {
        objectName: "insertNext"; text: "Играть следующей"
        enabled: menu.editable && menu.song.id.split(":")[0]!==menu.viewState.currentId
        onTriggered: menu.music.play_next(menu.song)
    }
    Entry {
        objectName: "appendTrack"; text: "В конец очереди"
        enabled: menu.editable
        onTriggered: menu.music.enqueue([menu.song])
    }
    Entry {
        text: "Найти похожие"; objectName: "songSimilar"
        visible: menu.music.studioFields.resonance && !!menu.song.available
        enabled: visible
        onTriggered: menu.explore()
    }
    Entry {
        text: "На карте"; objectName: "songOnMap"
        visible: menu.music.studioFields.atlas
        enabled: visible
        onTriggered: menu.locate()
    }
    Entry {
        text: "О композиции"; visible: menu.localInfo
        enabled: visible
        onTriggered: menu.info()
    }
}
