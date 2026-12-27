// One video of the queue: thumbnail (Play on hover), title, length, and a cross to take it off.
import QtQuick

Rectangle {
    id: root
    property string title: ""
    property string meta: ""
    property string thumb: ""
    property bool lit: false
    property bool lifted: false            // in the hand
    property bool leaving: false           // let go here and it is off the queue
    signal playAsked()
    signal removeAsked()

    radius: 12
    color: lifted ? Theme.slate : lit ? Qt.rgba(1, 1, 1, 0.09) : "transparent"
    border.color: leaving ? Theme.red : lifted ? "#40FFFFFF" : "transparent"
    Rectangle { visible: root.lifted; z: -1; anchors.fill: parent; anchors.topMargin: 8; anchors.bottomMargin: -8; radius: 14; color: "#80000000" }

    Rectangle {
        id: pic
        x: 6; anchors.verticalCenter: parent.verticalCenter
        width: 85; height: 48; radius: 7; color: "#1FFFFFFF"; clip: true
        Image { anchors.fill: parent; source: root.thumb; asynchronous: true; fillMode: Image.PreserveAspectCrop; sourceSize.width: 170 }
        HudIcon { visible: root.thumb === ""; anchors.centerIn: parent; kind: "queue"; color: Theme.faint }
        Rectangle { anchors.fill: parent; color: "#99000000"; visible: opacity > 0; opacity: root.lit ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 120 * Theme.motion } }
            Text { anchors.centerIn: parent; anchors.horizontalCenterOffset: 1; text: "\u25B6"; color: "#FFFFFF"; font.pixelSize: 16 }
            MouseArea { id: playArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.playAsked() }
            Tip { visible: playArea.containsMouse; text: "Play this one now" } }
    }
    Column {
        anchors { left: pic.right; leftMargin: 10; right: parent.right; rightMargin: root.lit ? 36 : 8; verticalCenter: parent.verticalCenter }
        spacing: 3
        Text { width: parent.width; text: root.title; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight
            maximumLineCount: 2; wrapMode: Text.Wrap }
        Text { visible: text !== ""; width: parent.width; text: root.leaving ? "Let go to take it off" : root.meta; color: root.leaving ? Theme.red : Theme.faint; font.pixelSize: 11; elide: Text.ElideRight }
    }
    Rectangle {
        visible: root.lit
        anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
        width: 26; height: 26; radius: 13; color: offArea.containsMouse ? Qt.rgba(1, 1, 1, 0.2) : "transparent"
        Text { anchors.centerIn: parent; text: "\u2715"; color: Theme.text; font.pixelSize: 12 }
        MouseArea { id: offArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.removeAsked() }
        Tip { visible: offArea.containsMouse; text: "Take it off the queue" }
    }
}
