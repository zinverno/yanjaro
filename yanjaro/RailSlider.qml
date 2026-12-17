import QtQuick
import QtQuick.Controls
Slider {
    id: slider
    implicitHeight: 26
    background: Rectangle {
        x: slider.leftPadding; y: (slider.height - height)/2
        width: slider.availableWidth; height: 2.5; radius: 2; color: Qt.alpha(Theme.text,.24)
        Rectangle { width: slider.visualPosition * parent.width; height: parent.height; radius: 2; color: Theme.accent }
    }
    handle: Rectangle {
        implicitWidth: 14
        implicitHeight: implicitWidth
        scale: slider.pressed || slider.hovered || slider.visualFocus ? 1 : .72
        Behavior on scale { enabled: Theme.motion; NumberAnimation { duration: 100; easing.type: Easing.OutQuad } }
        x: slider.leftPadding + slider.visualPosition*(slider.availableWidth - width)
        y: (slider.height - height)/2
        color: Theme.text; radius: width/2
        border.width: slider.visualFocus ? 2 : 0; border.color: Theme.accentText
    }
}
