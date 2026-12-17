import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs

Popup {
    id: dlg
    modal: true
    dim: true
    padding: 0
    width: Math.min(860, parent.width - 80)
    height: Math.min(600, parent.height - 80)
    x: (parent.width - width) / 2
    y: (parent.height - height) / 2
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    property int page: 0

    Overlay.modal: Rectangle { color: Theme.dark ? "#99000000" : "#55000000" }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140 }
        NumberAnimation { property: "scale"; from: 0.97; to: 1; duration: 160; easing.type: Easing.OutCubic }
    }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 110 } }
    background: Rectangle { color: Theme.panel; radius: 12; border.color: Theme.divider }

    readonly property bool xuOk: studio.connected && studio.info.xu === true

    component Heading: Label2 { font.pixelSize: 15; font.weight: Font.DemiBold; height: 36; topPadding: 6 }
    component Caption: Label2 { color: Theme.textDim; font.pixelSize: Theme.fsSmall; height: 26 }
    component Check: CheckBox {
        id: chk
        property bool soon: false
        // camera switch: shows the camera's state and asks for a change; flag = studio key
        property string flag: ""
        checked: flag ? studio.cam[flag] === true : false
        onToggled: if (flag) { studio.setFlag(flag, checked); checked = Qt.binding(() => studio.cam[chk.flag] === true) }
        enabled: !soon
        padding: 0
        spacing: 10
        focusPolicy: Qt.NoFocus
        indicator: Rectangle {
            width: 18; height: 18; radius: 4
            y: chk.topPadding + (chk.availableHeight - height) / 2
            color: chk.checked ? Theme.accent : "transparent"
            border.color: chk.checked ? Theme.accent : Theme.textFaint
            opacity: chk.enabled ? 1 : 0.4
            Icon { anchors.centerIn: parent; glyph: Theme.iCheck; font.pixelSize: 12; color: "#ffffff"; visible: chk.checked }
        }
        contentItem: Label2 {
            leftPadding: chk.indicator.width + chk.spacing
            text: chk.text + (chk.soon && studio.connected ? "   · " + Tr.s.soon : "")
            color: chk.enabled ? Theme.text : Theme.textFaint
            wrapMode: Text.WordWrap; elide: Text.ElideNone
        }
    }
    component Radio: RadioButton {
        id: rb
        property bool soon: false
        enabled: !soon
        padding: 0
        spacing: 8
        focusPolicy: Qt.NoFocus
        indicator: Rectangle {
            width: 18; height: 18; radius: 9
            y: rb.topPadding + (rb.availableHeight - height) / 2
            color: "transparent"
            border.color: rb.checked ? Theme.accent : Theme.textFaint; border.width: rb.checked ? 5 : 1.5
            opacity: rb.enabled ? 1 : 0.4
        }
        contentItem: Label2 { leftPadding: rb.indicator.width + rb.spacing; text: rb.text; color: rb.enabled ? Theme.text : Theme.textFaint }
    }
    component FolderRow: Item {
        id: fr
        property string key
        width: parent ? parent.width : 400
        height: 38
        Rectangle {
            anchors.left: parent.left; anchors.right: pick.left; anchors.rightMargin: 8
            height: 36; radius: 8; color: Theme.surface
            Label2 {
                anchors.fill: parent; leftPadding: 12; rightPadding: 12
                text: studio.prefs[fr.key] || ""; elide: Text.ElideMiddle
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: studio.openFolder(fr.key) }
        }
        IconButton {
            id: pick
            anchors.right: parent.right
            size: 36; glyph: Theme.iFolder; bgColor: Theme.surface
            onClicked: { folderDialog.key = fr.key; folderDialog.currentFolder = "file:///" + (studio.prefs[fr.key] || "").replace(/\\/g, "/"); folderDialog.open() }
        }
    }

    FolderDialog {
        id: folderDialog
        property string key
        onAccepted: studio.setFolder(key, selectedFolder.toString())
    }

    contentItem: Item {
        // ---------------- navigation
        Column {
            id: nav
            x: 16; y: 16
            width: 190
            spacing: 4
            Repeater {
                model: [
                    { t: Tr.s.general, g: Theme.iGeneral }, { t: Tr.s.camera, g: Theme.iVideo },
                    { t: Tr.s.gestures, g: Theme.iHand }, { t: Tr.s.hotkeys, g: Theme.iKeyboard },
                    { t: Tr.s.about, g: Theme.iInfo }
                ]
                delegate: AbstractButton {
                    id: navBtn
                    required property var modelData
                    required property int index
                    width: nav.width; height: 40
                    hoverEnabled: true
                    focusPolicy: Qt.NoFocus
                    onClicked: dlg.page = index
                    background: Rectangle {
                        radius: 8
                        color: dlg.page === navBtn.index ? Theme.surface : navBtn.hovered ? Theme.surfaceHover : "transparent"
                    }
                    contentItem: Row {
                        spacing: 12; leftPadding: 12
                        Icon { glyph: navBtn.modelData.g; anchors.verticalCenter: parent.verticalCenter; color: dlg.page === navBtn.index ? Theme.accent : Theme.textDim }
                        Label2 { text: navBtn.modelData.t; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
        }
        Rectangle { x: nav.x + nav.width + 15; width: 1; height: parent.height; color: Theme.divider }
        IconButton {
            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
            glyph: Theme.iClose; iconColor: Theme.textDim; iconSize: 13
            onClicked: dlg.close()
            z: 2
        }

        ScrollView {
            id: pageScroll
            x: nav.x + nav.width + 32
            y: 16
            width: parent.width - x - 24
            height: parent.height - 32
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            Loader {
                width: pageScroll.availableWidth
                sourceComponent: [generalPage, cameraPage, gesturePage, hotkeyPage, aboutPage][dlg.page]
            }
        }
    }

    // ================================================================ General
    Component {
        id: generalPage
        Column {
            spacing: 6
            Heading { text: Tr.s.general }
            Caption { text: Tr.s.language }
            DropDown {
                width: 220
                model: [{ text: "Русский", value: "ru" }, { text: "English", value: "en" }]
                current: studio.prefs.lang
                onPicked: (v) => studio.setPref("lang", v)
            }
            Item { width: 1; height: 8 }
            Caption { text: Tr.s.screenshotDir }
            FolderRow { key: "screenshotDir"; width: parent.width - 30 }
            Caption { text: Tr.s.recordDir }
            FolderRow { key: "recordDir"; width: parent.width - 30 }
            Item { width: 1; height: 8 }
            Caption { text: Tr.s.recordFormat }
            Row {
                spacing: 8
                Repeater {
                    model: [
                        { v: "mkv", t: "MKV", h: Tr.s.mkvHint }, { v: "mp4", t: "MP4", h: Tr.s.mp4Hint },
                        { v: "avi", t: "AVI", h: Tr.s.aviHint }
                    ]
                    delegate: ChoiceCard {
                        required property var modelData
                        title: modelData.t; hint: modelData.h
                        sel: (studio.prefs.recordFormat || "mkv") === modelData.v
                        onClicked: studio.setPref("recordFormat", modelData.v)
                    }
                }
            }
            Caption { text: Tr.s.audioCodec }
            Row {
                spacing: 8
                readonly property bool avi: studio.prefs.recordFormat === "avi"
                Repeater {
                    model: [
                        { v: "aac", t: "AAC", h: Tr.s.aacHint }, { v: "opus", t: "Opus", h: Tr.s.opusHint },
                        { v: "flac", t: "FLAC", h: Tr.s.flacHint }
                    ]
                    delegate: ChoiceCard {
                        required property var modelData
                        // AVI can't hold Opus or FLAC: the recorder writes AAC / plain PCM there instead
                        title: parent.avi && modelData.v === "flac" ? "PCM" : modelData.t
                        hint: modelData.h
                        enabled: !(parent.avi && modelData.v === "opus")
                        sel: (studio.prefs.audioCodec || "aac") === modelData.v && enabled
                             || parent.avi && modelData.v === "aac" && studio.prefs.audioCodec === "opus"
                        onClicked: studio.setPref("audioCodec", modelData.v)
                    }
                }
            }
            Row {
                spacing: 16
                Column {
                    spacing: 6
                    Caption { text: Tr.s.recordSplit }
                    DropDown {
                        width: 200
                        model: [{ text: Tr.s.never, value: 0 }, { text: Tr.minutes(10), value: 10 },
                                { text: Tr.minutes(15), value: 15 }, { text: Tr.minutes(30), value: 30 },
                                { text: Tr.minutes(60), value: 60 }]
                        current: studio.prefs.recordSplitMin || 0
                        onPicked: (v) => studio.setPref("recordSplitMin", v)
                    }
                }
                Column {
                    spacing: 6
                    Caption { text: Tr.s.recordLimit }
                    DropDown {
                        width: 200
                        model: [{ text: Tr.s.never, value: 0 }, { text: Tr.minutes(5), value: 5 },
                                { text: Tr.minutes(10), value: 10 }, { text: Tr.minutes(15), value: 15 },
                                { text: Tr.minutes(30), value: 30 }, { text: Tr.minutes(60), value: 60 },
                                { text: Tr.minutes(120), value: 120 }]
                        current: studio.prefs.recordLimitMin || 0
                        onPicked: (v) => studio.setPref("recordLimitMin", v)
                    }
                }
            }
            Item { width: 1; height: 8 }
            Check {
                text: Tr.s.autostart
                checked: studio.autostart
                onToggled: { studio.setAutostart(checked); checked = Qt.binding(() => studio.autostart) }
            }
            Item { width: 1; height: 8 }
            Caption { text: Tr.s.closeAction }
            Row {
                spacing: 24
                Radio { text: Tr.s.toTray; checked: studio.prefs.closeAction === "tray"; onClicked: studio.setPref("closeAction", "tray") }
                Radio { text: Tr.s.exitApp; checked: studio.prefs.closeAction !== "tray"; onClicked: studio.setPref("closeAction", "exit") }
            }
            Item { width: 1; height: 8 }
            Caption { text: Tr.s.appearance }
            Row {
                spacing: 12
                Repeater {
                    model: [
                        { v: "dark", t: Tr.s.themeDark }, { v: "light", t: Tr.s.themeLight }, { v: "system", t: Tr.s.themeSystem }
                    ]
                    delegate: Column {
                        id: tc
                        required property var modelData
                        spacing: 6
                        readonly property bool sel: Theme.mode === modelData.v
                        Rectangle {
                            width: 120; height: 72; radius: 8
                            border.width: tc.sel ? 2 : 1
                            border.color: tc.sel ? Theme.accent : Theme.divider
                            color: tc.modelData.v === "light" ? "#eef0f3" : tc.modelData.v === "dark" ? "#1b1c1f" : Theme.surface
                            // one mini window, or a dark and a light one side by side for "system"
                            Row {
                                anchors.centerIn: parent
                                spacing: 6
                                Repeater {
                                    model: tc.modelData.v === "system" ? ["dark", "light"] : [tc.modelData.v]
                                    delegate: Rectangle {
                                        required property string modelData
                                        readonly property bool lite: modelData === "light"
                                        width: tc.modelData.v === "system" ? 48 : 100; height: 52; radius: 4
                                        color: lite ? "#eef0f3" : "#1b1c1f"
                                        border.color: tc.modelData.v === "system" ? Theme.divider : "transparent"
                                        Rectangle { x: 5; y: 5; width: parent.width * 0.62 - 5; height: parent.height - 10; radius: 2; color: lite ? "#dfe2e6" : "#0f1012" }
                                        Rectangle { x: parent.width * 0.62 + 3; y: 5; width: parent.width * 0.38 - 8; height: parent.height - 10; radius: 2; color: lite ? "#ffffff" : "#2a2c30" }
                                    }
                                }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: studio.setPref("theme", tc.modelData.v) }
                        }
                        Label2 { text: tc.modelData.t; color: tc.sel ? Theme.accent : Theme.textDim; font.pixelSize: Theme.fsSmall; anchors.horizontalCenter: parent.horizontalCenter }
                    }
                }
            }
            Item { width: 1; height: 16 }
        }
    }

    // ================================================================ Camera
    Component {
        id: cameraPage
        Column {
            spacing: 8
            Heading { text: Tr.s.trackingSettings }
            Caption { text: Tr.s.trackingSpeed }
            Row {
                spacing: 24
                Repeater {
                    model: [{ v: 0, t: Tr.s.quick }, { v: 1, t: Tr.s.ordinary }, { v: 2, t: Tr.s.slow }]
                    delegate: Radio {
                        required property var modelData
                        text: modelData.t
                        soon: studio.info.xu !== true
                        checked: studio.cam.trackSpeed === modelData.v
                        onClicked: studio.setValue("trackSpeed", modelData.v)
                    }
                }
            }
            Caption { text: Tr.s.shot }
            Row {
                spacing: 24
                Repeater {
                    model: [{ v: 1, t: Tr.s.shotHead }, { v: 2, t: Tr.s.shotHalf }, { v: 3, t: Tr.s.shotFull }]
                    delegate: Radio {
                        required property var modelData
                        text: modelData.t
                        soon: studio.info.xu !== true
                        checked: studio.cam.framing === modelData.v
                        onClicked: studio.setValue("framing", modelData.v)
                    }
                }
            }
            Check { text: Tr.s.smartComposition; flag: "aiZoom"; soon: !xuOk; width: parent.width - 30 }
            Check { text: Tr.s.autoTracking; flag: "autoTracking"; soon: !xuOk; width: parent.width - 30 }
            Check { text: Tr.s.touchTracking; flag: "tapTracking"; soon: !xuOk; width: parent.width - 30 }
            Item { width: 1; height: 6 }
            Heading { text: Tr.s.framing }
            Check { text: Tr.s.smartAdjust; flag: "smartAdjust"; soon: !xuOk; width: parent.width - 30 }
            Caption { text: Tr.s.smartAdjustHint; width: parent.width - 30; wrapMode: Text.WordWrap; elide: Text.ElideNone; height: implicitHeight + 4 }
            Caption { text: Tr.s.rollTune; visible: !!(studio.info.ranges || {}).roll }
            Row {
                // the camera takes -100..100; shown like the official app, -1..1 in steps of 0.1
                visible: !!(studio.info.ranges || {}).roll
                spacing: 12
                SlimSlider {
                    id: rollSl
                    width: 280
                    anchors.verticalCenter: parent.verticalCenter
                    from: -1; to: 1; stepSize: 0.1
                    onMoved: studio.setValue("roll", Math.round(value * 10) * 10)
                    Binding on value { value: (studio.cam.roll || 0) / 100; when: !rollSl.held; restoreMode: Binding.RestoreNone }
                }
                Label2 {
                    anchors.verticalCenter: parent.verticalCenter; width: 34
                    text: (Math.round(rollSl.value * 10) / 10).toFixed(1).replace("-0.0", "0.0")
                    color: Theme.textDim; font.features: { "tnum": 1 }
                }
                IconButton {
                    anchors.verticalCenter: parent.verticalCenter
                    size: 28; iconSize: 13; glyph: Theme.iReset; tip: Tr.s.reset
                    enabled: Math.round(rollSl.value * 10) !== 0
                    onClicked: studio.setValue("roll", 0)
                }
            }
            Item { width: 1; height: 6 }
            Heading { text: Tr.s.compat }
            Check { text: Tr.s.portraitMode; flag: "verticalMode"; soon: !xuOk; enabled: !soon && !studio.recording; width: parent.width - 30 }
            Caption { text: Tr.s.portraitHint }
            Check { text: Tr.s.lockVertical; flag: "lockVertical"; soon: !xuOk; width: parent.width - 30 }
            Item { width: 1; height: 6 }
            Heading { text: Tr.s.other }
            Check { text: Tr.s.flip; flag: "flip"; soon: !xuOk; width: parent.width - 30 }
            Item { width: 1; height: 6 }
            Heading { text: Tr.s.preview }
            Check {
                text: Tr.s.hwDecode; width: parent.width - 30
                checked: studio.prefs.hwDecode !== false
                onToggled: studio.setPref("hwDecode", checked)
            }
            Check {
                text: Tr.s.invertDrag; width: parent.width - 30
                checked: studio.prefs.invertDrag === true
                onToggled: studio.setPref("invertDrag", checked)
            }
            Item { width: 1; height: 16 }
        }
    }

    // ================================================================ Gestures
    Component {
        id: gesturePage
        Column {
            spacing: 12
            Heading { text: Tr.s.gestures }
            Check { text: Tr.s.gestureTracking; flag: "gestureTracking"; soon: !xuOk }
            Check { text: Tr.s.gestureWhiteboard; flag: "gestureWhiteboard"; soon: !xuOk }
            Check { text: Tr.s.gestureZoom; flag: "gestureZoom"; soon: !xuOk }
        }
    }

    // ================================================================ Hotkeys
    Component {
        id: hotkeyPage
        Column {
            spacing: 4
            Heading { text: Tr.s.hotkeys }
            Caption { text: Tr.s.hotkeysHint }
            Item {
                width: parent.width - 30; height: 22
                Label2 {
                    anchors.right: parent.right; width: 64; horizontalAlignment: Text.AlignHCenter
                    text: Tr.s.hkGlobal; color: Theme.textDim; font.pixelSize: 11
                }
            }
            Repeater {
                model: [
                    { a: "modeTracking", t: Tr.s.tracking }, { a: "modeWhiteboard", t: Tr.s.whiteboard },
                    { a: "modeOverhead", t: Tr.s.overhead }, { a: "modeDeskView", t: Tr.s.deskview },
                    { a: "gimbalUp", t: Tr.s.gimbalUp }, { a: "gimbalDown", t: Tr.s.gimbalDown },
                    { a: "gimbalLeft", t: Tr.s.gimbalLeft }, { a: "gimbalRight", t: Tr.s.gimbalRight },
                    { a: "gimbalReset", t: Tr.s.gimbalReset }, { a: "zoomIn", t: Tr.s.zoomIn },
                    { a: "zoomOut", t: Tr.s.zoomOut },
                    { a: "preset1", t: Tr.s.hkScene + " 1" }, { a: "preset2", t: Tr.s.hkScene + " 2" },
                    { a: "preset3", t: Tr.s.hkScene + " 3" }, { a: "preset4", t: Tr.s.hkScene + " 4" },
                    { a: "preset5", t: Tr.s.hkScene + " 5" }, { a: "preset6", t: Tr.s.hkScene + " 6" },
                    { a: "preset7", t: Tr.s.hkScene + " 7" }, { a: "preset8", t: Tr.s.hkScene + " 8" },
                    { a: "preset9", t: Tr.s.hkScene + " 9" }, { a: "preset10", t: Tr.s.hkScene + " 10" },
                    { a: "miniBar", t: Tr.s.miniPanel }, { a: "screenshot", t: Tr.s.hkScreenshot },
                    { a: "record", t: Tr.s.hkRecord }, { a: "pauseRecord", t: Tr.s.hkPause },
                    { a: "preview", t: Tr.s.hkPreview },
                    { a: "showWindow", t: Tr.s.hkShow }, { a: "pip", t: Tr.s.pip }
                ]
                delegate: Item {
                    required property var modelData
                    width: parent.width - 30; height: 40
                    Label2 { anchors.verticalCenter: parent.verticalCenter; text: modelData.t; width: parent.width - 300 }
                    Label2 {
                        visible: studio.hotkeyConflicts.indexOf(modelData.a) >= 0
                        anchors.right: hkf.left; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        text: Tr.s.taken; color: Theme.danger; font.pixelSize: 11
                    }
                    HotkeyField {
                        id: hkf
                        anchors.right: glob.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                        sequence: (studio.prefs.hotkeys || {})[modelData.a] || ""
                        conflict: studio.hotkeyConflicts.indexOf(modelData.a) >= 0
                        onChanged: (seq) => studio.setHotkey(modelData.a, seq)
                    }
                    Item {
                        id: glob
                        anchors.right: parent.right; width: 64; height: parent.height
                        Check {
                            anchors.centerIn: parent
                            checked: (studio.prefs.hotkeysGlobal || {})[modelData.a] === true
                            onToggled: studio.setHotkeyGlobal(modelData.a, checked)
                            Tip { text: Tr.s.hkGlobalTip; visible: parent.hovered }
                        }
                    }
                }
            }
            Item { width: 1; height: 8 }
            PillButton { text: Tr.s.resetHotkeys; onClicked: studio.resetHotkeys() }
            Item { width: 1; height: 16 }
        }
    }

    // ================================================================ About
    Component {
        id: aboutPage
        Column {
            spacing: 12
            Rectangle {
                width: parent.width - 30; height: 84; radius: 10; color: Theme.surface
                Row {
                    anchors.verticalCenter: parent.verticalCenter; x: 18; spacing: 14
                    Image { source: "image://appicon/64"; width: 48; height: 48; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        Label2 { text: "Link Studio"; font.pixelSize: 16 }
                        Label2 { text: Tr.s.version + " " + studio.info.appVersion; color: Theme.textDim; font.pixelSize: Theme.fsSmall }
                        Label2 {
                            visible: text !== ""
                            text: studio.updateStatus === "latest" ? Tr.s.updateLatest : studio.updateStatus === "failed" ? Tr.s.updateCheckFailed : ""
                            color: studio.updateStatus === "failed" ? Theme.danger : Theme.textDim
                            font.pixelSize: Theme.fsSmall
                        }
                    }
                }
                PillButton {
                    readonly property bool has: studio.updateVersion !== ""
                    visible: studio.canUpdate
                    anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                    primary: has
                    enabled: studio.updateState === "" && !(has && studio.recording)
                    text: studio.updateState === "checking" ? Tr.s.updateChecking
                        : studio.updateState === "downloading" ? Tr.s.updateDownloading.arg(Math.round(studio.updateProgress * 100))
                        : studio.updateState === "installing" ? Tr.s.updateInstalling
                        : !has ? Tr.s.updateCheckNow
                        : studio.recording ? Tr.s.updateAfterRec : Tr.s.updateTo.arg(studio.updateVersion)
                    onClicked: has ? studio.installUpdate() : studio.checkUpdate()
                }
            }
            Rectangle {
                visible: studio.updateVersion !== "" && studio.updateNotes !== ""
                width: parent.width - 30; height: notesCol.implicitHeight + 28; radius: 10; color: Theme.surface
                Column {
                    id: notesCol
                    x: 18; y: 14; width: parent.width - 36
                    spacing: 8
                    Label2 { text: Tr.s.whatsNew.arg(studio.updateVersion); font.pixelSize: 15 }
                    Label2 {
                        width: parent.width
                        text: studio.updateNotes
                        textFormat: Text.MarkdownText
                        wrapMode: Text.WordWrap; elide: Text.ElideNone
                        color: Theme.textDim
                        onLinkActivated: (link) => Qt.openUrlExternally(link)
                        HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
                    }
                }
            }
            Rectangle {
                width: parent.width - 30; height: 40; radius: 10; color: Theme.surface
                ToggleRow {
                    label: Tr.s.updateCheck
                    checked: studio.prefs.updateCheck !== false
                    onToggled: (on) => studio.setPref("updateCheck", on)
                }
            }
            Rectangle {
                width: parent.width - 30; height: devCol.implicitHeight + 28; radius: 10; color: Theme.surface
                Column {
                    id: devCol
                    x: 18; y: 14; width: parent.width - 36
                    spacing: 6
                    Label2 { text: studio.connected ? studio.info.name : Tr.s.disconnected; font.pixelSize: 15 }
                    Label2 { visible: studio.connected; text: Tr.s.model + ": " + (studio.info.model || ""); color: Theme.textDim; font.pixelSize: Theme.fsSmall }
                    Label2 { visible: studio.connected; text: Tr.s.serial + ": " + (studio.info.serial || "—"); color: Theme.textDim; font.pixelSize: Theme.fsSmall }
                    Label2 { visible: studio.connected && !!studio.info.firmware; text: Tr.s.firmware + ": " + studio.info.firmware; color: Theme.textDim; font.pixelSize: Theme.fsSmall }
                    Item { width: 1; height: 6 }
                    Rectangle { width: parent.width; height: 1; color: Theme.divider }
                    Item {
                        width: parent.width; height: 40
                        Label2 { anchors.verticalCenter: parent.verticalCenter; text: Tr.s.factoryReset; width: parent.width - resetBtn.width - 16 }
                        PillButton {
                            id: resetBtn
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            property bool armed: false
                            text: armed ? Tr.s.confirmReset : Tr.s.resetButton
                            danger: armed
                            enabled: xuOk && !studio.recording
                            onClicked: {
                                if (!armed) { armed = true; disarm.restart(); return }
                                armed = false
                                studio.factoryReset()
                            }
                            Timer { id: disarm; interval: 4000; onTriggered: resetBtn.armed = false }
                        }
                    }
                    Caption {
                        visible: resetBtn.armed
                        width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; height: implicitHeight + 4
                        text: Tr.s.factoryResetHint
                    }
                    Item {
                        width: parent.width; height: 40
                        Label2 { anchors.verticalCenter: parent.verticalCenter; text: Tr.s.copyReport }
                        PillButton {
                            id: copyBtn
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            text: copied ? Tr.s.copied : "JSON"
                            property bool copied: false
                            enabled: studio.connected
                            onClicked: studio.dumpXu()
                            Connections {
                                target: studio
                                function onXuDumped(d) {
                                    clip.text = JSON.stringify({ info: studio.info, cam: studio.cam, xu: d }, null, 1)
                                    clip.selectAll(); clip.copy()
                                    copyBtn.copied = true
                                }
                            }
                            TextEdit { id: clip; visible: false }
                        }
                    }
                }
            }
        }
    }

    component ChoiceCard: AbstractButton {
        id: cc
        property string title
        property string hint
        property bool sel: false
        width: 132; height: 50
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        opacity: enabled ? 1 : 0.4
        background: Rectangle {
            radius: 8
            color: cc.sel ? Theme.accentSoft : cc.hovered ? Theme.surfaceHover : Theme.surface
            border.color: cc.sel ? Theme.accent : "transparent"
        }
        contentItem: Column {
            topPadding: 7; leftPadding: 12
            Label2 { text: cc.title; color: cc.sel ? Theme.accent : Theme.text }
            Label2 { text: cc.hint; color: Theme.textDim; font.pixelSize: 11 }
        }
    }
}
