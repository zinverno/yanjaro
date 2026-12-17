pragma ComponentBehavior: Bound
import QtQuick

// R08.7 reference. Allocate a slot for each glyph, even when hours are absent.
// Keep hourDigits constant throughout a session. 0 = up to 59:59, 1 = up to
// 9:59:59, 2 = up to 99:59:59. An unknown or out-of-range time shows a dash.
Item {
    id: root
    property int seconds: -1
    property int hourDigits: 2
    property string family: Theme.display
    property int pixelSize: Theme.caption
    property int weight: Font.Normal
    property color ink: Theme.secondary
    property string description: ""
    readonly property int hoursWidth: Math.min(2, Math.max(0, hourDigits))
    readonly property int places: hoursWidth === 0 ? 5 : 6 + hoursWidth
    function two(x) { return x < 10 ? "0" + x : String(x) }
    readonly property string display: {
        if (seconds < 0 || seconds >= Math.pow(10, hoursWidth) * 3600)
            return "–:––"
        const hours = Math.floor(seconds / 3600)
        const minutes = Math.floor(seconds / 60) % 60
        return (hours ? hours + ":" + two(minutes) : String(minutes))
                + ":" + two(seconds % 60)
    }
    readonly property string cells: ("        " + display).slice(-places)
    // Metrics are independent of seconds. The widest digit covers a font
    // without tabular figures and a font fallback with a wide dash.
    FontMetrics {
        id: metrics
        font.family: root.family
        font.pixelSize: root.pixelSize
        font.weight: root.weight
        font.features: ({ "tnum": 1, "kern": 0 })
    }
    readonly property int digitWidth: {
        const face = metrics.font
        let w = metrics.averageCharacterWidth
        for (const c of "0123456789–")
            w = Math.max(w, metrics.advanceWidth(c), metrics.boundingRect(c).width)
        return Math.ceil(w)
    }
    readonly property int colonWidth: {
        const face = metrics.font
        return Math.ceil(Math.max(metrics.advanceWidth(" "), metrics.advanceWidth(":"), metrics.boundingRect(":").width))
    }
    readonly property int colons: hoursWidth > 0 ? 2 : 1
    implicitWidth: digitWidth * (places - colons) + colonWidth * colons
    implicitHeight: Math.ceil(metrics.height) + 2
    Accessible.role: Accessible.StaticText
    Accessible.name: description + " " + display
    Row {
        id: row
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        Repeater {
            model: root.places
            delegate: Text {
                required property int index
                readonly property int fromRight: root.places - 1 - index
                objectName: "slot_" + index
                width: (fromRight === 2 || fromRight === 5) ? root.colonWidth : root.digitWidth
                height: root.implicitHeight
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                textFormat: Text.PlainText
                text: root.cells.charAt(index)
                font.family: root.family
                font.pixelSize: root.pixelSize
                font.weight: root.weight
                font.features: ({ "tnum": 1, "kern": 0 })
                color: root.ink
                Accessible.ignored: true
            }
        }
    }
}
