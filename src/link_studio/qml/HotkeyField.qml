import QtQuick
import QtQuick.Controls.Basic

// Click, then press a combination. Esc cancels, Backspace/Delete clears.
AbstractButton {
    id: hk
    property string sequence
    property bool conflict: false
    property bool listening: false
    signal changed(string seq)
    implicitWidth: 170
    implicitHeight: 30
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    onClicked: { listening = true; forceActiveFocus(); studio.suspendHotkeys() }
    onActiveFocusChanged: if (!activeFocus && listening) stop()

    Component.onDestruction: if (listening) studio.resumeHotkeys()     // the page was left while listening

    function stop() { listening = false; studio.resumeHotkeys() }

    background: Rectangle {
        radius: 6
        color: hk.listening ? Theme.accentSoft : hk.hovered ? Theme.surfaceHover : Theme.surface
        border.color: hk.listening ? Theme.accent : hk.conflict ? Theme.danger : "transparent"
    }
    contentItem: Label2 {
        horizontalAlignment: Text.AlignHCenter
        text: hk.listening ? Tr.s.pressKeys : (hk.sequence || Tr.s.none)
        color: hk.listening ? Theme.accent : hk.sequence ? Theme.text : Theme.textFaint
        font.pixelSize: Theme.fsSmall
    }

    Keys.onPressed: (e) => {
        if (!listening) return
        e.accepted = true
        const k = e.key
        if (k === Qt.Key_Escape) { stop(); return }
        if (k === Qt.Key_Backspace || k === Qt.Key_Delete) { changed(""); stop(); return }
        if (k === Qt.Key_Control || k === Qt.Key_Shift || k === Qt.Key_Alt || k === Qt.Key_Meta) return
        const names = {}
        names[Qt.Key_Left] = "Left"; names[Qt.Key_Right] = "Right"; names[Qt.Key_Up] = "Up"; names[Qt.Key_Down] = "Down"
        names[Qt.Key_Space] = "Space"; names[Qt.Key_Home] = "Home"; names[Qt.Key_End] = "End"
        names[Qt.Key_PageUp] = "PgUp"; names[Qt.Key_PageDown] = "PgDown"; names[Qt.Key_Insert] = "Ins"
        names[Qt.Key_Return] = "Enter"; names[Qt.Key_Enter] = "Enter"; names[Qt.Key_Tab] = "Tab"
        names[Qt.Key_Equal] = "="; names[Qt.Key_Plus] = "="; names[Qt.Key_Minus] = "-"; names[Qt.Key_Comma] = ","
        names[Qt.Key_Period] = "."; names[Qt.Key_Slash] = "/"; names[Qt.Key_Print] = "Print"; names[Qt.Key_Pause] = "Pause"
        let key = names[k]
        if (!key && k >= Qt.Key_F1 && k <= Qt.Key_F24) key = "F" + (k - Qt.Key_F1 + 1)
        if (!key && ((k >= Qt.Key_A && k <= Qt.Key_Z) || (k >= Qt.Key_0 && k <= Qt.Key_9))) key = String.fromCharCode(k)
        if (!key) key = studio.keyName(e.nativeScanCode)     // another input language, or Shift changed the character
        if (!key) return
        const m = e.modifiers
        const isF = key.length > 1 && key[0] === "F"
        if (!(m & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) && !isF) return   // needs a modifier
        let seq = ""
        if (m & Qt.ControlModifier) seq += "Ctrl+"
        if (m & Qt.AltModifier) seq += "Alt+"
        if (m & Qt.ShiftModifier) seq += "Shift+"
        if (m & Qt.MetaModifier) seq += "Win+"
        changed(seq + key)
        stop()
    }
}
