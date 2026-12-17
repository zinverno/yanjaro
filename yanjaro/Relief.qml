pragma ComponentBehavior: Bound
import QtQuick
import "Stream.js" as Stream

Item {
    id: sky
    objectName: "horizon"
    required property var music
    required property var viewState
    required property var studio
    required property string view
    required property DreamRecord record
    required property var camera
    required property var stations
    readonly property bool exposed: Window.window?.visible && Window.visibility!==Window.Minimized
    readonly property bool enabledLight: Theme.motion && studio.adapt && !studio.pinned
    readonly property bool running: exposed && enabledLight && viewState.playbackStatus==="playing"
    property var envelopes: [0,0,0,0,0,0,0,0,0]
    property var light: Stream.still()
    readonly property real bass: light.bass
    readonly property real flow: light.distance
    readonly property real rotationPhase: (flow*360)%360
    property string lastId
    property real previous: -1
    property real inheritance: 0
    property real residual: 0
    property real acquire: 0
    function read() {
        if(!music || !exposed)return
        const m=music.studio.motion
        const f=m.atPlayer()
        envelopes=f
        if(!enabledLight) {
            previous=-1
            if(!studio.pinned && !viewState.loading && viewState.loaded && (residual || lastId!==record.identity || !light.form)) {
                light=Stream.quiet(f)
                lastId=record.identity
                residual=0
            }
            return
        }
        if(!running || !viewState.loaded || viewState.loading) {
            if(viewState.loaded && !viewState.loading && (record.identity!==lastId || !light.form))
                light=Stream.quiet(f)
            previous=-1
            return
        }
        if(record.identity!==lastId) {
            inheritance=lastId ? 1:0
            lastId=record.identity
            previous=f[0]
        }
        const elapsed=previous<0 ? 0 : f[0]-previous
        // Do not integrate the same sliver twice when an mpv sample trails our estimate.
        if(elapsed<=0 && elapsed>=-.1) { if(previous<0)previous=f[0]; return }
        previous=f[0]
        const seek=elapsed<-.1 || elapsed>.32
        const dt=seek?.025:Math.min(.1,elapsed)
        inheritance=Math.max(0,inheritance-dt/2.5)
        if(!m.measured) {
            acquire=.16
            residual=Math.max(0,residual-dt)
            if(f.length>=20 || inheritance>0) {
                light=Stream.transport(light,f,dt,inheritance,false)
            } else if(residual>0) {
                light=Stream.transport(light,f,dt,inheritance,false)
            }
            return
        }
        residual=2.5
        // A late worker result starts here, not at the page's first attack.
        acquire=seek ? 0 : Math.max(0,acquire-dt)
        light=Stream.transport(light,f,dt,Math.max(inheritance,acquire ? .91+acquire*.56:0),seek)
    }
    FrameAnimation {
        id: playbackFrame
        running: (sky.running && (sky.music.studio.motion.measured || sky.residual>0 || sky.inheritance>0))
                 || (sky.exposed && sky.enabledLight && paper.inFrame && sky.music.studio.motion.surface.transferring)
        onTriggered: sky.read()
    }
    onRunningChanged: Qt.callLater(read)
    onEnabledLightChanged: Qt.callLater(read)
    onExposedChanged: if(exposed)Qt.callLater(read)
    Connections {
        target: sky.music.studio.motion
        function onSampleReady() { if(sky.exposed) Qt.callLater(sky.read) }
    }
    Connections {
        target: sky.music
        // The QML signal handler may run before Accompaniment.observe.
        // Never extrapolate a fresh timestamp from the previous anchor.
        function onPositionChanged() {
            if(sky.exposed && !playbackFrame.running)Qt.callLater(sky.read)
        }
    }

    readonly property var blend: record.weights
    property real solitude: view==="listen"?1:0
    Behavior on solitude { enabled: Theme.motion; NumberAnimation { duration: 540; easing.type: Easing.InOutCubic } }
    readonly property real route: blend[1]*(1-solitude)
    readonly property real atlas: blend[3]*(1-solitude)
    readonly property real near: blend[2]*(1-solitude)
    readonly property var bend: {
        const t=light.tone || [.72,0,-.045,.72,0,-.045]
        return {depth:t[0],violet:t[1],amber:t[2],surface:t[3],red:t[4],gold:t[5]}
    }
    readonly property real tipX: paper.centreX
    readonly property real tipY: paper.centreY
    readonly property bool calm: !["home","path","near","world","listen"].includes(view) || !viewState.signedIn
    Rectangle { anchors.fill: parent; color: Theme.background }
    Paper { id: paper; anchors.fill: parent; sky: parent }
    Rectangle {
        anchors.fill: parent; color: Theme.background
        opacity: sky.calm ? .88 : sky.near*.6
        Behavior on opacity { enabled: Theme.motion; NumberAnimation { duration: 260 } }
    }
}
