pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Templates as T
import QtQuick.Layouts
FocusScope {
    id: bar
    required property var music
    required property var viewState
    required property bool queueOpen
    required property bool pointerDown
    signal nowPlaying()
    signal settings()
    signal showQueue()
    signal focusTrack()
    objectName: "playerBar"
    implicitHeight: Theme.playerHeight
    readonly property real inset: width<900 ? 12 : width*.042
    readonly property int controlY: Math.round((height-21)/2)
    // Do not format off-screen text. Keep transport commands and IDs live.
    readonly property bool hasCurrent: !!viewState.currentId
    readonly property bool presenting: visible && !concealed
    readonly property string nextTitle: presenting ? viewState.nextTitle || "" : ""
    readonly property bool suggest: viewState.view==="home" && !!nextTitle
    readonly property bool pinned: music.studioFields.playerPinned
    readonly property T.Control focused: activeFocus ? Window.activeFocusItem as T.Control : null
    readonly property bool keyFocus: !!focused?.visualFocus
    function containsPoint(x: real, y: real): bool {
        // The map uses the space behind the hidden player. Keep only the edge live there.
        return y >= height+anchors.bottomMargin-8 ||
               (!(hidden && viewState.view==="atlas") && y >= 0 && x >= inset && x < width-inset)
    }
    readonly property bool overPanel: pointer.hovered && containsPoint(pointer.point.position.x,pointer.point.position.y)
    readonly property bool interacting: Window.active && (overPanel ||
        pointerDown || seek.pressed || volume.pressed || keyFocus)
    readonly property bool held: pinned || queueOpen || interacting ||
        !!viewState.playerError || !!viewState.stationError || !!viewState.likeError
    property bool hidden: false
    readonly property bool concealed: hidden && surface.opacity===0
    function reveal() {
        hidden=false
        if (!held && visible) idle.restart()
        else idle.stop()
    }
    function focusControls() {
        reveal()
        if (playPause.enabled) playPause.forceActiveFocus(Qt.TabFocusReason)
        else pin.forceActiveFocus(Qt.TabFocusReason)
    }
    activeFocusOnTab: hidden
    onActiveFocusChanged: if (activeFocus && hidden) focusControls()
    Keys.onEscapePressed: event => {
        event.accepted = !queueOpen && !pinned
        if (event.accepted) {
            focus=false
            if (!held) { idle.stop(); hidden=true }
        }
    }
    // Revealing changes the active strip. Let the hover binding settle first.
    onHeldChanged: Qt.callLater(reveal)
    onVisibleChanged: reveal()
    Component.onCompleted: reveal()
    Timer { id: idle; interval: 3800; onTriggered: if (!bar.held) bar.hidden=true }
    // Observe the parent, so child buttons keep their own hover and pointer grabs.
    HoverHandler { id: pointer; margin: bar.anchors.bottomMargin; blocking: false }
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: bar.viewState.view==="atlas" ? 4-bar.anchors.bottomMargin : 3-bar.anchors.bottomMargin*.5
        width: 58; height: 4; radius: 2; color: Theme.secondary
        opacity: bar.hidden ? .65 : 0
        Behavior on opacity { enabled: Theme.motion; NumberAnimation { duration: 130 } }
    }
    Item {
        anchors.fill: parent
        id: surface
        objectName: "playerSurface"
        enabled: !bar.hidden || opacity>0
        opacity: bar.hidden ? 0 : 1
        transform: Translate { y: Theme.motion ? (1-surface.opacity)*12 : 0 }
        Behavior on opacity {
            enabled: Theme.motion
            NumberAnimation { duration: bar.hidden ? 220 : 135; easing.type: Easing.OutQuad }
        }
        RowLayout {
            id: metadata
            objectName: "playerMetadata"
            anchors.left: parent.left; anchors.leftMargin: bar.inset
            y: bar.controlY-height/2
            width: Math.max(100,bar.width/2-bar.inset-center.width/2-9)
            spacing: 5
            ActionButton {
                objectName: "queueButton"; symbol: "up-next"
                iconOnly: bar.hasCurrent || bar.width<880
                text: "Очередь"; onClicked: bar.showQueue()
            }
            LikeButton {
                music: bar.music
                trackId: bar.presenting ? String(bar.viewState.currentId || "") : ""
                albumId: bar.presenting ? String(bar.viewState.currentRow.albumId || "") : ""
            }
            Label {
                visible: bar.suggest && bar.width>810
                text: "Далее"; color: Theme.secondary; font.pixelSize: bar.width>1200?16:13
            }
            Button {
                id: credit
                objectName: "expandTrack"
                Layout.fillWidth: true; Layout.minimumWidth: 0
                enabled: bar.hasCurrent
                implicitHeight: 40
                Accessible.name: bar.suggest?"Открыть очередь":"Сейчас играет"
                contentItem: Label {
                    text: !bar.presenting || !credit.enabled ? "" : bar.suggest ? bar.nextTitle+"   ↗" : bar.viewState.current
                    font.pixelSize: bar.width>1200?18:14; font.weight: Font.Bold
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    verticalAlignment: Text.AlignVCenter
                }
                ToolTip.visible: hovered && enabled
                ToolTip.text: !bar.presenting ? "" : bar.suggest ? "В очереди · "+bar.nextTitle : bar.viewState.current+" · "+bar.viewState.artist
                onClicked: bar.suggest ? bar.showQueue():bar.nowPlaying()
                background: Rectangle { radius: 8; color: credit.hovered ? Theme.hover : "transparent"; border.width: credit.visualFocus ? 2 : 0; border.color: Theme.accent }
            }
        }
        Row {
            id: center
            objectName: "playerCenter"
            anchors.horizontalCenter: parent.horizontalCenter
            y: bar.controlY-height/2
            spacing: bar.width < 900 ? 2 : Math.max(10,bar.width*.015)
                ActionButton { objectName: "shuffleButton"; anchors.verticalCenter: parent.verticalCenter; symbol: "shuffle"; iconOnly: true; selected: bar.viewState.shuffle; text: bar.viewState.onJourney ? "Маршрут сохраняет порядок переходов" : bar.viewState.finiteQueue ? (bar.viewState.shuffle ? "Выключить перемешивание" : "Перемешать оставшиеся треки") : "Перемешивание доступно для конечной очереди"; enabled: bar.viewState.finiteQueue && !bar.viewState.onJourney; onClicked: bar.music.set_shuffle(!bar.viewState.shuffle) }
                ActionButton { objectName: "previousButton"; anchors.verticalCenter: parent.verticalCenter; icon.width: 24; icon.height: 24; symbol: "previous"; iconOnly: true; text: "Предыдущий трек"; enabled: bar.viewState.canPrevious; onClicked: bar.music.previous_track() }
                ActionButton {
                    id: playPause
                    objectName: "pauseButton"
                    implicitWidth: Math.min(68,bar.height-22); implicitHeight: implicitWidth; icon.width: width*.38; icon.height: width*.38
                    symbol: bar.viewState.playbackStatus === "playing" || bar.viewState.playbackStatus === "buffering" || (bar.viewState.loading && !bar.viewState.desiredPaused) ? "pause" : "play"
                    iconOnly: true
                    primary: true
                    text: !bar.presenting ? (symbol==="pause" ? "Пауза" : "Продолжить") : bar.viewState.playbackStatus==="error" ? "Повторить воспроизведение" : bar.viewState.loading ? (bar.viewState.desiredPaused ? "Продолжить после загрузки" : "Пауза после загрузки") : symbol === "pause" ? "Пауза" : "Продолжить"
                    enabled: bar.hasCurrent && bar.viewState.ready
                    onClicked: bar.music.pause()
                }
                ActionButton { objectName: "nextButton"; anchors.verticalCenter: parent.verticalCenter; icon.width: 24; icon.height: 24; symbol: "next"; iconOnly: true; text: "Следующий трек"; enabled: bar.viewState.canNext; onClicked: bar.music.next_track() }
                ActionButton { objectName: "repeatButton"; anchors.verticalCenter: parent.verticalCenter; symbol: bar.viewState.repeatMode === "Track" ? "repeat-one" : "repeat"; iconOnly: true; selected: bar.viewState.repeatMode !== "None"; text: !bar.viewState.finiteQueue ? "Повтор доступен для конечной очереди" : "Повтор: " + ({None: "выключен", Playlist: "вся очередь", Track: "один трек"})[bar.viewState.repeatMode]; enabled: bar.viewState.finiteQueue; onClicked: bar.music.cycle_repeat() }
        }
        RowLayout {
                anchors.left: parent.left; anchors.right: parent.right
                anchors.leftMargin: bar.inset-24; anchors.rightMargin: bar.inset
                anchors.bottom: parent.bottom
                spacing: 13
                StableClock { objectName: "elapsedClock"; pixelSize: bar.width>=1200 ? 15:12; description: qsTr("Прошло"); seconds: bar.presenting && bar.viewState.currentId ? Math.floor(seek.pressed ? seek.value : bar.music.position) : -1 }
                RailSlider {
                    id: seek
                    objectName: "seekSlider"
                    Layout.fillWidth: true
                    from: 0
                    to: bar.presenting ? Math.max(1, bar.viewState.duration) : 1
                    enabled: bar.presenting && bar.viewState.loaded && bar.viewState.seekable
                    Accessible.name: "Позиция воспроизведения"
                    Binding { target: seek; property: "value"; value: bar.music.position; when: bar.presenting && !seek.pressed }
                    onPressedChanged: if (!pressed) bar.music.seek(value)
                    Keys.onLeftPressed: bar.music.seek(Math.max(0, bar.music.position - 5))
                    Keys.onRightPressed: bar.music.seek(Math.min(bar.viewState.duration, bar.music.position + 5))
                }
                StableClock { objectName: "durationClock"; pixelSize: bar.width>=1200 ? 15:12; description: qsTr("Длительность"); seconds: bar.presenting ? Math.floor(bar.viewState.duration || -1) : -1 }
        }
        BusyIndicator { anchors.bottom: parent.bottom; anchors.bottomMargin: 2; anchors.horizontalCenter: parent.horizontalCenter; running: bar.presenting && (bar.viewState.loading || bar.viewState.buffering); visible: running; width: 16; height: 16 }
        RowLayout {
            id: volumeControls
            objectName: "volumeControls"
            anchors.right: parent.right
            anchors.rightMargin: bar.inset
            y: bar.controlY-height/2
            spacing: 4
            ActionButton { objectName: "muteButton"; symbol: bar.viewState.muted ? "muted" : "volume"; iconOnly: true; text: bar.viewState.muted ? "Включить звук" : "Выключить звук"; enabled: bar.viewState.ready; onClicked: bar.music.mute() }
            RailSlider {
                id: volume
                objectName: "volumeSlider"
                visible: bar.width>=850; Layout.preferredWidth: bar.width < 1100 ? 68 : 100
                from: 0; to: 100; stepSize: 1
                enabled: bar.viewState.ready
                Accessible.name: "Громкость"
                Binding { target: volume; property: "value"; value: bar.viewState.volume; when: !volume.pressed }
                onMoved: bar.music.volume(value)
                ToolTip.visible: hovered || pressed
                ToolTip.text: Math.round(value) + "%"
            }
            ActionButton { objectName: "soundSettings"; text: "Настройки"; symbol: "tune"; iconOnly: true; onClicked: bar.settings() }
            ActionButton {
                id: pin; objectName: "pinPlayer"
                symbol: "pin"; iconOnly: true; selected: bar.pinned
                text: bar.pinned ? "Автоматически скрывать плеер" : "Закрепить плеер"
                onClicked: bar.music.studio.option("playerPinned",!bar.pinned)
            }
        }
    }
}
