pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes

// Lit surface is stationary. Only the small paper label rotates.
Item {
    id: plate
    anchors.fill: parent
    readonly property real dark: Theme.night
    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: "#baffffff"; strokeWidth: 1.4
            fillGradient: ConicalGradient {
                centerX: plate.width/2; centerY: plate.height/2; angle: 21+Theme.bloom*13
                GradientStop { position: 0; color: Theme.mix("#9dbcf9","#151831",plate.dark) }
                GradientStop { position: .15; color: Theme.mix("#fad8df","#493356",plate.dark) }
                GradientStop { position: .24; color: Theme.mix("#fffdfa","#766481",plate.dark) }
                GradientStop { position: .31; color: Theme.mix("#b9aff2","#241e4c",plate.dark) }
                GradientStop { position: .47; color: Theme.mix("#9edcfb","#192242",plate.dark) }
                GradientStop { position: .61; color: Theme.mix("#d4d8ff","#1c203c",plate.dark) }
                GradientStop { position: .72; color: Theme.mix("#fff2df","#4d5275",plate.dark) }
                GradientStop { position: .76; color: Theme.mix("#fffdf9","#686891",plate.dark) }
                GradientStop { position: .86; color: Theme.mix("#d0cdff","#242645",plate.dark) }
                GradientStop { position: 1; color: Theme.mix("#9dbcf9","#151831",plate.dark) }
            }
            PathAngleArc {centerX: plate.width/2;centerY: plate.height/2;radiusX: Math.max(0,plate.width/2-1);radiusY: radiusX;startAngle:0; sweepAngle:360}
        }
    }
    Canvas {
        anchors.centerIn: parent
        width: Math.max(54,Math.round(plate.width));height: width
        onWidthChanged: requestPaint()
        onPaint: {
            const c=getContext('2d'), r=width/2
            c.reset()
            for(let a=r*.45;a<r-1;a+=3.4) {
                c.beginPath();c.arc(r,r,a,0,Math.PI*2)
                c.lineWidth=1.2;c.strokeStyle="#18363861";c.stroke()
                c.beginPath();c.arc(r,r,a+.95,0,Math.PI*2)
                c.lineWidth=.85;c.strokeStyle="#39ffffff";c.stroke()
            }
        }
    }
}
