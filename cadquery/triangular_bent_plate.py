"""Builds a bent plate made from a semi-triangular material"""

import itertools
import math
from typing import Iterable

import OCP.BRepAdaptor
import cadquery as cq

HEIGHT = 10
THICKNESS = 0.2
BEND_RADIUS = 0.2
CUT_ANGLE = 15


def circle_edge_angle(edge: cq.Edge) -> float:
    curve = OCP.BRepAdaptor.BRepAdaptor_Curve(edge.wrapped)
    return math.degrees(curve.FirstParameter() - curve.LastParameter())


def enlarge(edge: cq.Edge) -> cq.Edge:
    """Make an edge a bit longer to accommodate for (I assume) rounding errors when cutting."""
    assert edge.geomType() == "LINE"
    start, end = edge.startPoint(), edge.endPoint()
    v = (end - start) * 0.01
    return cq.Edge.makeLine(
        start - v,
        end + v,
    )


def tilt(face: cq.Face) -> cq.Workplane:
    """Tilt the cut face so that it extrudes deeper into the plate as cutting progresses."""
    return (
        cq.Workplane()
        .add(face)
        .workplane()
        .transformed(rotate=(CUT_ANGLE, 0, 0))
        .add(face)
    )


def make_plate() -> cq.Workplane:
    """Build the plate that we will be cutting."""
    sweep_path = (
        cq.Workplane("XY")
        .line(10, 0)
        .line(0, 10)
        .line(-5, 0)
        .line(0, BEND_RADIUS * 2)
        .line(10, 0)
        .wire()
        .val()
    )

    sweep_path = sweep_path.fillet2D(
        BEND_RADIUS,
        sweep_path.Vertices()[1:-1],
    )

    return cq.Workplane("YZ").rect(THICKNESS, HEIGHT).sweep(sweep_path, isFrenet=True)


plate = make_plate()

# The face that will be removed when cutting
top_face = plate.faces(">Z")
# The edge to start cutting at
first_edge = top_face.edges("<X").val()
# The edge to stop cutting at
last_edge = top_face.edges(">X").val()

# Iterable with edges between first_edge and last_edge
cut_path = itertools.islice(
    itertools.takewhile(
        last_edge.__ne__,
        itertools.dropwhile(first_edge.__ne__, itertools.cycle(top_face.edges())),
    ),
    1,
    None,
)

cut_face_edge = enlarge(first_edge)


cut_face = tilt(
    # How to make sure that the normal of this face is in the direction of cutting,
    # not the opposite direction?
    cq.Face.makeRuledSurface(
        cut_face_edge.translate(top_face.val().normalAt().normalized() * HEIGHT),
        cut_face_edge,
    )
)


def make_cutouts(path: Iterable[cq.Edge], cut_face: cq.Workplane) -> cq.Workplane():
    """Builds an object that should be subtracted from the plate to achieve a desired cut."""

    cutouts = cq.Workplane()

    for edge in path:
        match edge.geomType():
            case "LINE":
                distance = edge.Length() / math.cos(math.radians(CUT_ANGLE))
                cutout = cut_face.extrude(distance)
                cut_face = cutout.faces(cq.DirectionMinMaxSelector(cutout.plane.zDir))
            case "CIRCLE":
                depth = edge.Length() * math.tan(math.radians(CUT_ANGLE))
                cutout = (
                    cq.Workplane(
                        cq.Plane(
                            origin=edge.arcCenter(),
                            normal=edge.normal(),
                        )
                    )
                    .add(cut_face)
                    .twistExtrude(
                        -depth,
                        circle_edge_angle(edge),
                        combine=False,
                    )
                )
                cut_face = tilt(cutout.faces("%PLANE")[-1])
            case _:
                raise ValueError("unknown edge type", edge.geomType())
        cutouts += cutout
    return cutouts


cutouts = make_cutouts(cut_path, cut_face)

plate = plate - cutouts

if "show_object" in globals():
    # show_object(cutouts)
    show_object(plate)
