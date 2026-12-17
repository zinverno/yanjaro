pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    required property var music
    property var openLibrary: null
    property var sources: null
    property var s: music.playbackFields
    width: 1280
    height: 820
    minimumWidth: 680
    minimumHeight: 440
    visible: true
    title: "Sareo"
    readonly property bool hasCurrent: !!s.currentId
    readonly property var paletteTarget: Theme.scene
    readonly property string profileKey: (studio.pinned ? "" : s.currentId) + JSON.stringify(studio.scene)
    onProfileKeyChanged: {
        if (!paletteTarget.base || !studio.adapt || studio.reduced || studio.pinned) {
            blend.stop()
            if (JSON.stringify(studio.scene)!==JSON.stringify(paletteTarget))
                Theme.drift(studio.scene, !paletteTarget.base || studio.reduced || !studio.adapt)
        } else blend.restart()
    }
    Timer {
        id: blend
        // Wait for the thumbnail before committing a metadata-only scene.
        interval: !window.openLibrary && window.s.cover && !window.studio.colors ? 520 : 230
        onTriggered: if (JSON.stringify(window.studio.scene)!==JSON.stringify(window.paletteTarget))
                         Theme.drift(window.studio.scene, window.studio.reduced)
    }
    color: Theme.background
    FontLoader { source: "fonts/Inter_400Regular.ttf" }
    FontLoader { id: manrope; source: "fonts/Manrope_400Regular.ttf" }
    FontLoader { source: "fonts/Manrope_700Bold.ttf" }
    FontLoader { source: "fonts/CormorantGaramond_400Regular.ttf" }
    font.family: manrope.name || "Sans Serif"
    readonly property var studio: music.studioFields
    readonly property bool narrow: width < 1120 || height < 590
    property bool listening: false
    property bool maximizedBefore: false
    property bool special: s.view === "home" || s.view === "library"
    Binding { target: Theme; property: "motion"; value: !window.studio.reduced }

    readonly property bool panorama: studio.atlas && ((s.view==="home" && width>=900) || s.view==="atlas")
    Relief {
        id: relief
        anchors.fill: parent
        music: window.music; viewState: window.s; studio: window.studio
        record: platter; camera: atlas.camera; stations: atlas.stations
        view: window.listening ? "listen" : window.s.view==="atlas" ?
              ["path","near","world"][atlas.modeIndex] : window.s.view
    }
    Binding { target: Theme; property: "phase"; value: relief.rotationPhase }
    Binding { target: Theme; property: "playhead"; value: relief.running && !window.studio.pinned && window.studio.adapt ? relief.envelopes[0] : window.music.position }
    Image {
        id: sample
        width: 32; height: 32; x: -40
        sourceSize: Qt.size(100,100)
        asynchronous: true
        source: window.studio.adapt ? window.s.cover : ""
        onStatusChanged: {
            if (status !== Image.Ready) return
            let identity = window.s.cover
            grabToImage(function(result) { if (window.s.cover === identity) window.music.studio.sample(identity, result.image) })
        }
    }
    function toggleListening() {
        if (!listening && !s.currentId) return
        listening = !listening
        if (listening) {
            maximizedBefore = visibility === Window.Maximized
            showFullScreen()
        } else if (maximizedBefore) showMaximized()
        else showNormal()
    }
    Shortcut { sequence: "F11"; onActivated: window.toggleListening() }
    Shortcut { sequence: "F6"; enabled: (window.listening || player.visible) && !settings.visible; onActivated: window.listening ? listeningView.reveal(true) : player.focusControls() }
    // Neither blank space nor a click on the already focused button changes Qt's focus reason.
    Item {
        anchors.fill: parent; z: 1
        PointHandler {
            id: contact
            enabled: player.visible
            acceptedButtons: Qt.AllButtons
            onActiveChanged: if (active && player.keyFocus) player.focus=false
        }
    }
    onActiveChanged: if (!active && player) player.focus=false
    onListeningChanged: {
        if(listening) {
            searching=false
            queue.close()
            listeningView.forceActiveFocus()
        }
        player.reveal()
    }
    Shortcut { sequence: "Escape"; enabled: window.listening; onActivated: window.toggleListening() }
    Connections {
        target: window.music
        function onNotice(message) { toast.text = message; dismiss.restart() }
        function onChanged() {
            if (!window.s.signedIn) {
                window.searching=false
                if (window.listening) window.toggleListening()
                search.clear()
                settings.close()
                queue.close()
            }
        }
    }
    Shortcut {
        sequence: "Ctrl+R"; enabled: window.s.signedIn && window.studio.resonance
        onActivated: { if (window.listening) window.toggleListening(); window.navigate("resonance") }
    }
    font.pixelSize: Theme.body
    // Changing QPalette repolishes the entire Qt Controls tree. Keep native roles
    // stable within each polarity; painted surfaces and accents can drift freely.
    readonly property color paper: Theme.day ? "#f5f6f3" : "#182020"
    palette.window: paper
    palette.windowText: Theme.ink
    palette.base: paper
    palette.text: Theme.ink
    palette.button: paper
    palette.buttonText: Theme.ink
    palette.highlight: Theme.ink
    palette.highlightedText: paper
    palette.placeholderText: Theme.ink

    Label {
        id: toast
        z: 8; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: player.top
        visible: dismiss.running; padding: 12; color: Theme.accentText
        width: Math.min(implicitWidth,window.width-42); wrapMode: Text.Wrap; textFormat: Text.PlainText
        background: Rectangle { radius: 10; color: Theme.accent }
        Timer { id: dismiss; interval: undoNext.visible ? 4800:2100 }
    }
    ActionButton {
        id: undoNext
        objectName: "undoNext"
        visible: toast.visible && !atlas.visible && !!atlas.live.edit.undo
        anchors.horizontalCenter: toast.horizontalCenter; anchors.bottom: toast.top; anchors.bottomMargin: 4
        z: 8; primary: true; text: "Отменить изменение очереди"; symbol: "back"
        onClicked: { atlas.live.undo(); dismiss.stop() }
    }
    function openTrip() {
        if (listening) toggleListening()
        queue.close()
        if (!atlas.visible) navigate("atlas")
        if(s.onJourney)atlas.openActive()
        else atlas.switchMode(0)
    }
    function onMap(key) {
        queue.close()
        navigate("atlas")
        atlas.explore(key.split(":")[0])
    }
    function similar(row) {
        const input=row?.id ? row : s.currentRow
        if(!input?.id) { navigate("resonance"); return }
        echo(Object.assign({},input,{kind:"track"}))
    }
    function echo(row) {
        queue.close()
        music.navigate("resonance")
        journey.openFrom(row)
    }
    function back() {
        if (atlas.visible && atlas.previousCenter()) return
        music.back()
    }
    function navigate(view) {
        if (tracks.visible) music.save_scroll(tracks.contentY)
        else if (stationPage.visible) music.save_scroll(stationPage.scrollPosition)
        if (view === "resonance" && s.view === view && studio.anchored) return
        music.navigate(view)
        if (view === "resonance" && (!studio.anchored || s.pageStatus==="idle")) journey.openFrom(studio.seed)
        if (view === "search") showSearch(true)
    }
    Shortcut { sequence: "Alt+Left"; enabled: (window.s.canBack || atlas.canReturn) && !window.listening && !settings.opened; onActivated: window.back() }
    Shortcut { sequence: "Ctrl+M"; enabled: window.s.signedIn && window.studio.atlas; onActivated: { if(window.listening) window.toggleListening(); window.navigate("atlas"); if(atlas.modeIndex!==2)atlas.switchMode(2) } }
    property bool globalQuery: false
    property bool searching: false
    function showSearch(global) {
        globalQuery=global
        searching=true
        search.forceActiveFocus()
        search.selectAll()
    }
    function closeSearch() {
        searching=false
        globalQuery=false
        contentItem.forceActiveFocus()
    }
    onPanoramaChanged: globalQuery=false
    Shortcut { sequence: "Ctrl+F"; onActivated: { if (window.listening) window.toggleListening(); window.showSearch(true) } }
    Shortcut { sequence: "Ctrl+L"; onActivated: { if (window.listening) window.toggleListening(); window.showSearch(true) } }
    Shortcut {
        sequence: "Space"
        enabled: window.s.canPause && !(window.activeFocusItem instanceof TextInput) && !(window.activeFocusItem instanceof TextEdit) && !(window.activeFocusItem instanceof LikeButton) && !(window.activeFocusItem instanceof Button) && !(window.activeFocusItem instanceof CheckBox) && !settings.opened && !queue.opened
        onActivated: window.music.pause()
    }

    SourcePicker {
        id: picker
        signedIn: window.s.signedIn
        sources: window.sources
        onChosen: key=>Qt.callLater(function() {
            if (key==="account" && welcome.visible) welcome.login=true
            if(!window.sources.choose(key)) {
                toast.text="Не удалось сменить медиатеку. Проверьте установку или завершите вход."
                dismiss.restart()
            }
        })
    }
    Shortcut {
        sequence: "Ctrl+Shift+L"; enabled: !!window.sources && !window.s.authBusy && window.visible
        onActivated: picker.open()
    }
    Listening {
        id: listeningView
        anchors.fill: parent
        visible: window.listening
        music: window.music; viewState: window.s; studio: window.studio
        onLeave: window.toggleListening()
    }
    ColumnLayout {
        id: body
        objectName: "stageContent"
        // Keep hover and clicks over the expanded timeline above the sleeping player.
        z: section==="atlas" && player.concealed ? .5 : 0
        property string section: window.s.view
        onSectionChanged: if(Theme.motion && window.s.signedIn && !reveal.running) reveal.start()
        NumberAnimation { id: reveal; target: body; property: "opacity"; from: .94; to: 1; duration: 125; easing.type: Easing.OutQuad }
        visible: !window.listening
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: parent.top; anchors.bottom: errors.top
        anchors.leftMargin: window.narrow ? 18 : Math.min(window.width*.042,125)
        anchors.rightMargin: anchors.leftMargin
        anchors.topMargin: window.height < 550 ? 6 : Math.min(42,window.height*.035)
        // Float the temporary player over the map. Hiding it never moves the camera.
        anchors.bottomMargin: section==="atlas" ? 9-atlas.overlayInset : window.height < 550 ? 6 : 20
        spacing: window.height < 600 ? 6 : 14
        Item {
            id: header
            visible: window.s.signedIn
            z: 5
            Layout.fillWidth: true
            implicitHeight: window.narrow ? 40 : Math.round(Math.min(65,window.height*.068))
            readonly property bool tiny: width<820
            readonly property int sizePx: Math.max(13,Math.min(23,width*.0136))
            Row {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Button {
                    id: brand
                    implicitHeight: 40; implicitWidth: logo.width
                    objectName: "homeBrand"
                    Accessible.name: "Sareo · Слушать"
                    onClicked: window.navigate("home")
                    padding: 0
                    background: Rectangle { color: brand.hovered ? Theme.hover : "transparent"; radius: 8; border.width: brand.visualFocus?1:0; border.color: Theme.accent }
                    contentItem: Item {
                        Brand {
                            id: logo
                            iconOnly: header.tiny
                            size: Math.max(24,Math.round(header.sizePx*1.83))
                            anchors.centerIn: parent
                        }
                    }
                }
                ActionButton {
                    objectName: "selectSource"
                    visible: !!window.sources
                    text: "Источник ⌄"
                    symbol: header.tiny?"library":""
                    iconOnly: header.tiny
                    font.pixelSize: 13
                    Accessible.name: "Сменить источник музыки · "+(window.sources?.title || "")
                    ToolTip.visible: hovered || visualFocus
                    ToolTip.text: Accessible.name+"  (Ctrl+Shift+L)"
                    ToolTip.delay: 450
                    onClicked: picker.open()
                }
                ActionButton {
                    objectName: "navBack"; visible: window.s.canBack || atlas.canReturn
                    text: "Назад"; symbol: "back"; iconOnly: true; onClicked: window.back()
                }
            }
            component Nav: ActionButton {
                id: nav
                required property string page
                implicitWidth: Math.max(52,implicitContentWidth+ (header.tiny ? 14:32))
                implicitHeight: header.height
                font.pixelSize: header.sizePx
                font.weight: selected ? Font.Bold : Font.Normal
                font.letterSpacing: -header.sizePx*.03
                selected: window.s.view===page || (page==="files" && window.s.view==="library")
                Accessible.checkable: true; Accessible.checked: selected
                onClicked: if(page!=="atlas")window.navigate(page)
                background: Rectangle {
                    color: nav.hovered ? Theme.hover : "transparent"
                    radius: 8; border.width: nav.visualFocus ? 2 : 0; border.color: Theme.accent
                    Rectangle {
                        visible: nav.selected
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: parent.bottom
                        width: header.tiny?4:6; height: width; radius: width/2
                        color: Theme.ink
                    }
                }
            }
            Row {
                anchors.centerIn: parent
                spacing: header.tiny ? 0:Math.min(58,Math.max(0,(header.width-880)*.073))
                visible: !window.searching
                Nav { objectName: "navHome"; text: "Слушать"; page: "home" }
                Nav {
                    objectName: "atlasMode0"; text: "Путь"; page:"atlas"
                    visible: window.studio.atlas
                    selected: atlas.visible && atlas.modeIndex===0
                    onClicked: window.openTrip()
                }
                Nav {
                    objectName: "atlasMode2"; text: "Карта"; page: "atlas"
                    visible: window.studio.atlas
                    selected: atlas.visible && atlas.modeIndex===2
                    Item { anchors.fill: parent; objectName: "navAtlas" }
                    onClicked: {
                        if(!atlas.visible)window.navigate("atlas")
                        if(atlas.modeIndex!==2)atlas.switchMode(2)
                    }
                }
                Nav { objectName: window.s.local?"navFiles":"navLibrary"; text: "Медиатека"; page: window.s.local?"files":"library" }
            }
            TextField {
                id: search
                readonly property bool inMap: atlas.visible && atlas.modeIndex===2 && !window.globalQuery
                objectName: inMap ? "mapSearch":"searchField"
                visible: window.searching && window.s.canSearch
                anchors.centerIn: parent
                width: Math.min(460,header.width*.41)
                implicitHeight: 38; leftPadding: 8; rightPadding: 42
                placeholderText: inMap ? "На карте" : window.s.local ? "Поиск в медиатеке" : "Найти музыку"
                Accessible.name: placeholderText
                onTextChanged: atlas.match=0
                onInMapChanged: clear()
                Keys.onEscapePressed: window.closeSearch()
                maximumLength: 300
                selectByMouse: true
                color: Theme.text
                background: Rectangle {
                    color: Theme.sidebar; radius: 12
                    border.color: search.activeFocus ? Theme.accent : Theme.line
                }
                function submit() {
                    if(!text.trim()) {forceActiveFocus();return}
                    if(inMap)atlas.findSong(text)
                    else {if(tracks.visible)window.music.save_scroll(tracks.contentY);window.music.search(text)}
                    window.closeSearch()
                }
                onAccepted: submit()
                ActionButton { objectName: "navSearch"; anchors.right: parent.right; text: "Искать"; iconOnly: true; symbol: "lens"; onClicked: search.submit() }
            }
            Row {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: header.tiny ? 0 : 7
                ActionButton {
                    objectName: "showSearch"; visible: window.s.canSearch
                    text: window.searching?"Закрыть поиск":"Поиск"; symbol: window.searching?"close":"lens"; iconOnly: true
                    onClicked: window.searching?window.closeSearch():window.showSearch(false)
                }
                ActionButton { objectName: "navLikes"; visible: window.s.canFavorite && !header.tiny; iconOnly: true; text: "Мне нравится"; symbol: "heart"; onClicked: window.navigate("likes") }
                ActionButton {
                    objectName: "expandButton"; visible: window.hasCurrent
                    text: "Уединение"; iconOnly: header.width<1100; symbol: "expand"
                    font.pixelSize: header.sizePx; onClicked: window.toggleListening()
                }
                ActionButton {
                    objectName: "loginButton"
                    text: "Музыка и настройки"; symbol: "menu"; iconOnly: true
                    enabled: !window.s.authBusy
                    onClicked: profile.open()
                Menu {
                    id: profile
                    MenuItem { text: "Мне нравится"; visible: header.tiny && window.s.canFavorite; height: visible ? implicitHeight:0; onTriggered: window.navigate("likes") }
                    MenuItem { objectName: "navRoute"; text: window.studio.anchored?"Вернуться к похожим":"Похожие"; enabled: window.studio.resonance; onTriggered: window.navigate("resonance") }
                    MenuItem { objectName: "navStations"; text: "Станции"; visible: !window.s.local && (window.s.stationsAvailable || window.s.demo); height: visible ? implicitHeight:0; onTriggered: window.navigate("stations") }
                    MenuItem { objectName: "changeLight"; text: Theme.lighting===0?"Сумерки":Theme.lighting===1?"Дневной свет":"Автоматический свет"; onTriggered: Theme.lighting=(Theme.lighting+1)%3 }
                    MenuItem { objectName: "pinAtmosphere"; text: window.studio.pinned?"Отпустить свет":"Закрепить свет"; enabled: window.hasCurrent && window.studio.adapt; onTriggered: window.music.studio.pin_scene() }
                    MenuItem { visible: !!window.openLibrary && window.hasCurrent; enabled: visible; height: visible ? implicitHeight : 0; text: "О текущей песне"; onTriggered: openPanel.openInfo() }
                    MenuItem { objectName: "preferencesButton"; text: "Настройки"; onTriggered: settings.open() }
                    MenuItem { text: "О приложении"; onTriggered: about.open() }
                    MenuItem { text: "Выйти из аккаунта"; visible: !window.s.demo && !window.s.local; enabled: visible; height: visible ? implicitHeight : 0; onTriggered: window.music.logout() }
                }
            }
        }
        }
        PassageBar {
            visible: window.s.onJourney && window.s.view!=="home" && !atlas.visible
            Layout.fillWidth: true
            music: window.music; viewState: window.s
            onOpenRoute: window.openTrip()
            onChangeDirection: atlas.openSounds("current")
        }
        RowLayout {
            visible: window.s.signedIn && !window.special && !["artist","album"].includes(window.s.entityKind) && window.s.view !== "resonance" && window.s.view !== "atlas"
            Layout.fillWidth: true
            Layout.topMargin: window.height < 640 ? 0 : 10
            Label {
                text: window.s.view === "search" && window.s.query ? window.s.query : window.openLibrary && window.s.view==="files" ? window.openLibrary.title : window.s.heading
                elide: Text.ElideRight; textFormat: Text.PlainText
                font.pixelSize: window.height < 640 ? 26 : Theme.title
                font.family: Theme.display; font.weight: Font.DemiBold; font.letterSpacing: -1; Layout.fillWidth: true
            }
            ActionButton { visible: window.s.view === "files" && window.s.loadedCount>0; objectName: "browseLibrary"; text: "Альбомы и исполнители"; onClicked: window.navigate("library") }
            ActionButton { visible: window.s.view === "files"; enabled: window.s.loadedCount>0; text: "Слушать"; symbol: "play"; primary: true; onClicked: window.music.play_page() }
            Label { visible: window.s.view === "likes" && window.s.total >= 0; text: window.s.total + " треков"; color: Theme.secondary }

        }
        Item { Layout.fillHeight: true; visible: openPanel.empty }
        Label {
            visible: openPanel.empty; text: window.openLibrary?.title || "Моя музыка"
            font.family: Theme.display; font.pixelSize: window.height<550 ? 32 : 54
            font.weight: Font.DemiBold; font.letterSpacing: -1.6
        }
        OpenPanel {
            id: openPanel
            readonly property bool empty: !!library && window.s.view==="home" && !window.s.loadedCount && !window.hasCurrent
            library: window.openLibrary
            music: window.music
            shown: window.s.view==="files" || (window.s.view==="home" && !window.s.loadedCount)
            Layout.fillWidth: true
        }
        Item { Layout.fillHeight: true; visible: openPanel.empty }
        Route { id: journey; openMusic: !!window.openLibrary; onConfigure: settings.open(); onAtlas: key => window.onMap(key); onExplain: text => tracks.explain(text); onSearch: window.navigate("search"); Layout.fillHeight: !journey.listMode; music: window.music; viewState: window.s; studio: window.studio; Layout.fillWidth: true; visible: window.s.signedIn && window.s.view === "resonance" }
        RowLayout {
            visible: window.s.signedIn && window.s.view === "search"
            Layout.fillWidth: true
            Repeater {
                model: [{kind:"all", title:"Все"}, {kind:"track", title:"Треки"}, {kind:"artist", title:"Исполнители"}, {kind:"album", title:"Альбомы"}]
                ActionButton { required property var modelData; text: modelData.title; selected: window.s.searchType === modelData.kind; onClicked: window.music.search_tab(modelData.kind) }
            }
        }
        EntityHeader { music: window.music; viewState: window.s; Layout.fillWidth: true; visible: window.s.signedIn && (window.s.entityKind === "artist" || window.s.entityKind === "album") }
        RowLayout {
            visible: window.s.signedIn && window.s.view === "likes"
            Layout.fillWidth: true
            ActionButton { objectName: "likesAtlas"; visible: window.studio.atlas; text: "Atlas"; symbol: "map"; onClicked: window.navigate("atlas") }
            ActionButton { objectName: "playLiked"; text: "Слушать"; symbol: "play"; primary: true; enabled: window.s.ready && window.s.total>0; onClicked: window.music.play_collection(false) }
            ActionButton { text: "Перемешать"; symbol: "shuffle"; enabled: window.s.ready && window.s.total>0; onClicked: window.music.play_collection(true) }
            Item { Layout.fillWidth: true }
            Label { visible: window.width >= 900; text: "Загружено " + window.s.loadedCount + " из " + window.s.total; color: Theme.secondary; font.pixelSize: Theme.caption }
        }
        Item {
            visible: !window.s.signedIn
            Layout.fillWidth: true; Layout.fillHeight: true

            id: welcome
            readonly property var choices: visible && window.sources ? window.sources.options : []
            readonly property var collection: choices.find(o=>o.available && (o.key==="listening" || o.key==="open"))
            readonly property bool personal: choices.some(o=>o.available && o.key==="personal")
            property bool login: false
            readonly property bool signing: login || !window.sources || !!window.s.code
            Column {
                x: parent.width*.055
                width: parent.width*.39
                anchors.verticalCenter: parent.verticalCenter
                spacing: window.narrow ? 12 : 20
                Brand { size: Math.min(78,welcome.width*.08) }
                Label {
                    text: "Music is a place"; font.pixelSize: window.narrow ? 20 : 29
                    font.letterSpacing: -.7; color: Theme.text
                }
                Label {
                    width: parent.width
                    color: Theme.secondary; font.pixelSize: window.narrow ? 15 : 18
                    text: "Включите песню, найдите похожие или соберите путешествие под настроение."
                    wrapMode: Text.WordWrap; lineHeight: 1.16
                }
            }
            ScrollView {
                anchors.right: parent.right; anchors.rightMargin: parent.width*.045
                width: Math.min(490,parent.width*.46); height: parent.height; clip: true
                id: loginView
                contentWidth: availableWidth
                ColumnLayout {
                    width: loginView.availableWidth; height: Math.max(implicitHeight, loginView.availableHeight)
                    spacing: window.narrow ? 9 : 14
                    Item { Layout.fillHeight: true }
                    Label {
                        text: welcome.signing ? "Яндекс Музыка" : "С чего начнём?"
                        font.weight: Font.DemiBold; font.letterSpacing: -.9; font.pixelSize: window.narrow ? 24 : 34
                        Layout.bottomMargin: 8
                    }
                    ActionButton {
                        objectName: "welcomePlay"; visible: !!welcome.collection && !welcome.signing
                        enabled: !window.s.authBusy
                        text: "Открыть подборку"; primary: true; symbol: "library"
                        onClicked: picker.chosen(welcome.collection.key)
                    }
                    Label {
                        visible: !!welcome.collection && !welcome.signing
                        Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.secondary
                        text: (welcome.collection?.title || "")+"  ·  Уже на устройстве"
                    }
                    ActionButton {
                        objectName: "welcomePersonal"; visible: welcome.personal && !welcome.signing
                        enabled: !window.s.authBusy
                        text: "Открыть свои файлы"; symbol: "queue"; primary: !welcome.collection
                        onClicked: picker.chosen("personal")
                    }
                    ActionButton {
                        objectName: "welcomeLogin"; visible: !welcome.signing
                        enabled: !window.s.authBusy
                        text: window.s.authBusy ? "Проверяем вход…" : "Войти в Яндекс Музыку"
                        symbol: "account"; primary: !welcome.collection && !welcome.personal
                        onClicked: welcome.login=true
                    }
                    ActionButton {
                        objectName: "welcomeSource"
                        visible: !!window.sources; enabled: !window.s.authBusy
                        text: "Все источники"; symbol: "forward"; onClicked: picker.open()
                    }
                    ColumnLayout {
                    visible: welcome.signing
                    Layout.fillWidth: true
                    Label { text: "Неофициальный клиент. Подтвердите вход в браузере."; color: Theme.secondary; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    CheckBox { text: "Запомнить аккаунт на этом устройстве"; checked: window.s.remember; enabled: !window.s.authBusy; Layout.alignment: Qt.AlignLeft; onToggled: window.music.remember_account(checked) }
                    ActionButton { text: window.s.authBusy ? "Ожидаем подтверждения…" : "Войти через браузер"; symbol: "account"; primary: !window.sources; enabled: !window.s.authBusy; Layout.alignment: Qt.AlignLeft; onClicked: window.music.login() }
                    Label { visible: window.s.code.length > 0; text: window.s.code; font.pixelSize: 32; font.bold: true; Layout.alignment: Qt.AlignLeft; Accessible.name: "Код подтверждения " + window.s.code }
                    Label { visible: window.s.code.length > 0; text: window.s.loginUrl; textFormat: Text.PlainText; color: Theme.secondary; wrapMode: Text.WordWrap; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft }
                    RowLayout {
                        visible: window.s.authBusy
                        Layout.alignment: Qt.AlignLeft
                        ActionButton { text: "Открыть браузер"; visible: window.s.code.length > 0; onClicked: window.music.open_browser() }
                        ActionButton { text: "Отменить"; onClicked: window.music.cancel_login() }
                    }
                    Label { text: window.s.accountMessage; visible: text.length > 0; textFormat: Text.PlainText; wrapMode: Text.WordWrap; Layout.fillWidth: true; color: Theme.secondary }
                    ActionButton { text: window.s.storageAction === "delete" ? "Удалить сохранённый вход" : "Повторить доступ"; visible: window.s.authError.length > 0; enabled: !window.s.authBusy; onClicked: window.music.retry_storage() }
                    Label { visible: window.s.authError.length > 0; text: window.s.authError; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    ActionButton { visible: !!window.sources && !window.s.authBusy; text: "Назад"; onClicked: welcome.login=false }
                    }
                    Item { Layout.fillHeight: true }
                }
            }
        }
        Shelf {
            id: shelf
            opacity: shelf.library ? 1 : Math.max(0,2*platter.weights[0]-1)
            music: window.music; viewState: window.s; visible: window.s.signedIn && window.special && !openPanel.empty
            onFocusTrack: window.toggleListening()
            libraryInfo: !!window.openLibrary
            sourceTitle: window.sources?.title || window.openLibrary?.title || ""
            onSoundInfo: key=>openPanel.openInfo(key)
            onRequestSound: key => {
                if(key)atlas.launch(key,30,"auto",false,0)
                else atlas.openSounds()
            }
            onAround: key => window.onMap(key)
            onOpenRoute: window.openTrip()
            onSavedTrips: { window.navigate("atlas"); atlas.openSaved() }
            onRoute: song => window.similar(song)
            Layout.fillWidth: true; Layout.fillHeight: true
        }
        RowLayout {
            visible: window.s.signedIn && (window.s.pageError.length > 0 || (window.s.view==="atlas" && !!window.s.likesError))
            Layout.fillWidth: true
            Label { text: "Не удалось загрузить раздел. " + (window.s.view==="atlas" ? window.s.likesError : window.s.pageError); textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ActionButton { text: "Повторить"; symbol: "retry"; onClicked: window.music.retry_page() }
        }
        RowLayout {
            visible: window.s.signedIn && window.s.storageAction === "save"
            Layout.fillWidth: true
            Label { text: window.s.accountMessage; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ActionButton { text: "Повторить сохранение"; enabled: !window.s.authBusy; onClicked: window.music.retry_storage() }
        }
        TrackList {
            id: tracks
            localInfo: !!window.openLibrary
            onSongInfo: key=>openPanel.openInfo(key)
            onExplore: row => window.similar(row)
            onMapTrack: key => window.onMap(key)
            music: window.music
            viewState: window.s
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: window.s.signedIn && !window.special && window.s.view !== "stations" && window.s.view !== "atlas" && (window.s.view !== "resonance" || journey.listMode)
            Label {
                anchors.centerIn: parent
                visible: window.s.view !== "resonance" && tracks.count === 0 && window.s.pageStatus !== "loading" && !window.s.pageError
                text: window.s.view === "search" ? (window.s.query ? "Ничего не найдено" : "Введите название песни или исполнителя") : window.s.view==="likes" ? "Добавляйте песни сердцем в плеере или в списке" : "Здесь пока нет треков"
                color: Theme.secondary
            }
        }
        Atlas {
            id: atlas
            onVisibleChanged: window.globalQuery=false
            onModeIndexChanged: window.globalQuery=false
            courier: platter
            queueOpen: queue.visible
            queueEntry: queue.visible ? queue.hoveredEntry : ""
            queueHover: queue.visible ? (queue.pointed || queueTrail.tracks[queueTrail.picked]?.id || "") : ""
            playerHidden: player.concealed
            overlayInset: errors.height>0 || atlas.modeIndex!==2 ? 0 : player.height + player.anchors.bottomMargin - 8
            music: window.music; viewState: window.s; studio: window.studio
            visible: window.s.signedIn && window.s.view === "atlas"
            Layout.fillHeight: true; Layout.fillWidth: true
            onConfigure: window.openLibrary ? openPanel.openInfo(atlas.selected.id || "") : settings.open()
            onSearch: window.navigate("search")
            onOpenQueue: queue.open()
            onList: window.navigate(window.s.local ? "files" : "likes")
            onSimilar: row => window.similar(row)
            onEcho: row => window.echo(row)
        }
        Stations { id: stationPage; music: window.music; viewState: window.s; Layout.fillWidth: true; Layout.fillHeight: true; visible: window.s.signedIn && window.s.view === "stations" }
    }
    BusyIndicator {
        anchors.right: body.right; anchors.top: body.top; anchors.topMargin: 48
        width: 23; height: 23
        visible: running; running: window.s.signedIn && window.s.pageStatus==="loading" && !window.listening
        Accessible.name: window.s.view==="search" ? "Ищем" : "Загружаем"
    }
    ColumnLayout {
        id: errors
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: player.top
        spacing: 0
        RowLayout {
            visible: window.s.playerError.length > 0
            Layout.fillWidth: true
            Layout.margins: Theme.small
            Label { text: "Ошибка воспроизведения: " + window.s.playerError; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ActionButton { text: "Повторить"; symbol: "retry"; enabled: window.hasCurrent && window.s.ready; onClicked: window.music.retry_play() }
        }
        RowLayout {
            visible: window.s.stationError.length > 0
            Layout.fillWidth: true
            Layout.margins: Theme.small
            Label { text: window.s.stationError; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ActionButton { text: "Повторить"; symbol: "retry"; enabled: !window.s.refilling; onClicked: window.music.retry_station() }
        }
        RowLayout {
            visible: window.s.likeError.length > 0
            Layout.fillWidth: true
            Layout.margins: Theme.small
            Label { text: window.s.likeError; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ActionButton { text: "Закрыть"; onClicked: window.music.clear_like_error() }
        }
    }
    Pane {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: player.top
        visible: !!atlas.travel.starting || window.s.startingStation
        z: 7; padding: 5
        background: Rectangle { radius: 8; color: Theme.sidebar }
        RowLayout {
            Label { text: window.s.startingStation ? "Подключаем станцию…" : "Подбираем музыку…"; leftPadding: 8 }
            ActionButton {
                text: "Отменить"; objectName: "cancelIntent"
                onClicked: window.music.cancel_pending()
            }
        }
    }
    Binding { target: Theme; property: "bloom"; value: relief.bass }
    Item {
        id: bendTarget
        x: window.width*.8-1; y: window.height*.35-1
        width: 2; height: 2
    }
    DreamRecord {
        id: platter
        clock: window.music.studio.motion
        playing: window.s.playbackStatus === "playing"
        z: .7
        view: window.s.view==="home" ? 0 : window.s.view==="atlas" ? atlas.modeIndex+1 : -1
        active: !window.listening && window.s.signedIn && !openPanel.empty
        targetItem: view===0 ? bendTarget : atlas.disc
        identity: (window.sources?.selected || "")+"/"+(window.s.currentId || "")+"/"+window.s.currentEntry

        waiting: view>0 && atlas.waiting
        interacting: view===3 && atlas.camera.manualInput

    }
    PlayerBar {
        id: player; music: window.music; viewState: window.s; queueOpen: queue.visible
        pointerDown: contact.active && containsPoint(contact.point.pressPosition.x,contact.point.pressPosition.y-y)
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.bottomMargin: window.height < 550 ? 6 : window.height*.023
        height: (window.s.signedIn && !openPanel.empty) || window.s.currentId || window.s.loaded ? Math.min(112,Math.max(76,window.height*.107)) : 0
        visible: height > 0 && !window.listening
        onFocusTrack: window.toggleListening()
        onSettings: settings.open()
        onNowPlaying: window.navigate("home")
        onShowQueue: queue.visible ? queue.close() : queue.open()
    }
    Drawer {
        id: queue
        objectName: "queuePanel"
        edge: Qt.RightEdge
        property var rows: visible ? window.music.queueRows : []
        property string pointed: ""
        property string hoveredEntry: ""
        function inspect(index) {
            queueTrail.picked=index
            if (atlas.visible) atlas.inspectQueue(index)
        }
        onClosed: { pointed=""; hoveredEntry=""; queueTrail.picked=-1 }
        enter: Transition { SmoothedAnimation { velocity: Theme.motion ? 5:1000 } }
        exit: Transition { SmoothedAnimation { velocity: Theme.motion ? 6:1000 } }
        width: Math.min(440, window.width*.62)
        height: player.y - 6
        modal: false
        dim: false
        background: Rectangle { color: Theme.sidebar; border.color: Theme.line }
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Theme.gap
            RowLayout {
                Label { text: "Очередь"; font.pixelSize: 30; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ActionButton { objectName: "closeQueue"; text: "Закрыть очередь"; symbol: "close"; iconOnly: true; onClicked: queue.close() }
            }
            ActionButton { objectName: "queueTrip"; visible: window.s.onJourney && window.studio.atlas
                text: "Открыть путешествие"; symbol: "map"; onClicked: window.openTrip()
            }
            Label { visible: !!queue.rows.length; text: !visible ? "" : (Theme.sourceTitle(window.s.source) || "Музыка ещё не выбрана") + (window.s.finiteQueue ? "     "+(window.s.queueIndex+1)+" / "+window.s.queueSize : ""); textFormat: Text.PlainText; color: Theme.secondary; elide: Text.ElideRight; Layout.fillWidth: true }
            Trail {
                id: queueTrail
                Layout.fillWidth: true; compact: true
                tracks: queue.visible && window.s.onJourney ? window.music.activeRoute : []
                current: tracks.length ? window.s.queueIndex : -1; elapsed: visible ? window.music.position : 0
                onChoose: step=>queue.inspect(step)
                onPlay: step=>window.music.jump_queue(step)
                onHoveredStepChanged: {
                    queue.pointed=tracks[hoveredStep]?.id || ""
                    queue.hoveredEntry=atlas.line[hoveredStep]?.entryId || ""
                }
            }
            Label {
                visible: !queue.rows.length
                Layout.fillWidth: true; wrapMode: Text.Wrap
                text: "Очередь пуста. Включите песню из медиатеки или поиска."
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                reuseItems: true
                model: queue.rows
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    id: queued
                    objectName: "queuedStep"+modelData.queueIndex
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: Theme.track
                    enabled: modelData.available && modelData.queueIndex !== -1
                    hoverEnabled: true
                    onHoveredChanged: {
                        let key=modelData.id.split(":")[0]
                        if(hovered) { queue.pointed=key; queue.hoveredEntry=modelData.entryId || "" }
                        else if(queue.pointed===key){ queue.pointed=""; queue.hoveredEntry="" }
                    }
                    ListView.onPooled: if(hovered){queue.pointed="";queue.hoveredEntry=""}
                    onClicked: window.s.onJourney || (atlas.visible && window.s.finiteQueue) ? queue.inspect(modelData.queueIndex) : window.music.jump_queue(modelData.queueIndex)
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: queueActions.popup()
                    }
                    Keys.onPressed: event => { if(event.key===Qt.Key_Menu) { queueActions.popup(); event.accepted=true } }
                    SongMenu {
                        id: queueActions
                        viewState: window.s; music: window.music
                        song: queued.modelData; localInfo: !!window.openLibrary
                        onShowAlbum: { queue.close(); window.music.open_entity("album", String(song.albumId)) }
                        onExplore: window.similar(song)
                        onLocate: window.onMap(song.id)
                        onInfo: { queue.close(); openPanel.openInfo(song.id) }
                    }
                    onDoubleClicked: if(window.s.onJourney || (atlas.visible && window.s.finiteQueue))window.music.jump_queue(modelData.queueIndex)
                    Keys.onReturnPressed: window.music.jump_queue(modelData.queueIndex)
                    Accessible.description: window.s.onJourney || (atlas.visible && window.s.finiteQueue) ? "Выбрать. Двойной щелчок или Enter запускает трек." : ""
                    background: Rectangle { color: queued.modelData.isCurrent ? Theme.selected : queued.hovered || (atlas.visible && atlas.highlightEntry && atlas.highlightEntry===queued.modelData.entryId) ? Theme.hover : "transparent"; radius: 6; border.width: queued.visualFocus ? 2 : 0; border.color: Theme.accent }
                    contentItem: RowLayout {
                        spacing: 12
                        Artwork { url: queued.modelData.cover || ""; label: queued.modelData.title || "" }
                        ColumnLayout {
                        Label { text: (queued.modelData.isCurrent ? (Theme.playbackLabel(window.s.playbackStatus) + ": ") : "") + queued.modelData.title; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true; color: queued.modelData.isCurrent ? Theme.accent : Theme.text }
                        Label { text: queued.modelData.artist || queued.modelData.detail || ""; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true; color: Theme.secondary; font.pixelSize: Theme.caption }
                        }
                        StableClock { visible: queue.width>370; seconds: Math.floor(queued.modelData.duration || -1); pixelSize: 12 }
                        ActionButton { text: "Действия с песней"; symbol: "menu"; iconOnly: true; onClicked: queueActions.popup() }
                    }
                }
            }
        }
    }
    Preferences { id: settings; sources: window.sources; onPick: { settings.close(); picker.open() }
        openMusic: !!window.openLibrary; onRefresh: {
        if (atlas.visible) atlas.refresh()
        if (journey.visible && window.s.pageStatus==="idle" && !window.studio.expanding) journey.build()
    }
        music: window.music; viewState: window.s; studio: window.studio }
    Label {
        visible: window.s.demo || (window.s.local && !window.sources)
        anchors.top: parent.top; anchors.horizontalCenter: parent.horizontalCenter
        text: window.openLibrary ? "ЛОКАЛЬНО   /   "+window.openLibrary.mode : window.s.local ? "ЛОКАЛЬНО   /   ТОЛЬКО НА СЕАНС" : window.height < 600 ? "ДЕМО" : "ДЕМО   /   СИНТЕТИЧЕСКИЙ ЗВУК"; color: Theme.accent; font.pixelSize: 10; font.letterSpacing: 1.4
    }
    Dialog {
        id: about
        title: "Sareo    /    Zinverno Labs"
        anchors.centerIn: parent
        width: 470
        modal: true
        standardButtons: Dialog.Ok
        Label { width: parent.width; text: "Music is a place\n\n"+(window.openLibrary ? "Sareo Core   /   "+window.openLibrary.mode+"\n\nЛокальная коллекция без входа. Признаки рассчитываются на устройстве. Права на запись можно посмотреть в меню «О композиции».\n\nPolyForm Noncommercial 1.0.0. Иконки GNOME Project / Adwaita (LGPL-3.0)." : "Неофициальный клиент Яндекс Музыки.\nPolyForm Noncommercial 1.0.0, без гарантий.\n\nПри включённом запоминании токен хранится только в системном Secret Service. При отказе хранилища — только в памяти текущего сеанса.\nИстория временно скрыта: новые прослушивания в ней не подтверждены.\n\nИконки: GNOME Project / Adwaita (LGPL-3.0)."); wrapMode: Text.WordWrap }
    }
}
