import QtQuick
import QtQuick.Controls.Basic

// Ratio | Resolution | Frame rate, like the original picker.
Popup {
    id: pop
    padding: 10
    width: 300
    background: Rectangle { color: Theme.popup; radius: 10; border.color: Theme.divider }

    property string ratio: studio.format.ratio
    property string res: studio.format.res
    onAboutToShow: { ratio = studio.format.ratio; res = studio.format.res }

    readonly property var ratios: {
        const out = []
        for (const f of studio.formats) if (out.indexOf(f.ratio) < 0) out.push(f.ratio)
        return out
    }
    readonly property var resolutions: studio.formats.filter(f => f.ratio === pop.ratio)
    readonly property var current: resolutions.find(f => f.res === pop.res) || resolutions[0]

    function choose(f, fps) {
        if (!f) return
        let want = fps || studio.format.fps
        if (f.fps.indexOf(want) < 0) want = f.fps.indexOf(30) >= 0 ? 30 : f.fps[f.fps.length - 1]
        studio.setFormat(f.w, f.h, want)
    }

    component Choice: AbstractButton {
        id: c
        property bool selected: false
        width: 84; height: 32
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        background: Rectangle {
            radius: 6
            color: c.selected ? Theme.accentSoft : c.hovered ? Theme.surfaceHover : "transparent"
        }
        contentItem: Label2 {
            text: c.text; horizontalAlignment: Text.AlignHCenter
            color: c.selected ? Theme.accent : Theme.text
        }
    }

    contentItem: Row {
        spacing: 6
        Column {
            spacing: 2
            Label2 { text: Tr.s.ratio; color: Theme.textDim; font.pixelSize: Theme.fsSmall; width: 84; horizontalAlignment: Text.AlignHCenter; height: 26 }
            Repeater {
                model: pop.ratios
                Choice {
                    required property string modelData
                    text: modelData
                    selected: pop.ratio === modelData
                    onClicked: {
                        pop.ratio = modelData
                        const list = studio.formats.filter(f => f.ratio === modelData)
                        const keep = list.find(f => f.res === pop.res) || list.find(f => f.res === "1080p") || list[0]
                        pop.res = keep.res
                        pop.choose(keep)
                    }
                }
            }
        }
        Rectangle { width: 1; height: parent.height; color: Theme.divider }
        Column {
            spacing: 2
            Label2 { text: Tr.s.resolution; color: Theme.textDim; font.pixelSize: Theme.fsSmall; width: 84; horizontalAlignment: Text.AlignHCenter; height: 26 }
            Repeater {
                model: pop.resolutions
                Choice {
                    required property var modelData
                    text: modelData.res
                    selected: pop.res === modelData.res && studio.format.ratio === pop.ratio
                    onClicked: { pop.res = modelData.res; pop.choose(modelData) }
                }
            }
        }
        Rectangle { width: 1; height: parent.height; color: Theme.divider }
        Column {
            spacing: 2
            Label2 { text: Tr.s.frame; color: Theme.textDim; font.pixelSize: Theme.fsSmall; width: 84; horizontalAlignment: Text.AlignHCenter; height: 26 }
            Repeater {
                model: [60, 50, 30, 25, 24]
                Choice {
                    required property int modelData
                    text: modelData
                    enabled: !!pop.current && pop.current.fps.indexOf(modelData) >= 0
                    opacity: enabled ? 1 : 0.35
                    selected: studio.format.fps === modelData && studio.format.res === pop.res && studio.format.ratio === pop.ratio
                    onClicked: pop.choose(pop.current, modelData)
                }
            }
        }
    }
}
