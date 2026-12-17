pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: route
    required property var music
    required property var viewState
    required property var studio
    signal configure()
    signal search()
    signal atlas(string key)
    objectName: "echo"
    signal explain(string explanation)
    property bool openMusic: false
    property string mode: "Resonance"
    property bool linear: false
    property int chosen: 0
    // Commands read the live studio even before navigation. Hidden labels and
    // both cover layouts need only the latest seed when Echo becomes visible.
    readonly property var displaySeed: visible ? studio.seed : ({})
    readonly property string displayTitle: visible ? studio.anchor : ""
    readonly property string playingId: visible ? viewState.currentId : ""
    readonly property bool small: width<850 || Window.height<645
    readonly property var rows: visible && viewState.view==="resonance" ? music.content.rows : []
    readonly property bool listMode: (linear || small) && rows.length>0
    readonly property var track: rows[chosen] || ({})
    property string restorePick: ""
    onRowsChanged: {
        if(!rows.length)return
        if(restorePick) {
            chosen=Math.max(0,rows.findIndex(row=>row.id===restorePick))
            restorePick=""
        } else if(chosen>=rows.length)chosen=0
    }
    readonly property bool loading: viewState.pageStatus==="loading" || studio.expanding
    spacing: small ? 4 : 12
    // Capture the picked cover before explore() invalidates the old result model.
    function pivot() {
        let row=track
        let source=satellites.itemAt(chosen)
        if(!row.id || !source)return
        let p=source.mapToItem(orbit,source.width/2,source.height/2)
        travel.stop()
        travel.x=p.x; travel.y=p.y; travel.side=source.width-6
        openFrom(row)
        if(Theme.motion && visible && !small)travel.start()
    }
    NumberAnimation {
        id: travel
        property real x
        property real y
        property real side
        property real t: 1
        target: travel; property: "t"; from: 0; to: 1
        duration: 420; easing.type: Easing.InOutCubic
    }
    onVisibleChanged: if(!visible)travel.stop()
    onListModeChanged: if(listMode)travel.stop()
    Connections {
        target: Theme
        function onMotionChanged() { if(!Theme.motion)travel.stop() }
    }
    function openFrom(row) {
        travel.stop()
        music.studio.discover()
        music.studio.explore(row)
        build()
    }
    function build(metadata=false, pick="") {
        restorePick=pick
        chosen=0
        if (!studio.acoustic && mode==="Journey") mode="Resonance"
        if (studio.anchor) music.studio.build(mode, proximity.value, energy.value, novelty.value, metadata, aspect.currentIndex)
    }
    Connections {
        target: route.music.studio
        function onExpanded() { if (route.visible) route.build(true) }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 5
        Label {
            text: "Похожие"
            font.family: Theme.display; font.weight: Font.DemiBold; font.pixelSize: route.small?24:38; font.letterSpacing: -1
        }
        Item { Layout.fillWidth: true }
        ActionButton {
            objectName: "routeBack"; text: "К прошлому центру"; iconOnly: true; symbol: "back"; visible: route.studio.canReturn
            onClicked: { travel.stop(); const pick=route.studio.seed.id; route.music.studio.return_seed(); route.build(false,pick) }
        }
        ActionButton {
            text: "От текущей песни"; symbol: "vibe"; iconOnly: route.small
            visible: !!route.playingId && route.displaySeed.id !== route.playingId
            onClicked: route.openFrom({})
        }
        ActionButton {
            objectName: "routeList"; text: route.linear ? "По кругу" : "Весь список  ·  "+route.rows.length
            visible: !route.small && route.rows.length>0
            onClicked: route.linear=!route.linear
        }
        ActionButton { objectName: "directions"; text: "Настроить"; symbol: "tune"; iconOnly: route.small; onClicked: tune.open() }
        ActionButton {
            objectName: "centerOnMap"; visible: route.studio.atlas && (route.listMode || !route.rows.length) && !!route.displaySeed.id
            text: "На карте"; iconOnly: route.width<980; symbol: "map"
            onClicked: route.atlas(route.studio.seed.id.split(":")[0])
        }
        ActionButton {
            objectName: "playRoute"
            text: route.loading ? "Отмена" : "Слушать все" + (route.rows.length ? "  ·  "+route.rows.length : "")
            symbol: route.loading ? "close" : "play"; primary: true
            enabled: route.loading || (route.rows.length>0 && route.viewState.ready)
            Accessible.description: "Начать новую очередь с первого трека"
            onClicked: route.loading ? route.music.studio.clear_results() : route.music.play_page()
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Label {
            text: !route.displayTitle ? "От какой песни отправимся?" :
                  (route.listMode ? route.displayTitle+"   /   " : "") + (route.loading ? "Подбираем…" : route.studio.message || "Выберите направление")
            Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.preferredWidth: 0; Layout.preferredHeight: Math.max(22,contentHeight); wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
            textFormat: Text.PlainText; color: Theme.secondary
        }
        ActionButton {
            objectName: "providerPicks"
            visible: !!route.displayTitle && !!route.viewState.providerName && !route.viewState.local && !route.viewState.demo
            text: route.studio.provider ? "К своим" : route.viewState.providerName || ""
            enabled: !route.loading
            onClicked: { route.chosen=0; if (route.studio.provider) route.build(); else route.music.studio.ask_provider() }
        }
        ActionButton {
            visible: !route.studio.indexSize && !route.viewState.local && !route.viewState.demo
            text: route.studio.candidates.length ? "Подключить звук" : "Поиск по звуку"
            iconOnly: route.small; symbol: "tune"
            onClicked: route.configure()
        }
        ActionButton {
            visible: !route.studio.provider && route.studio.metadata && route.studio.canExpand && !route.viewState.local && !!route.displayTitle
            text: route.displaySeed.artists?.length ? "Ещё у исполнителя" : "Ещё из альбома"; iconOnly: route.small; symbol: "library"
            onClicked: route.music.studio.expand()
        }
        ActionButton {
            visible: route.studio.enabled && !!route.playingId
            text: "Оценить в плеере"; symbol: "heart"; iconOnly: route.small; onClicked: votes.open()
            Menu {
                id: votes
                MenuItem { text: route.visible ? route.viewState.current : ""; enabled: false }
                MenuItem { text: "Больше такого"; onTriggered: route.music.studio.rate(1) }
                MenuItem { text: "Меньше такого"; onTriggered: route.music.studio.rate(-1) }
                MenuItem { text: "Не предлагать"; onTriggered: route.music.studio.rate(-2) }
                MenuItem { text: "Снять оценку"; onTriggered: route.music.studio.rate(0) }
            }
        }
    }
    RowLayout {
        visible: !route.small && !route.linear && (route.rows.length>0 || (route.loading && !!route.displayTitle))
        Layout.fillWidth: true; Layout.fillHeight: true
        spacing: 18
        Item {
            id: orbit
            Layout.fillWidth: true; Layout.fillHeight: true
            readonly property int count: Math.min(route.rows.length,8)
            readonly property real side: Math.min(width*.185,height*.21)
            readonly property real rx: width*.38
            readonly property real ry: height*.36
            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    anchors.centerIn: parent
                    width: orbit.rx*(1.4+index*.30); height: orbit.ry*(1.4+index*.30)
                    radius: width/2; color: "transparent"; border.width: 1
                    border.color: Qt.alpha(Theme.accent,index===2?.22:.075)
                }
            }
            Column {
                anchors.centerIn: parent
                id: origin
                width: orbit.width*.42; spacing: 6
                Artwork {
                    anchors.horizontalCenter: parent.horizontalCenter
                    id: centerArt
                    objectName: "resonanceCenter"
                    readonly property real remaining: travel.running ? 1-travel.t : 0
                    width: orbit.side*1.26; height: width
                    scale: 1+remaining*(travel.side/Math.max(1,width)-1)
                    transform: Translate {
                        x: (travel.x-orbit.width/2)*centerArt.remaining
                        y: (travel.y-origin.y-centerArt.height/2)*centerArt.remaining
                    }
                    url: route.visible ? route.displaySeed.cover || "" : ""; label: route.displayTitle
                }
                Label {
                    opacity: 1-centerArt.remaining
                    width: parent.width; text: route.displayTitle
                    font.family: Theme.display; font.weight: Font.DemiBold; font.pixelSize: 26; horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight; textFormat: Text.PlainText
                }
                Label { opacity: 1-centerArt.remaining; width: parent.width; text: route.displaySeed.artist || ""; color: Theme.secondary; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; textFormat: Text.PlainText }
            }
            Repeater {
                id: satellites
                model: orbit.visible ? route.rows.slice(0,orbit.count) : []
                Button {
                    id: satellite
                    required property int index
                    required property var modelData
                    opacity: Math.max(0,1-1.6*centerArt.remaining)
                    enabled: opacity>.4
                    property real angle: Math.PI*2*index/orbit.count - Math.PI/2
                    width: orbit.side*(route.chosen===index?.94:.75); height: width
                    x: orbit.width/2+orbit.rx*Math.cos(angle)-width/2
                    y: orbit.height/2+orbit.ry*Math.sin(angle)-height/2
                    padding: 3
                    objectName: "pick"+index
                    Accessible.name: (index+1)+". "+modelData.title+", "+modelData.artist
                    onClicked: route.chosen=index
                    onDoubleClicked: route.music.play(modelData.id)
                    contentItem: Artwork { url: satellite.modelData.cover || ""; label: satellite.modelData.title }
                    background: Rectangle {
                        color: Theme.background; border.width: satellite.visualFocus || route.chosen===satellite.index ? 2:0
                        border.color: Theme.accent
                    }
                    Label {
                        x: -18; y: 1
                        text: "0"+(satellite.index+1); color: Theme.accent; font.pixelSize: 11; font.weight: Font.DemiBold
                    }
                }
            }
        }
        ColumnLayout {
            Layout.preferredWidth: route.width*.33; Layout.minimumWidth: 0; Layout.maximumWidth: route.width*.35
            opacity: route.rows.length ? 1 : 0
            enabled: route.rows.length>0
            spacing: 14
            Label {
                text: "0"+(route.chosen+1)+"   /   "+(route.studio.provider ? (route.viewState.providerName||"").toUpperCase() : route.studio.metadata ? "АРТИСТ ИЛИ АЛЬБОМ" : route.mode==="Journey" ? "ПОСТЕПЕННАЯ СМЕНА" : route.mode==="Discovery" ? "ОТКРЫТИЯ" : "ПОХОЖИЕ")
                color: Theme.accent; font.letterSpacing: 2; font.pixelSize: 12
            }
            Label { text: route.track.title || ""; Layout.fillWidth: true; font.family: Theme.display; font.weight: Font.DemiBold; font.pixelSize: Math.min(54,route.width*.045); wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText }
            Label { text: route.track.artist || ""; Layout.fillWidth: true; font.pixelSize: 21; elide: Text.ElideRight; textFormat: Text.PlainText }
            Label { text: Theme.reason(route.track.reason); Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.secondary; textFormat: Text.PlainText }
            RowLayout {
                ActionButton { objectName: "playPick"; text: "Слушать"; symbol: "play"; primary: true; onClicked: route.music.play(route.track.id) }
                ActionButton {
                    objectName: "toAtlas"; visible: route.studio.atlas
                    text: "На карте"; symbol: "map"; iconOnly: route.width<980
                    onClicked: route.atlas(route.track.id.split(":")[0])
                }
                ActionButton { objectName: "whyPick"; text: "Почему"; onClicked: route.explain(route.track.explanation) }
            }
            ActionButton { objectName: "branch"; text: "Найти похожие отсюда"; symbol: "forward"; enabled: !!route.track.id; onClicked: route.pivot() }
            RowLayout {
                visible: route.viewState.finiteQueue && !route.viewState.onJourney
                ActionButton {
                    text: "Играть следующей"; objectName: "echoNext"
                    enabled: !!route.track.id && route.track.id.split(":")[0]!==route.playingId
                    onClicked: route.music.play_next(route.track)
                }
                ActionButton {
                    text: "В конец очереди"; objectName: "echoAppend"; symbol: "queue"; iconOnly: route.width<1050
                    onClicked: route.music.enqueue([route.track])
                }
            }
        }
    }
    RowLayout {
        visible: !route.rows.length && !route.loading
        Layout.fillWidth: true; Layout.fillHeight: true
        Artwork {
            visible: !!route.displayTitle
            Layout.preferredWidth: Math.min(route.width*.3,route.height*.52)
            Layout.preferredHeight: Layout.preferredWidth
            url: route.displaySeed.cover || ""; label: route.displayTitle
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            Label { visible: !!route.displayTitle; text: "ТОЧКА ОТСЧЁТА"; color: Theme.accent; font.letterSpacing: 2; font.pixelSize: 12 }
            Label { text: route.displayTitle || (route.viewState.local ? "Выберите песню" : "Начните с любимого"); font.family: Theme.display; font.weight: Font.DemiBold; font.pixelSize: route.small?24:40; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText }
            Label { visible: !!route.displayTitle; text: route.displaySeed.artist || ""; color: Theme.secondary; font.pixelSize: 19; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText }
            RowLayout {
                ActionButton { text: "Найти трек"; symbol: "search"; onClicked: route.search() }
                ActionButton { text: route.studio.acoustic ? "По исполнителю" : "Обновить"; visible: !!route.displayTitle; onClicked: route.build(route.studio.acoustic) }
            }
            ListView {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                visible: !route.displayTitle
                model: visible ? route.music.shelf.filter(r=>r.available && r.kind==="track" && r.id!==route.displaySeed.id).slice(0,8) : []
                delegate: ItemDelegate {
                    id: choice
                    required property int index
                    objectName: "echoSeed"+index
                    required property var modelData
                    width: ListView.view.width; height: 54
                    onClicked: route.openFrom(modelData)
                    contentItem: RowLayout {
                        Artwork { url: choice.modelData.cover || ""; label: choice.modelData.title; Layout.preferredWidth: 38; Layout.preferredHeight: 38 }
                        Label { text: choice.modelData.title+"    ·    "+choice.modelData.artist; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                }
            }
        }
    }
    Item {
        visible: false
        Dialog {
        id: tune
        parent: Overlay.overlay
        anchors.centerIn: parent; width: Math.min(580,parent.width-30)
        modal: true
        background: Rectangle { radius: 12; color: Theme.sidebar }
        padding: 21
        ColumnLayout {
            width: parent.width; spacing: 10
            RowLayout {
                Repeater {
                    model: ["Resonance","Journey","Discovery"]
                    ActionButton {
                        required property string modelData
                        objectName: "mode"+modelData
                        text: modelData==="Journey"?"Постепенная смена":modelData==="Discovery"?"Открытия":"Похожие"
                        selected: route.mode===modelData
                        enabled: modelData!=="Journey" || route.studio.acoustic
                        onClicked: route.mode=modelData
                    }
                }
            }
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: route.mode==="Discovery" ? "Больше новых имён, по одному треку исполнителя." : route.mode==="Journey" ? "Каждый следующий трек подбирается с учётом предыдущего." : "Держаться ближе к исходной записи."
            }
            ComboBox {
                id: source
                visible: route.studio.indexSize>0
                Layout.fillWidth: true
                model: tune.visible ? route.music.studio.entries : []; textRole: "label"; valueRole: "id"
                displayText: "Выбрать песню с данными о звуке"
                Accessible.name: displayText
                onActivated: route.music.studio.from_index(currentValue)
            }
            component Direction: RowLayout {
                property alias value: slider.value
                property string title
                Layout.fillWidth: true
                Label { text: parent.title; Layout.preferredWidth: 142 }
                RailSlider {
                    id: slider
                    Layout.fillWidth: true
                    from: 0; to: 1; stepSize: .05; value: .5
                    Accessible.name: parent.title
                }
            }
            ComboBox {
                id: aspect
                objectName: "soundAspect"
                visible: route.openMusic && route.studio.acoustic
                Layout.fillWidth: true
                model: ["Всё звучание", "Ближе по тембру", "Ближе по ритму", "Похожая динамика", "Похожие интервалы", "Похожее развитие"]
                Accessible.name: "Что важнее в звучании"
            }
            Direction { id: proximity; title: "Сходство"; value: .8 }
            Direction { id: energy; title: !enabled ? "Без акустики" : Math.abs(value-.5)<.001 ? "Энергия" : value<.5 ? "К тишине" : "К подъёму"; enabled: route.studio.acoustic }
            Direction { id: novelty; title: "Новые имена" }
            ActionButton { objectName: "buildRoute"; text: "Применить"; primary: true; enabled: !!route.displayTitle; onClicked: { tune.close(); route.build() } }
        }
    }
    }
}
