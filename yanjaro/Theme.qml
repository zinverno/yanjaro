pragma Singleton
import QtQuick
QtObject {
    property real phase: 0
    property real playhead: 0
    property var scene: ({})
    property bool motion: false
    property var previous: ({})
    property real fraction: 1
    property int duration: 0
    property NumberAnimation transition: NumberAnimation {
        target: Theme; property: "fraction"; to: 1
        duration: Theme.duration; easing.type: Easing.InOutSine
    }
    function drift(next, instant) {
        transition.stop()
        // QML colour wrappers can remain live references. A fixed snapshot avoids
        // blending a frame back into itself and racing to the target on fast displays.
        let start = {base:natural.toString(), day:day, text:text.toString(),
                     secondary:secondary.toString(), accent:accent.toString(),
                     ahead:ahead.toString(), flare:flare.toString(), silk:silk.toString(), grain:grain}
        duration = instant ? 0 : Math.round(next.pace * (next.progress != null ? 1.94 : 1))
        previous = start
        fraction = duration ? 0 : 1
        scene = next
        if (duration) transition.start()
    }
    onMotionChanged: if (!motion) { transition.stop(); fraction=1 }

    function mix(a: color, b: color, t: real): color {
        return t>=1 ? b : t<=0 ? a : Qt.tint(a, Qt.alpha(b,t))
    }
    function linear(x: real): real {
        return x<=.04045 ? x/12.92 : Math.pow((x+.055)/1.055,2.4)
    }
    // A window-local light preference. Never mutate the persisted Aura or its pin.
    property real bloom: 0
    property int lighting: 0
    property real exposure: lighting===0 ? Math.min(0,Math.max(-1,((scene.light ?? .6)-.42)*7)) : lighting===1 ? -1 : 1
    Behavior on exposure { enabled: Theme.motion; NumberAnimation { duration: Theme.lighting ? 540:3200; easing.type: Easing.InOutSine } }
    readonly property color ground: "#f0f0f5"
    readonly property color background: mix(ground,"#111427",Math.max(0,-exposure))
    readonly property color natural: mix(previous.base || "#f4f4ed",scene.base || "#f4f4ed",fraction)
    readonly property real light: linear(background.r)*.2126 + linear(background.g)*.7152 + linear(background.b)*.0722
    readonly property real night: Math.min(1,Math.max(0,(.33-light)/.302))
    readonly property bool day: light>=.179
    // Interpolating black through white would briefly erase the controls. Desaturate
    // towards the higher-contrast ink before changing polarity, once, at equal contrast.
    readonly property real tint: Math.min(1,day ? (light-.179)/.41 : (.179-light)/.119)
    readonly property color ink: day ? "#1b203c":"#ffffff"
    function pigment(key: string, fallback: color): color {
        let start=previous.day===day ? previous[key] : ink
        let end=scene.day===day ? scene[key] : ink
        return mix(ink, mix(start || fallback,end || fallback,fraction),tint)
    }
    readonly property color sidebar: Qt.tint(background, Qt.alpha("#ffffff",tint*(day?.34:.063)))
    readonly property color surface: Qt.tint(sidebar, Qt.alpha(text,.04))
    readonly property color hover: Qt.alpha(text,.065)
    readonly property color selected: Qt.alpha(accent,.08)
    readonly property color line: Qt.alpha(text,.18)
    readonly property color text: ink
    readonly property color secondary: day ? "#394164":"#dce4ff"
    readonly property color accent: day ? "#23294c" : "#f1f3ff"
    readonly property color accentText: day ? "#fffefa" : "#11181b"
    readonly property color ahead: mix(previous.ahead || flare,scene.ahead || flare,fraction)
    readonly property color flare: mix(previous.flare || accent,scene.flare || accent,fraction)
    readonly property color silk: mix(previous.silk || accent,scene.silk || accent,fraction)
    readonly property real grain: (previous.grain || 0)*(1-fraction)+(scene.grain || 0)*fraction
    readonly property color error: day ? "#842817" : "#ffcdc0"
    readonly property string display: "Inter"
    readonly property int small: 8
    readonly property int gap: 16
    readonly property int margin: 32
    readonly property int radius: 8
    readonly property int button: 38
    readonly property int track: 66
    readonly property int playerHeight: 84
    readonly property int body: 14
    readonly property int caption: 13
    readonly property int title: 44
    function playbackLabel(status) {
        return ({playing: "Играет", paused: "Пауза", loading: "Загрузка", buffering: "Буферизация", error: "Ошибка", stopped: "Остановлен"})[status] || ""
    }
    // Only translate the actual closest measured blocks from Echo.
    function reason(message) {
        if (!message || !message.startsWith("Ближе по звуку · ")) return message || ""
        const words={"тембр":"тембр","ритм":"ритм","интервалы":"сочетания нот","динамика":"изменения громкости",
                     "развитие":"развитие песни","модель":"общее звучание по оценке модели"}
        const parts=message.split(" · ")
        return ["Сходство",parts[1].split(", ").map(k=>words[k] || k).join(" и "),...parts.slice(2)].join("  ·  ")
    }
    function sourceTitle(name) {
        if (name==="Journey" || name==="Passage") return "Путешествие"
        if (name==="Дрейф" || name==="Drift") return "Без финиша"
        if (name==="Stay") return "В этом звучании"
        if (name==="Selection") return "Выбранные песни"
        if (name==="Resonance") return "Echo"
        if (name==="Discovery") return "Открытия"
        return name
    }
    function clock(seconds) {
        let n = Math.max(0, Math.floor(seconds || 0))
        return (n>=3600 ? Math.floor(n/3600)+":" : "") + String(Math.floor(n / 60)%60).padStart(n>=3600?2:1, "0") + ":" + (n % 60).toString().padStart(2, "0")
    }
}
