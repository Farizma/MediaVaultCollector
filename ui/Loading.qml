// A turning circle with what is being waited for beside it.
//   Loading { visible: searching; text: "Searching TMDB\u2026" }
import QtQuick

Row {
    id: root
    property string text: ""
    property color color: Theme.faint
    property int size: 14
    spacing: 9
    Spinner { size: root.size; color: Theme.blue; running: root.visible; anchors.verticalCenter: parent.verticalCenter }
    Text { visible: text !== ""; text: root.text; color: root.color; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
}
