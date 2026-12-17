pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FocusScope {
    id: listening
    objectName: "solitude"
    required property var music
    required property var viewState
    required property var studio
    signal leave()
    property bool revealed: true
    readonly property real gap: Math.min(width*.046,height*.069)
    function reveal(keyboard) {
        revealed=true
        if(keyboard)play.forceActiveFocus(Qt.TabFocusReason)
        hide.restart()
    }
    Timer {
        id: hide
        interval: 3800
        onTriggered: {
            if(seek.pressed || play.hovered || exitView.hovered || seek.hovered || play.visualFocus || seek.visualFocus || exitView.visualFocus)restart()
            else listening.revealed=false
        }
    }
    onVisibleChanged: if(visible)reveal(false);else hide.stop()
    HoverHandler {
        property point previous
        onPointChanged: {
            if(!listening.visible || previous===point.position)return
            previous=point.position
            listening.reveal(false)
        }
    }
    TapHandler { onTapped: listening.reveal(false) }
    Keys.onPressed: event=> { reveal(false);event.accepted=false }
    Item {
        anchors.fill: parent
        opacity: listening.revealed ? 1:0
        enabled: listening.revealed
        Behavior on opacity { enabled: Theme.motion; NumberAnimation { duration: 230 } }
        Label {
            x: listening.gap; y: listening.gap
            width: parent.width*.75; elide: Text.ElideRight; textFormat: Text.PlainText
            text: listening.visible ? listening.viewState.current+"    "+listening.viewState.artist : ""
            font.pixelSize: Math.min(28,Math.max(18,parent.width*.016))
        }
        ActionButton {
            id: exitView
            anchors.right: parent.right; anchors.rightMargin: listening.gap; y: listening.gap-5
            text: "Вернуться · Esc"; symbol: "expand"; iconOnly: true; onClicked: listening.leave()
        }
        RowLayout {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom; anchors.bottomMargin: listening.gap*.72
            ActionButton {
                id: play
                objectName: "soloPlay"
                text: symbol==="pause"?"Пауза":"Продолжить"
                symbol: listening.viewState.paused?"play":"pause"; iconOnly: true
                enabled: listening.viewState.canPause
                onClicked: listening.music.pause()
            }
            RailSlider {
                id: seek
                Layout.preferredWidth: Math.min(310,listening.width*.24)
                Accessible.name: "Позиция воспроизведения"
                to: listening.visible ? Math.max(1,listening.viewState.duration) : 1
                enabled: listening.visible && listening.viewState.loaded && listening.viewState.seekable
                Binding { target: seek; property: "value"; value: listening.music.position; when: listening.visible && !seek.pressed }
                onPressedChanged: if(!pressed)listening.music.seek(value)
                Keys.onLeftPressed: listening.music.seek(Math.max(0,value-5))
                Keys.onRightPressed: listening.music.seek(Math.min(to,value+5))
            }
            StableClock { seconds: Math.floor(seek.value); pixelSize: 16; description: "Прошло" }
        }
    }
}
