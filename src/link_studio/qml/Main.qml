import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Window

ApplicationWindow {
    id: win
    width: 1400
    height: 860
    minimumWidth: 980
    minimumHeight: 580
    visible: false      // shown from Python once the saved size, place and maximized state are applied
    title: "Link Studio"
    color: Theme.bg
    font.family: Theme.font
    font.pixelSize: Theme.fs

    onClosing: (close) => {
        if (studio.prefs.closeAction === "tray") {
            close.accepted = false
            win.hide()
        } else {
            Qt.quit()
        }
    }
    // decode only while someone can see the picture (main window or picture in picture)
    function updateVisible() {
        studio.setWindowVisible((win.visible && win.visibility !== Window.Minimized && win.visibility !== Window.Hidden) || pip.visible)
    }
    onVisibilityChanged: updateVisible()
    function openPip() {
        if (pip.visible) return
        pip.place(win.screen)
        pip.show()
        win.hide()
        updateVisible()
    }
    function openMini() {
        mini.x = win.x + (win.width - mini.width) / 2
        mini.y = Math.max(0, win.y + 20)
        mini.show()
        studio.styleWindow(mini, Theme.dark)
        win.hide()
    }
    function closeMini() { mini.hide(); studio.showWindowRequested() }
    function closePip() {
        pip.hide()
        studio.showWindowRequested()     // Python shows it as it was (maximized or not)
        updateVisible()
    }
    Component.onCompleted: studio.styleWindow(win, Theme.dark)
    Connections {
        target: Theme
        function onDarkChanged() { studio.styleWindow(win, Theme.dark); studio.styleWindow(mini, Theme.dark) }
    }
    Connections {
        target: studio
        function onToast(key, kind, path) { toast.show(key, kind, path) }
        function onPipRequested() { pip.visible ? win.closePip() : win.openPip() }
        function onMiniRequested() { mini.visible ? win.closeMini() : win.openMini() }
        function onNotice(key) { notice.text = Tr.s[key] || key; notice.open() }
    }

    PreviewArea {
        id: preview
        x: 16; y: 16
        width: side.x - 32
        height: parent.height - bottom.height - 16
    }
    BottomBar {
        id: bottom
        x: 16
        width: side.x - 32
        anchors.bottom: parent.bottom
    }
    SidePanel {
        id: side
        width: 312
        height: parent.height
        anchors.right: parent.right
        onOpenSettings: settings.open()
        onOpenPip: win.openPip()
        onOpenMini: win.openMini()
    }
    Toast {
        id: toast
        anchors.horizontalCenter: preview.horizontalCenter
        y: preview.y + preview.height - height - 18
    }
    UpdateCard {
        objectName: "updateCard"
        anchors.horizontalCenter: preview.horizontalCenter
        onOpenAbout: { settings.page = 4; settings.open() }
        y: preview.y + 14
    }
    SettingsDialog { id: settings; objectName: "settings" }

    // camera messages that need a look (e.g. no whiteboard found), centred over the preview
    Popup {
        id: notice
        objectName: "notice"
        property string text
        modal: true
        dim: true
        x: preview.x + (preview.width - width) / 2
        y: preview.y + (preview.height - height) / 2
        width: 460
        padding: 24
        closePolicy: Popup.CloseOnEscape
        Overlay.modal: Rectangle { color: Theme.dark ? "#66000000" : "#33000000" }
        background: Rectangle { color: Theme.panel; radius: 12; border.color: Theme.divider }
        contentItem: Column {
            spacing: 20
            Label2 {
                width: parent.width
                text: notice.text
                wrapMode: Text.WordWrap; elide: Text.ElideNone
                font.pixelSize: 14
            }
            PillButton {
                anchors.right: parent.right
                primary: true
                text: Tr.s.gotIt
                onClicked: notice.close()
            }
        }
    }

    PipWindow {
        id: pip
        objectName: "pip"
        onBackToMain: win.closePip()
        onVisibleChanged: win.updateVisible()
    }

    MiniBar {
        id: mini
        objectName: "mini"
        onBackToMain: win.closeMini()
    }

    // keyboard shortcuts inside the window
    Shortcut { sequence: "Ctrl+,"; onActivated: settings.open() }
    Shortcut { sequence: "F12"; onActivated: studio.screenshot() }
}
