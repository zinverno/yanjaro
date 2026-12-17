pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: bar
    required property var music
    required property var viewState
    signal openRoute()
    signal changeDirection()
    readonly property bool narrow: width<910
    readonly property var trip: visible ? music.studio.journey.state : ({})
    spacing: width<800 ? 2 : 8

    Trail {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        summary: true
        compact: true
        tracks: bar.visible ? bar.music.activeRoute : []
        current: tracks.length ? bar.viewState.queueIndex : -1
        elapsed: bar.visible ? bar.music.position : 0
    }
    ActionButton {
        objectName: "returnTrip"
        text: bar.narrow ? "Маршрут" : "Открыть путешествие"
        symbol: "map"
        selected: true
        enabled: !bar.trip.busy && bar.music.studioFields.atlas
        onClicked: bar.openRoute()
    }
    ActionButton {
        objectName: "moreSounds"
        text: "Сменить направление"
        symbol: "vibe"
        visible: !!bar.trip.intents && !bar.viewState.journeyDone
        iconOnly: bar.narrow
        enabled: !bar.trip.busy && bar.music.studioFields.atlas
        onClicked: bar.changeDirection()
    }
    ActionButton {
        objectName: "endTrip"
        text: "Завершить"
        Accessible.name: "Завершить путешествие и продолжить очередь"
        ToolTip.text: Accessible.name
        ToolTip.visible: hovered || visualFocus
        symbol: "close"
        iconOnly: bar.width<1080
        onClicked: bar.music.studio.journey.leave()
    }
}
