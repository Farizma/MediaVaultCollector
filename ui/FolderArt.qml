// Make a folder card's picture: slices of the folder's thumbnails (chosen below the preview), each dragged on its
// own, put in another order with the controls under it, and the name on a slanted tag bottom right. The preview uses utils/folder_art.py's geometry (1280 x 720).
//   FolderArt { id: a }     a.load(rel, name, [{path, url, iw, ih}], {})   (every thumbnail; some are picked at random,
//   or a picture made before as it was: {slices: [{path, fx, fy}, or {} for one that is gone]})
import QtQuick
import QtQuick.Controls

Sheet {
    id: art
    title: editing ? "Cover generator \u00B7 Edit cover" : "Cover generator"
    sub: (gone === 0 ? "" : gone === 1 ? "One thumbnail is no longer there, so another took its place. " : gone + " thumbnails are no longer there, so others took their place. ")
        + "Click a slice, then a thumbnail below to put it there. Drag a slice to choose the part that shows."
    property bool loading: false                // its thumbnails are being looked up: `read` of `all` (0: not known yet)
    property int read: 0
    property int all: 0
    property string cancelled: ""               // closed while loading: what arrives for it later does not open it again
    onClosed: if (loading) { cancelled = rel; loading = false }
    function wait(folder, edit, done, total) {
        if (!isOpen || rel !== folder || !loading) {
            if (cancelled === folder && total > 0) return
            cancelled = ""
            rel = folder; editing = edit; gone = 0; thumbs = []; picks.clear(); field.text = folder; loading = true
            open()
        }
        read = done; all = total
    }
    property bool editing: false                // a picture made here before, opened as it was
    property int gone: 0                        // its slices whose thumbnail is no longer there
    maxWidth: 720
    maxHeight: 840
    hugs: true
    property string rel: ""
    property var thumbs: []
    readonly property int most: Math.min(6, thumbs.length)
    property int wanted: 4                      // how many slices
    property int current: 0                     // the slice a clicked thumbnail goes into
    property int edits: 0                       // bumped on every change of picks, so the numbers below follow
    ListModel { id: picks }                     // {path, url, iw, ih, fx, fy}, left to right
    function load(folder, name, list, was) {
        if (cancelled === folder) { cancelled = ""; return }
        if (!loading || rel !== folder) return
        loading = false
        if (list.length === 0) { close(); return }
        rel = folder; field.text = name; thumbs = list; gone = 0; wanted = 4
        editing = (was.slices || []).length > 0
        shuffle()
        if (editing) restore(was.slices)
        if (!isOpen) open()
    }
    function restore(slices) {
        var used = slices.map(function(s) { return s.path || "" })
        var spare = thumbs.filter(function(t) { return used.indexOf(t.path) < 0 })
        wanted = slices.length
        picks.clear()
        for (var i = 0; i < slices.length; i++) {
            var s = slices[i], t = thumbs.filter(function(x) { return x.path === s.path })[0]
            if (t) picks.append({ path: t.path, url: t.url, iw: t.iw, ih: t.ih, fx: s.fx, fy: s.fy })
            else { gone++; if (spare.length) picks.append(entry(spare.shift())) }
        }
        edits++
    }
    function entry(t) { return { path: t.path, url: t.url, iw: t.iw, ih: t.ih, fx: 0.5, fy: 0.5 } }
    function shuffle() {
        var pool = thumbs.slice()
        picks.clear()
        while (pool.length && picks.count < wanted) picks.append(entry(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]))
        current = 0
        edits++
    }
    function sliceOf(path) {
        for (var i = 0; i < picks.count; i++) if (picks.get(i).path === path) return i
        return -1
    }
    // one slice more (a thumbnail not used yet) or less (the last one)
    function setCount(n) {
        wanted = Math.max(1, Math.min(most, n))
        while (picks.count > wanted) picks.remove(picks.count - 1)
        var spare = thumbs.filter(function(t) { return sliceOf(t.path) < 0 })
        while (picks.count < wanted && spare.length) picks.append(entry(spare.splice(Math.floor(Math.random() * spare.length), 1)[0]))
        current = Math.min(current, picks.count - 1)
        edits++
    }
    // a slice to another place; the ones between make room
    function shift(from, to) {
        if (to < 0 || to >= picks.count || to === from) return
        picks.move(from, to, 1)
        current = to
        edits++
    }
    // put a thumbnail in the selected slice; one already showing elsewhere swaps places
    function choose(t) {
        var other = sliceOf(t.path)
        if (other === current) return
        if (other >= 0) {
            var lo = Math.min(other, current), hi = Math.max(other, current)
            picks.move(hi, lo, 1); picks.move(lo + 1, hi, 1)
        }
        else picks.set(current, entry(t))
        edits++
    }
    function save() {
        var out = []
        for (var i = 0; i < picks.count; i++) { var p = picks.get(i); out.push({ path: p.path, fx: p.fx, fy: p.fy }) }
        Backend.saveFolderArt(rel, field.text, JSON.stringify(out))
        close()
    }

    Column {                                   // while the thumbnails are looked up
        visible: art.loading
        width: parent.width
        topPadding: 46; bottomPadding: 56
        spacing: 16
        Spinner { running: art.loading; size: 34; color: Theme.blue; anchors.horizontalCenter: parent.horizontalCenter }
        Text { anchors.horizontalCenter: parent.horizontalCenter; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold
            text: art.all === 0 ? "Looking for thumbnails\u2026" : art.read < art.all ? "Loading thumbnails\u2026 " + art.read + " of " + art.all
                                : art.editing ? "Opening the cover as you made it\u2026" : "Almost there\u2026" }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 300; height: 5; radius: 2.5; color: Theme.fill
            opacity: art.all > 0 ? 1 : 0
            Rectangle { height: parent.height; radius: parent.radius; color: Theme.blue; width: parent.width * (art.all > 0 ? art.read / art.all : 0) }
        }
    }
    Column {
        visible: !art.loading
        width: parent.width
        spacing: 14
        Item {
            id: stage
            // smaller in a low window, so Save is on screen without scrolling (470: everything else in the popup)
            width: Math.min(parent.width, Math.max(320, (art.height / art.zoom - 48 - 470) * 16 / 9)); height: width * 9 / 16
            anchors.horizontalCenter: parent.horizontalCenter
            readonly property real k: width / 1280
            Row {
                anchors.fill: parent
                move: Transition { enabled: Theme.motion > 0; NumberAnimation { property: "x"; duration: 220; easing.type: Easing.OutCubic } }
                Repeater {
                    model: picks
                    Item {
                        id: slice
                        required property int index
                        required property string url
                        required property int iw
                        required property int ih
                        required property real fx
                        required property real fy
                        width: stage.width / Math.max(1, picks.count); height: stage.height
                        clip: true
                        readonly property real s: Math.max(width / Math.max(1, iw), height / Math.max(1, ih))
                        readonly property real overX: Math.max(0, iw * s - width)
                        readonly property real overY: Math.max(0, ih * s - height)
                        Image {
                            x: -slice.overX * slice.fx; y: -slice.overY * slice.fy
                            width: slice.iw * slice.s; height: slice.ih * slice.s
                            source: slice.url; asynchronous: true; smooth: true; mipmap: true
                        }
                        MouseArea {
                            anchors.fill: parent
                            preventStealing: true          // the window scrolls: a drag here moves the picture only
                            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                            property real lastX: 0
                            property real lastY: 0
                            onPressed: (m) => { art.current = slice.index; lastX = m.x; lastY = m.y }
                            onPositionChanged: (m) => {
                                if (slice.overX > 0) picks.setProperty(slice.index, "fx", Math.max(0, Math.min(1, slice.fx - (m.x - lastX) / slice.overX)))
                                if (slice.overY > 0) picks.setProperty(slice.index, "fy", Math.max(0, Math.min(1, slice.fy - (m.y - lastY) / slice.overY)))
                                lastX = m.x; lastY = m.y
                            }
                        }
                        // the selected slice
                        Rectangle { anchors.fill: parent; color: "transparent"; border.color: Theme.blue; border.width: 3
                            visible: slice.index === art.current }
                    }
                }
            }
            // the name tag
            Item {
                id: tag
                visible: field.text.trim() !== ""
                readonly property real pad: 36 * stage.k
                readonly property real slant: 72 * stage.k
                width: Math.min(stage.width * 0.92, label.implicitWidth + 2 * pad + slant); height: 130 * stage.k
                anchors { right: parent.right; bottom: parent.bottom }
                Canvas {
                    anchors.fill: parent
                    onWidthChanged: requestPaint()
                    onHeightChanged: requestPaint()
                    onPaint: {
                        var c = getContext("2d")
                        c.reset()
                        c.fillStyle = "rgba(255,255,255,0.92)"
                        c.beginPath(); c.moveTo(tag.slant, 0); c.lineTo(width, 0); c.lineTo(width, height); c.lineTo(0, height); c.closePath()
                        c.fill()
                    }
                }
                Text {
                    id: label
                    anchors { right: parent.right; rightMargin: tag.pad; verticalCenter: parent.verticalCenter }
                    text: field.text.trim()
                    color: "#161618"; font.family: "Arial"; font.weight: Font.Bold; font.pixelSize: Math.max(1, 80 * stage.k)
                    fontSizeMode: Text.HorizontalFit; minimumPixelSize: Math.max(1, Math.round(40 * stage.k))
                    width: Math.min(implicitWidth, stage.width * 0.92 - 2 * tag.pad - tag.slant)
                    elide: Text.ElideRight
                }
            }
        }
        // under each slice: left, a grip to drag it over the others, right
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            move: Transition { enabled: Theme.motion > 0; NumberAnimation { property: "x"; duration: 220; easing.type: Easing.OutCubic } }
            Repeater {
                model: picks
                Item {
                    id: ctl
                    required property int index
                    width: stage.width / Math.max(1, picks.count); height: 28
                    z: grip.pressed ? 1 : 0
                    component Arrow: Rectangle {
                        property alias text: mark.text
                        property bool can: true
                        signal pressed()
                        width: 26; height: 26; radius: 8
                        opacity: can ? 1 : 0.25
                        color: can && arrowArea.containsMouse ? Theme.fillHover : Theme.fill
                        scale: arrowArea.pressed && can ? 0.94 : 1
                        Behavior on scale { NumberAnimation { duration: 120 * Theme.motion; easing.type: Easing.OutCubic } }
                        Text { id: mark; anchors.centerIn: parent; anchors.verticalCenterOffset: -1; color: Theme.text; font.pixelSize: 17; font.weight: Font.Bold }
                        MouseArea { id: arrowArea; anchors.fill: parent; hoverEnabled: true; enabled: parent.can; cursorShape: Qt.PointingHandCursor; onClicked: parent.pressed() }
                    }
                    Row {
                        anchors.centerIn: parent
                        spacing: ctl.width >= 96 ? 6 : 1
                        Arrow { text: "\u2039"; can: ctl.index > 0; onPressed: art.shift(ctl.index, ctl.index - 1) }
                        Rectangle {
                            width: Math.min(34, Math.max(18, ctl.width - 58)); height: 26; radius: 8
                            visible: picks.count > 1
                            color: grip.pressed ? Theme.blue : grip.containsMouse ? Theme.fillHover : Theme.fill
                            Grid {                       // six dots: a grip
                                anchors.centerIn: parent
                                columns: 3; spacing: 4
                                Repeater { model: 6; Rectangle { width: 3; height: 3; radius: 1.5; color: Theme.text } }
                            }
                            MouseArea {
                                id: grip
                                anchors.fill: parent
                                hoverEnabled: true
                                preventStealing: true
                                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                onPressed: art.current = ctl.index
                                onPositionChanged: (m) => {
                                    if (!pressed) return
                                    var x = mapToItem(stage, m.x, m.y).x
                                    art.shift(ctl.index, Math.max(0, Math.min(picks.count - 1, Math.floor(x / ctl.width))))
                                }
                            }
                        }
                        Arrow { text: "\u203A"; can: ctl.index < picks.count - 1; onPressed: art.shift(ctl.index, ctl.index + 1) }
                    }
                }
            }
        }
        GridView {
            id: grid
            width: parent.width; height: Math.min(2, Math.ceil(art.thumbs.length / 5)) * cellHeight
            cellWidth: Math.floor((width - 14) / 5); cellHeight: Math.round(cellWidth * 0.62)
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: art.thumbs
            // always there when there is more below, so it shows that the grid scrolls
            ScrollBar.vertical: ScrollBar {
                id: bar
                policy: grid.contentHeight > grid.height + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                padding: 2
                contentItem: Rectangle { implicitWidth: 6; radius: 3; color: bar.pressed ? "#FFFFFF" : "#99FFFFFF" }
                background: Rectangle { implicitWidth: 10; radius: 5; color: "#22FFFFFF" }
            }
            SmoothWheel { view: grid; step: grid.cellHeight }
            delegate: Item {
                id: cell
                required property var modelData
                width: grid.cellWidth; height: grid.cellHeight
                // which slice shows it (1..4), 0 none
                readonly property int at: art.edits >= 0 ? art.sliceOf(cell.modelData.path) + 1 : 0
                Spinner { anchors.centerIn: parent; visible: cellImg.status === Image.Loading; running: visible; size: 18 }
                Image { id: cellImg; anchors.fill: parent; anchors.margins: 3; source: cell.modelData.url; asynchronous: true
                    fillMode: Image.PreserveAspectCrop; sourceSize.width: 200 }
                Rectangle { anchors.fill: parent; anchors.margins: 1; color: "transparent"; radius: 4; border.width: 2
                    border.color: cell.at ? Theme.blue : cellArea.containsMouse ? "#66FFFFFF" : "transparent" }
                Rectangle { visible: cell.at > 0; x: 6; y: 6; width: 18; height: 18; radius: 9; color: Theme.blue
                    Text { anchors.centerIn: parent; text: cell.at; color: "#FFFFFF"; font.pixelSize: 11; font.weight: Font.Bold } }
                MouseArea { id: cellArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: art.choose(cell.modelData) }
            }
        }
        Column {
            width: parent.width
            spacing: 6
            Text { text: "Banner title"; color: Theme.text; font.pixelSize: 13; font.weight: Font.Bold }
            Field { id: field; width: parent.width; placeholderText: "Leave empty for no banner"; onAccepted: art.save() }
            Text { text: "Shown bottom right on the cover. Leave it empty for no banner."; color: Theme.faint; font.pixelSize: 11 }
        }
        Item {
            width: parent.width; height: buttons.height
            Row {                                  // how many slices
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Text { text: "Slices"; color: Theme.text; font.pixelSize: 13; font.weight: Font.Bold; anchors.verticalCenter: parent.verticalCenter }
                GlassButton { small: true; label: "\u2212"; implicitWidth: 34; tip: "One slice less"; enabled: picks.count > 1; opacity: enabled ? 1 : 0.35; onClicked: art.setCount(picks.count - 1) }
                Text { text: picks.count; width: 14; horizontalAlignment: Text.AlignHCenter; color: Theme.text; font.pixelSize: 14; font.weight: Font.Bold; anchors.verticalCenter: parent.verticalCenter }
                GlassButton { small: true; label: "+"; implicitWidth: 34; tip: "One slice more (up to " + art.most + ")"; enabled: picks.count < art.most; opacity: enabled ? 1 : 0.35; onClicked: art.setCount(picks.count + 1) }
            }
            Row {
                id: buttons
                anchors.right: parent.right
                spacing: 8
                GlassButton { small: true; label: "Shuffle"; tip: "Other thumbnails at random"; onClicked: art.shuffle() }
                GlassButton { small: true; label: "Cancel"; onClicked: art.close() }
                GlassButton { small: true; primary: true; label: "Save"; onClicked: art.save() }
            }
        }
    }
}
