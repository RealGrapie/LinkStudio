import QtQuick

// Tone curve editor, like the official one. Points are [x, y] in 0..1, kept in the order they were added:
// [0] is the left end, [1] the right end (both move only up and down), the rest are added by clicking the line.
// "−" removes the last added point, the reset button goes back to a straight line.
// The curve is the official app's one (same maths as control.curve_values, which goes to the camera).
Item {
    id: ec
    property var points: [[0, 0], [1, 1]]
    signal edited(var points)
    readonly property bool dragging: ma.drag >= 0
    onPtsChanged: cv.requestPaint()
    width: parent ? parent.width : 280
    height: 214
    opacity: enabled ? 1 : 0.45

    readonly property var pts: norm(points)
    readonly property bool isDefault: pts.length === 2 && pts[0][1] === 0 && pts[1][1] === 1

    // old prefs were evenly spaced y values; keep them working
    function norm(p) {
        if (!p || p.length < 2) return [[0, 0], [1, 1]]
        let out
        if (typeof p[0] === "number") {
            const n = p.length - 1
            out = [[0, p[0]], [1, p[n]]]
            for (let i = 1; i < n; i++) out.push([i / n, p[i]])
        } else {
            out = p.map(q => [q[0], q[1]])
        }
        let low = 0         // no point lower than the one to its left, like the official editor
        sorted(out).forEach(q => { q[1] = low = Math.max(low, q[1]) })
        return out
    }
    function sorted(p) { return p.slice().sort((a, b) => a[0] - b[0]) }
    // The official app's curve (see curve_values in control.py): centripetal Catmull-Rom through the points
    // plus two fixed hidden ends. Like the official drawing code, a dip is drawn flat (the values sent to the
    // camera use its own rule, see curve_values). Returns a polyline [[x, y], ...] for drawing and hit tests.
    function polyline(p) {
        const s = sorted(p)
        if (s.length === 2 && s[0][0] === 0 && s[0][1] === 0 && s[1][0] === 1 && s[1][1] === 1)
            return [[0, 0], [1, 1]]
        const e = [[-0.1, -0.1]].concat(s, [[1.1, 1.1]])
        const out = []
        let last = -1
        for (let k = 0; k + 3 < e.length; k++) {
            const p0 = e[k], p1 = e[k + 1], p2 = e[k + 2], p3 = e[k + 3]
            const t0 = 0, t1 = Math.sqrt(Math.hypot(p1[0] - p0[0], p1[1] - p0[1])) + t0
            const t2 = Math.sqrt(Math.hypot(p2[0] - p1[0], p2[1] - p1[1])) + t1
            const t3 = Math.sqrt(Math.hypot(p3[0] - p2[0], p3[1] - p2[1])) + t2
            const steps = Math.max(8, Math.ceil((p2[0] - p1[0]) * 256))
            for (let j = 0; j <= steps; j++) {
                const t = (t2 - t1) * j / steps + t1
                const L = (a, b, ta, tb) => [((tb - t) * a[0] + (t - ta) * b[0]) / (tb - ta),
                                             ((tb - t) * a[1] + (t - ta) * b[1]) / (tb - ta)]
                const a1 = L(p0, p1, t0, t1), a2 = L(p1, p2, t1, t2), a3 = L(p2, p3, t2, t3)
                const q = L(L(a1, a2, t0, t2), L(a2, a3, t1, t3), t1, t2)
                if (isNaN(q[0]) || isNaN(q[1]) || q[0] < 0 || q[0] > 1) continue
                last = Math.max(last, Math.max(0, Math.min(1, q[1])))
                out.push([q[0], last])
            }
        }
        return out
    }
    function yAt(line, x) {
        for (let i = 1; i < line.length; i++)
            if (line[i][0] >= x) {
                const a = line[i - 1], b = line[i]
                return b[0] === a[0] ? b[1] : a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
            }
        return line[line.length - 1][1]
    }
    function update(p) { ec.points = p; cv.requestPaint() }

    Label2 { x: 20; y: 8; text: Tr.s.curve }
    Label2 {
        visible: !ec.enabled
        anchors.right: parent.right; anchors.rightMargin: 20; y: 8
        text: Tr.s.soon; color: Theme.textFaint; font.pixelSize: Theme.fsSmall
    }
    Row {
        visible: ec.enabled
        anchors.right: parent.right; anchors.rightMargin: 14; y: 2
        IconButton {
            size: 28; iconSize: 14; glyph: Theme.iReset; iconColor: Theme.textDim; tip: Tr.s.reset
            enabled: !ec.isDefault
            onClicked: { ec.update([[0, 0], [1, 1]]); ec.edited(ec.points) }
        }
        IconButton {
            size: 28; iconSize: 14; glyph: Theme.iRemove; iconColor: Theme.textDim; tip: Tr.s.removePoint
            enabled: ec.pts.length > 2
            onClicked: { const p = ec.pts.slice(); p.pop(); ec.update(p); ec.edited(ec.points) }
        }
    }
    Rectangle {
        id: box
        x: 20; y: 36; width: parent.width - 40; height: 168
        color: Theme.surface; radius: 4
        Canvas {
            id: cv
            anchors.fill: parent
            onPaint: {
                const c = getContext("2d")
                c.reset()
                c.strokeStyle = Theme.divider
                c.lineWidth = 1
                for (let i = 1; i < 4; i++) {
                    const x = Math.round(width * i / 4) + 0.5, y = Math.round(height * i / 4) + 0.5
                    c.beginPath(); c.moveTo(x, 0); c.lineTo(x, height); c.stroke()
                    c.beginPath(); c.moveTo(0, y); c.lineTo(width, y); c.stroke()
                }
                c.strokeStyle = ec.enabled ? Theme.accent : Theme.textDim
                c.lineWidth = 1.5
                c.beginPath()
                const line = ec.polyline(ec.pts)
                line.forEach((q, i) => {
                    const x = width * q[0], y = height * (1 - q[1])
                    if (i === 0) c.moveTo(x, y); else c.lineTo(x, y)
                })
                c.stroke()
            }
            Connections { target: Theme; function onDarkChanged() { cv.requestPaint() } }
        }
        Repeater {
            model: ec.pts.length
            delegate: Rectangle {
                required property int index
                readonly property var p: ec.pts[index] || [0, 0]
                width: 10; height: 10; radius: 5
                color: Theme.panel; border.color: ec.enabled ? Theme.accent : Theme.textDim; border.width: 1.5
                x: box.width * p[0] - 5
                y: box.height * (1 - p[1]) - 5
            }
        }
        // one mouse area: grab the nearest point, or click the line to add a point there (and keep dragging it)
        MouseArea {
            id: ma
            anchors.fill: parent; anchors.margins: -8
            enabled: ec.enabled
            hoverEnabled: true
            preventStealing: true       // else the side panel's scroll view takes the drag over
            property int drag: -1
            readonly property real grab: 10
            function local(m) { return mapToItem(box, m.x, m.y) }
            function pointAt(q) {
                let best = -1, bd = grab
                ec.pts.forEach((p, i) => {
                    const dd = Math.hypot(box.width * p[0] - q.x, box.height * (1 - p[1]) - q.y)
                    if (dd <= bd) { bd = dd; best = i }
                })
                return best
            }
            function onLine(q) {
                const x = q.x / box.width
                return x > 0.02 && x < 0.98 && Math.abs(box.height * (1 - ec.yAt(ec.polyline(ec.pts), x)) - q.y) <= grab
            }
            onPressed: (m) => {
                const q = local(m)
                drag = pointAt(q)
                if (drag < 0 && onLine(q)) {
                    const x = q.x / box.width, p = ec.pts.slice()
                    p.push([x, ec.yAt(ec.polyline(p), x)])
                    ec.update(p)
                    drag = p.length - 1
                }
                m.accepted = drag >= 0
            }
            onPositionChanged: (m) => {
                const q = local(m)
                if (!pressed || drag < 0) {
                    cursorShape = pointAt(q) >= 0 ? Qt.SizeAllCursor : onLine(q) ? Qt.PointingHandCursor : Qt.ArrowCursor
                    return
                }
                const p = ec.pts.slice(), s = ec.sorted(p), cur = p[drag], at = s.indexOf(cur)
                const lo = at > 0 ? s[at - 1] : null, hi = at < s.length - 1 ? s[at + 1] : null
                // like the official: a point stays between its neighbours' heights (never below the one on its left)
                let x = cur[0], y = Math.max(lo ? lo[1] : 0, Math.min(hi ? hi[1] : 1, 1 - q.y / box.height))
                if (drag > 1)       // inner points move both ways, between their neighbours
                    x = Math.max(lo[0] + 0.02, Math.min(hi[0] - 0.02, q.x / box.width))
                p[drag] = [x, y]
                ec.update(p)
            }
            onReleased: { if (drag >= 0) ec.edited(ec.points); drag = -1 }
        }
    }
}
