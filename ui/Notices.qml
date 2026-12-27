// Notifications: cards that come in from the edge of the corner chosen in Settings > Appearance, newest nearest to it, and leave by themselves (longer texts stay longer; a
// pointer on one keeps it). say(text) for what happened, ask(text) for something that can be undone.
import QtQuick

Item {
    id: root
    signal undo()
    width: 380
    height: list.contentHeight
    ListModel { id: notes }
    property int nextId: 0
    readonly property bool atTop: Theme.noticeCorner[0] === "t"
    readonly property bool atLeft: Theme.noticeCorner[1] === "l"

    function kind(text) {
        if (/^(could not|no |none |not |nobody|that |stop |sign in|install )|could not|stopped|failed|cannot|skipped/i.test(text)) return "warn"
        return /(\u2026|background)$/.test(text) ? "info" : "done"
    }
    function add(text, undoable) {
        for (var i = notes.count - 1; i >= 0; i--)          // said again, or an older Undo that no longer applies
            if (notes.get(i).message === text || (undoable && notes.get(i).undoable)) notes.remove(i)
        notes.insert(0, { nid: nextId++, message: text, undoable: undoable, look: kind(text) })
        while (notes.count > 4) notes.remove(notes.count - 1)
    }
    function say(text) { if (text) add(text, false) }
    function ask(text) { add(text, true) }
    function drop(id) { for (var i = 0; i < notes.count; i++) if (notes.get(i).nid === id) { notes.remove(i); return } }

    ListView {
        id: list
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: contentHeight
        interactive: false
        verticalLayoutDirection: root.atTop ? ListView.TopToBottom : ListView.BottomToTop
        spacing: 10
        model: notes
        add: Transition {
            id: coming
            ParallelAnimation {
                NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 * Theme.motion; easing.type: Easing.OutCubic }
                NumberAnimation { property: "y"; from: coming.ViewTransition.destination.y + (root.atTop ? -70 : 70); duration: 380 * Theme.motion; easing.type: Easing.OutBack; easing.overshoot: 0.9 }
            }
        }
        remove: Transition {
            ParallelAnimation {
                NumberAnimation { property: "opacity"; to: 0; duration: 160 * Theme.motion; easing.type: Easing.InCubic }
                NumberAnimation { property: "x"; to: root.atLeft ? -60 : 60; duration: 180 * Theme.motion; easing.type: Easing.InCubic }
            }
        }
        displaced: Transition {
            ParallelAnimation {                                  // a card pushed on while still dropping in ends up whole
                NumberAnimation { property: "y"; duration: 260 * Theme.motion; easing.type: Easing.OutCubic }
                NumberAnimation { property: "opacity"; to: 1; duration: 120 * Theme.motion }
            }
        }
        delegate: Rectangle {
            id: note
            required property int nid
            required property string message
            required property bool undoable
            required property string look
            readonly property color tone: look === "warn" ? Theme.amber : look === "info" ? Theme.blue : Theme.green
            width: list.width
            height: Math.max(62, words.implicitHeight + 32)
            radius: 16
            color: Theme.slate
            border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.55); border.width: 1.5
            Rectangle { z: -1; anchors.fill: parent; anchors.topMargin: 8; anchors.margins: -3; radius: 19; color: "#80000000" }     // shadow
            Rectangle {
                id: badge
                x: 16; anchors.verticalCenter: parent.verticalCenter
                width: 30; height: 30; radius: 15
                color: Qt.rgba(note.tone.r, note.tone.g, note.tone.b, 0.18)
                Text { anchors.centerIn: parent; text: note.look === "warn" ? "!" : note.look === "info" ? "i" : "\u2713"
                    color: note.tone; font.pixelSize: 16; font.weight: Font.ExtraBold }
            }
            Text {
                id: words
                anchors { left: badge.right; leftMargin: 14; right: undoBtn.visible ? undoBtn.left : shut.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                text: note.message; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight
                color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; lineHeight: 1.1
            }
            HoverHandler { id: over }
            Rectangle {
                id: undoBtn
                visible: note.undoable
                anchors { right: shut.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                width: undoText.implicitWidth + 24; height: 32; radius: 10
                color: undoArea.containsMouse ? Theme.text : Qt.rgba(1, 1, 1, 0.14)
                Text { id: undoText; anchors.centerIn: parent; text: "Undo"; font.pixelSize: 13; font.weight: Font.Bold
                    color: undoArea.containsMouse ? Theme.black : Theme.text }
                MouseArea { id: undoArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: { root.undo(); root.drop(note.nid) } }
            }
            Rectangle {
                id: shut
                anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                width: 26; height: 26; radius: 13
                color: shutArea.containsMouse ? Theme.fillHover : "transparent"
                Text { anchors.centerIn: parent; text: "\u2715"; color: Theme.muted; font.pixelSize: 11 }
                MouseArea { id: shutArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.drop(note.nid) }
            }
            Timer { running: !over.hovered; interval: note.undoable ? 8000 : Math.min(9000, 4000 + note.message.length * 35); onTriggered: root.drop(note.nid) }
        }
    }
}
