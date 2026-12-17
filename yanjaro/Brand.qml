pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Row {
    id: signature
    property int size: 29
    property bool iconOnly: false
    spacing: Math.round(size*.2)
    Label {
        objectName: "sareoText"
        anchors.verticalCenter: parent.verticalCenter
        text: "Sareo"
        color: Theme.text
        font.pixelSize: signature.iconOnly ? 14 : signature.size; font.weight: Font.Bold
        font.letterSpacing: -signature.size*.049
    }
}
