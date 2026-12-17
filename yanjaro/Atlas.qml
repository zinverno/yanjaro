pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: atlas
    objectName: "travelAtlas"
    // A view change is never a transport command.
    required property var courier
    readonly property alias camera: map
    readonly property var stations: deck.stations
    readonly property bool waiting: modeIndex===2 ? !!playing && (decode.running || travel.busy) && !map.now :
        !!playing && (modeIndex===0 ? !deck.manual && !!now.id : focusKey===playing && !!deck.center.id)
    readonly property Item disc: modeIndex===2 ? map.landing : deck.visible ? (deck.visibleSongs.find(dot=>dot.shown && dot.now) || null) : null
    property int modeIndex: 2
    readonly property var live: engine.live
    // Only the queue revision invalidates this snapshot. Hiding Atlas does not.
    property var orderedLine: null
    onLiveChanged: orderedLine=visible && live ? JSON.parse(live.lineJson()) : null
    readonly property var line: orderedLine || []
    readonly property var edit: visible ? live.edit : ({rows:[]})
    readonly property int indexNow: viewState.finiteQueue ? viewState.queueIndex : -1
    readonly property var now: line.length && line[indexNow] || ({})
    readonly property var next: line.length && line[indexNow+1] || ({})
    property bool detailsOpen: false
    readonly property bool inspectRoute: detailsOpen || !!map.zone
    function closeTools() {
        detailsOpen=false
        map.zone=null
        map.forceActiveFocus()
    }
    function tools(directory) {
        clearChoice()
        map.zone=null
        map.browsing=directory
        detailsOpen=true
    }
    property string focusKey: ""
    property var centers: []
    property string queueEntry: ""
    property bool queueOpen: false
    property string highlightEntry: ""
    property var chosen: ({})
    readonly property bool canReturn: visible && modeIndex===1 && centers.length>0
    signal echo(var row)

    function entryFor(key) {
        if (now.id===key) return now
        return line.find((r,i)=>i>indexNow && r.id===key)
    }
    function clearChoice() {
        chosen={}
        live.cancel()
    }
    function choose(row) {
        if(!row?.id)return
        live.cancel()
        chosen=row.entryId ? row : (entryFor(row.id) || row)
    }
    function inspectQueue(index) {
        if (!line[index])return
        if(modeIndex===2)selectKey(line[index].id,true)
        else if(modeIndex===0)deck.browse(index)
        choose(line[index])
    }
    function locateChoice() {
        let key=chosen.id
        switchMode(2)
        explore(key)
    }
    function playItem(row) {
        if(!row?.available)return
        let i=row.entryId ? line.findIndex(r=>r.entryId===row.entryId) : -1
        clearChoice()
        if(i>=0)music.jump_queue(i)
        else if(!row.entryId)engine.play_one(row.id)
    }
    function near(key, remember=false) {
        if(!key)return
        if (remember && focusKey && focusKey!==key)
            centers=[...centers.slice(-31),{key:focusKey,pick:chosen}]
        else if(!remember)centers=[]
        clearChoice()
        focusKey=key
        modeIndex=1
        live.around(key)
    }
    function previousCenter() {
        if(!canReturn)return false
        let before=centers[centers.length-1], saved=centers.slice(0,-1)
        near(before.key)
        centers=saved
        chosen=before.pick
        return true
    }
    function switchMode(index) {
        clearChoice()
        if(index===1) {
            let key=focusKey || playing || selected.id
            if(key)near(key,!!focusKey)
            else modeIndex=1
        } else {
            if(index===2 && index===modeIndex){ map.remember(); map.fit() }
            modeIndex=index
        }
    }
    onModeIndexChanged: {
        Qt.callLater(updateWheel)
        if(modeIndex!==2){map.tracking=false; closeTools()}
    }
    Connections {
        target: atlas.live
        function onApplied() {
            atlas.chosen={}
            if(atlas.traveling)atlas.showPath()
        }
        function onOrdered() {
            atlas.orderedLine=atlas.visible ? JSON.parse(atlas.live.lineJson()) : null
            if(atlas.chosen.entryId && !atlas.line.some(r=>r.entryId===atlas.chosen.entryId))
                atlas.clearChoice()
        }
    }
    Shortcut {
        sequence: "Escape"
        enabled: atlas.visible && !!atlas.chosen.id && !atlas.queueOpen && !actions.visible && !saved.visible && !filters.visible
        onActivated: atlas.clearChoice()
    }
    Shortcut {
        sequences: ["Return","Enter"]
        enabled: atlas.visible && !!atlas.chosen.id && !atlas.queueOpen && !actions.visible && !saved.visible && !filters.visible &&
                 atlas.Window.activeFocusItem?.objectName!=="timeStrip" &&
                 !(atlas.Window.activeFocusItem instanceof TextInput) && !(atlas.Window.activeFocusItem instanceof Button)
        onActivated: atlas.playItem(atlas.chosen)
    }
    property bool classic: false
    property bool linger: false
    property bool keepNext: true
    readonly property bool passage: !!travel.boundaries && !classic && mode!=="Stay"
    readonly property bool inPassage: viewState.onJourney && viewState.source==="Passage"
    function lengthText(seconds) {
        let n=Math.round(seconds/60)
        return n<60 ? n+" мин" : Math.floor(n/60)+" ч"+(n%60 ? " "+n%60+" мин" : "")
    }
    required property var music
    required property var viewState
    required property var studio
    signal list()
    signal openQueue()
    readonly property bool guided: following && inPassage && draft.some(r=>r.character)
    function openSounds(source="") {
        filters.show(source || (traveling && !viewState.journeyDone ? "current":"auto"), !visible)
    }
    function launch(key,duration,source,direct,bg) {
        const members=source==="area" ? directory.members.slice() : []
        previewRequested=false
        engine.listen_for(key,duration,source,members,direct,bg)
    }
    function openSaved() { saved.open() }
    function openActive() {
        if (!traveling || travel.busy) return
        detailsOpen=false
        switchMode(0)
        deck.browse(-1)
        map.tracking=false
        engine.inspect_active()
        map.zone=null
        map.browsing=false
        choosingEnd=false
        selection=[]
        showPath()

    }
    function showPath() {
        if (!draft.length) return
        mode=travel.mode
        classic=!travel.passage
        following=true
        start=draft[0].id
        finish=mode==="Journey" ? draft[draft.length-1].id : ""
        stops=draft.filter(row=>row.routeStop && row.id!==start && row.id!==finish).map(row=>row.id)
        minutes.value=Math.max(1,Math.round(travel.seconds/60))
        markProgress()
    }
    signal search()
    signal configure()
    signal similar(var row)
    readonly property var engine: music.studio.journey
    readonly property var travel: engine?.state || ({rows:[],saved:[]})
    property var nodes: []
    property var world: ({})
    // Decode at most 800 records per frame. A new snapshot discards partial work.
    Timer {
        id: decode
        property int page: 0
        property var pending: []
        property var spatial
        interval: 1
        function begin() {
            stop(); pending=[]; page=0
            spatial=map.emptyIndex()
            nextPage()
        }
        function nextPage() {
            const json=atlas.engine.mapPage(page++)
            if(json) {
                const batch=JSON.parse(json)
                map.indexPage(spatial,batch)
                for(let n of batch)pending.push(n)
                if(page<atlas.engine.mapPageCount) { restart();return }
            }
            atlas.world=JSON.parse(atlas.engine.worldJson)
            atlas.nodes=pending
            map.publishIndex(spatial)
            spatial=null
            pending=[]
        }
        onTriggered: nextPage()
    }
    property bool recalling: false
    Connections {
        target: atlas.engine
        function onChanged() {
            if (!atlas.recalling || atlas.travel.planning) return
            atlas.recalling=false
            if (!atlas.travel.rows.length) return
            atlas.stops=atlas.travel.rows.filter(row=>row.routeStop).map(row=>row.id)
            minutes.value=Math.max(1,Math.round(atlas.travel.seconds/60))
            Qt.callLater(map.fitRoute)
        }
        function onMapped() { decode.begin(); if(atlas.visible && atlas.modeIndex===1)atlas.live.around(atlas.focusKey) }
        function onStartedIntent() { atlas.showPath() }
    }
    // Change the window filter after the click that opened or closed Atlas.
    function updateWheel() { if(engine && Window.window)engine.watch_zoom(Window.window,map,visible && modeIndex===2) }
    Connections {
        target: atlas.Window.window
        function onVisibleChanged() {
            if(atlas.Window.window.visible && atlas.visible && atlas.modeIndex===1 && atlas.focusKey)
                atlas.live.around(atlas.focusKey)
        }
    }
    Component.onCompleted: { decode.begin(); if(visible)Qt.callLater(updateWheel) }
    readonly property var filtered: !filters.mask ? [] : filters.mask & 16384 ?
                                    filters.ordered.filter(k=>map.matches(map.points[k])) :
                                    nodes.filter(n=>n.available && map.matches(n)).map(n=>n.id)
    readonly property bool directoryVisible: !!map.zone || (map.spatial && map.browsing && !map.localView && !draft.length && !selection.length && !map.drawing && (mode==="Stay" || choosingEnd))
    property bool choosingEnd: false
    property string pendingKey: ""
    property bool previewRequested: false
    readonly property int panelWidth: small ? 222 : Math.min(274,Math.max(244,width*.21))
    function explore(key) {
        modeIndex=2; clearChoice()
        pendingKey=key
        if(visible) Qt.callLater(openPending)
    }
    function openPending() {
        if(!visible || !pendingKey || decode.running)return
        let n=map.points[pendingKey]
        if(n) {
            pendingKey=""
            selectMode("Stay")
            map.around(n)
        } else if(!travel.busy && !viewState.fetchingLikes) {
            music.notice("Этой песни пока нет на карте")
            pendingKey=""
        }
    }
    function districtEnd(key,first) {
        detailsOpen=true
        const node=map.points[key]
        if(!node)return
        map.zone=null
        selected=node
        if(first) {
            selectMode("Journey")
            start=key; finish=""; stops=[]
            map.remember();map.fit()
            choosingEnd=true
        } else {
            choosingEnd=false
            endpoint(false)
            map.focusNode(node)
            prepare()
        }
    }
    onDraftChanged: if(previewRequested && draft.length>1 && !area) {
        previewRequested=false
        Qt.callLater(map.fitRoute)
    }
    readonly property var activePath: visible && traveling && (!following || area) ? music.activeRoute : []
    readonly property int currentIndex: visible && traveling ? viewState.queueIndex : -1
    readonly property var activePast: (following && !area ? draft : activePath).slice(0,currentIndex+1).map(r=>r.id)
    property string queueHover: ""
    property string stepHover: ""
    readonly property bool inPreview: draft.length>0 && !following
    readonly property var draft: travel.rows.map(r=>Object.assign({},r,{id:r.id.split(":")[0]}))
    readonly property bool area: travel.mode==="Stay" || travel.mode==="Selection"
    readonly property bool previewArea: (selection.length>0 || (draft.length>0 && area)) && !following
    readonly property var region: visible && selected.available && mode==="Stay" && engine && !travel.busy ? engine.area(selected.id) : []
    readonly property var path: draft.length && !area ? draft : activePath.some(r=>r.transition!=null) && !previewArea ? activePath : []
    readonly property int likedCount: nodes.filter(n=>n.liked).length
    readonly property bool small: width<900 || height<455
    property int overlayInset: 0
    property bool playerHidden: false
    property real footer: playerHidden ? 0 : overlayInset
    Behavior on footer { enabled: Theme.motion && atlas.visible; NumberAnimation { duration: 170; easing.type: Easing.OutQuad } }
    property bool tuning: false
    property var selected: ({})
    property string mode: "Stay"
    property string start: ""
    property string finish: ""
    property var stops: []
    property var passed: []
    property var selection: []
    property bool following: false
    property string previewKey: travel.rows.map(r=>r.id).join(",")
    onPreviewKeyChanged: { stepHover=""; if (!previewKey) following=false }
    property int match: 0
    readonly property var points: [start,...stops,finish].filter(Boolean)
    spacing: small ? 4 : 7
    component Tool: ActionButton {
        implicitHeight: 34
        implicitWidth: iconOnly ? 34 : Math.max(34,implicitContentWidth+18)
        font.pixelSize: Theme.caption
    }
    component TravelTime: SpinBox {
        id: spin
        implicitWidth: 116; implicitHeight: 34
        leftPadding: 36; rightPadding: 36
        up.indicator: Label {
            x: spin.width-width
            width: 36; height: spin.height; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            text: "+"; color: Theme.accent; font.pixelSize: 19
        }
        down.indicator: Label {
            width: 36; height: spin.height; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            text: "−"; color: Theme.accent; font.pixelSize: 19
        }
        background: Rectangle { radius: 9; color: Theme.hover; border.width: spin.activeFocus?1:0; border.color: Theme.accent }
    }
    function toggle(n) {
        if (!n.available) return
        map.browsing=false
        selected=n; following=false
        selection=selection.includes(n.id) ? selection.filter(k=>k!==n.id) : [...selection,n.id]
        mode="Stay"
        if(selection.length) engine.prepare("Selection",selection,0,0,0,false)
        else engine.clear()
    }
    function clearArea() {
        selection=[]
        engine.clear()
        detail.contentItem.contentY=0
    }
    function inspect(n) {
        if(following && map.zone)detailsOpen=true
        map.browsing=false; map.zone=null
        choosingEnd=false
        if(selection.length || (!following && mode!=="Journey" && selected.id!==n.id)) clearArea()
        selected=n
        detail.contentItem.contentY=0
    }
    function refresh() { engine.refresh(travel.extra) }
    function center(n,keepScroll=false) {
        if (!n) return
        map.zone=null;choosingEnd=false
        reveal.stop()
        selected=n
        if(!keepScroll)detail.contentItem.contentY=0
        map.focusNode(n)
    }
    function selectKey(k,keepScroll=false) {
        if(!map.points[k])return
        if(map.localView)map.around(map.points[k])
        else center(map.points[k],keepScroll)
    }
    function rebuild() {
        if (!nodes.length) filters.clear()
        if(pendingKey) Qt.callLater(openPending)
        selection=selection.filter(k=>nodes.some(n=>n.id===k))
        if (!nodes.length) {  passed=[]; following=false }
        selected=nodes.find(n=>n.id===selected.id) || nodes.find(n=>n.id===viewState.currentId) || (!map.spatial && nodes[0]) || ({})
        if (!nodes.some(n=>n.id===start && n.measured)) {
            start=selected.measured ? selected.id : nodes.find(n=>n.measured && n.available)?.id || ""
            finish=""; stops=[]
        }
        if (!nodes.some(n=>n.id===finish)) finish=""
        stops=stops.filter(k=>nodes.some(n=>n.id===k))
        // SoundMap fits the new bounds itself. A deferred fit would undo a search on arrival.
    }
    function selectMode(name) {
        map.zone=null; choosingEnd=false;previewRequested=false
        selection=[]; mode=name; engine.clear(); following=false; passed=[]
        detail.contentItem.contentY=0
        if(name==="Journey" && selected.measured && !finish) start=selected.id
    }
    function endpoint(first) {
        let k=selected.id
        if(first) { start=k; if(finish===k) finish="" }
        else { finish=k; if(start===k) start="" }
        stops=stops.filter(id=>id!==k)
        engine.clear()
    }
    function recall(index) {
        modeIndex=2; clearChoice()
        let ids=engine.recall(index)
        if(!ids.length) return
        detailsOpen=true
        map.zone=null
        map.browsing=false
        recalling=travel.planning
        mode=travel.mode==="Selection"?"Stay":travel.mode
        if(mode!=="Stay") classic=!travel.passage
        selection=travel.mode==="Selection"?ids:[]
        start=ids[0];finish=mode==="Journey"?ids[ids.length-1]:"";stops=[]
        selected=map.points[start]
        minutes.value=Math.max(1,Math.round(travel.seconds/60))
        following=false;passed=[]
    }
    function prepare(update=false,alternative=false) {
        detailsOpen=true
        selection=[]
        let ids = mode==="Journey" ? points : [selected.id]
        if(mode==="Journey") {
            if(!finish || (!start && !update)) return
            if(update) ids=[playing,...stops,finish]
        }
        previewRequested=mode!=="Stay"
        engine.prepare(mode,ids,minutes.value,smooth.value,outside.value,update,passage,linger,keepNext,alternative)
        keepNext=true
        following=false; passed=[]
    }
    function findSong(input) {
        let q=input.toLowerCase().trim()
        let hits=nodes.filter(n=>(n.title+" "+n.artist).toLowerCase().includes(q))
        if (hits.length) {
            if (mode==="Stay" && area && draft.length && !traveling) clearArea()
            const hit=hits[match++%hits.length]
            center(hit)
            choose(hit)
        }
        if(!hits.length)music.notice("На карте нет совпадений")
    }
    onNodesChanged: rebuild()
    onVisibleChanged: {
        Qt.callLater(updateWheel)
        if(visible) {
            if(!orderedLine && live)orderedLine=JSON.parse(live.lineJson())
            music.studio.discover()
            if(modeIndex===1)live.around(focusKey)
        } else { actions.close(); filters.close(); detailsOpen=false;pendingKey=""; live.cancel() }
    }
    property string playing: viewState.currentId
    property int coverage: studio.indexSize
    onCoverageChanged: if (visible && !studio.indexing) Qt.callLater(refresh)
    onPlayingChanged: markProgress()
    property bool traveling: viewState.onJourney
    onTravelingChanged: if (!traveling) {
        if(following && draft.some(r=>r.character))engine.clear()
        following=false
        passed=[]
    }
    function markProgress() {
        if(following && viewState.onJourney){
            let i=indexNow
            if(i>=0) passed=travel.rows.slice(0,i+1).map(r=>r.id)
        }
    }
    SoundFilters {
        id: filters
        count: atlas.filtered.length
        seed: map.now || atlas.selected
        engine: atlas.engine; travel: atlas.travel
        areaName: map.zone?.title || ""
        hasCurrent: !!atlas.playing && !!map.now?.measured
        changing: atlas.traveling && !atlas.viewState.journeyDone
        playback: visible && changing ? atlas.music.activeRoute : []
        position: visible && changing ? atlas.viewState.queueIndex : -1
        elapsed: visible && changing ? atlas.music.position : 0
        onRequest: (key,duration,source,direct,bg)=>atlas.launch(key,duration,source,direct,bg)
        onListen: atlas.engine.listen(atlas.filtered,"По звучанию")
    }
    Item {
        id: surface
        Layout.fillWidth: true; Layout.fillHeight: true
    }
    LivingStage {
        id: deck
        parent: surface
        anchors.fill: parent
        opacity: map.blend(atlas.courier.weights[1]+atlas.courier.weights[2],.19,.87)
        enabled: atlas.modeIndex!==2
        visible: enabled || opacity>.001
        host: atlas
    }
    Item {
        id: mapPanel
        parent: surface
        anchors.fill: parent
        opacity: map.blend(atlas.courier.weights[3],.26,.94)
        enabled: atlas.modeIndex===2
        visible: enabled || opacity>.001
        ColumnLayout {
            anchors.fill: parent; spacing: 6
        SoundMap {
            id: map
            // Extend the drawable area when the player hides, without changing camera coordinates.
            frameHeight: Math.max(0,height-(timeTrail.visible ? 0:atlas.overlayInset))
            transportInset: timeTrail.visible ? 0:atlas.footer
            courier: atlas.courier
            onShowRegions: atlas.tools(true)
            onSimilarRequest: atlas.similar(atlas.engine.song(atlas.selected.id))
            onShowInspector: atlas.tools(false)
            onShowSounds: atlas.openSounds()
            onList: atlas.list()
            objectName: "soundMap"
            Column {
                anchors.centerIn: parent; width: Math.min(350,parent.width-24); spacing: 14; z: 5
                visible: !atlas.nodes.length
                Label {
                    width: parent.width; wrapMode: Text.Wrap
                    text: atlas.travel.busy || decode.running || atlas.viewState.fetchingLikes ? "Собираем карту…" :
                          atlas.viewState.local ? "Коллекция пока пуста" :
                          atlas.viewState.likesError ? "Загрузка прервана" : "Здесь появятся любимые песни"
                    font.pixelSize: atlas.small ? 21:30; font.weight: Font.DemiBold
                }
                Label {
                    width: parent.width; wrapMode: Text.Wrap; color: Theme.secondary
                    visible: !atlas.viewState.fetchingLikes && !atlas.travel.busy && !decode.running
                    text: atlas.viewState.local ? "Добавьте песни в медиатеку." :
                          "Отмечайте треки сердцем. Atlas соберёт их на одной карте."
                }
                ActionButton {
                    text: atlas.viewState.local ? "Медиатека" : "Найти музыку"
                    objectName: "emptyAtlasAction"
                    symbol: atlas.viewState.local ? "queue" : "search"
                    visible: !atlas.viewState.fetchingLikes && !atlas.travel.busy && !decode.running
                    onClicked: atlas.viewState.local ? atlas.music.navigate("files") : atlas.search()
                }
            }
            Layout.fillWidth: true; Layout.fillHeight: true
            nodes: atlas.nodes
            world: atlas.world
            readonly property int displayedCount: atlas.nodes.length
            filterMask: filters.mask
            rhythms: filters.rhythms
            current: atlas.playing
            playing: atlas.viewState.playbackStatus==="playing"
            route: atlas.path
            alternate: atlas.edit.rows.length ? [atlas.next.id ? atlas.next:atlas.now,...atlas.edit.rows] : []
            inspected: timeTrail.activeStep
            past: atlas.travel.rows.length && !atlas.following ? []:atlas.activePast
            links: atlas.engine && points[focusKey] ? atlas.engine.neighbors(focusKey,localView ? 10 : 6) : []
            canDraw: atlas.travel.measured>=2 && !atlas.travel.busy
            onSketch: keys => {
                atlas.selectMode("Journey")
                atlas.start=keys[0]; atlas.finish=keys[keys.length-1];atlas.stops=keys.slice(1,-1)
                atlas.selected=map.points[atlas.finish]
                atlas.prepare()
            }
            selected: atlas.selected; stops: atlas.mode==="Journey"?atlas.points:[]
            onPick: node => atlas.inspect(node)
            onSelectedByUser: node => atlas.choose(node)
            onZoneChanged: if(zone){atlas.clearChoice();atlas.detailsOpen=false}
            onHoveredChanged: atlas.highlightEntry=atlas.entryFor(hovered)?.entryId || ""
            onToggle: node => {atlas.toggle(node);atlas.detailsOpen=!!atlas.selection.length}
            previewArea: atlas.previewArea
            selection: atlas.area && atlas.draft.length ? atlas.draft.map(r=>r.id) :
                       atlas.selection.length ? atlas.selection : calculate.hovered && atlas.mode==="Stay" ? atlas.region : []
            onClearSelection: {atlas.clearArea();atlas.clearChoice()}
            onPlay: key => { atlas.clearChoice(); atlas.engine.play_one(key) }
            onContext: (node,x,y) => { actions.key=node.id; actions.popup(x,y) }
            Menu {
                id: actions
                objectName: "mapMenu"
                width: 246; padding: 6; margins: 8
                property string key
                readonly property var song: map.points[key] || ({})
                onSongChanged: if(visible && !song.id) close()
                background: Rectangle { radius: Theme.radius; color: Theme.sidebar; border.color: Theme.line }
                MenuItem {
                    enabled: false
                    contentItem: Label {
                        text: actions.song.title || ""; textFormat: Text.PlainText
                        color: Theme.accent; font.weight: Font.DemiBold; elide: Text.ElideRight
                    }
                }
                MenuItem {
                    text: "Слушать"; enabled: !!actions.song.available
                    onTriggered: { atlas.inspect(actions.song); atlas.engine.play_one(actions.key) }
                }
                MenuItem {
                    objectName: "mapNext"; text: "Играть следующей"
                    enabled: atlas.viewState.finiteQueue && !atlas.traveling && !!actions.song.available && actions.key!==atlas.playing
                    onTriggered: atlas.music.play_next(atlas.engine.song(actions.key))
                }
                MenuItem {
                    objectName: "mapAppend"; text: "В конец очереди"
                    enabled: atlas.viewState.finiteQueue && !atlas.traveling && !!actions.song.available
                    onTriggered: atlas.music.enqueue([atlas.engine.song(actions.key)])
                }
                MenuItem { text: "В фокус"; visible: !!actions.song.measured; onTriggered: map.around(actions.song) }
                MenuItem {
                    text: atlas.selection.includes(actions.key) ? "Убрать из выбора" : "Добавить к выбору"
                    enabled: !!actions.song.available; onTriggered: atlas.toggle(actions.song)
                }
                MenuItem {
                    text: "Найти похожие"; objectName: "contextSimilar"
                    enabled: atlas.studio.resonance && !!actions.song.available
                    onTriggered: atlas.similar(atlas.engine.song(actions.key))
                }
                MenuItem {
                    visible: atlas.viewState.local; enabled: visible; height: visible ? implicitHeight : 0
                    text: "О композиции"; onTriggered: { atlas.inspect(actions.song); atlas.configure() }
                }
                MenuItem {
                    text: "Выбрать область"; enabled: !!actions.song.available && !atlas.travel.busy
                    onTriggered: { atlas.selectMode("Stay");atlas.selected=actions.song;atlas.prepare() }
                }
            }
            Shortcut {
                sequence: "Escape"
                enabled: map.visible && !atlas.chosen.id && !actions.visible && !saved.visible && !filters.visible && !(atlas.Window.activeFocusItem instanceof TextInput) &&
                         (map.drawing || map.previewArea || map.tracking || map.localView || atlas.inspectRoute)
                onActivated: atlas.inspectRoute ? atlas.closeTools() : map.cancelGesture()
            }
        }
            Trail {
                id: timeTrail
                objectName: "routeTimeline"
                Layout.fillWidth: true; Layout.bottomMargin: atlas.overlayInset
                compact: atlas.small
                segmented: atlas.following && !map.localView && !details
                tracks: map.visible ? atlas.path : []
                current: !tracks.length || atlas.inPreview ? -1 : atlas.viewState.queueIndex
                elapsed: current<0 || !visible ? 0 : atlas.music.position
                highlight: atlas.queueEntry && atlas.following ? atlas.line.findIndex(r=>r.entryId===atlas.queueEntry) : tracks.findIndex(r=>r.id===(atlas.stepHover || atlas.queueHover || map.hovered))
                withQueue: current>=0
                onQueue: atlas.openQueue()
                onChoose: i=>{ if(atlas.following)atlas.inspectQueue(i); else atlas.selectKey(tracks[i].id,true) }
                onPlay: i=>atlas.following ? atlas.music.jump_queue(i) : atlas.engine.play_one(tracks[i].id)
            }
        }
        Rectangle {
            visible: atlas.inspectRoute
            id: inspector
            x: map.now && map.now.x<map.cx ? Math.max(0,parent.width-width-55) : 0
            width: atlas.panelWidth+34; height: Math.max(160,map.frameHeight-8)
            radius: 20; color: Qt.alpha(Theme.sidebar,.975)
            MouseArea { anchors.fill: parent; onWheel: wheel=>wheel.accepted=true }
            ColumnLayout {
                objectName: "mapInspector"
                anchors.fill: parent; anchors.margins: 12; spacing: 4
                RowLayout {
                    visible: !map.zone
                    ActionButton { text: "Области"; selected: atlas.directoryVisible; visible: map.spatial && !atlas.draft.length && !map.localView && !atlas.selection.length && atlas.mode==="Stay"; onClicked: atlas.tools(true) }
                    ActionButton { text: "Путь"; selected: !atlas.directoryVisible; onClicked: atlas.tools(false) }
                    Item {Layout.fillWidth:true}
                    ActionButton { text: "Закрыть"; symbol: "close"; objectName:"hideTools"; iconOnly:true;onClicked:atlas.closeTools() }
                }
                Flow {
                    Layout.fillWidth:true
                    Layout.preferredHeight:childrenRect.height
                    visible: !atlas.directoryVisible
                    spacing: 2
        ActionButton {
            objectName: "moreMap"
            visible: atlas.viewState.moreLikes && !atlas.viewState.local && !atlas.viewState.likesError
            enabled: atlas.viewState.filling || !atlas.viewState.fetchingLikes
            text: atlas.viewState.filling ? "Приостановить" : "Загрузить все"
            Accessible.name: "Загрузить оставшиеся названия и обложки из избранного"
            ToolTip.visible: hovered
            ToolTip.text: "Запросить оставшиеся страницы избранного без загрузки аудио"
            onClicked: atlas.music.load_favorites()
        }
        ActionButton {
            visible: !atlas.viewState.local
            objectName: "extraMap"
            text: atlas.travel.extra?"Только любимые":"Вне избранного"
            iconOnly: true; symbol: "library"; selected: atlas.travel.extra
            onClicked: atlas.engine.refresh(!atlas.travel.extra)
            ToolTip.visible: hovered
            ToolTip.text: "Добавить треки из открытого поиска и подключённой коллекции"
        }
        ActionButton {
            objectName: "savedRoutes"; text: "Сохранённые"; symbol: "pin"; iconOnly: true
            visible: atlas.travel.saved.length>0
            onClicked: saved.open()
        }
        ActionButton { visible: !atlas.viewState.local || !!atlas.selected.id; text: atlas.viewState.local ? "О песне" : atlas.studio.candidates.length && !atlas.studio.indexSize ? "Подключить звук" : "Настройки"; symbol: atlas.viewState.local?"activity":"tune"; iconOnly: true; onClicked: atlas.configure() }

                    ActionButton { visible: !!filters.mask; symbol:"close"; text:"Сбросить фильтры";iconOnly:true; onClicked:filters.clear() }
                }
            MapDirectory {
                id: directory
                objectName: "mapDirectory"
                visible: atlas.directoryVisible
                camera: map; engine: atlas.engine; travel: atlas.travel
                start: atlas.mode==="Journey" ? atlas.start : ""
                Layout.fillHeight: true; Layout.fillWidth: true; Layout.minimumHeight: 0
                onFromArea: atlas.openSounds("area")
                onInspect: key => {atlas.center(map.points[key]);atlas.choose(map.points[key])}
                onEndpoint: (key,first) => atlas.districtEnd(key,first)
                onCancelTrip: atlas.selectMode("Stay")
            }
            ScrollView {
                visible: !atlas.directoryVisible
                id: detail
                Layout.fillWidth: true
                Layout.minimumHeight: 0
                onContentHeightChanged: if (reveal.running) reveal.restart()
                Timer {
                    id: reveal
                    interval: 60
                    onTriggered: if (previewBar.visible || travelNote.visible) {
                        detail.contentItem.contentY = Math.max(0, Math.min(travelNote.visible ? travelNote.y : previewHeading.y, detail.contentHeight - detail.availableHeight))
                    }
                }
                Layout.fillHeight: true
                clip: true; contentWidth: availableWidth
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                ColumnLayout {
                    width: detail.availableWidth-10
                    spacing: atlas.small ? 4 : 7
                    ItemDelegate {
                        visible: atlas.activePath.length>0 && !atlas.following
                        Layout.fillWidth: true; implicitHeight: 34
                        onClicked: atlas.openActive()
                        contentItem: Label {
                            color: Theme.accent; textFormat: Text.PlainText; elide: Text.ElideRight
                            text: !visible ? "" : "Играет   "+(atlas.viewState.queueIndex+1)+" / "+atlas.activePath.length+"   ·   "+atlas.viewState.current
                        }
                        background: Rectangle { radius: 5; color: Theme.selected }
                    }
                    Tool {
                        visible: map.localView && atlas.selected.id!==map.lensKey
                        objectName: "pickFocus"
                        text: "Выбрать центр"; symbol: "map"
                        onClicked: atlas.inspect(map.points[map.lensKey])
                    }
                    Label {
                        visible: !!atlas.selected.id && !atlas.small
                        text: atlas.selected.id===map.lensKey ? (atlas.selected.id===atlas.playing ? "В ФОКУСЕ  ·  В ПЛЕЕРЕ" : "В ФОКУСЕ") :
                              atlas.selected.id===atlas.playing ? "В ПЛЕЕРЕ" : "ВЫБРАНО НА КАРТЕ"
                        font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 1.8; color: Theme.accent
                    }
                    RowLayout {
                        visible: !!atlas.selected.id
                        Artwork {
                            url: atlas.visible?atlas.selected.cover || "":""
                            label: atlas.selected.title || ""
                            Layout.preferredWidth: atlas.small?44:56; Layout.preferredHeight: Layout.preferredWidth
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; Layout.minimumWidth: 0
                            Label {
                                HoverHandler { id: titleHover }
                                ToolTip.visible: titleHover.hovered && truncated
                                ToolTip.text: text
                                text: atlas.selected.title || ""; font.family: Theme.display; font.weight: Font.DemiBold; font.pixelSize: atlas.small?17:20; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText }
                            Label { text: atlas.selected.artist || ""; color: Theme.secondary; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText }
                            Label { Layout.fillWidth: true; elide: Text.ElideRight; text: !atlas.selected.available ? "Недоступно" : !atlas.selected.verified ? "Проверим доступ при запуске" : atlas.selected.bridge?"Связывает группы":atlas.selected.measured?(atlas.selected.groupTitle || "По звучанию"):"По метаданным"; font.pixelSize: 12; color: Theme.secondary }
                        }
                        Tool {
                            objectName: "atlasMenu"; symbol: "menu"; iconOnly: true
                            text: "Действия с песней"
                            onClicked: { actions.key=atlas.selected.id; actions.popup(this, 0, height) }
                        }
                    }
                    RowLayout {
                        visible: !!atlas.selected.id
                        Tool {
                            objectName: "atlasPlay"
                            readonly property bool pause: atlas.selected.id===atlas.playing && map.playing
                            text: pause ? "Пауза" : "Слушать"; symbol: pause ? "pause" : "play"
                            enabled: !!atlas.selected.available
                            onClicked: pause ? atlas.music.pause() : atlas.engine.play_one(atlas.selected.id)
                        }
                        Tool { objectName: map.spatial ? "atlasSimilar" : "inspectorSimilar"; text: "Найти похожие"; symbol: "vibe"; iconOnly: atlas.small || atlas.mode==="Journey" || map.overview || atlas.panelWidth<260; visible: atlas.studio.resonance; enabled: !!atlas.selected.available; onClicked: atlas.similar(atlas.engine.song(atlas.selected.id)) }
                        Tool {
                            visible: map.overview && atlas.mode!=="Journey"
                            text: "Приблизить"; iconOnly: true; symbol: "expand"
                            onClicked: map.focusNode(atlas.selected)
                        }
                        Tool {
                            visible: atlas.mode==="Journey" && !!atlas.selected.measured
                            text: "К центру области"; iconOnly: true; symbol: "map"
                            onClicked: atlas.selectKey(atlas.engine.center(atlas.selected.id))
                        }
                    }
                    Tool {
                        objectName: "showNeighbors"; visible: !!atlas.selected.measured && atlas.mode==="Stay" && map.lensKey!==atlas.selected.id
                        text: map.localView ? "Приблизить песню" : "Окружение песни"
                        symbol: "map"; selected: map.localView
                        onClicked: map.around(atlas.selected)
                    }
                    RowLayout {
                        spacing: 0
                        Repeater {
                            model: ["Stay","Journey","Drift"]
                            Tool {
                                required property string modelData
                                objectName: "trip"+modelData
                                text: modelData==="Stay"?"Группа":modelData==="Journey"?"Маршрут":"Без финиша"
                                implicitWidth: implicitContentWidth+12
                                selected: atlas.mode===modelData
                                onClicked: atlas.selectMode(modelData)
                            }
                        }
                    }
                    Label {
                        visible: !atlas.guided && !atlas.travel.starting && (map.drawing || !!atlas.selection.length || atlas.mode!=="Stay" || !atlas.selected.measured)
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13; color: Theme.secondary
                        text: map.drawing ? "Проведите через песни со звуком. До восьми точек, от старта до финиша." :
                            atlas.selection.length ? "В порядке выбора." :
                            map.distant && !atlas.selected.measured && atlas.mode==="Stay" ? "Круги объединяют песни по артисту или альбому. Расстояния между группами условны." :
                            atlas.mode==="Stay" ? "Общий артист или альбом." :
                            atlas.travel.measured<2 ? "Для переходов нужны хотя бы две записи со звуком. Добавьте их или слушайте рядом." :
                            atlas.mode==="Drift" ? "Постепенная смена музыки без заданного финиша." :
                            atlas.inPassage ? "Смените финиш и нажмите «От текущей». Время — на оставшийся путь." :
                            atlas.passage ? (atlas.finish ? "Время включает обе песни." : "Выберите финиш на карте.") :
                            "Выберите конечную песню на карте."
                    }
                    ColumnLayout {
                        visible: !atlas.guided && !atlas.travel.starting && atlas.mode==="Journey" && atlas.travel.measured>1
                        RowLayout {
                            spacing: 0
                            enabled: !!atlas.selected.available && !!atlas.selected.measured
                            Tool { text: "Старт"; objectName: "startHere"; onClicked: atlas.endpoint(true) }
                            Tool { text: "+ Точка"; objectName: "waypoint"; enabled: atlas.stops.length<6 && !atlas.points.includes(atlas.selected.id); onClicked: { atlas.stops=[...atlas.stops,atlas.selected.id];atlas.engine.clear() } }
                            Tool { text: "Финиш"; objectName: "endHere"; onClicked: atlas.endpoint(false) }
                        }
                        ListView {
                            objectName: "journeyStops"
                            Layout.fillWidth: true
                            implicitHeight: Math.min(count,atlas.small?2:3)*32
                            clip: true; boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar {}
                            model: atlas.mode==="Journey" ? atlas.points : []
                            onCountChanged: if(count>3)positionViewAtEnd()
                            delegate: RowLayout {
                                required property string modelData
                                required property int index
                                id: stop
                                width: ListView.view.width-9; height: 32
                                Button {
                                    flat: true; Layout.fillWidth: true; Layout.minimumWidth: 0
                                    onClicked: atlas.selectKey(stop.modelData)
                                    contentItem: Label {
                                        text: (stop.index===0?"Из  ": stop.modelData===atlas.finish?"В  ":stop.index+"  ·  ")+(map.points[stop.modelData]?.title || "")
                                        elide: Text.ElideRight; textFormat: Text.PlainText
                                    }
                                }
                                Tool { text: "Убрать"; iconOnly: true; symbol: "close"; visible: stop.index>0; onClicked: {
                                    if (stop.modelData===atlas.finish) atlas.finish=""
                                    else atlas.stops=atlas.stops.filter(k=>k!==stop.modelData)
                                    atlas.engine.clear()
                                } }
                            }
                        }
                    }
                    RowLayout {
                        visible: !atlas.guided && !atlas.travel.starting && atlas.mode!=="Stay" && atlas.travel.measured>1
                        Label { text: "Минут"; Layout.fillWidth: true }
                        Tool { objectName: "tripTuning"; text: "Настроить переходы"; symbol: "tune"; iconOnly: true; selected: atlas.tuning; onClicked: atlas.tuning=!atlas.tuning }
                        TravelTime { id: minutes; objectName: "minutes"; from: 1;to: 360;Component.onCompleted: value=atlas.viewState.demo?5:30;editable:true;onValueModified: atlas.engine.clear() }
                    }
                    RowLayout {
                        visible: !atlas.guided && !atlas.travel.starting && atlas.passage && atlas.travel.measured>1
                        spacing: 2
                        Repeater {
                            model: [15,30,60,120,180]
                            Tool {
                                required property int modelData
                                objectName: "time"+modelData
                                Layout.fillWidth: true
                                implicitWidth: 36; implicitHeight: 29
                                text: modelData<60 ? modelData.toString() : (modelData/60)+" ч"
                                Accessible.name: modelData+" минут"
                                selected: minutes.value===modelData
                                onClicked: if(!selected) { minutes.value=modelData; atlas.engine.clear() }
                            }
                        }
                    }
                    ColumnLayout {
                        visible: atlas.tuning && atlas.travel.boundaries && atlas.mode!=="Stay"
                        spacing: 2
                        Tool {
                            objectName: "linger"; visible: atlas.passage
                            text: atlas.mode==="Drift"?"Держаться рядом":"Сначала рядом со стартом"
                            selected: atlas.linger
                            onClicked: { atlas.linger=!atlas.linger; atlas.engine.clear() }
                        }
                        Tool {
                            objectName: "protectNext"; visible: atlas.passage && atlas.traveling
                            text: atlas.keepNext?"Сохранить следующую":"Можно сменить следующую"
                            selected: atlas.keepNext
                            onClicked: { atlas.keepNext=!atlas.keepNext; atlas.engine.clear() }
                        }
                        Tool {
                            objectName: "classicTrip"; text: "Только связи Atlas"
                            selected: atlas.classic
                            onClicked: { atlas.classic=!atlas.classic; atlas.engine.clear() }
                        }
                    }
                    RowLayout {
                        visible: atlas.tuning && atlas.mode!=="Stay" && atlas.travel.measured>1
                        Label { text: "Плавность" }
                        RailSlider { id: smooth; Layout.fillWidth: true; value: .65; Accessible.name: "Плавность переходов";onMoved: atlas.engine.clear() }
                    }
                    RowLayout {
                        visible: atlas.tuning && atlas.mode!=="Stay" && atlas.travel.measured>1 && atlas.travel.extra
                        Label { text: "Новых"; Layout.fillWidth: true }
                        TravelTime { id: outside; from:0;to:100;value:3;onValueModified: atlas.engine.clear() }
                    }
                    ColumnLayout {
                        visible: atlas.mode==="Stay" && !atlas.travel.rows.length && !atlas.selection.length &&
                                 !atlas.travel.busy && !atlas.activePath.length && map.neighbors.length>0
                        Layout.fillWidth: true; spacing: 1
                        Label {
                            Layout.fillWidth: true; topPadding: 9
                            text: (map.focusKey===atlas.playing ? "Рядом с текущей" : map.localView ? "Вокруг центра" : "Рядом с выбранной") +
                                  (map.points[map.focusKey]?.measured ? "" : " · каталог")
                            color: Theme.secondary; font.pixelSize: 12; elide: Text.ElideRight
                        }
                        Repeater {
                            model: map.neighbors.slice(0,4)
                            ItemDelegate {
                                id: neighbor
                                required property string modelData
                                readonly property var song: map.points[modelData]
                                Layout.fillWidth: true; implicitHeight: 35; padding: 3
                                visible: !!song
                                objectName: "nearby"+modelData
                                onClicked: atlas.selectKey(modelData)
                                Accessible.name: "Показать на карте " + (song?.title || "")
                                background: Rectangle { radius: 5; color: neighbor.hovered || neighbor.visualFocus ? Theme.hover : "transparent" }
                                contentItem: Label {
                                    text: (neighbor.song?.title || "")+"  ·  "+(neighbor.song?.artist || "")
                                    font.pixelSize: 13; verticalAlignment: Text.AlignVCenter
                                    textFormat: Text.PlainText; elide: Text.ElideRight
                                }
                            }
                        }
                    }
                    Label {
                        objectName: "noMutual"
                        visible: map.localView && !map.links.length
                        Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13
                        text: "На карте близких соседей нет. Попробуйте поиск шире в «Похожих»."
                    }
                    Label {
                        visible: map.localView && (map.points[map.lensKey]?.cover || "").startsWith("image://sound/")
                        text: "Для песен без обложки Sareo рисует этикетку."
                        Layout.fillWidth: true; wrapMode: Text.Wrap
                        color: Theme.secondary; font.pixelSize: 12
                    }
                    Label {
                        id: travelNote
                        visible: !!text; Layout.fillWidth: true; wrapMode: Text.Wrap
                        text: atlas.travel.note; color: Theme.secondary; font.pixelSize: Theme.caption
                        onTextChanged: if(travelNote.text) reveal.restart()
                    }
                    Label {
                        id: previewHeading
                        Layout.fillWidth: true; color: Theme.secondary; font.pixelSize: 12; elide: Text.ElideRight; textFormat: Text.PlainText
                        visible: atlas.travel.rows.length>0
                        text: atlas.following && atlas.viewState.journeyDone ? "Маршрут завершён" : atlas.following && atlas.traveling ? "В пути   "+(atlas.viewState.queueIndex+1)+" / "+atlas.viewState.queueSize+"    →    "+(atlas.travel.rows[atlas.travel.rows.length-1]?.title || "") :
                              (atlas.travel.updating?"Дальше":"Путь")+"   ·   "+atlas.travel.rows.length+"   ·   "+(atlas.travel.passage ? atlas.lengthText(atlas.travel.seconds) : Theme.clock(atlas.travel.seconds))
                    }
                    Label {
                        visible: atlas.travel.passage && atlas.travel.rows.length>1 && !atlas.following && atlas.mode==="Journey"
                        Layout.fillWidth: true; textFormat: Text.PlainText
                        font.pixelSize: Theme.body; font.weight: Font.DemiBold
                        elide: Text.ElideRight; color: Theme.text
                        text: "К финишу  ·  "+(atlas.travel.rows[atlas.travel.rows.length-1]?.title || "")
                    }
                    // Coalesce route and playback signals before creating a multi-hour queue.
                    Binding {
                        target: upcoming; property: "model"; delayed: true
                        value: !map.visible || atlas.following ? [] : atlas.travel.rows
                    }
                    Repeater {
                        id: upcoming
                        objectName: "routeInspector"
                        readonly property int first: atlas.guided ? Math.max(0,atlas.currentIndex-1) : 0
                        ItemDelegate {
                            id: step
                            objectName: "pathStep"+(upcoming.first+index)
                            required property int index
                            required property var modelData
                            readonly property bool detailed: atlas.travel.passage
                            Layout.fillWidth: true; implicitHeight: detailed ? 47 : 37
                            padding: 5
                            background: Rectangle { radius: 6; color: step.hovered || step.visualFocus ? Theme.hover : step.modelData.id===atlas.playing?Theme.selected:"transparent" }
                            hoverEnabled: true
                            onHoveredChanged: {
                                let key=modelData.id.split(":")[0]
                                if(hovered)atlas.stepHover=key
                                else if(atlas.stepHover===key)atlas.stepHover=""
                            }
                            onClicked: atlas.selectKey(modelData.id.split(":")[0],true)
                            onDoubleClicked: atlas.engine.play_one(modelData.id.split(":")[0])
                            Keys.onReturnPressed: atlas.engine.play_one(modelData.id.split(":")[0])
                            Accessible.description: modelData.connection || ""
                            Loader {
                                active: !!step.modelData.connection && (step.hovered || step.visualFocus)
                                sourceComponent: ToolTip {
                                    visible: true; delay: 350; width: Math.min(300,atlas.width*.38)
                                    contentItem: Label {
                                        wrapMode: Text.Wrap; textFormat: Text.PlainText
                                        color: Theme.text; text: step.modelData.connection || ""
                                    }
                                    background: Rectangle { radius: 8; color: Theme.surface }
                                }
                            }
                            contentItem: RowLayout {
                                spacing: 5
                                Label {
                                    text: step.modelData.id===atlas.playing ? "▶" : atlas.passed.includes(step.modelData.id) ? "✓" : (upcoming.first+step.index+1).toString()
                                    color: step.modelData.id===atlas.playing ? Theme.accent : Theme.secondary
                                    font.pixelSize: Theme.caption
                                    Layout.preferredWidth: 23
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true; spacing: 1
                                    Label {
                                        Layout.fillWidth: true
                                        text: (step.modelData.routeStop ? "◆  " : step.modelData.bridge ? "Мост  ·  " : "")+step.modelData.title
                                        color: step.modelData.id===atlas.playing || step.modelData.bridge ? Theme.accent : Theme.text
                                        elide: Text.ElideRight; textFormat: Text.PlainText
                                    }
                                    Label {
                                        Layout.fillWidth: true; visible: step.detailed
                                        text: Theme.clock(step.modelData.duration)+"   "+step.modelData.artist
                                        color: Theme.secondary; font.pixelSize: Theme.caption
                                        elide: Text.ElideRight; textFormat: Text.PlainText
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Tool {
                visible: atlas.travel.intents && atlas.traveling && !atlas.viewState.journeyDone && !atlas.travel.busy
                objectName: "newDirection"; symbol: "vibe"; text: "Сменить направление"
                Layout.fillWidth: true
                onClicked: atlas.openSounds("current")
            }
            Tool {
                visible: atlas.traveling
                objectName: "leavePassage"
                text: "Вернуться к очереди"
                ToolTip.visible: hovered
                ToolTip.text: "Завершить путешествие и продолжить те же песни"
                Layout.fillWidth: true
                onClicked: { atlas.engine.leave(); atlas.selectMode("Stay") }
            }
            // Route actions stay reachable even when the preview spans hours.
            RowLayout {
                visible: !atlas.directoryVisible && !atlas.guided && (!previewBar.visible || atlas.mode!=="Stay")
                Tool { visible: atlas.mode!=="Stay" && atlas.travel.measured<2; text: "Слушать рядом"; onClicked: atlas.selectMode("Stay") }
                Tool {
                    id: calculate
                    readonly property bool another: atlas.passage && atlas.travel.passage &&
                        atlas.travel.rows.length>atlas.points.length && !atlas.travel.updating && !atlas.traveling
                    objectName: "calculateTrip"
                    visible: atlas.mode==="Stay" ? (!map.localView || atlas.region.length>1) : atlas.travel.measured>1
                    text: atlas.travel.planning ? "Отменить" : atlas.travel.busy ? "Считаем…" : atlas.mode==="Stay" ? "Выбрать группу  ·  "+atlas.region.length : another ? "Другой путь" : atlas.inPassage ? "От старта" : "Построить"
                    enabled: atlas.travel.planning || !!atlas.selected.available && !atlas.travel.busy && (atlas.mode!=="Journey" || (!!atlas.start && !!atlas.finish)) && (atlas.mode==="Stay" ? atlas.region.length>0 : atlas.travel.measured>1)
                    primary: !previewBar.visible
                    onClicked: atlas.travel.planning ? atlas.engine.clear() : atlas.prepare(false,another)
                }
                Tool { objectName: "updateTrip"; text: "От текущей"; visible: atlas.viewState.onJourney && atlas.mode!=="Stay" && atlas.travel.measured>1; enabled: !atlas.travel.busy && (atlas.mode!=="Journey" || !!atlas.finish); onClicked: atlas.prepare(true) }
            }
            RowLayout {
                visible: !atlas.directoryVisible && atlas.travel.rows.length>0
                id: previewBar
                onVisibleChanged: if (visible) reveal.restart()
                Tool {
                    objectName: "playTrip"
                    text: atlas.travel.updating ? "Применить" : atlas.following && atlas.viewState.journeyDone ? "Сначала" : atlas.following && atlas.traveling ? (atlas.viewState.playbackStatus==="playing" ? "Пауза":"Продолжить") : atlas.area ? "Слушать выбор" : "Играть путь"
                    symbol: text==="Пауза"?"pause":"play"; primary: true
                    onClicked: {
                        if (atlas.following && atlas.traveling && !atlas.travel.updating && !atlas.viewState.journeyDone) atlas.music.pause()
                        else {atlas.engine.play();atlas.following=!atlas.travel.updating && atlas.traveling;atlas.markProgress()}
                    }
                }
                Tool { text: "Сохранить"; objectName: "saveRoute"; iconOnly: atlas.small || !atlas.guided; symbol: "pin"; visible: !atlas.travel.updating; onClicked: atlas.engine.save_route() }
                Tool {
                    objectName: "editPath"
                    text: "Изменить"; iconOnly: true; symbol: "tune"
                    onClicked: { if(atlas.guided)atlas.engine.clear(); detail.contentItem.contentY=0 }
                }
            }
        }
    }

    }
    Item {
        Layout.fillWidth: true; implicitHeight: 0; z: 8
        LivingChoice {
            host: atlas
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: atlas.modeIndex===2 ? atlas.footer+(timeTrail.visible ? timeTrail.height:0)+10 : deck.bottomSpace
        }
    }
    Item { visible: false
    Dialog {
        id: saved
        parent: Overlay.overlay
        anchors.centerIn: parent; width: Math.min(540,parent.width-40); height: Math.min(420,parent.height-50)
        modal: true; padding: 18
        header: Label { text: "Мои маршруты"; font.pixelSize: 24; padding: 18 }
        background: Rectangle { radius: 16; color: Theme.sidebar }
        ListView {
            anchors.fill: parent; clip: true
            model: saved.visible ? atlas.travel.saved : []
            delegate: RowLayout {
                id: memory
                required property int index
                required property string modelData
                width: ListView.view.width
                ItemDelegate {
                    objectName: "recall"+memory.index
                    Layout.fillWidth: true; Layout.minimumWidth: 0
                    contentItem: Label { text: memory.modelData; elide: Text.ElideRight; textFormat: Text.PlainText }
                    onClicked: { atlas.recall(memory.index);saved.close() }
                }
                ActionButton {
                    text: "Удалить"; iconOnly: !confirm; symbol: "close"; property bool confirm: false
                    onClicked: { if(confirm)atlas.engine.forget(memory.index); else confirm=true }
                    onActiveFocusChanged: if(!activeFocus) confirm=false
                }
            }
        }
        footer: DialogButtonBox { ActionButton { text: "Закрыть"; onClicked: saved.close() } }
    }
    }
}
