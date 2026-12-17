pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs as Files

RowLayout {
    id: panel
    required property var library
    required property var music
    required property bool shown
    readonly property bool noTracks: music.playbackFields.loadedCount===0
    readonly property var job: library ? library.state : ({})
    visible: !!library && shown
    spacing: 6
    BusyIndicator { running: !!panel.job.busy && !panel.job.paused; visible: running; Layout.preferredHeight: 26; Layout.preferredWidth: 26 }
    Label {
        color: Theme.secondary
        Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.maximumWidth: panel.noTracks ? 315 : Infinity
        text: panel.job.paused ? "Пауза  ·  "+panel.job.note : panel.job.note || ""
        elide: Text.ElideRight; wrapMode: Text.Wrap; maximumLineCount: 2
    }
    ActionButton {
        objectName: "openImport"
        visible: !!panel.job.personal && !panel.job.busy && !panel.job.resume
        text: "Добавить музыку"; primary: panel.noTracks; symbol: "library"
        onClicked: consent.open()
    }
    Item { Layout.fillWidth: true; visible: panel.noTracks }
    ActionButton {
        visible: !panel.job.busy && (!!panel.job.resume || (panel.noTracks && (!panel.job.personal || !!panel.job.failed)))
        text: panel.job.resume ? "Продолжить" : "Обновить"
        onClicked: panel.library.retry()
    }
    ActionButton {
        visible: !!panel.job.resume && !panel.job.busy
        text: "Снять задание"
        onClicked: panel.library.discard()
    }
    ActionButton {
        visible: !!panel.job.processing
        text: panel.job.paused ? "Продолжить" : "Пауза"
        onClicked: panel.library.pause()
    }
    ActionButton { visible: !!panel.job.processing; text: "Остановить"; onClicked: panel.library.cancel() }
    ActionButton {
        objectName: "openDiagnostic"
        visible: !panel.noTracks || !!panel.job.excluded
        text: panel.noTracks ? "Пропущенные файлы" : "О песне"
        onClicked: panel.openInfo()
    }
    function openInfo(key="") {
        info.track=key || music.playbackFields.currentId
        info.dataRow=library.info(key)
        info.diagnostics=false
        info.error=""
        scroll.contentItem.contentY=0
        info.open()
    }
    Item {
    visible: false
    Files.FolderDialog {
        id: folder
        objectName: "musicFolder"
        title: "Музыка для локального анализа, включая вложенные папки"
        onAccepted: panel.library.add([selectedFolder],true)
    }
    Files.FileDialog {
        id: files
        objectName: "musicFiles"
        title: "Музыка для локального анализа"
        fileMode: Files.FileDialog.OpenFiles
        nameFilters: ["Аудио (*.mp3 *.wav *.flac *.ogg *.opus *.aac *.m4a *.aiff *.aif *.MP3 *.WAV *.FLAC)"]
        onAccepted: panel.library.add(selectedFiles,true)
    }
    Dialog {
        id: consent
        objectName: "musicConsent"
        parent: Overlay.overlay
        modal: true; anchors.centerIn: parent
        width: Math.min(540,parent.width-30)
        title: "Добавить свою музыку"
        ColumnLayout {
            width: parent.width
            Label {
                Layout.fillWidth: true; wrapMode: Text.Wrap
                text: "Выбирая файлы или папку, вы подтверждаете право на локальный анализ музыки, включая вложенные папки. Пути и признаки сохранятся на устройстве. Оригиналы останутся на месте. Подходят записи от 12 секунд до 10 минут."
            }
            RowLayout {
                ActionButton { text: "Отмена"; onClicked: consent.close() }
                ActionButton { text: "Выбрать файлы"; onClicked: { consent.close(); files.open() } }
                ActionButton { text: "Выбрать папку"; primary: true; onClicked: { consent.close(); folder.open() } }
            }
        }
    }
    Dialog {
        id: info
        parent: Overlay.overlay
        anchors.centerIn: parent; modal: true
        width: Math.min(560,parent.width-30)
        height: Math.min((diagnostics ? 620 : content.implicitHeight+header.height+footer.height+2*padding+8),parent.height-36)
        title: "О композиции"
        property string track: ""
        property var dataRow: ({})
        property bool diagnostics: false
        property string error: ""
        function visit(url) {
            if (!Qt.openUrlExternally(url)) error="Не удалось открыть ссылку в браузере."
        }
        background: Rectangle { radius: 16; color: Theme.sidebar }
        padding: 20
        header: Label { text: info.title; leftPadding: 20; topPadding: 22; color: Theme.secondary; font.pixelSize: 15 }
        footer: DialogButtonBox {
            background: Rectangle { radius: 16; color: Theme.sidebar }
            ActionButton {
                text: info.diagnostics ? "Скрыть данные" : "Диагностика"
                objectName: "showDiagnostics"
                visible: !!info.dataRow.diagnostic
                onClicked: {
                    info.diagnostics=!info.diagnostics
                    Qt.callLater(()=>scroll.contentItem.contentY=info.diagnostics ? details.y : 0)
                }
            }
            ActionButton { text: "Готово"; primary: true; onClicked: info.close() }
        }
        ScrollView {
            id: scroll
            anchors.fill: parent; contentWidth: availableWidth; clip: true
            ColumnLayout {
                id: content
                width: scroll.availableWidth-14; spacing: 9
                component Line: Label {
                    visible: !!text; Layout.fillWidth: true; wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                }
                Line { text: info.dataRow.title || ""; font.pixelSize: 26; font.weight: Font.DemiBold }
                Line { text: [info.dataRow.artist,info.dataRow.album].filter(Boolean).join("  ·  "); color: Theme.secondary }
                Line { text: info.dataRow.summary || ""; Layout.topMargin: 8; font.pixelSize: 17 }
                Line { text: info.dataRow.light ? "Aura  ·  "+info.dataRow.light : ""; color: Theme.secondary }
                Line {
                    color: Theme.secondary
                    text: info.track===panel.music.playbackFields.currentId && panel.music.studio.motion.measured ?
                          "Движение света следует за басом, протяжными звуками и атаками в локальной записи." :
                          "Свет по профилю песни или обложке. Движение по звуку сейчас недоступно."
                }
                Line { Layout.topMargin: 9; text: info.dataRow.license || ""; color: Theme.secondary }
                RowLayout {
                    visible: !!info.dataRow.source
                    ActionButton { text: "Запись на FMA ↗"; onClicked: info.visit(info.dataRow.source) }
                    ActionButton { text: "Условия лицензии ↗"; onClicked: info.visit(info.dataRow.terms) }
                }
                Line { text: info.error; color: Theme.error }
                Line {
                    visible: !!info.dataRow.artist; font.pixelSize: 13; color: Theme.secondary
                    text: info.dataRow.original ? "Обложка из файла записи." : "Если в файле нет доступной обложки, Sareo рисует этикетку по звучанию."
                }
                TextArea {
                    id: details
                    objectName: "soundDetails"
                    visible: info.diagnostics
                    text: info.dataRow.diagnostic || ""
                    Layout.fillWidth: true; Layout.minimumWidth: 0
                    readOnly: true; selectByMouse: true
                    color: Theme.text; font.pixelSize: 14; wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText; background: null
                }
            }
        }
    }
    }
}
