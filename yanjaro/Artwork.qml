pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: art
    property bool uncropped: false
    property string url: ""
    property string label: "music"
    readonly property int pixels: width > 300 ? 600 : width > 100 ? 400 : 100
    readonly property bool ready: picture.status === Image.Ready || original.status === Image.Ready
    implicitWidth: 44
    implicitHeight: 44
    function resized(uri: string, side: int): string {
        return uri.startsWith("https://") ? uri.replace(/\/(100x100|300x300)$/, "/" + side + "x" + side) : uri
    }
    // A small original may exist even if the CDN does not offer a larger rendition.
    Image {
        id: picture
        objectName: "coverImage"
        anchors.fill: parent
        source: art.resized(art.url,art.pixels)
        asynchronous: true
        fillMode: art.uncropped ? Image.PreserveAspectFit : Image.PreserveAspectCrop
        sourceSize: Qt.size(art.pixels,art.pixels)
        visible: status === Image.Ready
    }
    Image {
        id: original
        anchors.fill: parent
        source: picture.status === Image.Error && String(picture.source) !== art.url ? art.url : ""
        asynchronous: true
        fillMode: art.uncropped ? Image.PreserveAspectFit : Image.PreserveAspectCrop
        visible: status === Image.Ready
    }
    Loader {
        anchors.fill: parent
        active: !art.ready
        sourceComponent: Rectangle {
            id: motif
            clip: true
            property real phase: {
                let key = art.label || art.url || "Y"
                let n = 0
                for (let i=0; i<key.length; i++) n=(n*31+key.charCodeAt(i))%359
                return n/359
            }
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.hsla(motif.phase,.44,.53,1) }
                GradientStop { position: 1; color: Qt.hsla((motif.phase+.14)%1,.39,.14,1) }
            }
            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    width: parent.width*(1.46-index*.15); height: width; radius: width/2
                    x: parent.width*(motif.phase*.8-.72)
                    y: parent.height*(.21+index*.17)
                    color: Qt.hsla((motif.phase+.08*index)%1,.6,.87,.13)
                }
            }
            Text {
                anchors.centerIn: parent
                text: Array.from(art.label.trim() || "♪")[0].toUpperCase()
                color: "#fffefa"; font.weight: Font.DemiBold
                font.pixelSize: Math.max(10,motif.height*.5); textFormat: Text.PlainText
            }
        }
    }
}
