pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Item {
    id: cover
    required property var row
    property bool vinyl: true
    property bool playing: false
    property string action: "Открыть"
    signal activated()
    readonly property real side: Math.min(width/(vinyl ? 1.33 : 1), height)
    Item {
        width: cover.side; height: width
        anchors.verticalCenter: parent.verticalCenter
        x: (parent.width-width*(cover.vinyl?1.33:1))/2
        Item {
            // Only the exposed crescent needs to be composited on each frame.
            visible: cover.vinyl; clip: true
            x: parent.width; width: parent.width*.329; height: parent.height
            Item {
                id: vinyl
                objectName: "vinyl"
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                width: parent.height*.974; height: width
                NumberAnimation on rotation {
                    from: 0; to: 360; loops: Animation.Infinite; duration: 16500
                    paused: !vinyl.visible || !vinyl.Window.window?.visible ||
                            vinyl.Window.visibility===Window.Minimized || !cover.playing || !Theme.motion
                }
                Canvas {
                    anchors.fill: parent
                    onWidthChanged: requestPaint()
                    onPaint: {
                        let c=getContext("2d"), r=width/2
                        c.clearRect(0,0,width,height)
                        if(r<=1) return
                        // Keep the disc in one texture. Rotating a rounded Rectangle can expose seams at fractional DPI.
                        c.beginPath(); c.arc(r,r,r-.5,0,Math.PI*2)
                        c.fillStyle="#16171a"; c.fill()
                        c.strokeStyle="#516164"; c.lineWidth=1; c.stroke()
                        for(let i=0;i<64;i++){
                            c.beginPath(); c.arc(r,r,r*(.42+.0087*i),0,Math.PI*2)
                            c.strokeStyle=Qt.rgba(.88,.9,.95,i%12===0?.34:.105)
                            c.lineWidth=.85; c.stroke()
                        }
                        for (let i=0;i<4;i++) {
                            let a=i*Math.PI/2+.24
                            for (let j=-38;j<=38;j++) {
                                let angle=a+j*.009
                                c.strokeStyle=Qt.rgba(.85,.89,.94,(i%2?.13:.3)*(1-Math.abs(j)/39))
                                c.beginPath();c.moveTo(r,r);c.lineTo(r+.96*r*Math.cos(angle),r+.96*r*Math.sin(angle)); c.stroke()
                            }
                            c.beginPath(); c.arc(r,r,.94*r,a+.41,a+.41+.032*(1+i))
                            c.strokeStyle=Qt.rgba(.92,.93,1,.62);c.lineWidth=1.6;c.stroke();c.lineWidth=.85
                        }
                    }
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width*.40; height: width; radius: width/2
                    color: Theme.flare
                    Rectangle { anchors.centerIn: parent; width: parent.width*.12; height: width; radius: width/2; color: Theme.background }
                    Rectangle { x: parent.width*.64; y: parent.height*.32; width: parent.width*.21; height: width; radius: width/2; color: Theme.accent }
                }
            }
        }
        Repeater {
            model: 6
            Rectangle {
                required property int index
                x: -index*1.65; y: 3+index*.8
                width: parent.width+index*3.3; height: width
                color: "#090e1513"; radius: index*2
            }
        }
        Button {
            id: face
            anchors.fill: parent
            objectName: "heroCover"
            padding: 0
            Accessible.name: cover.action + " · " + (cover.row.title || "")
            ToolTip.visible: hovered && cover.vinyl
            ToolTip.text: cover.action
            ToolTip.delay: 500
            onClicked: cover.activated()
            scale: hovered && Theme.motion ? 1.014 : 1
            Behavior on scale { enabled: Theme.motion; NumberAnimation { duration: 170; easing.type: Easing.OutQuad } }
            background: Rectangle { color: "transparent"; anchors.fill: parent; anchors.margins: -4; border.width: face.visualFocus?2:0; border.color: Theme.accent }
            contentItem: Artwork { uncropped: !cover.vinyl; url: cover.visible ? cover.row.cover || "" : ""; label: cover.row.title || "Sareo" }
        }
    }
}
