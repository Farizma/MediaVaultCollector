// A dropdown that opens away from the nearest edge: upwards when what it belongs to is in the lower half of the window,
// downwards in the upper half. It decides each time it opens, and is kept inside the window either way.
import QtQuick
import QtQuick.Controls

Popup {
    property bool up: false
    property real gap: 6                     // between it and what it belongs to
    margins: 8
    y: up ? -height - gap : parent ? parent.height + gap : 0
    onAboutToShow: {
        if (!parent) return
        var top = parent
        while (top.parent) top = top.parent
        up = parent.mapToItem(top, 0, parent.height / 2).y > top.height / 2
    }
}
