import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: panel
    color: Theme.panel
    signal openSettings()
    signal openMini()
    signal openPip()

    readonly property var cam: studio.cam
    readonly property var ranges: studio.info.ranges || ({})
    function pct(key) {
        const r = ranges[key]
        if (!r || cam[key] === undefined) return 0
        return Math.round((cam[key] - r.min) * 100 / Math.max(1, r.max - r.min))
    }
    readonly property bool xu: studio.info.xu === true
    readonly property var isoStops: [100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6400]
    readonly property var shutterStops: [15, 25, 30, 50, 60, 100, 125, 250, 500, 1000, 2000, 4000, 8000]
    function nearest(list, v) {
        let best = 0
        for (let i = 1; i < list.length; i++)
            if (Math.abs(Math.log(list[i] / v)) < Math.abs(Math.log(list[best] / v))) best = i
        return best
    }
    function fromPct(key, p) {
        const r = ranges[key]
        return r ? r.min + p * (r.max - r.min) / 100 : p
    }

    // ---------------- header: device card
    Item {
        id: header
        width: parent.width
        height: 120
        Rectangle {
            id: devIcon
            x: 20; y: 20
            width: 48; height: 48; radius: 12
            color: Theme.surface
            Icon { anchors.centerIn: parent; glyph: Theme.iVideo; font.pixelSize: 22; color: studio.connected ? Theme.text : Theme.textFaint }
            Rectangle {
                width: 10; height: 10; radius: 5
                anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: -2
                color: studio.connected ? Theme.accent : Theme.textFaint
                border.width: 2; border.color: Theme.panel
            }
        }
        Column {
            anchors.left: devIcon.right; anchors.leftMargin: 12
            anchors.right: parent.right; anchors.rightMargin: 16
            anchors.verticalCenter: devIcon.verticalCenter
            spacing: 3
            Label2 { width: parent.width; text: studio.connected ? (studio.info.name || "Insta360 Link") : "Insta360 Link"; font.pixelSize: 14 }
            Label2 {
                width: parent.width
                color: Theme.textDim; font.pixelSize: Theme.fsSmall
                text: !studio.connected ? Tr.s.disconnected
                    : studio.streamState === "live" ? studio.streamInfo.codec.toUpperCase() + " · " + studio.streamInfo.width + "×" + studio.streamInfo.height
                    : (studio.info.model || "")
            }
        }
        Row {
            id: headerButtons
            x: 14; anchors.top: devIcon.bottom; anchors.topMargin: 8
            spacing: 2
            IconButton {
                id: remoteBtn
                glyph: Theme.iPhone; tip: Tr.s.remote
                iconColor: studio.remoteOn ? Theme.accent : Theme.textDim
                onClicked: remotePop.opened ? remotePop.close() : remotePop.open()
                RemotePopup { id: remotePop; y: parent.height + 6; x: 0 }
            }
            IconButton { glyph: Theme.iPip; tip: Tr.s.pip; iconColor: Theme.textDim; onClicked: panel.openPip() }
            IconButton { glyph: Theme.iMini; tip: Tr.s.miniPanel; iconColor: Theme.textDim; onClicked: panel.openMini() }
            IconButton { glyph: Theme.iSettings; tip: Tr.s.settings; iconColor: Theme.textDim; onClicked: panel.openSettings() }
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.divider }
    }

    ScrollView {
        id: scroll
        anchors.top: header.bottom; anchors.bottom: parent.bottom
        width: parent.width
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        Column {
            width: scroll.availableWidth

            // ---------------- scene presets
            Section {
                id: presetSec
                title: Tr.s.presets
                open: studio.presets.length > 0
                extraGlyph: Theme.iAdd
                extraTip: Tr.s.presetsHint
                onExtraClicked: { studio.addPreset(Tr.s.presetName.arg(studio.presets.length + 1)); open = true }
                enabled: studio.connected

                Label2 {
                    visible: studio.presets.length === 0
                    x: 20; height: 34; color: Theme.textFaint; font.pixelSize: Theme.fsSmall
                    text: Tr.s.noPresets
                }
                Repeater {
                    model: studio.presets
                    delegate: Item {
                        id: pr
                        required property var modelData
                        required property int index
                        width: presetSec.width; height: 38
                        property bool editing: false
                        Rectangle {
                            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                            radius: 8
                            color: prMa.containsMouse ? Theme.surfaceHover : "transparent"
                        }
                        MouseArea {
                            id: prMa
                            anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: studio.applyPreset(pr.index)
                            onDoubleClicked: pr.editing = true
                        }
                        Rectangle {
                            x: 22; anchors.verticalCenter: parent.verticalCenter
                            width: 22; height: 22; radius: 6; color: Theme.surface
                            Label2 { anchors.centerIn: parent; text: pr.index + 1; font.pixelSize: 11; color: Theme.textDim }
                        }
                        Label2 {
                            visible: !pr.editing
                            x: 54; anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 54 - 80
                            text: pr.modelData.name
                        }
                        TextField {
                            visible: pr.editing
                            x: 50; anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 50 - 80; height: 28
                            text: pr.modelData.name
                            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fs
                            selectByMouse: true
                            background: Rectangle { radius: 6; color: Theme.surface; border.color: Theme.accent }
                            onVisibleChanged: if (visible) { text = pr.modelData.name; forceActiveFocus(); selectAll() }
                            onAccepted: { studio.renamePreset(pr.index, text); pr.editing = false }
                            onActiveFocusChanged: if (!activeFocus && pr.editing) { studio.renamePreset(pr.index, text); pr.editing = false }
                            Keys.onEscapePressed: pr.editing = false
                        }
                        Row {
                            anchors.right: parent.right; anchors.rightMargin: 16
                            anchors.verticalCenter: parent.verticalCenter
                            visible: prMa.containsMouse || hovered1.hovered || hovered2.hovered || hovered3.hovered
                            IconButton { id: hovered1; glyph: Theme.iEdit; size: 26; iconSize: 12; iconColor: Theme.textDim; tip: Tr.s.presetRename; onClicked: pr.editing = true }
                            IconButton { id: hovered2; glyph: Theme.iSync; size: 26; iconSize: 12; iconColor: Theme.textDim; tip: Tr.s.presetUpdate; onClicked: studio.updatePreset(pr.index) }
                            IconButton { id: hovered3; glyph: Theme.iDelete; size: 26; iconSize: 12; iconColor: Theme.textDim; tip: Tr.s.presetDelete; onClicked: studio.removePreset(pr.index) }
                        }
                    }
                }
                Item { width: 1; height: 8 }
            }

            // ---------------- view: joystick + zoom
            Section {
                title: Tr.s.view
                open: studio.prefs.viewOpen !== false
                onToggled: (o) => studio.setPref("viewOpen", o)
                showReset: true
                onResetClicked: studio.resetView()
                enabled: studio.connected

                Item {
                    width: parent.width; height: 160
                    Joystick { x: (parent.width - 40 - 24 - width) / 2; y: 8 }
                    ZoomBar { anchors.right: parent.right; anchors.rightMargin: 28; y: 8 }
                }
                Label2 {
                    width: parent.width; horizontalAlignment: Text.AlignHCenter
                    height: 26; color: Theme.textFaint; font.pixelSize: 11
                    font.features: { "tnum": 1 }
                    text: "Pan " + (panel.cam.pan || 0).toFixed(1) + "°   Tilt " + (panel.cam.tilt || 0).toFixed(1) + "°"
                }
                Item { width: 1; height: 6 }
            }

            // ---------------- image
            Section {
                title: Tr.s.image
                open: studio.prefs.imageOpen === true
                onToggled: (o) => studio.setPref("imageOpen", o)
                showReset: true
                onResetClicked: studio.resetImage()
                enabled: studio.connected

                ToggleRow {
                    label: Tr.s.hdr
                    hint: Tr.s.hdrHint
                    soon: studio.connected && !panel.xu
                    checked: panel.cam.hdr === true
                    onToggled: (on) => studio.setFlag("hdr", on)
                }
                ToggleRow {
                    label: Tr.s.whiteBalance
                    checked: panel.cam.whitebalanceAuto === true
                    onToggled: (on) => studio.setAuto("whitebalance", on)
                }
                SliderRow {
                    visible: panel.cam.whitebalanceAuto === false
                    label: Tr.s.temperature
                    from: (panel.ranges.whitebalance || {}).min || 2000
                    to: (panel.ranges.whitebalance || {}).max || 10000
                    stepSize: 50
                    value: panel.cam.whitebalance || 5000
                    valueText: Math.round(value) + " K"
                    onMoved: (v) => studio.setValue("whitebalance", v)
                }
                ToggleRow {
                    label: Tr.s.exposure
                    soon: studio.connected && !panel.xu
                    checked: panel.cam.aeAuto !== false
                    onToggled: (on) => studio.setValue("aeAuto", on ? 1 : 0)
                }
                SliderRow {
                    visible: panel.xu && panel.cam.aeAuto !== false
                    label: Tr.s.ev
                    from: -9; to: 9; stepSize: 1
                    value: panel.cam.ev || 0
                    valueText: (value > 0 ? "+" : value < 0 ? "−" : "") + (Math.abs(value) / 3).toFixed(1) + " EV"
                    onMoved: (v) => studio.setValue("ev", v)
                }
                SliderRow {
                    visible: panel.xu && panel.cam.aeAuto === false
                    label: Tr.s.iso
                    from: 0; to: panel.isoStops.length - 1; stepSize: 1
                    value: panel.nearest(panel.isoStops, panel.cam.iso || 400)
                    valueText: panel.isoStops[Math.round(value)]
                    onMoved: (v) => studio.setValue("iso", panel.isoStops[Math.round(v)])
                }
                SliderRow {
                    visible: panel.xu && panel.cam.aeAuto === false
                    label: Tr.s.shutter
                    from: 0; to: panel.shutterStops.length - 1; stepSize: 1
                    value: panel.nearest(panel.shutterStops, panel.cam.shutter || 30)
                    valueText: "1/" + panel.shutterStops[Math.round(value)]
                    onMoved: (v) => studio.setValue("shutter", panel.shutterStops[Math.round(v)])
                }
                ExposureCurve {
                    visible: panel.xu && panel.cam.aeAuto === false
                    id: curveEd
                    // not a plain binding: the editor assigns points itself, which would end it
                    Binding on points { value: studio.prefs.curve || [[0, 0], [1, 1]]; when: !curveEd.dragging; restoreMode: Binding.RestoreNone }
                    onEdited: (pts) => studio.setCurve(pts)
                }
                ToggleRow {
                    label: Tr.s.autoFocus
                    checked: panel.cam.focusAuto === true
                    onToggled: (on) => studio.setAuto("focus", on)
                }
                SliderRow {
                    visible: panel.cam.focusAuto === false
                    label: Tr.s.focus
                    from: (panel.ranges.focus || {}).min || 0
                    to: (panel.ranges.focus || {}).max || 100
                    value: panel.cam.focus || 0
                    onMoved: (v) => studio.setValue("focus", v)
                }
                Repeater {
                    model: [
                        { key: "brightness", label: Tr.s.brightness },
                        { key: "contrast", label: Tr.s.contrast },
                        { key: "saturation", label: Tr.s.saturation },
                        { key: "sharpness", label: Tr.s.sharpness }
                    ]
                    delegate: SliderRow {
                        required property var modelData
                        label: modelData.label
                        visible: panel.ranges[modelData.key] !== undefined
                        value: panel.pct(modelData.key)
                        valueText: Math.round(value) + "%"
                        onMoved: (v) => studio.setValue(modelData.key, panel.fromPct(modelData.key, v))
                    }
                }
                Item {
                    width: parent.width; height: 44
                    visible: panel.ranges.powerline !== undefined
                    Label2 { x: 20; anchors.verticalCenter: parent.verticalCenter; text: Tr.s.antiFlicker }
                    DropDown {
                        anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
                        width: 110
                        model: [
                            { text: Tr.s.flickerAuto, value: 3 }, { text: Tr.s.flicker50, value: 1 },
                            { text: Tr.s.flicker60, value: 2 }, { text: Tr.s.flickerOff, value: 0 }
                        ]
                        current: panel.cam.powerline
                        onPicked: (v) => studio.setValue("powerline", v)
                    }
                }
                ToggleRow {
                    label: Tr.s.startup
                    checked: studio.prefs.startupImage === true
                    onToggled: (on) => studio.setStartupImage(on)
                }
                Item { width: 1; height: 8 }
            }
        }
    }
}
