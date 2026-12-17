pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs as Files

Dialog {
    id: settings
    objectName: "studioSettings"
    required property var music
    required property var viewState
    required property var studio
    property bool openMusic: false
    property var sources: null
    signal pick()
    title: "Sareo   /   Настройки"
    signal refresh()
    onOpened: music.studio.discover()
    onClosed: refresh()
    anchors.centerIn: parent
    width: Math.min(570, parent.width - 40)
    height: Math.min(690, parent.height - 32)
    modal: true
    footer: DialogButtonBox {
        ActionButton { text: "Готово"; primary: true; onClicked: settings.close() }
        background: Rectangle { color: Theme.sidebar }
    }
    background: Rectangle { color: Theme.sidebar; radius: Theme.radius }
    Files.FileDialog {
        id: choose
        title: "Выберите свои данные о звучании"
        nameFilters: ["Personal Acoustic Index (*.sqlite3)"]
        onAccepted: settings.music.studio.connect_index(selectedFile)
    }
    component Section: Label {
        topPadding: 12; font.pixelSize: 20; font.weight: Font.DemiBold
    }
    component Note: Label {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText
        color: Theme.secondary; font.pixelSize: Theme.caption
    }
    header: Label { text: settings.title; padding: 18; font.pixelSize: 24; font.weight: Font.DemiBold }
    leftPadding: 18; rightPadding: 18
    contentItem: ScrollView {
        id: scroll
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: scroll.availableWidth-16
            spacing: 4
            ActionButton {
                visible: !!settings.sources; enabled: !settings.viewState.authBusy
                text: "Сменить медиатеку  ·  "+(settings.sources?.title || "")
                symbol: "library"; onClicked: settings.pick()
            }
            Section { text: "Aura   ·   Атмосфера" }
            CheckBox { text: "Цвета и формы по текущему треку"; checked: settings.studio.adapt; onToggled: settings.music.studio.option("adapt",checked) }
            CheckBox { text: "Уменьшить движение"; checked: settings.studio.reduced; onToggled: settings.music.studio.option("reduced",checked) }
            CheckBox { text: "Всегда показывать плеер"; checked: settings.studio.playerPinned; onToggled: settings.music.studio.option("playerPinned",checked) }
            Note { text: "Чтобы вернуть скрытый плеер, подведите курсор к нижнему краю окна или нажмите F6." }
            Section { text: "Atlas, Echo и Passage" }
            CheckBox { text: "Музыкальная карта и путешествия"; checked: settings.studio.atlas; onToggled: settings.music.studio.option("atlas",checked) }
            CheckBox { text: "Показывать похожие песни"; checked: settings.studio.resonance; onToggled: settings.music.studio.option("resonance",checked) }
            Note {
                text: settings.openMusic ? "Для этой медиатеки сохраняются избранное, маршруты, закрепление плеера, адаптация Aura и уменьшение движения. Очередь и остальные настройки действуют до выхода." :
                      settings.viewState.local ? "Только выбранные WAV. Профили, избранное и настройки исчезнут при закрытии." :
                      settings.viewState.demo ? "Синтетическая коллекция. Измерено треков — "+settings.studio.indexSize :
                      settings.studio.indexSize ? "По звуку доступны записи из личной коллекции — "+settings.studio.indexSize :
                      settings.studio.scanning ? "Проверяем локальные коллекции…" : settings.studio.candidates.length ?
                      "На устройстве есть данные о звучании. Подключайте только разрешённые записи. После проверки количество может уменьшиться." :
                      "Без данных о звуке используем исполнителей и альбомы. Если они у вас есть, можно открыть личную коллекцию."
            }
            Repeater {
                model: settings.studio.indexSize ? [] : settings.studio.candidates
                ActionButton {
                    required property int index
                    required property int modelData
                    objectName: "allowCollection"+index
                    text: "Подключить на этот сеанс  ·  "+modelData+" зап."
                    enabled: !settings.studio.indexing
                    primary: true
                    onClicked: settings.music.studio.connect_found(index)
                }
            }
            RowLayout {
                visible: !settings.viewState.demo && !settings.viewState.local
                ActionButton { text: "Открыть файл…"; enabled: !settings.studio.indexing; onClicked: choose.open() }
                ActionButton { text: settings.studio.indexing ? "Отмена" : "Отключить"; enabled: settings.studio.indexSize > 0 || settings.studio.indexing; onClicked: settings.music.studio.disconnect_index() }
            }
            Note { text: "При подключении читаются только ранее рассчитанные признаки. Поток с сервиса не анализируется."; visible: !settings.viewState.demo && !settings.viewState.local }
            ActionButton {
                visible: settings.studio.canCheck
                enabled: !settings.studio.checking
                text: settings.studio.checking ? "Проверяем…" : "Уточнить обложки и доступность у Яндекса"
                onClicked: settings.music.studio.check_details()
            }
            Note { visible: settings.studio.canCheck; text: "По кнопке отправятся только номера треков, до 50 за раз. Без проверки доступ выяснится при запуске." }
            Note { visible: !!text; text: settings.studio.warning; color: Theme.error }
            CheckBox { text: "Учиться на этом устройстве"; enabled: settings.studio.resonance; checked: settings.studio.enabled; onToggled: settings.music.studio.option("enabled",checked) }
            Note { text: settings.openMusic ? "Локальные оценки и обучение действуют до выхода. Отключение останавливает сбор и использование этих сигналов." : "До 90 дней локальных оценок и прослушиваний. Подбор учитывает избранное, повторы и повторные пропуски. Отключение останавливает сбор и использование этих сигналов." }
            RowLayout {
                ActionButton { text: "Удалить историю"; onClicked: { confirm.all = false; confirm.open() } }
                ActionButton { text: "Сбросить предпочтения"; onClicked: { confirm.all = true; confirm.open() } }
            }
            Section { text: "Аккаунт и система"; visible: !settings.viewState.local && !settings.viewState.demo }
            Note { visible: !settings.viewState.local && !settings.viewState.demo; text: "Плеер отправляет Яндексу обычные события воспроизведения и обратную связь станций. Профиль Echo остаётся на устройстве." }
            CheckBox { visible: !settings.viewState.demo && !settings.viewState.local; text: "Запомнить аккаунт на этом устройстве"; checked: settings.viewState.remember; enabled: !settings.viewState.authBusy; onToggled: settings.music.remember_account(checked) }
            Note { text: settings.viewState.accountMessage; visible: !!text }
            ActionButton { visible: !settings.viewState.demo && !settings.viewState.local; text: settings.viewState.storageAction === "save" ? "Повторить сохранение" : settings.viewState.storageAction === "delete" ? "Удалить сохранённый вход" : "Повторить доступ"; enabled: !settings.viewState.authBusy; onClicked: settings.music.retry_storage() }
            Note { text: settings.viewState.mprisStatus; visible: !settings.viewState.local && !settings.viewState.demo }
            ActionButton {
                visible: settings.studio.legacy && settings.studio.enabled
                text: "Добавить оценки из прежнего подбора"
                onClicked: { settings.music.studio.import_ratings(); text="Оценки добавлены" }
            }
        }
    }
    Dialog {
        id: confirm
        property bool all
        anchors.centerIn: parent
        title: all ? "Удалить историю и оценки Echo?" : "Удалить историю Echo?"
        modal: true
        footer: DialogButtonBox {
            ActionButton { text: "Отмена"; onClicked: confirm.reject() }
            ActionButton { text: "Удалить"; onClicked: confirm.accept() }
        }
        onAccepted: settings.music.studio.clear(all)
    }
}
