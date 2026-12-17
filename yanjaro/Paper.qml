pragma ComponentBehavior: Bound
import QtQuick
import "Stream.js" as Stream

Item {
    id: paper
    objectName: "paper"
    required property var sky
    readonly property real night: Theme.night
    readonly property var dyes: Stream.palette(sky.bend,night)
    readonly property bool hardware: [GraphicsInfo.OpenGL,GraphicsInfo.Vulkan,GraphicsInfo.Direct3D11,GraphicsInfo.Metal].includes(GraphicsInfo.api) && !shader.failed
    onHardwareChanged: request()
    property bool coverage: false
    property var ribbon: []
    readonly property real pathWeight: sky.route
    readonly property real atlasWeight: sky.atlas
    readonly property real home: 1-Stream.unit(pathWeight+atlasWeight)
    readonly property var anchor: sky.record
    readonly property real here: anchor.active && anchor.width>0 ? (1-home):0
    // Stable layout envelope. The transport may auto-hide without changing it.
    readonly property real homeFrame: home*(1-sky.solitude)*(1-sky.near)
    readonly property bool inFrame: volume.visible
    readonly property real baseUnit: Math.min(width/1.53,height)
    readonly property real room: Math.min(Math.sqrt(1.33),Math.max(1,(height-156)/(.686*baseUnit)))
    readonly property real unit: baseUnit*(.224+.063*sky.solitude+.224*homeFrame*(room-1))
    readonly property real local: unit*(1-.65*atlasWeight)
    readonly property real cx: width*(.684+.013*homeFrame-.184*sky.solitude)
    readonly property real cy: height*.49
    readonly property real centreX: Stream.mix(cx,anchor.centerX,here)
    readonly property real centreY: Stream.mix(cy,anchor.centerY,here)
    readonly property real focusX: Stream.mix(centreX,width*.5,pathWeight)
    readonly property real focusY: Stream.mix(centreY,height*.5,pathWeight)
    readonly property real breadth: Stream.mix(local*6.4,width*1.35,pathWeight)
    property var drawn: ({})
    property var tint: []
    property real painted: -1
    property bool pending: false
    function request() {
        if(pending || !visible || !sky.exposed)return
        pending=true
        Qt.callLater(updateMaterial)
    }
    function updateMaterial() {
        pending=false
        if(!visible || !sky.exposed || width<=0 || height<=0)return
        const pins=[]
        const scale=6.4/Math.max(1,breadth)
        if(pathWeight>0)for(const r of ribbon)
            pins.push([(r.x-width/2)*scale,(r.y-height/2)*scale])
        if(atlasWeight && (!tint.length || dyes.some((col,i)=>col.some((v,j)=>Math.abs(v-tint[i][j])>.016)))) {
            tint=dyes
            wash.requestPaint()
        }
        drawn={route:pathWeight,atlas:atlasWeight,ink:dyes}
        if(volume.visible)sky.music.studio.motion.surface.request(dyes,pathWeight,pins,coverage,!sky.enabledLight,hardware,atlasWeight>.995)
    }
    Connections {
        target: paper.sky
        function onStationsChanged() {
            if(paper.sky.stations.length)paper.ribbon=paper.sky.stations
        }
        function onExposedChanged() { paper.request() }
        function onEnabledLightChanged() { paper.request() }
        function onEnvelopesChanged() {
            // Start the field before Quick blocks for vsync. GPU colour is
            // supplied as uniforms and never needs to invalidate the texture.
            if(paper.hardware && paper.sky.running && !paper.pending)paper.updateMaterial()
            else paper.request()
        }
    }
    onDyesChanged: if(!hardware || !sky.running)request()
    onPathWeightChanged: request()
    onAtlasWeightChanged: { request(); if(atlasWeight)wash.requestPaint() }
    onRibbonChanged: if(pathWeight>0)request()
    onCoverageChanged: request()
    onBreadthChanged: request()
    onVisibleChanged: request()
    Component.onCompleted: {
        sky.music.studio.motion.surface.attach(paper)
        request()
    }

    // The worker has already sampled every point. Keep three decoded masks
    // resident for this map. The material and its shadows use the same camera.
    readonly property var masks: sky.camera?.world?.density || []
    Repeater {
        id: layers
        model: paper.masks
        Image {
            required property var modelData
            visible: false
            asynchronous: true
            cache: false
            source: modelData.url
            onStatusChanged: if(status===Image.Ready && paper.sky.atlas)wash.requestPaint()
        }
    }
    readonly property var fieldCamera: {
        const c=sky.camera
        if(!sky.atlas || !c?.spatial || c.localView)return null
        return {origin:c.viewportItem.mapToItem(paper,c.originX,c.originY),k:c.span,zoom:c.scaleRatio}
    }
    onFieldCameraChanged: if(atlasWeight)wash.requestPaint()

    function geography(c,w,h) {
        c.reset()
        c.scale(w/width,h/height)
        const air=Theme.background
        const shadow=dyes[0], body=dyes[1], flare=dyes[2]
        const [low,midTone,high]=[shadow,body,flare].map(a=>Qt.rgba(a[0],a[1],a[2],1))
        const frame=fieldCamera
        const pad=2*width/w
        if(frame) {
            c.clearRect(-pad,-pad,width+2*pad,height+2*pad)
            const mid=Stream.ease((frame.zoom-1.08)/1.84)
            const near=Stream.ease((frame.zoom-2.5)/3.3)
            const opacity=[1-.65*mid,mid*(1-.65*near),near]
            // Open actual geography from the moving fold. By arrival
            // every sample projects exactly like a track centre.
            const p=[centreX,centreY], xScale=.72+.28*atlasWeight, yScale=.24+.76*atlasWeight
            c.save()
            c.translate(p[0]*(1-xScale),p[1]*(1-yScale))
            c.scale(xScale,yScale)
            for(let i=0;i<layers.count;i++) {
                const image=layers.itemAt(i)
                if(opacity[i]<=0 || !image || image.status!==Image.Ready)continue
                const b=image.modelData
                c.globalAlpha=opacity[i]*atlasWeight
                // A destination-size drawImage allocates the enlarged world
                // before clipping in software. Transform the painter instead.
                c.save()
                c.translate(frame.origin.x+b.x*frame.k,frame.origin.y+b.y*frame.k)
                c.scale(b.w*frame.k/image.sourceSize.width,b.h*frame.k/image.sourceSize.height)
                c.drawImage(image,0,0)
                c.restore()
            }
            c.restore()
            c.globalCompositeOperation="source-atop"
            const ink=c.createLinearGradient(0,0,width*.11,height)
            ink.addColorStop(0,low)
            ink.addColorStop(.42,Theme.mix(low,midTone,.66))
            ink.addColorStop(.69,high)
            ink.addColorStop(1,high)
            c.globalAlpha=.72
            c.fillStyle=ink
            c.fillRect(-pad,-pad,width+2*pad,height+2*pad)
            c.globalAlpha=1
            c.globalCompositeOperation="destination-over"
        }
        c.fillStyle=air
        c.fillRect(-pad,-pad,width+2*pad,height+2*pad)
    }
    Canvas {
        id: wash
        visible: paper.atlasWeight>0
        onVisibleChanged: if(visible)requestPaint()
        // The global field is static during playback. Repaint on camera/colour changes.
        antialiasing: true
        renderStrategy: Canvas.Immediate
        objectName: "material"
        // The global field already has three zoom-dependent levels.
        readonly property real budget: Math.max(192,16*Math.ceil(19/Screen.devicePixelRatio))
        width: Math.min(budget,Math.ceil(paper.width))
        height: Math.max(1,Math.ceil(width*paper.height/Math.max(1,paper.width)))
        scale: paper.width/Math.max(1,width)
        transformOrigin: Item.TopLeft
        smooth: true
        onPaint: {
            paper.geography(getContext("2d"),width,height)
        }
    }

    Item {
        id: volume
        width: (surface.sourceSize.width>0 ? surface.sourceSize.width:192)/Screen.devicePixelRatio
        height: width*.75
        x: paper.focusX-width*.5
        y: paper.focusY-height*.5
        scale: paper.breadth/width
        opacity: 1-paper.atlasWeight*(paper.sky.camera?.target ? .32 : 1)
        visible: opacity>.001
        onVisibleChanged: if(visible)paper.request()
        Connections {
            target: paper.sky.music.studio.motion.surface
            function onRendered(seconds,cost) {
                if(paper.hardware) {
                    const v=paper.sky.music.studio.motion.surface.vortices()
                    if(v.length===6) {
                        shader.currentA=Qt.vector3d(v[0],v[1],v[2])
                        shader.currentB=Qt.vector3d(v[3],v[4],v[5])
                    }
                }
                paper.painted=seconds
                surface.serial++
            }
        }
        Image {
            id: surface
            objectName: "matter"
            anchors.fill: parent
            smooth: true
            visible: !paper.hardware
            cache: false
            asynchronous: false
            property int serial: 0
            source: serial>0 ? "image://matter/"+serial : ""
        }
        ShaderEffect {
            id: shader
            anchors.fill: parent
            visible: paper.hardware
            property bool failed: false
            onStatusChanged: if(status===ShaderEffect.Error)failed=true
            property var source: surface
            function ink(i,value) {
                const c=paper.coverage ? [value,value,value]:paper.dyes[i]
                return Qt.vector4d(c[0],c[1],c[2],1)
            }
            property vector4d ink0: ink(0,.2)
            property vector4d ink1: ink(1,.45)
            property vector4d ink2: ink(2,.68)
            property vector4d ink3: ink(3,.9)
            property vector2d resolution: Qt.vector2d(Math.max(1,surface.sourceSize.width),Math.max(1,surface.sourceSize.height))
            property real route: paper.pathWeight
            property vector3d currentA
            property vector3d currentB
            fragmentShader: "matter.frag.qsb"
        }
    }

    // Reserve fixed diffusion margins under the header and transport.
    // They never depend on the title width, player visibility or audio peaks.
    Rectangle {
        width: parent.width; height: Math.min(206,parent.height*.28)
        visible: opacity>0
        opacity: paper.homeFrame
        gradient: Gradient {
            GradientStop { position: 0.16; color: Theme.background }
            GradientStop { position: 0.30; color: Qt.alpha(Theme.background,.96) }
            GradientStop { position: 0.42; color: Qt.alpha(Theme.background,.84) }
            GradientStop { position: 0.55; color: Qt.alpha(Theme.background,.57) }
            GradientStop { position: 0.70; color: Qt.alpha(Theme.background,.24) }
            GradientStop { position: 0.84; color: Qt.alpha(Theme.background,.06) }
            GradientStop { position: 0.94; color: Qt.alpha(Theme.background,.009) }
            GradientStop { position: 1; color: Qt.alpha(Theme.background,0) }
        }
    }
    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width; height: Math.min(140,parent.height*.2)
        visible: opacity>0
        opacity: paper.homeFrame
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(Theme.background,0) }
            GradientStop { position: 0.16; color: Qt.alpha(Theme.background,.05) }
            GradientStop { position: 0.32; color: Qt.alpha(Theme.background,.20) }
            GradientStop { position: 0.69; color: Qt.alpha(Theme.background,.79) }
            GradientStop { position: 0.85; color: Qt.alpha(Theme.background,.95) }
            GradientStop { position: 1; color: Theme.background }
        }
    }
}
