// The play queue, on the right of the library and of the player: the same list in both (Queue, ui/play_queue.py).
// Drag a video up or down to reorder it, out of the panel to take it off; cards from the library and video files from
// Explorer are dropped in where the line shows.
import QtQuick
import QtQuick.Controls

Rectangle {
    id: root
    property bool canPlay: false              // nothing plays: a Play button at the bottom
    property string emptyText: ""
    signal playAsked(int row)                 // -1: from the top
    signal hideAsked()

    readonly property bool hovered: hover.hovered
    readonly property bool busy: drag.active  // a video is in the hand
    signal moved()                            // the pointer moves over it (the player keeps its controls)
    readonly property int rowH: 64
    property int slot: -1                     // where something dragged in would land (-1: nothing over the panel)

    // something dragged from outside, at a point of this panel: shows where it would go. False: not over it
    function over(p) {
        var inside = p.x >= 0 && p.y >= 0 && p.x <= width && p.y <= height
        slot = inside ? Math.max(0, Math.min(Queue.count, Math.round((p.y - list.y + list.contentY - list.originY) / rowH))) : -1
        return inside
    }

    radius: 18
    color: Theme.graphite
    border.color: "#33FFFFFF"
    HoverHandler { id: hover; onPointChanged: if (hovered) root.moved() }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; onWheel: (w) => w.accepted = true }   // nothing falls through
    Rectangle { z: -1; anchors.fill: parent; anchors.margins: -2; anchors.topMargin: 8; anchors.bottomMargin: -8; radius: 20; color: "#66000000" }

    Item {
        id: head
        x: 18; y: 12; width: parent.width - 30; height: 40
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 1
            Text { text: "Queue"; color: Theme.text; font.pixelSize: 17; font.weight: Font.Bold; font.letterSpacing: -0.3 }
            Text { visible: text !== ""; text: Queue.summary; color: Theme.muted; font.pixelSize: 11 }
        }
        Row {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            spacing: 6
            GlassButton { visible: Queue.count > 0; small: true; label: "Clear"; tip: "Take everything off"; onClicked: Queue.clear() }
            GlassButton { small: true; glyph: "\u2715"; implicitWidth: 32; tip: "Hide the queue (nothing is taken off)"; onClicked: root.hideAsked() }
        }
    }

    Text {
        visible: Queue.count === 0 && root.slot < 0      // (the card in the hand says what to do then)
        anchors { left: parent.left; right: parent.right; margins: 28; verticalCenter: parent.verticalCenter }
        horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; lineHeight: 1.25
        text: root.emptyText
        color: Theme.muted; font.pixelSize: 13
    }

    // under the list: the rows let the mouse through to it, so one that scrolls out of sight cannot end the drag
    MouseArea {
        id: drag
        anchors.fill: list
        preventStealing: true
        cursorShape: active ? Qt.ClosedHandCursor : Queue.count > 0 ? Qt.OpenHandCursor : Qt.ArrowCursor
        property bool active: false
        property int row: -1
        property point from
        property real grabY: 0
        readonly property bool out: active && (ghost.x + ghost.width / 2 < 0 || ghost.x + ghost.width / 2 > root.width)
        function rowAt(y) { return Math.floor((y + list.contentY - list.originY) / root.rowH) }
        function rowY(i) { return list.y + list.originY - list.contentY + i * root.rowH }
        function follow() {
            if (out) return
            var to = Math.max(0, Math.min(Queue.count - 1, rowAt(mouseY)))
            if (to !== row) { Queue.move(row, to); row = to }
        }
        onPressed: (m) => { var i = rowAt(m.y); row = i < Queue.count ? i : -1; from = Qt.point(m.x, m.y); grabY = m.y - (rowY(i) - list.y) }
        onPositionChanged: (m) => {
            if (row < 0) return
            if (!active) {
                if (Math.abs(m.x - from.x) + Math.abs(m.y - from.y) < 6) return
                home.stop()
                ghost.take(row); active = true
            }
            ghost.x = list.x + m.x - from.x
            ghost.y = list.y + m.y - grabY
            follow()
        }
        function drop(keep) {
            if (!active) { row = -1; return }
            var gone = out && !keep, r = row
            active = false; row = -1
            if (gone) { ghost.gone(); Queue.remove(r) }
            else { ghost.landing = r; home.toY = rowY(r); home.restart() }
        }
        onReleased: drop(false)
        onCanceled: drop(true)
        // the video was taken off meanwhile (it started, or its folder locked)
        Connections { target: Queue; function onModelReset() { drag.end() } function onRowsRemoved() { drag.end() } }
        function end() { if (active) { active = false; row = -1; ghost.gone() } }
        // near the top or bottom edge the list moves along
        Timer { interval: 16; repeat: true
            readonly property real push: drag.mouseY < 36 ? drag.mouseY - 36 : drag.mouseY > list.height - 36 ? drag.mouseY - list.height + 36 : 0
            running: drag.active && !drag.out && push !== 0
            onTriggered: { list.contentY = Math.max(list.originY, Math.min(list.originY + Math.max(0, list.contentHeight - list.height), list.contentY + Math.max(-14, Math.min(14, push * 0.3)))); drag.follow() } }
    }
    ListView {
        id: list
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: foot.top; leftMargin: 10; rightMargin: 10; topMargin: 8; bottomMargin: 8 }
        clip: true
        interactive: false                    // a drag moves a video; the wheel and the bar scroll
        model: Queue
        SmoothWheel { view: list; step: 128 }
        ScrollBar.vertical: ScrollBar { policy: list.contentHeight > list.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 200 * Theme.motion } }
        displaced: Transition {
            NumberAnimation { property: "y"; duration: 200 * Theme.motion; easing.type: Easing.OutCubic }
            NumberAnimation { property: "opacity"; to: 1; duration: 120 * Theme.motion } }     // an entrance cut short
        delegate: Item {
            id: row
            required property int index
            required property string title
            required property string meta
            required property string thumb
            width: list.width; height: root.rowH
            QueueRow {
                anchors.fill: parent; anchors.bottomMargin: 4
                opacity: (drag.active && drag.row === row.index) || ghost.landing === row.index ? 0 : 1
                title: row.title; meta: row.index === 0 ? ["Up next", row.meta].filter(Boolean).join(" \u00B7 ") : row.meta; thumb: row.thumb
                lit: rowHover.hovered && !drag.active
                HoverHandler { id: rowHover }
                onPlayAsked: root.playAsked(row.index)
                onRemoveAsked: Queue.remove(row.index)
            }
        }
    }
    Rectangle {                               // where a card or file dropped now would go
        visible: root.slot >= 0 && Queue.count > 0
        x: list.x + 4; width: list.width - 8; height: 3; radius: 1.5; color: Theme.blue
        y: Math.max(list.y, Math.min(list.y + list.height - 3, drag.rowY(Math.max(0, root.slot)) - 3))
        Behavior on y { NumberAnimation { duration: 120 * Theme.motion; easing.type: Easing.OutCubic } }
    }
    Rectangle { visible: root.slot >= 0; anchors.fill: parent; radius: root.radius; color: "transparent"; border.color: Theme.blue; border.width: 2 }

    DropArea {                                // video files from Explorer
        anchors.fill: parent
        keys: ["text/uri-list"]
        onPositionChanged: (d) => root.over(Qt.point(d.x, d.y))
        onExited: root.slot = -1
        onDropped: (d) => { var at = root.slot; root.slot = -1; if (d.hasUrls) { Backend.queueFiles(d.urls, at); d.acceptProposedAction() } }
    }

    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: root.canPlay && Queue.count > 0 ? 66 : 6
        Behavior on height { NumberAnimation { duration: 200 * Theme.motion; easing.type: Easing.OutCubic } }
        clip: true
        GlassButton { x: 14; y: 8; width: parent.width - 28; implicitHeight: 44; primary: true; glyph: "\u25B6"; label: "Play"; onClicked: root.playAsked(-1) }
    }

    // the video in your hand; it leaves the panel with the pointer
    QueueRow {
        id: ghost
        z: 10
        visible: drag.active || home.running
        width: list.width; height: root.rowH - 4
        lifted: true
        leaving: drag.out
        scale: drag.active ? 1.03 : 1
        Behavior on scale { NumberAnimation { duration: 140 * Theme.motion; easing.type: Easing.OutCubic } }
        property int landing: -1
        function take(i) {
            var it = list.itemAtIndex(i)
            title = it ? it.title : ""; meta = it ? it.meta : ""; thumb = it ? it.thumb : ""
            landing = -1
        }
        function gone() { landing = -1 }
        ParallelAnimation {
            id: home
            property real toY: 0
            NumberAnimation { target: ghost; property: "x"; to: list.x; duration: 220 * Theme.motion; easing.type: Easing.OutCubic }
            NumberAnimation { target: ghost; property: "y"; to: home.toY; duration: 220 * Theme.motion; easing.type: Easing.OutCubic }
            onStopped: ghost.landing = -1
        }
    }
}
