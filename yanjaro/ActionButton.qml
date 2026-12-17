import QtQuick
import QtQuick.Controls
Button {
    id: control
    property string symbol: ""
    property bool navigation: false
    property bool primary: false
    property bool selected: false
    property bool iconOnly: false
    implicitHeight: Theme.button
    implicitWidth: iconOnly ? Theme.button : Math.max(Theme.button, implicitContentWidth + 28)
    display: iconOnly ? AbstractButton.IconOnly : AbstractButton.TextBesideIcon
    icon.source: symbol ? Qt.resolvedUrl("icons/" + symbol + ".svg") : ""
    icon.width: 18
    icon.height: 18
    icon.color: primary ? Theme.accentText : selected ? Theme.accent : Theme.ink
    palette.buttonText: icon.color
    font.weight: primary || selected ? Font.DemiBold : Font.Medium
    leftPadding: navigation && !iconOnly ? 12 : 6
    rightPadding: navigation && !iconOnly ? Math.max(6, width - implicitContentWidth - leftPadding) : 6
    font.pixelSize: Theme.body
    spacing: Theme.small
    opacity: enabled ? 1 : 0.46
    scale: down && Theme.motion ? .96 : 1
    Behavior on scale { enabled: Theme.motion; NumberAnimation { duration: 92; easing.type: Easing.OutQuad } }
    Accessible.name: text
    ToolTip.text: text
    ToolTip.visible: (hovered || visualFocus) && iconOnly
    ToolTip.delay: 600
    background: Rectangle {
        radius: control.primary ? height/2 : Theme.radius
        color: control.primary ? (control.hovered ? Qt.lighter(Theme.accent, Theme.day ? .88 : 1.12) : Theme.accent) : control.down ? Theme.line :
               control.selected ? Qt.alpha(Theme.accent,control.hovered?.19:.135) : control.hovered ? Theme.hover : "transparent"
        border.width: control.visualFocus ? 2 : 0
        border.color: control.primary ? Theme.accentText : Theme.accent
    }
}
