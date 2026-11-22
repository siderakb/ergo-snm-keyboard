"""Right hand: the left case mirrored (params.MIRROR_X), with the 1x2 thumb keys and the trackball (cup, sensor, pod)."""

import sys
from pathlib import Path

import numpy as np
import pytest
from build123d import Pos, Sphere

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import analysis  # noqa: E402
import batterydoor  # noqa: E402
import bottomcase  # noqa: E402
import geometry  # noqa: E402
import outline  # noqa: E402
import params  # noqa: E402
import topcase  # noqa: E402
import trackball  # noqa: E402
from assembly import load_boards  # noqa: E402
from placeholders import battery_holder, core_board_placeholders  # noqa: E402


def test_outline_is_the_left_outline_mirrored():
    left, right = outline.case_outline_polygon("left"), outline.case_outline_polygon("right")
    x0, y0, x1, y1 = left.bounds
    assert right.area == pytest.approx(left.area, rel=1e-9)
    assert np.allclose(right.bounds, (params.MIRROR_X - x1, y0, params.MIRROR_X - x0, y1), atol=1e-6)


def test_walls_are_the_left_walls_height_the_pod_hangs_below():
    left, right = topcase.walls("left").bounding_box(), topcase.walls("right").bounding_box()
    assert right.min.Z == pytest.approx(left.min.Z, abs=0.01)                       # walls not wrapped round the pod
    shell = trackball.pod_shell()
    assert shell.bounding_box().min.Z < right.min.Z - 5.0                            # still hangs below (9.8 with BALL_RAISE 10)
    assert shell.distance_to(topcase.walls("right")) >= params.BALL_POD_EDGE_CLEAR - 0.01
    assert trackball.ball().distance_to(shell) >= params.BALL_POD_R_IN - params.BALL_D / 2 - 0.02


def test_posts_and_battery_door_are_mirrored():
    for (xl, yl), (xr, yr) in zip(topcase.post_positions("left"), topcase.post_positions("right")):
        shift = next((d for s, d in params.BOSS_SHIFT_RIGHT.items() if np.hypot(xr - d[0] - s[0], yr - d[1] - s[1]) < 1.0), (0.0, 0.0))
        assert (xr - shift[0], yr - shift[1]) == pytest.approx((params.MIRROR_X - xl, yl))
    l, r = batterydoor.layout("left"), batterydoor.layout("right")
    assert r["door"] == pytest.approx((params.MIRROR_X - l["door"][2], l["door"][1], params.MIRROR_X - l["door"][0], l["door"][3]))
    core = next(b for b in load_boards("right") if b.label == "core_board_e73").bounding_box()
    assert battery_holder("right").bounding_box().max.X < core.min.X        # holder on the core board's -X side


def test_ball_hole_goes_through_the_thumb_plate():
    skin = topcase.top_skin_keyed("right")
    _, n = outline.plate_plane("thumb_1x2", "right")
    c = np.array(params.BALL_HOLE_CENTER_RIGHT)
    mid = lambda p: tuple(p - params.PLATE_T / 2 * n)                       # mid-thickness of the skin
    u = np.cross(n, (0.0, 0.0, 1.0))
    u /= np.linalg.norm(u)
    assert not skin.is_inside(mid(c)) and not skin.is_inside(mid(c + (params.BALL_HOLE_D / 2 - 0.3) * u))
    assert skin.is_inside(mid(c + (params.BALL_HOLE_D / 2 + 0.5) * u))


@pytest.fixture(scope="module")
def right_case():
    return {"top": topcase.top_case("right"), "bottom": bottomcase.bottom_case("right"), "door": bottomcase.battery_door("right"),
            "cup": trackball.cup()}


def test_right_case_clears_the_boards_placeholders_and_trackball_parts(right_case):
    parts = ({b.label: b for b in load_boards("right")} | core_board_placeholders("right") | {"holder": battery_holder("right")}
             | trackball.sensor_parts() | {"ball": trackball.ball()} | {f"steel_{i}": s for i, s in enumerate(trackball.steel_balls())})
    for cn, c in right_case.items():
        for n, p in parts.items() | {"cup": right_case["cup"]}.items():
            if cn != n:
                assert analysis.interference_volume(c, p) < 0.01, (cn, n)


def test_door_matches_the_left_one():
    # the door itself; its foot is longer on the right (the trackball pod lifts the whole half)
    assert batterydoor.door("right").volume == pytest.approx(batterydoor.door("left").volume, rel=1e-4)


def test_seat_bottom_rim_keeps_a_wall_to_the_cup_trim():
    """The hole's bottom edge (not just its axis) stays >= 1.0 from the cylinder the cup is trimmed to."""
    r_keep = params.BALL_POD_R_IN - params.BALL_POD_CLEAR
    for c in trackball.bearings():
        k = c / np.linalg.norm(c)
        e1 = np.cross((0, 0, 1), k)
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(k, e1)
        for t in np.linspace(0, 2 * np.pi, 360):
            q = c + params.BEARING_BALL_D / 2 * k + params.BEARING_HOLE_D / 2 * (np.cos(t) * e1 + np.sin(t) * e2)
            assert r_keep - np.hypot(q[0], q[1]) >= 1.0 - 1e-6


def test_ball_escape_is_hardest_towards_the_thumb_arm():
    """One steel ball faces -u (down the thumb plate, the collar's open side), and it is the steepest."""
    (az, polar), = [s for s in params.BEARINGS if abs(((s[0] - 180) + 180) % 360 - 180) < 1e-6]
    assert polar == max(pl for _, pl in params.BEARINGS)


def test_ball_rests_on_three_steel_balls_and_clears_the_cup(right_case):
    centres = trackball.bearings()
    assert len(centres) == 3
    for p in centres:
        assert np.linalg.norm(p) == pytest.approx(params.BALL_D / 2 + params.BEARING_BALL_D / 2)       # touching the ball
    for p, (az, polar) in zip(centres, params.BEARINGS):
        assert np.degrees(np.arccos(-p[2] / np.linalg.norm(p))) == pytest.approx(polar)
        assert np.degrees(np.arctan2(p[1], p[0])) % 360 == pytest.approx(az % 360)
    assert right_case["cup"].distance_to(trackball.ball()) == pytest.approx(params.BALL_CUP_GAP, abs=0.05)
    for p in centres:                                                  # open seats with >= 1.0 of wall behind the bottom
        k = p / np.linalg.norm(p)
        ball = trackball.loc() * Pos(*p) * Sphere(params.BEARING_BALL_D / 2)
        assert analysis.interference_volume(right_case["cup"], ball) < 1e-6
        bottom = p + params.BEARING_BALL_D / 2 * k
        assert right_case["cup"].is_inside(tuple(trackball.to_case(*(bottom + 0.95 * k))))


def test_cup_and_board_go_into_the_pod_from_above():
    """The pod is a straight tube: nothing of the cup or the board is farther from the axis than its inner radius."""
    def max_rho(shape):
        c, u, v, n = trackball.frame()
        pts = np.array([tuple(p) for p in shape.vertices()] + [tuple(e @ 0.5) for e in shape.edges()]) - c
        return np.hypot(pts @ u, pts @ v).max()
    assert max_rho(trackball.cup()) <= params.BALL_POD_R_IN - params.BALL_POD_CLEAR + 0.01
    assert max_rho(trackball.sensor_parts()["pmw3610_board"]) < params.BALL_POD_R_IN


def test_cup_rim_clears_the_arm_walls_and_the_plate(right_case):
    assert right_case["cup"].distance_to(right_case["top"]) >= 0.5 - 0.05
    assert right_case["cup"].distance_to(right_case["bottom"]) >= params.BALL_POD_CLEAR - 0.01   # the straight pod tube
    assert trackball.ball().distance_to(right_case["bottom"]) >= params.BALL_POD_R_IN - params.BALL_D / 2 - 0.02


def test_board_corners_clear_the_round_pod_wall(right_case):
    from build123d import Vertex

    for w in (trackball.W_BOARD, trackball.W_SENSOR):
        for a, b in trackball.board_holes():                 # the rounded corners' farthest points from the axis
            k = params.PMW3610_BOARD_CORNER_R / np.hypot(a, b)
            corner = Vertex(*trackball.to_case(a * (1 + k), b * (1 + k), w))
            for part in ("top", "bottom"):
                assert right_case[part].distance_to(corner) >= params.BALL_POD_BOARD_CLEAR - 0.01, (part, a, b, w)


def test_sensor_stack_and_pod_depths():
    R = params.BALL_D / 2
    lens_top = trackball.W_BOARD + params.PMW3610_LENS_PROTRUSION
    assert -R - lens_top == pytest.approx(params.PMW3610_WORKING_DISTANCE)          # nominal, with the nominal shim
    assert trackball.W_SEAT - trackball.W_BOARD == pytest.approx(params.SENSOR_SHIM_NOM)
    assert trackball.W_LOW - trackball.W_POD_IN == pytest.approx(params.BALL_POD_FLOOR_CLEAR)
    parts = trackball.sensor_parts()
    _, _, _, n = trackball.frame()
    c = np.array(geometry.ball_center())
    low = min(float((np.array((v.X, v.Y, v.Z)) - c) @ n) for s in parts.values() for v in s.vertices())
    assert low >= trackball.W_POD_IN                                                # nothing below the pod floor


def test_thumb_foot_stands_under_the_pod():
    axes = bottomcase._foot_axes("right", False)
    x, y = trackball.foot_xy()
    assert any(np.hypot(t[0] - x, t[1] - y) < 1e-6 for t, _, _ in axes)
    assert topcase.floor_z("right", x, y) == pytest.approx(trackball.pod_floor_z(x, y), abs=1e-6)


def test_board_sandwich_screws_engage_the_standoff_and_stay_blind():
    shim_max = 2 * params.SENSOR_SHIM_NOM
    tip_short = trackball.W_TIP - (shim_max - params.SENSOR_SHIM_NOM)             # thickest shim pack pushes the cup up
    assert tip_short >= trackball.W_SEAT + params.STANDOFF_H - 1.0                   # at least 3 mm of thread engaged
    assert trackball.W_TIP + 0.5 <= params.CUP_BLOCK_TOP                             # blind hole stays inside the block
    proud = trackball.W_POD_OUT - (trackball.W_HEAD - params.SENSOR_SCREW_HEAD_H)
    assert proud <= params.BOTTOM_RECESS + 1e-9                                       # head no lower than the walls' edge
    assert trackball.W_HEAD < trackball.W_POD_IN                                     # counterbore stays in the floor
    assert trackball.W_SENSOR - trackball.W_HEAD >= 1.5                              # material under the head


def test_cup_seat_clears_the_sensor_pins_on_bcu():
    u0, u1, v0, v1 = trackball.pin_field()
    c = params.PMW3610_PIN_CLEAR - 0.1
    pins = trackball.loc() * trackball._box(u0 + c, u1 - c, v0 + c, v1 - c, trackball.W_BOARD, trackball.W_BOARD + 1.5)
    assert analysis.interference_volume(trackball.cup(), pins) < 1e-6


def test_standoffs_clear_the_sensor_parts():
    parts = trackball.sensor_parts()
    for s in trackball.standoffs():
        for k in ("pmw3610_ic", "pmw3610_fpc"):
            assert s.distance_to(parts[k]) >= 0.5, k


def test_ball_hole_collar_wall_runs_from_the_skin_to_the_plate_and_keeps_off_the_thumb_board():
    collar = topcase.ball_collar("right")
    assert collar is not None and len(collar.solids()) <= 2
    c, u, v, n = trackball.frame()
    top = np.array(params.BALL_HOLE_CENTER_RIGHT)
    r = params.BALL_HOLE_D / 2
    p = lambda ang, rr, depth: tuple(top + rr * (np.cos(ang) * u + np.sin(ang) * v) - depth * n)
    for depth in (params.PLATE_T + 0.5, params.PLATE_T + 1.5):                       # under the skin, above the cable arch
        assert collar.is_inside(p(0.0, r + params.BALL_HOLE_WALL / 2, depth)), depth       # full wall on the open side
        assert not collar.is_inside(p(0.0, r - 0.3, depth))                                 # the bore is the hole
    assert not collar.is_inside(p(np.pi, r + 0.5, params.PLATE_T + 2.0))             # open slot where the board edge is
    boards = {b.label: b for b in load_boards("right")}
    assert collar.distance_to(boards["thumb_1x2"]) >= params.BALL_HOLE_PCB_CLEAR - 0.02
    assert trackball.ball().distance_to(collar) >= params.BALL_HOLE_D / 2 - params.BALL_D / 2 - 0.05
    prof = topcase.ball_collar_profile("right")                                       # no sliver thinner than the minimum
    assert prof.buffer(-params.BALL_HOLE_WALL_MIN / 2 + 0.02).buffer(params.BALL_HOLE_WALL_MIN / 2 - 0.02).area == pytest.approx(prof.area, rel=0.02)


def test_ball_hole_top_edge_is_chamfered():
    skin = topcase.top_skin_keyed("right")
    c, u, v, n = trackball.frame()
    top = np.array(params.BALL_HOLE_CENTER_RIGHT)
    r, ch = params.BALL_HOLE_D / 2, params.BALL_HOLE_CHAMFER
    at = lambda rr, depth: tuple(top + rr * v - depth * n)                           # on the +v side, clear of the collar slot
    assert not skin.is_inside(at(r + ch * 0.5, ch * 0.25))        # just under the top, inside the chamfer cone
    assert skin.is_inside(at(r + ch * 0.5, ch * 0.75))            # deeper at the same radius: solid
    assert skin.is_inside(at(r + ch + 0.3, 0.2))                  # beyond the chamfer: the top face is whole
    assert not skin.is_inside(at(r - 0.3, params.PLATE_T / 2))    # the hole itself


def test_cable_windows_open_the_pod_wall_on_both_sides_and_leave_the_wall(right_case):
    bottom, wi = right_case["bottom"], trackball.plate_inner_w()
    at = lambda u, v, w: tuple(trackball.to_case(u, v, w))
    hw = params.BALL_POD_FPC_W / 2
    for s in (-1, 1):
        for w in (wi - 0.5, -5.0, -8.0):                                              # open from the plate down to the wide part
            for r in (17.0, 18.0, 19.0):
                assert not bottom.is_inside(at(s * r, 0.0, w)), (s, r, w)
        r = (params.BALL_POD_R_IN + params.BALL_POD_FPC_R1) / 2                       # in the tube wall (inside the tube is open anyway)
        assert not bottom.is_inside(at(s * r, hw - 0.3, -5.0))                         # the full width is open ...
        assert bottom.is_inside(at(s * r, hw + 0.4, -5.0))                             # ... and no wider
        assert bottom.is_inside(at(s * (params.BALL_POD_FPC_R1 + 0.7), 0.0, -5.0))   # wall left outside the window (>= 1.6 thick)
        assert not bottom.is_inside(at(s * 18.0, 0.0, wi - 1.0))                      # (the window cuts the whole plate there)


def test_collar_arch_on_the_uphill_side_only(right_case):
    wi = trackball.plate_inner_w()
    collar = topcase.ball_collar("right")
    r = params.BALL_HOLE_D / 2 + params.BALL_HOLE_WALL / 2
    at = lambda u, v, w: tuple(trackball.to_case(u, v, w))
    assert not collar.is_inside(at(r, 0.0, wi + 1.0))                       # arch (+u)
    assert collar.is_inside(at(r, 0.0, wi + params.BALL_POD_FPC_ARCH_H + 0.5))   # wall above the arch
    assert collar.is_inside(at(r, params.BALL_POD_FPC_W / 2 + 0.5, wi + 1.0))    # wall beside it
    assert not collar.is_inside(at(-r, 0.0, wi + 1.0))                      # -u: the slot at the thumb board
    assert collar.distance_to(trackball.ball()) >= 1.2


def test_cable_lane_through_the_pod_under_the_sensor_board_is_open():
    parts = list(trackball.sensor_parts().values()) + trackball.standoffs()
    floor = trackball.W_POD_IN
    for u in np.linspace(-14.0, 14.0, 15):                                   # a flat cable (0.3) lying on the floor at v = 0
        p = tuple(trackball.to_case(u, 0.0, floor + 0.2))
        assert not any(s.is_inside(p) for s in parts), u
        assert not trackball.cup().is_inside(p), u


def test_thumb_cable_has_room_under_the_sensor_board():
    floor = trackball.W_POD_IN
    ic_bottom = trackball.W_SENSOR - params.PMW3610_IC_BOX[2]
    assert ic_bottom - floor >= 1.8 - 1e-6                                     # under the IC
    assert trackball.W_LOW - floor >= 1.5 - 1e-6                               # under the FPC connector
    assert trackball.W_SENSOR - floor == pytest.approx(3.5)                    # standoff height


@pytest.mark.parametrize("hand", ["left", "right"])
def test_button_access_hole_goes_through_the_bottom_plate_over_the_tact_button(hand):
    bottom = bottomcase.bottom_case(hand)
    holes = bottomcase.button_holes(hand)
    assert len(holes) == 1
    bb = holes[0].bounding_box()
    x, y = (bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2
    top, inner = topcase.floor_z(hand, x, y), topcase.floor_z(hand, x, y, params.BOTTOM_WALL)
    for z in (top + 0.3, (top + inner) / 2, inner - 0.3):
        assert not bottom.is_inside((x, y, z))                                                  # open through the plate
        assert not bottom.is_inside((x + params.BUTTON_HOLE_D / 2 - 0.1, y, z))
        assert bottom.is_inside((x + params.BUTTON_HOLE_D / 2 + 0.2, y, z))                     # and no wider
    board = next(b for b in load_boards(hand) if b.label == "main_board")
    assert bottom.distance_to(board) > 0.0


@pytest.mark.parametrize("hand", ["left", "right"])
def test_label_is_raised_0_8_from_the_inner_face_and_clears_the_core_board(hand):
    label = bottomcase.label_text(hand)
    bottom = bottomcase.bottom_case(hand)
    cx, cy = bottomcase.label_centre(hand)
    z = topcase.floor_z(hand, cx, cy, params.BOTTOM_WALL)
    bb = label.bounding_box()
    assert bb.min.Z == pytest.approx(z - 0.1, abs=0.02) and bb.max.Z == pytest.approx(z + params.LABEL_HEIGHT, abs=0.02)
    x0 = 152.0 if hand == "right" else params.MIRROR_X - 182.0                   # the flat core-level strip
    assert x0 + 1.0 < bb.min.X and bb.max.X < x0 + 30.0 - 1.0
    assert len(bottom.solids()) == 1
    parts = [b for b in load_boards(hand) if b.label == "core_board_e73"] + list(core_board_placeholders(hand).values())
    assert all(label.distance_to(p) >= 0.5 for p in parts)                      # the board and its parts stay clear of the letters
    assert topcase.floor_z(hand, cx, cy) == pytest.approx(z - params.BOTTOM_WALL)      # the outer face stays flat
    big = [s for s in label.solids() if s.volume > 1.0][0].center()
    assert bottom.is_inside((big.X, big.Y, z + params.LABEL_HEIGHT / 2))         # a letter is part of the plate body
    assert not bottom.is_inside((big.X, big.Y, z + params.LABEL_HEIGHT + 0.2))       # and no taller than LABEL_HEIGHT
    # reads normally looking down (X to the right): the line "SideraKB" is the top one (largest Y), its 'S' at the smallest X
    first = [s for s in label.solids() if s.bounding_box().min.Y > bb.max.Y - 5.5]
    assert min(s.bounding_box().min.X for s in first) == pytest.approx(min(s.bounding_box().min.X for s in label.solids() if s.volume > 0.5), abs=1.5)


def test_both_halves_stand_at_the_same_height():
    nl, dl = bottomcase.desk_plane("left")
    nr, dr = bottomcase.desk_plane("right")
    # the main plate's top (Z 3.8) over the desk, at mirrored points (X <-> MIRROR_X - X), is the same on both halves
    for x in (0.0, 60.0, 112.0):
        left = float(nl @ np.array((x, -80.0, 3.8))) - dl
        right = float(nr @ np.array((params.MIRROR_X - x, -80.0, 3.8))) - dr
        assert left == pytest.approx(right, abs=1e-6)
    # the three matching feet (-X pair and the one beside the battery door) stand as high on both hands
    lengths = lambda hand: sorted(round(float(bottomcase.desk_plane(hand)[0] @ top - (d + params.FOOT_END_T)), 2)
                                  for on in (False, True) for top, _, d in bottomcase._foot_axes(hand, on))
    left, right = [x for x in lengths("left") if 15.0 < x < 25.0], [x for x in lengths("right") if 15.0 < x < 25.0]
    assert len(left) == len(right) == 3 and left == pytest.approx(right, abs=0.01)


@pytest.mark.parametrize("hand", ["left", "right"])
def test_led_holes_go_through_the_plus_y_wall_at_the_core_board_leds(hand):
    holes = topcase.led_wall_holes(hand)
    assert len(holes) == 2
    walls = topcase.walls(hand)
    cuts = topcase._opening_cuts(hand)
    outer = outline.case_outline_polygon(hand)
    for h in holes:
        bb = h.bounding_box()
        x, z = (bb.min.X + bb.max.X) / 2, (bb.min.Z + bb.max.Z) / 2
        from shapely.geometry import LineString

        ymax = outer.intersection(LineString([(x, -1000), (x, 1000)])).bounds[3]
        for y in (ymax - 1.5, ymax - 0.3):                                                       # through the wall's full thickness
            assert not walls.is_inside((x, y, z)), (x, y)
        r = params.LED_HOLE_D / 2
        assert walls.is_inside((x, ymax - 1.0, z + r + 0.3)) and walls.is_inside((x, ymax - 1.0, z - r - 0.3))   # wall round the hole
        assert all(analysis.interference_volume(h, c) < 1e-6 for c in cuts.values())                # clear of the USB and switch openings
        assert min(h.distance_to(c) for c in cuts.values()) >= 0.3
