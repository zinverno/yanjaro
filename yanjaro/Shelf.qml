pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: shelf
    required property var music
    required property var viewState
    property bool expanded: false
    signal focusTrack()
    signal around(string key)
    signal soundInfo(string key)
    property string sourceTitle: ""
    signal savedTrips()
    signal openRoute()
    signal requestSound(string key)
    readonly property var travel: visible && local && !library ? music.studio.journey.state : ({})
    readonly property bool canChoose: !library && local && music.studioFields.atlas && !!travel.intents
    property bool libraryInfo: false
    readonly property bool local: !!viewState.local
    readonly property string collection: local ? "files" : "likes"
    signal route(var song)
    property bool library: viewState.view === "library"
    property bool artists: false
    property bool small: height < (canChoose ? 516 : 460)
    property int columns: Math.max(3, Math.floor((width+20)/180))
    property real span: (width+20)/(library ? columns : Math.max(2,Math.floor(width/270)))
    property var entries: {
        let out = [], seen = new Set()
        for (let r of music.shelf) {
            if (!r.available) continue
            if (!library) { out.push(r); continue }
            let items = artists ? (r.artists || []) : [{ id:r.albumId, title:r.albumTitle }]
            for (let a of items) {
                if (!a.id || seen.has(a.id)) continue
                seen.add(a.id)
                out.push({id:a.id, title:a.title || "Альбом", artist:artists ? "Исполнитель" : r.artist, cover:r.cover, kind:artists ? "artist" : "album"})
            }
        }
        return out
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: shelf.small ? 6 : 14
        Item {
            id: feature
            visible: !shelf.library
            Layout.fillWidth: true
            Layout.fillHeight: true
            readonly property bool current: !!shelf.viewState.currentId
            readonly property bool wave: shelf.viewState.stationId === "user:onyourwave"
            readonly property var song: current ? shelf.viewState.currentRow : shelf.viewState.waveActive ? ({}) : shelf.entries[0] || ({})
            readonly property string status: shelf.viewState.playbackStatus
            readonly property bool live: current && (status==="playing" || status==="buffering" || status==="loading")
            readonly property bool explore: !!song.id && shelf.music.studioFields.resonance
            readonly property bool tiny: height < 240

            Column {
                id: copy
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: parent.width*.027
                width: parent.width*.398
                spacing: feature.tiny ? 6 : Math.min(17,feature.height*.035)
                Row {
                    spacing: 10
                    ActionButton {
                        id: options
                        objectName: "heroContext"
                        text: feature.current ? "Мой путь" : shelf.sourceTitle || "Моя музыка"
                        symbol: "vibe"
                        font.pixelSize: feature.tiny?13:Math.min(21,Math.max(16,shelf.width*.013))
                        font.weight: Font.Bold
                        implicitHeight: feature.tiny?28:40
                        leftPadding: 1; rightPadding: 4; implicitWidth: Math.min(copy.width*.76,implicitContentWidth+5)
                        onClicked: choices.open()
                        Menu {
                            id: choices
                            MenuItem {
                                text: "Открыть путь"; objectName: "returnTrip"; enabled: shelf.music.studioFields.atlas
                                onTriggered: shelf.openRoute()
                            }
                            MenuItem {
                                text: shelf.viewState.onJourney ? "Сменить направление" : "Подобрать музыку"
                                objectName: "moreSounds"
                                visible: shelf.canChoose; height: visible ? implicitHeight:0
                                onTriggered: shelf.requestSound("")
                            }
                            Repeater {
                                model: shelf.canChoose && !shelf.viewState.onJourney && feature.current ? [["work","Для работы"],["calm","Выдохнуть"],["charge","Взбодриться"]] : []
                                MenuItem {
                                    required property var modelData
                                    objectName: "quick_"+modelData[0]; text: modelData[1]+"  ·  30 мин"
                                    enabled: !shelf.travel.busy
                                    onTriggered: shelf.requestSound(modelData[0])
                                }
                            }
                            MenuItem {
                                objectName: "homeSaved"; text: "Сохранённые пути"
                                visible: !!shelf.travel.saved?.length; height: visible?implicitHeight:0
                                onTriggered: shelf.savedTrips()
                            }
                            MenuItem {
                                objectName: "endTrip"; text: "Завершить и оставить очередь"
                                visible: shelf.viewState.onJourney; height: visible?implicitHeight:0
                                onTriggered: shelf.music.studio.journey.leave()
                            }
                            MenuSeparator {}
                            MenuItem {
                                objectName: "albumLink"; text: "К альбому"
                                visible: !!feature.song.albumId; height: visible?implicitHeight:0
                                onTriggered: shelf.music.open_entity("album",feature.song.albumId)
                            }
                            MenuItem {
                                objectName: "openDiagnostic"; text: "О песне"
                                visible: shelf.libraryInfo && !!feature.song.id; height: visible?implicitHeight:0
                                onTriggered: shelf.soundInfo(feature.song.id)
                            }
                            MenuItem {
                                text: shelf.expanded?"Свернуть подборки":"Открыть подборки"
                                visible: !shelf.small && !!shelf.entries.length; height: visible?implicitHeight:0
                                onTriggered: shelf.expanded=!shelf.expanded
                            }
                        }
                    }
                    Label {
                        visible: feature.current
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: options.font.pixelSize; color: Theme.secondary
                        text: "·    "+(shelf.viewState.finiteQueue ? (shelf.viewState.queueIndex+1)+" из "+shelf.viewState.queueSize : Theme.playbackLabel(feature.status))
                    }
                }
                Label {
                    id: heading
                    objectName: "heroTitle"
                    text: feature.song.title || (shelf.local ? "Ваша музыка" : shelf.viewState.waveActive ? shelf.viewState.source : "Моя волна")
                    width: parent.width
                    font.family: "Cormorant Garamond"; font.weight: Font.Normal
                    readonly property int sizePx: Math.min(168, parent.width*(text.length>28?.092:text.length>14?.15:.235),
                                                         feature.height*(text.length>14?.165:.28))
                    FontMetrics {
                        id: measure
                        font.family: "Cormorant Garamond"
                        font.pixelSize: heading.sizePx
                        font.letterSpacing: -.043*heading.sizePx
                    }
                    // Fit indivisible words, leaving space for two balanced lines.
                    readonly property real longest: {
                        const face=measure.font
                        return text.split(/\s+/).reduce((max,w)=>Math.max(max,measure.advanceWidth(w)),1)
                    }
                    readonly property real fitted: Math.min(sizePx,Math.max(22,Math.floor(sizePx*(width-5)/longest)))
                    font.pixelSize: fitted
                    font.letterSpacing: -.043*fitted
                    lineHeight: .96
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2; elide: Text.ElideRight
                    textFormat: Text.PlainText
                    ToolTip.visible: truncated && titleHover.hovered
                    ToolTip.delay: 600
                    ToolTip.text: text
                    HoverHandler { id: titleHover }
                }
                EntityLinks {
                    objectName: "heroCredits"
                    width: parent.width
                    visible: !!feature.song.artist
                    music: shelf.music; rowData: feature.song
                    typeSize: Math.max(15,Math.min(26,feature.height*.064))
                    showAlbum: false
                }
                Row {
                    spacing: feature.tiny ? 4 : 12
                    topPadding: feature.tiny ? 0 : 7
                    ActionButton {
                        objectName: "heroPlay"
                        visible: !!feature.song.id && (!feature.current || feature.status==="error" || feature.status==="stopped")
                        primary: true
                        text: feature.status==="error" ? "Повторить" : feature.status==="paused" ? "Продолжить" : "Слушать"
                        symbol: feature.status==="error" ? "retry" : "play"
                        implicitHeight: feature.tiny ? 36 : 47
                        enabled: shelf.viewState.ready
                        onClicked: feature.current ? shelf.music.play_resume() : shelf.music.play_favorite(feature.song.id)
                    }
                    ActionButton {
                        id: exploreButton
                        objectName: "heroExplore"
                        visible: feature.explore || feature.live
                        primary: false
                        text: feature.explore ? "Похожие" : "На весь экран"
                        symbol: feature.explore ? "vibe" : "expand"
                        iconOnly: !feature.current && copy.width<285
                        font.pixelSize: Math.min(20,Math.max(14,shelf.width*.013))
                        font.weight: Font.Bold
                        background: Rectangle { radius: height/2; color: exploreButton.hovered ? Theme.hover : "transparent"; border.width: exploreButton.visualFocus?2:1; border.color: Qt.alpha(Theme.ink,.55) }
                        implicitHeight: feature.tiny ? 36 : 48
                        onClicked: feature.explore ? shelf.route(feature.current ? {} : feature.song) : shelf.focusTrack()
                    }
                    ActionButton {
                        objectName: "heroAround"
                        visible: !!feature.song.id && shelf.music.studioFields.atlas
                        text: "На карте"; symbol: "map"; font.pixelSize: exploreButton.font.pixelSize
                        iconOnly: copy.width < (feature.current ? 310 : 402)
                        implicitHeight: feature.tiny ? 36 : 48
                        Accessible.name: "Открыть окружение песни в Atlas"
                        onClicked: shelf.around(feature.song.id.split(":")[0])
                    }
                    ActionButton {
                        objectName: "homeWave"
                        visible: !shelf.local
                        primary: !feature.song.id
                        readonly property bool stations: feature.wave && feature.current
                        text: stations ? "Все станции" : feature.wave && shelf.viewState.loading ? "Подбираем…" :
                              !primary && copy.width<424 ? "Моя волна" : "Включить Мою волну"
                        symbol: "wave"; iconOnly: !primary && copy.width<(feature.live ? 535:575)
                        implicitHeight: feature.tiny ? 36 : 48
                        enabled: stations || (shelf.viewState.ready && !(feature.wave && shelf.viewState.loading))
                        Accessible.name: stations ? text : "Включить Мою волну"
                        onClicked: stations ? shelf.music.navigate("stations") : shelf.music.start_wave("user:onyourwave")
                    }
                }
            }
        }
        RowLayout {
            visible: shelf.canChoose && !shelf.viewState.onJourney && !feature.current
            Layout.fillWidth: true
            spacing: shelf.width<820 ? 1 : 8
            Label {
                text: shelf.width<890 ? "На 30 минут" :
                      feature.current ? "Новая очередь  ·  30 мин" : "Что послушаем?  ·  30 мин"
                elide: Text.ElideRight
                font.pixelSize: shelf.width<930 ? 17 : 21; font.weight: Font.DemiBold
                font.letterSpacing: -.55; Layout.fillWidth: true
            }
            Repeater {
                model: [["work","Для работы"],["calm","Выдохнуть"],["charge","Взбодриться"]]
                ActionButton {
                    required property var modelData
                    visible: modelData[0]!=="charge" || shelf.width>=820
                    enabled: !shelf.travel.busy
                    objectName: "quick_"+modelData[0]
                    text: modelData[1]; symbol: "play"; font.pixelSize: shelf.width<930 ? 13:15
                    implicitHeight: shelf.small ? 32 : 40
                    Accessible.name: "Слушать 30 минут. "+text
                    ToolTip.visible: hovered
                    ToolTip.text: feature.current ? "Заменить очередь и сразу слушать 30 минут" : "Слушать 30 минут"
                    onClicked: shelf.requestSound(modelData[0])
                }
            }
            ActionButton {
                objectName: "collectionPreview"; text: shelf.expanded ? "Свернуть":"Подборки"
                symbol: shelf.expanded ? "close":"library"; iconOnly: shelf.width<1100
                visible: !shelf.small && shelf.entries.length>0
                onClicked: shelf.expanded=!shelf.expanded
            }
            ActionButton {
                objectName: "homeSaved"; text: "Сохранённые путешествия"; iconOnly: true; symbol: "pin"
                visible: !!shelf.travel.saved?.length
                onClicked: shelf.savedTrips()
            }
            ActionButton {
                text: shelf.travel.busy ? "Подбираем…" : "Все варианты"
                objectName: "moreSounds"
                enabled: !shelf.travel.busy
                symbol: "forward"; selected: true
                font.pixelSize: shelf.width<930 ? 13:15
                implicitHeight: shelf.small ? 32 : 40
                onClicked: shelf.requestSound("")
            }
        }
        Rectangle { visible: shelf.expanded && !shelf.library && shelf.entries.length>0 && !shelf.small; Layout.fillWidth: true; implicitHeight: 1; color: Theme.line }
        RowLayout {
            visible: shelf.library || (shelf.entries.length>0 && !shelf.small && shelf.expanded)
            Layout.fillWidth: true
            Label {
                visible: shelf.library || !shelf.local || !shelf.music.shelfNames.length
                text: shelf.library ? "Медиатека" : shelf.local ? "В коллекции" : "Из любимого"
                font.family: Theme.display; font.weight: Font.DemiBold; font.pixelSize: shelf.library && !shelf.small ? Theme.title : 24
                font.letterSpacing: -1.2
            }
            Repeater {
                model: !shelf.library && shelf.local && shelf.music.shelfNames.length ? ["", ...shelf.music.shelfNames] : []
                ActionButton {
                    required property string modelData
                    objectName: "rail"+modelData
                    text: modelData==="Частые атаки" ? "Много звуков" : modelData==="Перепады" ? "Смена громкости" : modelData || "В коллекции"
                    selected: shelf.music.shelfName===modelData
                    font.pixelSize: shelf.width<1000 ? 13:15
                    implicitWidth: implicitContentWidth + (shelf.width<1000 ? 18 : 24)
                    leftPadding: 5; rightPadding: 5
                    onClicked: { shelf.music.choose_shelf(modelData); rail.positionViewAtBeginning() }
                }
            }
            Item { Layout.fillWidth: true }
            ActionButton {
                visible: !shelf.library && shelf.libraryInfo
                objectName: "openDiagnostic"
                text: "О песне"; symbol: "activity"; iconOnly: shelf.width<1050
                onClicked: shelf.soundInfo(feature.song.id || "")
            }
            ActionButton {
                objectName: "allSongs"; visible: shelf.library && shelf.local
                text: "Все треки"; onClicked: shelf.music.navigate("files")
            }
            ActionButton {
                text: shelf.library ? "Альбомы" : "Все треки"
                iconOnly: shelf.local && !shelf.library && shelf.width<860
                symbol: iconOnly ? "queue":""
                selected: shelf.library && !shelf.artists
                onClicked: shelf.library ? shelf.artists = false : shelf.music.navigate(shelf.collection)
            }
            ActionButton {
                visible: shelf.library; text: "Исполнители"; selected: shelf.artists
                onClicked: shelf.artists = true
            }
            ActionButton {
                visible: !shelf.library; symbol: "back"; iconOnly: true; text: "Предыдущие обложки"
                enabled: !rail.atXBeginning
                onClicked: rail.contentX = Math.max(0, rail.contentX - shelf.span*shelf.columns)
            }
            ActionButton {
                visible: !shelf.library; symbol: "forward"; iconOnly: true; text: "Следующие обложки"
                enabled: !rail.atXEnd
                onClicked: rail.contentX = Math.min(rail.contentWidth-rail.width, rail.contentX + shelf.span*shelf.columns)
            }
        }
        Component {
            id: tile
            ItemDelegate {
                id: item
                required property var modelData
                width: shelf.span
                height: shelf.library ? width + 50 : rail.height
                padding: 0; rightPadding: 20
                Accessible.name: modelData.title + ", " + modelData.artist
                onClicked: {
                    if (shelf.library) shelf.music.open_entity(modelData.kind, modelData.id)
                    else shelf.music.play_favorite(modelData.id)
                }
                background: Rectangle { color: "transparent"; border.width: item.visualFocus ? 2 : 0; border.color: Theme.accent }
                contentItem: Item {
                    Loader {
                        anchors.fill: parent
                        active: !shelf.library
                        sourceComponent: RowLayout {
                            spacing: 14
                            Artwork {
                                Layout.preferredWidth: Math.min(76,item.height); Layout.preferredHeight: Layout.preferredWidth
                                url: item.modelData.cover || ""; label: item.modelData.title
                                opacity: item.hovered ? .78 : 1
                            }
                            ColumnLayout {
                                spacing: 5; Layout.fillWidth: true; Layout.minimumWidth: 0
                                Label { Layout.fillWidth: true; text: item.modelData.title; textFormat: Text.PlainText; font.pixelSize: shelf.small ? 14 : 16; font.weight: Font.DemiBold; elide: Text.ElideRight }
                                Label { Layout.fillWidth: true; text: item.modelData.artist; textFormat: Text.PlainText; color: Theme.secondary; elide: Text.ElideRight }
                            }
                        }
                    }
                    Column {
                    visible: shelf.library; anchors.fill: parent
                    spacing: 4
                    Artwork {
                        width: Math.min(parent.width, Math.max(0,item.height-53)); height: width
                        url: shelf.library ? item.modelData.cover || "" : ""; label: item.modelData.title
                        opacity: item.hovered ? .84 : 1
                    }
                    Label { width: parent.width; topPadding: 4; text: item.modelData.title; textFormat: Text.PlainText; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Label { width: parent.width; text: item.modelData.artist; textFormat: Text.PlainText; color: Theme.secondary; font.pixelSize: Theme.caption; elide: Text.ElideRight }
                }
                }
            }
        }
        ListView {
            id: rail
            visible: !shelf.library && shelf.expanded && !shelf.small && count > 0
            Layout.fillWidth: true
            Layout.preferredHeight: shelf.small ? 48 : 76
            orientation: ListView.Horizontal
            clip: true; reuseItems: true; model: shelf.library ? [] : shelf.entries
            delegate: tile
            Behavior on contentX { enabled: Theme.motion && !rail.moving; NumberAnimation { duration: 230 } }
        }
        Label {
            visible: shelf.library
            text: shelf.viewState.local ? shelf.sourceTitle || "Из выбранных файлов" : "Из любимых треков   /   загружено " + shelf.viewState.loadedCount + " из " + Math.max(0,shelf.viewState.total)
            color: Theme.secondary
        }
        GridView {
            visible: shelf.library
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; reuseItems: true; model: shelf.library ? shelf.entries : []
            cellWidth: shelf.span-.01; cellHeight: shelf.span+50
            Layout.rightMargin: -20
            delegate: tile
            ScrollBar.vertical: ScrollBar {}
            footer: ActionButton { visible: shelf.viewState.more; text: "Загрузить ещё"; onClicked: shelf.music.more_likes() }
        }
        Label {
            visible: !shelf.entries.length && shelf.viewState.pageStatus === "ready" && (!shelf.local || shelf.library)
            text: shelf.local ? "Альбомы и исполнители появятся здесь после добавления записей." :
                                "Найдите любимую музыку и нажмите на сердце."
            Layout.fillWidth: true; wrapMode: Text.Wrap
            color: Theme.secondary
        }
    }
}
