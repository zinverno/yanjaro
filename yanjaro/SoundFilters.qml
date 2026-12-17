pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: picker
    required property int count
    required property var seed
    required property var engine
    required property var travel
    property int mask: 0
    property var rhythms: ({})
    property var ordered: []
    property string reference: ""
    property var candidates: []
    property bool details: false
    property string areaName: ""
    property bool hasCurrent: false
    property bool changing: false
    property bool exact: false
    property bool optionsOpen: false
    property int tab: 1
    property int duration: 30
    property int backgroundLevel: 0
    property string source: "auto"
    property bool direct: false
    property bool upbeat: false
    property bool home: false
    property var playback: []
    property int position: -1
    property real elapsed: 0
    readonly property string consequence: {
        if (!visible || exact) return ""
        if (source==="area") return "Новая очередь на "+duration+" мин начнётся в области «"+areaName+"». "+
            (hasCurrent ? "Текущая песня прервётся." : "Дальше возможны другие области.")
        if (source!=="current") return hasCurrent || changing ?
            "Начнётся новая очередь на "+duration+" мин. Текущая песня прервётся." :
            "Выберите музыку на "+duration+" мин."
        if (!changing) return "Продолжим текущую песню и заменим всё после неё. Всего около "+duration+" мин."
        const next=playback[position+1]
        const remaining=Math.ceil((playback.slice(position).reduce((s,r)=>s+r.duration,0)-elapsed)/60)
        const time="Осталось "+Math.max(0,remaining)+" мин"+(duration===remaining ? "." : ", после смены — около "+duration+" мин.")
        return time+" "+(next ?
            "Продолжим текущую и оставим следующую «"+next.title.slice(0,48)+(next.title.length>48?"…":"")+"». Заменим всё после неё." :
            "Дослушаем текущую и добавим продолжение.")
    }
    readonly property bool offered: !!travel.intents
    signal request(string key, int duration, string source, bool direct, int bg)
    function show(start,fromHome) {
        home=fromHome
        exact=!offered || (!home && !!mask && start==="auto")
        upbeat=false
        backgroundLevel=0
        duration=30
        source=start
        optionsOpen=false
        direct=false
        tab=changing && start==="current" ? 2 : 1
        directionList.contentItem.contentY=0
        open()
    }
    onTabChanged: directionList.contentItem.contentY=0
    readonly property var groups: [
        [["calm","Спокойное","Менее активные песни от начала до конца"],
         ["active","Энергичное","Бодрое звучание с первой песни"]],
        [[upbeat && !direct?"start":"work","Для работы",direct?"Ровный фон":upbeat?"Бодрое начало, затем ровный фон":"Мягкое начало, затем ровный фон"],
         ["read","Чтение и учёба","Больше инструментальных записей, если они отмечены. Вокал возможен."],
         ["move","Тренировка",direct?"Сразу активная музыка":"Разминка, активная часть и заминка"],
         ["rest","Отдых",direct?"Спокойная музыка":"Вначале умеренно, затем спокойнее"]],
        [["charge","Зарядиться",direct?"Сразу энергичнее":"Постепенно к энергичному звучанию"],
         ["exhale","Выдохнуть",direct?"Сразу спокойнее":"Постепенно к более спокойным песням"],
         ["light","Светлее",direct?"Светлая окраска · эксперимент":"Постепенно к более светлой окраске · эксперимент"],
         ["finish",source==="current" && !direct?"Продолжить в том же духе":"Ровный фон",source==="current" && !direct?"Сохранять энергию текущей песни":"Держать выбранный уровень энергии"]]
    ]
    readonly property string titles: {
        let chosen=mask&16384 ? ["Ритм · "+reference] : []
        for(let i=0;i<options.length;i++)for(let side=0;side<2;side++)
            if(mask&(1<<(i*2+side)))chosen.push(options[i][0]+" · "+options[i][side+1])
        return chosen.join("   /   ")
    }
    readonly property var options: [
        ["Громкость", "Тише", "Громче", "Средний уровень до −17 или от −12 дБ"],
        ["Темп", "Медленный", "Быстрый", "Пульс до 95 или от 125 ударов в минуту"],
        ["Новые звуки", "Реже", "Чаще", "До 3,4 или от 4,1 начала звука в секунду"],
        ["Высокие частоты", "Меньше", "Больше", "Центр спектра до 1330 или от 1820 Гц"],
        ["Громкость в песне", "Ровная", "Меняется", "Разница тихих и громких частей до 10,5 или от 16 дБ"],
        ["Бас", "Меньше", "Больше", "Доля низких частот до 13,5% или от 22%"],
        ["Лад", "Минор", "Мажор", "Грубая оценка по нескольким участкам песни"]
    ]
    readonly property var intents: [
        ["Тише и реже",17,"Более тихие записи, в которых реже вступают новые звуки."],
        ["Громче и чаще",34,"Более громкие записи с частыми вступлениями звуков."],
        ["Больше баса",2048,"Выражены низкие частоты до 188 Гц."],
        ["Мягче",64,"Меньше высоких частот по оценке спектра."],
        ["Похожий ритм",16384,"Похожи пульс и плотность звуков. За основу взята песня «"+reference+"»."]
    ]
    readonly property var intent: intents.find(r=>r[1]===mask)
    function clear() { mask=0; rhythms={}; ordered=[]; reference="" }
    function refresh() { candidates=seed?.measured ? engine.similar_rhythm(seed.id) : [] }
    onAboutToShow: refresh()
    onSeedChanged: if(visible)refresh()
    signal listen()
    objectName: "soundFilters"
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(568,parent.width-30)
    height: Math.min(contentItem.implicitHeight+2*padding,parent.height-24)
    padding: 18
    modal: true; focus: true
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.motion ? 110 : 0 } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.motion ? 80 : 0 } }
    background: Rectangle { radius: 14; color: Theme.sidebar; border.color: Theme.line }
    contentItem: ColumnLayout {
        spacing: 9
        RowLayout {
            Label { text: picker.exact ? "Фильтры звука" : picker.changing ? "Изменить путешествие" : "Что послушаем?"
                    Layout.fillWidth: true; font.pixelSize: 25; font.letterSpacing: -.7; font.weight: Font.DemiBold }
            ActionButton { text: picker.exact ? "Готово" : "Закрыть"; objectName: "filtersDone"; onClicked: picker.close() }
        }
        RowLayout {
            visible: !picker.exact
            Layout.fillWidth: true; spacing: 2
            Repeater {
                model: ["Настроение","Занятие","Направление"]
                ActionButton {
                    required property int index
                    required property string modelData
                    objectName: "soundsTab"+index; text: modelData; selected: index===picker.tab
                    font.pixelSize: 14; Layout.fillWidth: true; implicitHeight: 36
                    onClicked: picker.tab=index
                }
            }
        }
        ScrollView {
            id: directionList
            visible: !picker.exact && !picker.optionsOpen
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
            implicitHeight: directions.implicitHeight; contentWidth: availableWidth
            clip: true
            ColumnLayout {
                id: directions
                width: parent.width-10; spacing: 1
                Label {
                    visible: picker.tab===0
                    Layout.fillWidth: true; color: Theme.secondary; font.pixelSize: 13; wrapMode: Text.Wrap
                    text: "Песни схожей энергии. Настроение музыки оценивается приблизительно."
                }
                Repeater {
                    model: picker.groups[picker.tab]
                    ItemDelegate {
                        id: entry
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: Math.max(61,implicitContentHeight+14)
                        horizontalPadding: 9; hoverEnabled: true
                        objectName: "listen_"+modelData[0]
                        visible: modelData[0]!=="light" || !!picker.travel.valence
                        enabled: !picker.travel.busy && (picker.source!=="current" || picker.hasCurrent)
                        Accessible.name: "Слушать "+modelData[1]+", "+picker.duration+" мин"
                        Accessible.description: modelData[2]
                        onClicked: {
                            picker.close()
                            picker.request(modelData[0],picker.duration,picker.source,picker.direct,picker.backgroundLevel)
                        }
                        background: Rectangle {
                            color: entry.hovered || entry.visualFocus ? Theme.hover : "transparent"
                            radius: 8; border.width: entry.visualFocus ? 2:0; border.color: Theme.accent
                        }
                        contentItem: RowLayout {
                            ColumnLayout {
                                spacing: 3
                                Label { text: entry.modelData[1]; font.pixelSize: 17; font.weight: Font.DemiBold }
                                Label { text: entry.modelData[2]; font.pixelSize: 13; color: Theme.secondary
                                        Layout.fillWidth: true; wrapMode: Text.Wrap }
                            }
                            Label { text: "▶"; color: Theme.accent; font.pixelSize: 17; Layout.rightMargin: 5 }
                        }
                    }
                }
            }
        }
        Label {
            visible: !picker.exact
            Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13; color: Theme.secondary
            textFormat: Text.PlainText
            text: picker.consequence
        }
        ScrollView {
            visible: picker.optionsOpen && !picker.exact
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
            implicitHeight: tuning.implicitHeight; contentWidth: availableWidth; clip: true
            ColumnLayout {
            id: tuning
            width: parent.width-10; spacing: 3
            RowLayout {
                Label { text: "Время"; Layout.preferredWidth: 72; font.pixelSize: 13 }
                Repeater {
                    model: [15,30,60,120,180]
                    ActionButton {
                        required property int modelData
                        implicitHeight: 31; font.pixelSize: 13; objectName: "duration"+modelData
                        text: modelData<60 ? modelData+" мин" : modelData/60+" ч"
                        selected: picker.duration===modelData
                        onClicked: picker.duration=modelData
                    }
                }
            }
            RowLayout {
                Label { text: "Старт"; Layout.preferredWidth: 72; font.pixelSize: 13 }
                Repeater {
                    model: [["auto","Новая очередь",true],["current","С текущей",picker.hasCurrent],["area","В области",!!picker.areaName && !picker.home]]
                    ActionButton {
                        required property var modelData
                        implicitHeight: 31; font.pixelSize: 13; objectName: "origin_"+modelData[0]
                        text: modelData[1]; visible: modelData[2]; selected: picker.source===modelData[0]
                        onClicked: picker.source=modelData[0]
                    }
                }
            }
            RowLayout {
                visible: picker.tab===1 || (picker.tab===2 && (picker.source!=="current" || picker.direct))
                Label { text: picker.tab===1?"Фон для работы":"Ровный фон"; font.pixelSize: 13 }
                Repeater {
                    model: ["Спокойнее","Ровно","Бодрее"]
                    ActionButton {
                        required property int index
                        required property string modelData
                        implicitHeight: 31; font.pixelSize: 13; text: modelData
                        selected: picker.backgroundLevel===index-1
                        onClicked: picker.backgroundLevel=index-1
                    }
                }
            }
            CheckBox {
                objectName: "upbeatStart"; visible: picker.tab===1 && !picker.direct
                text: "Бодрое начало для работы"
                checked: picker.upbeat; onToggled: picker.upbeat=checked
                font.pixelSize: 14
            }
            CheckBox {
                objectName: "directSound"; visible: picker.tab!==0
                text: "Сразу к основному звучанию, без этапов"
                checked: picker.direct; onToggled: picker.direct=checked
                font.pixelSize: 14
            }
            }
        }
        RowLayout {
            visible: !picker.exact
            ActionButton {
                text: picker.optionsOpen ? "К выбору музыки" : "Время и старт  ·  "+picker.duration+" мин"; symbol: "tune"; selected: picker.optionsOpen
                objectName: "sessionOptions"; font.pixelSize: 14
                onClicked: picker.optionsOpen=!picker.optionsOpen
            }
            Item { Layout.fillWidth: true }
            ActionButton { visible: !picker.optionsOpen; text: "Фильтры звука"; font.pixelSize: 14; objectName: "exactFilters"; onClicked: picker.exact=true }
        }
        ScrollView {
            visible: picker.exact
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
            implicitHeight: choices.implicitHeight
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                id: choices
                width: parent.width-10; spacing: 6
                Flow {
                    Layout.fillWidth: true; spacing: 4
                    Repeater {
                        model: picker.intents
                        ActionButton {
                            required property var modelData
                            required property int index
                            text: modelData[0]; objectName: "intent"+index
                            implicitHeight: 34; font.pixelSize: 13
                            selected: picker.mask===modelData[1]
                            enabled: index!==4 || picker.candidates.length>0 || selected
                            onClicked: {
                                let apply=!selected
                                picker.clear()
                                if(!apply)return
                                if(index===4) {
                                    let ids={}
                                    for(let k of picker.candidates)ids[k]=true
                                    picker.ordered=picker.candidates
                                    picker.rhythms=ids
                                    picker.reference=picker.seed.title
                                }
                                picker.mask=modelData[1]
                            }
                        }
                    }
                }
                Label {
                    Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.secondary; font.pixelSize: 13
                    textFormat: Text.PlainText
                    text: picker.intent ? picker.intent[2] : picker.mask ? "Все условия действуют вместе." :
                          "Громкость, бас и темп выбираем по фиксированным границам. Ритм сравниваем с "+(picker.candidates.length ?
                          "«"+picker.seed.title+"»." : "песней, у которой можно уверенно определить пульс.")
                }
                ActionButton {
                    text: picker.details ? "Скрыть пояснения" : "Как выбираем песни"
                    font.pixelSize: 13; implicitHeight: 29
                    onClicked: picker.details=!picker.details
                }
                Repeater {
                    model: picker.options
                    RowLayout {
                        id: slider
                        required property var modelData
                        required property int index
                        spacing: 3
                        ColumnLayout {
                            Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                            Label { text: slider.modelData[0]; font.weight: Font.DemiBold; Layout.fillWidth: true; wrapMode: Text.Wrap }
                            Label { visible: picker.details; Layout.fillWidth: true; text: slider.modelData[3]; wrapMode: Text.Wrap; font.pixelSize: 12; color: Theme.secondary }
                        }
                        Repeater {
                            model: 2
                            ActionButton {
                                required property int index
                                readonly property int bit: 1<<(slider.index*2+index)
                                objectName: "filter"+(slider.index*2+index)
                                text: slider.modelData[index+1]; font.pixelSize: 13
                                implicitWidth: 108; implicitHeight: 34
                                selected: !!(picker.mask & bit)
                                Accessible.name: slider.modelData[0]+", "+text
                                onClicked: picker.mask=selected ? picker.mask & ~bit : (picker.mask & ~(3<<(slider.index*2))) | bit
                            }
                        }
                    }
                }
            }
        }
        RowLayout {
            visible: picker.exact
            ActionButton { text: "К вариантам"; visible: picker.offered; onClicked: picker.exact=false; font.pixelSize: 13 }
            ActionButton { text: "Сбросить"; objectName: "filtersClear"; enabled: !!picker.mask; onClicked: picker.clear() }
            Item { Layout.fillWidth: true }
            ActionButton {
                text: !picker.mask ? "Выберите звучание" : picker.changing && picker.count ? "Новая очередь  ·  "+picker.count : picker.count ? "Слушать  ·  "+picker.count : "Нет совпадений"
                objectName: "filtersPlay"; primary: true
                enabled: picker.mask!==0 && picker.count>0
                onClicked: { picker.close(); picker.listen() }
            }
        }
    }
}
