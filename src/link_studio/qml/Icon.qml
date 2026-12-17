import QtQuick

Text {
    property string glyph
    text: glyph
    font.family: Theme.iconFont
    font.pixelSize: 16
    color: Theme.text
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
}
