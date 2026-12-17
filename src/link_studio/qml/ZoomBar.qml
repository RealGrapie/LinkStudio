import QtQuick

// Vertical pill: zoom in, factor, zoom out. Hold to repeat.
Rectangle {
    id: zb
    property bool horizontal: false
    readonly property real factor: (studio.cam.zoom || 100) / 100
    readonly property var range: (studio.info.ranges || {}).zoom || ({ min: 100, max: 400 })
    width: horizontal ? 120 : 40
    height: horizontal ? 32 : 128
    radius: horizontal ? 8 : 20
    color: Theme.surface
    opacity: enabled ? 1 : 0.4

    Grid {
        anchors.centerIn: parent
        columns: zb.horizontal ? 3 : 1
        rows: zb.horizontal ? 1 : 3
        spacing: zb.horizontal ? 0 : 6
        horizontalItemAlignment: Grid.AlignHCenter
        verticalItemAlignment: Grid.AlignVCenter
        IconButton {
            glyph: Theme.iZoomIn; round: true; size: 30; iconSize: 15
            enabled: (studio.cam.zoom || 100) < zb.range.max
            autoRepeat: true; autoRepeatDelay: 350; autoRepeatInterval: 90
            onClicked: studio.zoomBy(1)
        }
        Label2 {
            width: 40; horizontalAlignment: Text.AlignHCenter
            text: zb.factor.toFixed(1) + "x"; font.pixelSize: Theme.fsSmall; color: Theme.textDim
        }
        IconButton {
            glyph: Theme.iZoomOut; round: true; size: 30; iconSize: 15
            enabled: (studio.cam.zoom || 100) > zb.range.min
            autoRepeat: true; autoRepeatDelay: 350; autoRepeatInterval: 90
            onClicked: studio.zoomBy(-1)
        }
    }
}
