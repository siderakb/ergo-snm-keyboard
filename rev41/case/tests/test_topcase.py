import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Point
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import analysis  # noqa: E402
import outline  # noqa: E402
import params  # noqa: E402
import topcase  # noqa: E402
from assembly import load_boards  # noqa: E402


@pytest.fixture(scope="module")
def case():
    return topcase.top_case("left")


def test_top_case_is_one_valid_solid(case):
    assert case.is_valid and len(case.solids()) == 1


def test_walls_run_from_the_top_surface_past_the_bottom_plate():
    w = topcase.walls("left")
    bb = w.bounding_box()
    top = params.PCB_T + params.PLATE_TOP_TO_PCB_TOP
    assert bb.max.Z == pytest.approx(top, abs=1e-6)
    assert topcase.floor_profile("left")["z_deep"] == pytest.approx(-19.0)      # main plate outer face under the battery
    assert bb.min.Z <= -19.0 - params.BOTTOM_RECESS + 1e-6                     # thumb downhill end is lower still


def test_posts_are_spread_and_clear_of_the_pcbs():
    all_pts = topcase.post_positions("left")
    pts, extra = all_pts[:params.BOSS_COUNT], all_pts[params.BOSS_COUNT:]
    assert len(pts) >= 3 and extra == list(params.BOSS_FIXED_LEFT)
    r_nut = (params.STANDOFF_AF + params.STANDOFF_POCKET_CLEAR) / 2      # pocket flat (a flat faces the nearest edge)
    outer = outline.case_outline_polygon("left")
    from shapely.geometry import Polygon
    from geometry import outline_in_case

    boards = [Polygon(max(outline_in_case(b, "left"), key=lambda l: Polygon(l).area)) for b in ("main_board", "core_board_e73")]
    for p in extra:      # corner post, slightly trimmed: at least 0.8 mm of material around the pocket on both sides
        assert min(b.distance(Point(p)) for b in boards) >= params.BOSS_PCB_CLEAR + r_nut + 0.8     # the door pocket is notched
        assert outer.exterior.distance(Point(p)) >= r_nut + 0.8
    union = topcase.pcb_union("left")
    inner = outline.case_outline_polygon("left").buffer(-params.BOTTOM_WALL)
    r = params.BOSS_D / 2
    r_nut = (params.STANDOFF_AF + params.STANDOFF_POCKET_CLEAR) / 2      # pocket flat (a flat faces the nearest edge)
    for p in pts:
        shifted = any(np.hypot(p[0] - sx - dx, p[1] - sy - dy) < 1.0 for (sx, sy), (dx, dy) in params.BOSS_SHIFT_LEFT.items())
        need = r_nut + 0.8 if shifted and (p[1] < -130 or p[0] < 30) else r       # hand-shifted post, trimmed by the PCB
        assert union.distance(Point(p)) >= need + params.BOSS_PCB_CLEAR - 0.01
        assert inner.buffer(-(r - 1.0) + 1e-6).contains(Point(p))
    a = np.array(all_pts)
    assert np.ptp(a[:, 0]) > 40 and np.ptp(a[:, 1]) > 40


def test_walls_and_posts_do_not_touch_the_boards():
    # the skin is left out: it has no key openings yet, so the switches still stick through it
    shell = topcase.walls("left") + topcase.posts("left")
    for board in load_boards("left"):
        assert analysis.interference_volume(shell, board) < 1e-3, board.label


def test_posts_reach_the_bottom_plate_with_the_standoff_pocket_at_the_lower_end(case):
    for x, y in topcase.post_positions("left"):
        top, n, t, u = topcase.standoff_frame("left", x, y)
        end = top - t * n
        probe = lambda d, off=np.zeros(3): case.is_inside(tuple(end + n * d + off))
        assert not probe(0.5) and not probe(params.STANDOFF_H - 0.1)     # in the pocket, all the way up
        assert probe(params.STANDOFF_H + 0.1)                            # solid above the standoff
        assert probe(t - params.PLATE_T / 2)                             # skin above is solid
        v = np.cross(n, u)
        a = (params.STANDOFF_AF + params.STANDOFF_POCKET_CLEAR) / np.sqrt(3)
        corner = np.cos(np.radians(30)) * u + np.sin(np.radians(30)) * v
        assert not probe(2.0, corner * (a - 0.05))                       # hex corner (with relief) is open
        rib = np.cos(np.radians(60)) * u + np.sin(np.radians(60)) * v
        assert probe(2.0, rib * (params.STANDOFF_AF / 2 - params.STANDOFF_RIB_INTERF + 0.05))   # crush rib crest
        assert not probe(2.0, u * (params.STANDOFF_AF / 2 + 0.05))      # plain flat facing u: clearance only


def test_pockets_are_empty_in_walls_and_in_the_fused_case(case):
    r_nut = params.STANDOFF_AF / 2 - params.STANDOFF_RIB_INTERF     # inscribed circle inside the ribs
    w = topcase.walls("left")
    for x, y in topcase.post_positions("left"):
        top, n, t = topcase.post_axis("left", x, y)
        seam = top - t * n
        for ang in np.linspace(0, 2 * np.pi, 12, endpoint=False):
            u = np.array([np.cos(ang), np.sin(ang), 0.0])
            u = u - n * np.dot(u, n)                       # in the plane perpendicular to the post axis
            u /= np.linalg.norm(u)
            pt = seam + n * 1.0 + u * (r_nut - 0.1)        # just inside the pocket wall
            assert not w.is_inside(tuple(pt)) and not case.is_inside(tuple(pt)), (x, y, ang)


def test_key_openings_cut_the_skin_square_for_every_switch():
    import outline
    cuts = topcase.key_cutouts("left")
    assert len(cuts) == 35                      # 29 main + 6 thumb keys
    skin = outline.top_skin("left")
    for c in cuts:
        skin = skin - c
    cut = outline.top_skin("left").volume - skin.volume
    assert cut == pytest.approx(len(cuts) * params.SWITCH_BODY**2 * params.PLATE_T, rel=1e-3)


def test_relief_pockets_clear_the_skin_of_main_and_thumb_board_parts():
    skin = topcase.top_skin_keyed("left")
    plain = outline.top_skin("left")
    for board in load_boards("left"):
        if board.label in ("main_board", "thumb_2x3"):
            assert analysis.interference_volume(plain, board) > 1.0      # without relief the parts hit the skin
            assert analysis.interference_volume(skin, board) == pytest.approx(0.0, abs=1e-6)


def test_relief_includes_both_2x10_socket_pin_rows():
    wide = [c for c in topcase.relief_cutouts("left") if c.bounding_box().size.X > 10]
    assert len(wide) == 2


def test_led_slots_join_each_plate_side_led_to_a_key_opening():
    slots = topcase.led_slots("left")
    assert len(slots) == 2                     # LD1, LD3 sit on the plate side in the left hand (LD2, LD4 are the alternates)
    keys = topcase.key_cutouts("left")
    for slot in slots:
        assert any(analysis.interference_volume(slot, k) > 0.5 for k in keys)


def test_thumb_end_wall_is_perpendicular_to_the_tilted_plate():
    _, n = outline.plate_plane("thumb_2x3", "left")
    fall = np.array(n[:2]) / np.hypot(n[0], n[1])
    vec = lambda v: np.array([v.X, v.Y, v.Z])
    planar = [f for f in topcase.walls("left").faces() if str(f.geom_type).endswith("PLANE") and f.area > 100 and vec(f.normal_at()) @ np.array([*fall, 0.0]) > 0.9 * np.cos(np.radians(20))]
    end = max(planar, key=lambda f: vec(f.center())[:2] @ fall)
    assert abs(vec(end.normal_at()) @ n) < 1e-3       # face normal lies in the plate plane


def test_wall_openings_for_usb_and_switch_sit_in_the_top_case_wall_with_wall_left_below():
    from placeholders import core_board_placeholders

    cuts = topcase.wall_openings("left")
    assert len(cuts) == 5                      # J4, J9, SW2 and the two LED holes
    for label, shape in core_board_placeholders("left").items():
        if label.startswith(("usb_", "switch_")):
            assert sum(analysis.interference_volume(c, shape) for c in cuts) > 0, label
    assert sum(analysis.interference_volume(c, topcase.walls("left")) for c in cuts) < 1e-3     # nothing left in the openings


def test_walls_end_bottom_recess_below_the_plate_outer_face():
    from build123d import Box, Pos
    from shapely.geometry import LineString

    w = topcase.walls("left")
    side = outline.case_outline_polygon("left").exterior.intersection(LineString([(-50, -60), (300, -60)]))
    x_far = min(p.x for p in side.geoms) + 1.0                # left wall (the right one is sheared near the thumb)
    probe = lambda z: w.is_inside((x_far, -60.0, z))
    bottom = topcase.floor_z("left", x_far, -60.0, -params.BOTTOM_RECESS)
    assert probe(bottom + 0.3) and not probe(bottom - 0.3)


@pytest.mark.parametrize("hand", ["left", "right"])
def test_tactile_dots_mark_the_middle_usb_and_the_switch_on_the_wall_outside(hand):
    cuts = topcase._opening_cuts(hand)
    bumps = topcase.tactile_bumps(hand)
    assert len(bumps) == len(params.TACTILE_BUMPS[hand]) == 2
    wall = topcase.walls(hand)
    for (label, where), dome in zip(params.TACTILE_BUMPS[hand], bumps):
        b, o = dome.bounding_box(), cuts[label].bounding_box()
        assert b.size.Y == pytest.approx(params.TACTILE_BUMP_H + 0.1, abs=0.02) and b.size.X == pytest.approx(params.TACTILE_BUMP_D, abs=0.4)
        cx, cz = (b.min.X + b.max.X) / 2, (b.min.Z + b.max.Z) / 2
        if where == "below":                                        # centred under the opening
            assert cx == pytest.approx((o.min.X + o.max.X) / 2, abs=0.01)
        else:                                                       # at the opening's mid height, beside it
            assert cz == pytest.approx((o.min.Z + o.max.Z) / 2, abs=0.01)
        assert dome.distance(cuts[label]) > 0.5                     # clear of the opening (plug entry)
        assert analysis.interference_volume(dome, wall) > 0.5         # fused with the wall
        assert wall.is_inside((cx, b.max.Y - 0.3, cz)) and not wall.is_inside((cx, b.max.Y + 0.05, cz))   # proud of the face
        for other in cuts.values():
            assert analysis.interference_volume(dome, other) < 1e-6
        for recess in topcase.switch_recess(hand):                  # and not eaten by the switch's chamfered dish
            assert analysis.interference_volume(dome, recess) < 1e-6


def test_usb_wall_openings_have_rounded_corners_like_the_receptacle_shell():
    cuts = topcase._opening_cuts("left")
    r = params.USB_C_FILLET + params.WALL_OPEN_CLEAR
    for label, cut in cuts.items():
        b = cut.bounding_box()
        mid_y = (b.min.Y + b.max.Y) / 2
        corner = (b.max.X - 0.15, mid_y, b.max.Z - 0.15)
        if label.startswith("usb_"):
            assert not cut.is_inside(corner)                                       # rounded off
            inset = r * (1 - 2 ** -0.5) + 0.05                                      # a point just inside the arc
            assert cut.is_inside((b.max.X - inset, mid_y, b.max.Z - inset))
            assert cut.is_inside(((b.min.X + b.max.X) / 2, mid_y, b.max.Z - 0.05))
        else:
            assert cut.is_inside(corner)                                           # the switch slot stays rectangular
