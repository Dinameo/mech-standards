"""
Parametric 3D CAD Model: MG996R 2-Jaw Parallel Servo Gripper (3D-Print Optimized)
Units: millimeters (mm)
"""

import json
import math
from pathlib import Path

import build123d as bd

# ==============================================================================
# MASTER PARAMETERS (Single Source of Truth for 3D Model & Engineering Drawings)
# ==============================================================================
PARAMS = {
    # Gear parameters (Involute Spur Gear, 1:1 ratio, FDM 3D-print optimized)
    "gear_module": 1.5,
    "gear_teeth": 18,
    "pressure_angle_deg": 20.0,
    "gear_pitch_dia": 27.0,         # m * Z
    "gear_tip_dia": 30.0,           # (Z + 2) * m
    "gear_root_dia": 23.25,         # (Z - 2.5) * m
    "gear_center_dist": 27.4,       # +0.4 mm backlash clearance for FDM
    "gear_half_cd": 13.7,           # X coordinate of gear centers: (-13.7, 0) and (+13.7, 0)
    "gear_thickness": 6.0,

    # 4-bar parallel linkage kinematics
    "arm_length": 42.0,             # Center-to-center length of crank arm & parallel link
    "link_dx": 19.0,                # X offset from gear pivot to parallel link pivot
    "link_dy": -11.0,               # Y offset from gear pivot to parallel link pivot
    "link_width": 9.0,
    "link_boss_r": 5.5,
    "link_thickness": 6.0,

    # Stroke angles (measured outward from +Y axis)
    "theta_closed_deg": 8.0,        # Min jaw opening (~0.1 mm)
    "theta_neutral_deg": 35.0,      # Assembly display pose (~36.6 mm opening)
    "theta_open_deg": 65.0,         # Max jaw opening (~64.5 mm)

    # Jaw geometry
    "jaw_inner_offset_x": 19.5,     # Distance from Q_inner to inner gripping face
    "jaw_plate_t": 5.0,             # Pivot plate thickness (Z = 11.8 .. 16.8)
    "jaw_pad_len": 32.0,            # Gripping pad length along +Y
    "jaw_pad_width": 10.0,          # Gripping pad thickness along X
    "jaw_pad_height": 16.8,         # Full gripping pad height (Z = 0.0 .. 16.8)

    # Z-stacking
    "base_t": 5.0,                  # Z = 0.0 .. 5.0
    "servo_collar_h": 4.5,          # Z = -4.5 .. 0.0 (underside collar for MG996R flange)
    "thrust_ring_h": 0.4,           # Z = 5.0 .. 5.4 and 11.4 .. 11.8
    "gear_z0": 5.4,                 # Z = 5.4 .. 11.4
    "top_plate_z0": 11.8,           # Z = 11.8 .. 15.8
    "top_plate_t": 4.0,

    # Fasteners & 3D-print clearances
    "m3_clearance_dia": 3.4,        # M3 pivot/mounting through hole
    "m4_clearance_dia": 4.4,        # M4 robot-arm mounting through hole
    "servo_access_dia": 8.0,        # Access hole in Top Plate for servo horn screw

    # MG996R standard servo dimensions (with 3D-print cutout clearance)
    "servo_cutout_w": 20.4,         # Nominal 19.7 + 0.7 clearance
    "servo_cutout_l": 41.4,         # Nominal 40.7 + 0.7 clearance
    "servo_shaft_from_front": 10.35,# Shaft offset from front edge of cutout
    "servo_hole_pitch_x": 10.0,
    "servo_hole_pitch_y": 49.5,

    # Spacer pillar coordinates (connecting Base Plate to Top Retainer Plate)
    "pillar_1": (18.0, -24.0),
    "pillar_2": (-32.7, -28.0),
    "pillar_dia": 8.4,

    # Robot arm mounting holes on rear flange of Base Plate
    "mount_y": -43.0,
    "mount_pitch_x": 30.0,
}

# Derived coordinates
P_GEAR_L = (-PARAMS["gear_half_cd"], 0.0)
P_GEAR_R = (PARAMS["gear_half_cd"], 0.0)
P_LINK_L = (-PARAMS["gear_half_cd"] - PARAMS["link_dx"], PARAMS["link_dy"])  # (-32.7, -11.0)
P_LINK_R = (PARAMS["gear_half_cd"] + PARAMS["link_dx"], PARAMS["link_dy"])   # (+32.7, -11.0)


def jaw_pivots(theta_deg: float, side: str = "R"):
    """Return (Q_inner, Q_outer) for given angle and side ('L' or 'R')."""
    rad = math.radians(theta_deg)
    s = 1.0 if side == "R" else -1.0
    p_gear = P_GEAR_R if side == "R" else P_GEAR_L
    p_link = P_LINK_R if side == "R" else P_LINK_L
    dx = s * PARAMS["arm_length"] * math.sin(rad)
    dy = PARAMS["arm_length"] * math.cos(rad)
    q_inner = (p_gear[0] + dx, p_gear[1] + dy)
    q_outer = (p_link[0] + dx, p_link[1] + dy)
    return q_inner, q_outer


def jaw_opening(theta_deg: float) -> float:
    q_in_r, _ = jaw_pivots(theta_deg, "R")
    face_x = q_in_r[0] - PARAMS["jaw_inner_offset_x"]
    return 2.0 * face_x


# ==============================================================================
# INVOLUTE SPUR GEAR 2D PROFILE
# ==============================================================================
def make_involute_gear_face(
    module: float = PARAMS["gear_module"],
    teeth: int = PARAMS["gear_teeth"],
    pressure_angle_deg: float = PARAMS["pressure_angle_deg"],
    backlash_rad_factor: float = 0.03,
    phase_deg: float = 0.0,
) -> bd.Face:
    """Create an accurate 2D involute spur gear Face centered at (0, 0)."""
    alpha = math.radians(pressure_angle_deg)
    rp = 0.5 * module * teeth
    rb = rp * math.cos(alpha)
    ra = rp + 1.0 * module
    rf = rp - 1.25 * module

    pitch_angle = 2.0 * math.pi / teeth
    # Half tooth angular thickness at pitch circle (with slight backlash thinning for 3D print)
    half_tooth_pitch = (math.pi / (2.0 * teeth)) * (1.0 - backlash_rad_factor)
    inv_alpha = math.tan(alpha) - alpha
    half_tooth_base = half_tooth_pitch + inv_alpha

    # Parameter t_max where involute reaches tip radius ra
    t_max = math.sqrt((ra / rb) ** 2 - 1.0)
    n_pts = 7

    pts = []
    phase = math.radians(phase_deg)
    for i in range(teeth):
        center_ang = phase + i * pitch_angle

        # Root start point (right side of previous space -> right flank of tooth i)
        r_flank_start_ang = center_ang - half_tooth_base
        # Slight root fillet transition
        pts.append((rf * math.cos(r_flank_start_ang - 0.03), rf * math.sin(r_flank_start_ang - 0.03)))
        if rb > rf:
            pts.append((rf * math.cos(r_flank_start_ang), rf * math.sin(r_flank_start_ang)))

        # Right involute flank (from base circle to tip circle)
        for k in range(n_pts + 1):
            t = t_max * (k / n_pts)
            r = rb * math.sqrt(1.0 + t * t)
            inv_t = t - math.atan(t)
            ang = center_ang - half_tooth_base + inv_t
            pts.append((r * math.cos(ang), r * math.sin(ang)))

        # Left involute flank (from tip circle down to base circle)
        for k in range(n_pts, -1, -1):
            t = t_max * (k / n_pts)
            r = rb * math.sqrt(1.0 + t * t)
            inv_t = t - math.atan(t)
            ang = center_ang + half_tooth_base - inv_t
            pts.append((r * math.cos(ang), r * math.sin(ang)))

        l_flank_end_ang = center_ang + half_tooth_base
        if rb > rf:
            pts.append((rf * math.cos(l_flank_end_ang), rf * math.sin(l_flank_end_ang)))
        pts.append((rf * math.cos(l_flank_end_ang + 0.03), rf * math.sin(l_flank_end_ang + 0.03)))

    pts.append(pts[0])
    wire = bd.Wire.make_polygon([bd.Vector(x, y, 0) for x, y in pts])
    return bd.Face(wire)


# ==============================================================================
# PART 1: BASE PLATE / SERVO MOUNT
# ==============================================================================
def build_base_plate() -> bd.Part:
    t = PARAMS["base_t"]
    collar_h = PARAMS["servo_collar_h"]
    tr_h = PARAMS["thrust_ring_h"]
    m3 = PARAMS["m3_clearance_dia"]
    m4 = PARAMS["m4_clearance_dia"]

    # Servo cutout center
    sc_x = P_GEAR_L[0]                                        # -13.7
    sc_y = PARAMS["servo_shaft_from_front"] - PARAMS["servo_cutout_l"] / 2.0  # -10.35

    with bd.BuildPart() as bp:
        # Main base plate outline (clean ergonomic polygon with generous fillets)
        with bd.BuildSketch():
            # Hull around key functional regions
            with bd.Locations(P_GEAR_L, P_GEAR_R):
                bd.Circle(14.5)
            with bd.Locations(P_LINK_L, P_LINK_R):
                bd.Circle(8.0)
            with bd.Locations(PARAMS["pillar_1"], PARAMS["pillar_2"]):
                bd.Circle(7.0)
            # Servo area & rear mounting flange
            with bd.Locations((sc_x - 10.0, sc_y + 24.0), (sc_x + 10.0, sc_y + 24.0),
                              (sc_x - 10.0, sc_y - 24.0), (sc_x + 10.0, sc_y - 24.0)):
                bd.Circle(5.0)
            with bd.Locations((-20.0, PARAMS["mount_y"]), (20.0, PARAMS["mount_y"])):
                bd.Circle(6.0)
            bd.make_hull()
        bd.extrude(amount=t)

        # Underside servo standoff collar (Z = -4.5 .. 0.0) around servo body & flange
        with bd.BuildSketch(bd.Plane.XY), bd.Locations((sc_x, sc_y)):
            bd.RectangleRounded(28.0, 57.5, 4.0)
        bd.extrude(amount=-collar_h)

        # Thrust rings on top face (Z = 5.0 .. 5.4) around non-servo pivot holes
        with bd.BuildSketch(bd.Plane.XY.offset(t)), bd.Locations(P_GEAR_R, P_LINK_L, P_LINK_R):
            bd.Circle(4.2)
        bd.extrude(amount=tr_h)

        # Two integral spacer pillars (Z = 5.0 .. 11.8) supporting Top Retainer Plate
        pillar_h = PARAMS["top_plate_z0"] - t  # 6.8 mm
        with bd.BuildSketch(bd.Plane.XY.offset(t)), bd.Locations(PARAMS["pillar_1"], PARAMS["pillar_2"]):
            bd.Circle(PARAMS["pillar_dia"] / 2.0)
        bd.extrude(amount=pillar_h)

        # Cutout for MG996R servo body (through plate and collar)
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations((sc_x, sc_y)):
            bd.RectangleRounded(PARAMS["servo_cutout_w"], PARAMS["servo_cutout_l"], 1.0)
        bd.extrude(amount=-(t + collar_h + 2.0), mode=bd.Mode.SUBTRACT)

        # 4x MG996R mounting holes (M3)
        sx_off = PARAMS["servo_hole_pitch_x"] / 2.0
        sy_off = PARAMS["servo_hole_pitch_y"] / 2.0
        servo_holes = [
            (sc_x - sx_off, sc_y + sy_off),
            (sc_x + sx_off, sc_y + sy_off),
            (sc_x - sx_off, sc_y - sy_off),
            (sc_x + sx_off, sc_y - sy_off),
        ]
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations(*servo_holes):
            bd.Circle(m3 / 2.0)
        bd.extrude(amount=-(t + collar_h + 2.0), mode=bd.Mode.SUBTRACT)

        # Pivot holes (Driven Gear + 2 Parallel Links) & Spacer Pillar holes (M3)
        m3_holes = [P_GEAR_R, P_LINK_L, P_LINK_R, PARAMS["pillar_1"], PARAMS["pillar_2"]]
        with bd.BuildSketch(bd.Plane.XY.offset(PARAMS["top_plate_z0"] + 1.0)), bd.Locations(*m3_holes):
            bd.Circle(m3 / 2.0)
        bd.extrude(amount=-(PARAMS["top_plate_z0"] + collar_h + 2.0), mode=bd.Mode.SUBTRACT)

        # 2x Rear robot-arm mounting holes (M4)
        m4_holes = [
            (-PARAMS["mount_pitch_x"] / 2.0, PARAMS["mount_y"]),
            (PARAMS["mount_pitch_x"] / 2.0, PARAMS["mount_y"]),
        ]
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations(*m4_holes):
            bd.Circle(m4 / 2.0)
        bd.extrude(amount=-(t + collar_h + 2.0), mode=bd.Mode.SUBTRACT)

    part = bp.part
    part.label = "Base_Plate"
    part.color = bd.Color("#3a4454")
    return part


# ==============================================================================
# PART 2: TOP RETAINER PLATE
# ==============================================================================
def build_top_retainer_plate() -> bd.Part:
    z0 = PARAMS["top_plate_z0"]
    t = PARAMS["top_plate_t"]
    tr_h = PARAMS["thrust_ring_h"]
    m3 = PARAMS["m3_clearance_dia"]

    with bd.BuildPart() as bp:
        with bd.BuildSketch(bd.Plane.XY.offset(z0)):
            with bd.Locations(P_GEAR_L, P_GEAR_R):
                bd.Circle(9.5)
            with bd.Locations(P_LINK_L, P_LINK_R):
                bd.Circle(7.0)
            with bd.Locations(PARAMS["pillar_1"], PARAMS["pillar_2"]):
                bd.Circle(6.5)
            bd.make_hull()
        bd.extrude(amount=t)

        # Underside thrust rings (Z = 11.4 .. 11.8) at pivot holes
        with bd.BuildSketch(bd.Plane.XY.offset(z0)), bd.Locations(P_GEAR_R, P_LINK_L, P_LINK_R):
            bd.Circle(4.2)
        bd.extrude(amount=-tr_h)

        # Center weight-reduction cutout (clear of all holes)
        with bd.BuildSketch(bd.Plane.XY.offset(z0 + t + 1.0)), bd.Locations((-7.0, -17.0)):
            bd.SlotOverall(20.0, 9.0, rotation=0)
        bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

        # Servo screw access hole at Drive Gear center
        with bd.BuildSketch(bd.Plane.XY.offset(z0 + t + 1.0)), bd.Locations(P_GEAR_L):
            bd.Circle(PARAMS["servo_access_dia"] / 2.0)
        bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

        # M3 through-holes (3 pivots + 2 pillars)
        m3_holes = [P_GEAR_R, P_LINK_L, P_LINK_R, PARAMS["pillar_1"], PARAMS["pillar_2"]]
        with bd.BuildSketch(bd.Plane.XY.offset(z0 + t + 1.0)), bd.Locations(*m3_holes):
            bd.Circle(m3 / 2.0)
        bd.extrude(amount=-(t + tr_h + 2.0), mode=bd.Mode.SUBTRACT)

    part = bp.part
    part.label = "Top_Retainer_Plate"
    part.color = bd.Color("#4f5d75")
    return part


# ==============================================================================
# PART 3 & 4: DRIVE GEAR (LEFT) AND DRIVEN GEAR (RIGHT) WITH INTEGRAL CRANK ARM
# ==============================================================================
def build_gear_with_crank(is_drive: bool = True) -> bd.Part:
    """
    Build Drive Gear (Left, is_drive=True) or Driven Gear (Right, is_drive=False)
    in its own LOCAL coordinates:
    - Gear center at (0, 0, 0), bottom at Z = 0, top at Z = gear_thickness (6.0 mm).
    - Crank arm extends along +Y from (0, 0) to (0, arm_length = 42.0).
    In assembly, Drive Gear is rotated by +theta around Z and moved to P_GEAR_L;
    Driven Gear is rotated by -theta around Z and moved to P_GEAR_R.
    """
    t = PARAMS["gear_thickness"]
    L = PARAMS["arm_length"]
    w = PARAMS["link_width"]
    r_tip = PARAMS["link_boss_r"]
    m3 = PARAMS["m3_clearance_dia"]

    # Phase:
    # Drive Gear (Left) has tooth centered at +X (0 deg) when theta = 0.
    # Driven Gear (Right) meshes at -X (180 deg) when theta = 0, so needs +10 deg (half pitch) phase!
    # Wait: When Drive rotates by +theta (CCW, arm swings to -X) and Driven rotates by -theta (CW, arm swings to +X),
    # at theta=0 Drive tooth at 0 deg meets Driven space at 180 deg -> phase_deg = 10.0 on Driven!
    # Check: as theta increases, Drive tooth moves to +theta, Driven tooth moves to 180 - theta -> perfect meshing!
    phase_deg = 0.0 if is_drive else (180.0 / PARAMS["gear_teeth"])

    gear_face = make_involute_gear_face(phase_deg=phase_deg)

    with bd.BuildPart() as bp:
        # 1. Extrude involute gear
        bd.extrude(gear_face, amount=t)

        # 2. Integral crank arm extending along +Y to (0, L)
        with bd.BuildSketch():
            with bd.Locations((0.0, L / 2.0)):
                bd.Rectangle(w, L)
            with bd.Locations((0.0, L)):
                bd.Circle(r_tip)
            with bd.Locations((0.0, 0.0)):
                bd.Circle(10.5)
        bd.extrude(amount=t)

        # 3. Tip pivot hole (M3) at (0, L)
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations((0.0, L)):
            bd.Circle(m3 / 2.0)
        bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

        # 4. Weight-reduction slot along crank arm (clear of gear root and tip boss)
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations((0.0, 26.5)):
            bd.SlotOverall(14.0, 3.6, rotation=90)
        bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

        # 5. Center hub features
        if is_drive:
            # MG996R servo horn recess on underside (Z = 0.0 .. 2.4 mm):
            # Standard 2-arm / round MG996R horn hub (Ø9.0 mm boss + 2-arm slot 30x6.2 mm or Ø20.4 mm round disc)
            # We use a Ø20.4 mm x 2.2 mm deep circular recess for standard MG996R round servo horn
            # plus 4x Ø2.2 mm self-tapping screw holes on Ø14.0 mm bolt circle, and Ø6.2 mm center spline clearance!
            with bd.BuildSketch(bd.Plane.XY.offset(-0.5)):
                bd.Circle(10.2)  # Ø20.4 mm round horn pocket
            bd.extrude(amount=2.7, mode=bd.Mode.SUBTRACT)

            # Center hole for M3 servo horn screw (Ø6.2 mm)
            with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)):
                bd.Circle(3.1)
            bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

            # 4x M2 horn mounting holes on Ø14.0 mm PCD (at 45, 135, 225, 315 deg)
            horn_holes = [
                (7.0 * math.cos(math.radians(a)), 7.0 * math.sin(math.radians(a)))
                for a in (45, 135, 225, 315)
            ]
            with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations(*horn_holes):
                bd.Circle(1.1)  # Ø2.2 mm for M2 screws into servo horn
            bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)
        else:
            # Driven gear: simple M3 pivot bore (Ø3.4 mm)
            with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)):
                bd.Circle(m3 / 2.0)
            bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

    part = bp.part
    part.label = "Drive_Gear" if is_drive else "Driven_Gear"
    part.color = bd.Color("#e07a5f" if is_drive else "#f2cc8f")
    return part


# ==============================================================================
# PART 5: PARALLEL LINK (QTY: 2 IDENTICAL)
# ==============================================================================
def build_parallel_link() -> bd.Part:
    """
    Local coordinates:
    - Pivot 1 at (0, 0), Pivot 2 at (0, L = 42.0), Z = 0 .. 6.0 mm.
    """
    L = PARAMS["arm_length"]
    w = PARAMS["link_width"]
    r_tip = PARAMS["link_boss_r"]
    t = PARAMS["link_thickness"]
    m3 = PARAMS["m3_clearance_dia"]

    with bd.BuildPart() as bp:
        with bd.BuildSketch():
            with bd.Locations((0.0, L / 2.0)):
                bd.Rectangle(w, L)
            with bd.Locations((0.0, 0.0), (0.0, L)):
                bd.Circle(r_tip)
        bd.extrude(amount=t)

        # Two M3 pivot holes
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations((0.0, 0.0), (0.0, L)):
            bd.Circle(m3 / 2.0)
        bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

        # Central weight-reduction slot
        with bd.BuildSketch(bd.Plane.XY.offset(t + 1.0)), bd.Locations((0.0, L / 2.0)):
            bd.SlotOverall(22.0, 3.6, rotation=90)
        bd.extrude(amount=-(t + 2.0), mode=bd.Mode.SUBTRACT)

    part = bp.part
    part.label = "Parallel_Link"
    part.color = bd.Color("#81b29a")
    return part


# ==============================================================================
# PART 6: GRIPPER JAW (LEFT & RIGHT MIRROR PAIR)
# ==============================================================================
def build_gripper_jaw(side: str = "R") -> bd.Part:
    """
    Build Right Jaw (side='R') in local coordinates where:
    - Inner pivot hole (Q_inner) is at (0, 0)
    - Outer pivot hole (Q_outer) is at (+19.0, -11.0)
    - Inner gripping face is at X = -19.5 mm (facing -X toward centerline)
    - Z = 0.0 .. 16.8 mm (full gripping pad), pivot plate Z = 11.8 .. 16.8 mm.
    Left Jaw (side='L') is exact mirror across YZ plane (X -> -X).
    """
    dx = PARAMS["link_dx"]               # 19.0
    dy = PARAMS["link_dy"]               # -11.0
    in_off = PARAMS["jaw_inner_offset_x"]# 19.5
    plate_z0 = PARAMS["top_plate_z0"]    # 11.8
    plate_t = PARAMS["jaw_plate_t"]      # 5.0 -> top at 16.8
    pad_h = PARAMS["jaw_pad_height"]     # 16.8
    pad_w = PARAMS["jaw_pad_width"]      # 10.0
    pad_l = PARAMS["jaw_pad_len"]        # 32.0
    m3 = PARAMS["m3_clearance_dia"]

    # Pad spans X: [-19.5, -9.5], Y: [+10.0, +42.0], Z: [0.0, 16.8]
    pad_y0 = 10.0
    pad_xc = -in_off + pad_w / 2.0       # -14.5
    pad_yc = pad_y0 + pad_l / 2.0        # +26.0

    with bd.BuildPart() as bp:
        # 1. Upper pivot plate (Z = 11.8 .. 16.8) connecting Q_inner, Q_outer, and top of gripping pad
        with bd.BuildSketch(bd.Plane.XY.offset(plate_z0)):
            with bd.Locations((0.0, 0.0), (dx, dy)):
                bd.Circle(6.0)
            with bd.Locations((pad_xc - pad_w / 2.0 + 3.0, pad_y0 + 3.0),
                              (pad_xc + pad_w / 2.0 - 3.0, pad_y0 + 3.0)):
                bd.Circle(3.0)
            bd.make_hull()
        bd.extrude(amount=plate_t)

        # 2. Full-height gripping finger pad (Z = 0.0 .. 16.8)
        with bd.BuildSketch(bd.Plane.XY), bd.Locations((pad_xc, pad_yc)):
            bd.RectangleRounded(pad_w, pad_l, 2.0)
        bd.extrude(amount=pad_h)

        # 3. Structural gusset rib connecting pad back to pivot plate (Z = 11.8 .. 16.8)
        with bd.BuildSketch(bd.Plane.XY.offset(plate_z0)), bd.Locations((-7.0, 14.0)):
            bd.Rectangle(14.0, 12.0)
        bd.extrude(amount=plate_t)

        # 4. Anti-slip serrations / V-grooves on inner gripping face (X = -19.5)
        # 5 vertical triangular grooves along Y from 14 to 38 mm
        with bd.BuildSketch(bd.Plane.XY.offset(-1.0)):
            for gy in (15.0, 20.5, 26.0, 31.5, 37.0):
                pts = [
                    (-in_off - 0.5, gy - 1.6),
                    (-in_off + 1.4, gy),
                    (-in_off - 0.5, gy + 1.6),
                ]
                bd.Polygon(*pts, align=None)
        bd.extrude(amount=pad_h + 2.0, mode=bd.Mode.SUBTRACT)

        # 5. Two M3 pivot holes at (0, 0) and (dx, dy)
        with bd.BuildSketch(bd.Plane.XY.offset(plate_z0 + plate_t + 1.0)), bd.Locations((0.0, 0.0), (dx, dy)):
            bd.Circle(m3 / 2.0)
        bd.extrude(amount=-(plate_t + 2.0), mode=bd.Mode.SUBTRACT)

    part = bp.part
    if side == "L":
        part = part.mirror(bd.Plane.YZ)
        part.label = "Gripper_Jaw_L"
    else:
        part.label = "Gripper_Jaw_R"
    part.color = bd.Color("#3d5a80")
    return part


# ==============================================================================
# COTS REFERENCE MODEL: MG996R SERVO (For Assembly Visualization & Clearance Check)
# ==============================================================================
def build_mg996r_reference() -> bd.Part:
    """
    Standard MG996R servo reference envelope positioned directly in assembly coordinates:
    - Output shaft at P_GEAR_L = (-13.7, 0.0)
    - Flange top at Z = -4.5 mm (bolted to underside of Base Plate collar)
    """
    sc_x = P_GEAR_L[0]
    sc_y = PARAMS["servo_shaft_from_front"] - PARAMS["servo_cutout_l"] / 2.0
    z_flange_top = -PARAMS["servo_collar_h"]  # -4.5

    with bd.BuildPart() as bp:
        # Main body: 19.7 x 40.7 x 38.0 (bottom at -4.5 - 29.0 = -33.5, top at -4.5 + 9.0 = +4.5)
        with bd.BuildSketch(bd.Plane.XY.offset(z_flange_top - 29.0)), bd.Locations((sc_x, sc_y)):
            bd.RectangleRounded(19.7, 40.7, 1.0)
        bd.extrude(amount=38.0)

        # Mounting flange: 20.0 x 54.0 x 2.5 (Z = -7.0 .. -4.5)
        with bd.BuildSketch(bd.Plane.XY.offset(z_flange_top - 2.5)), bd.Locations((sc_x, sc_y)):
            bd.RectangleRounded(20.0, 54.0, 1.5)
        bd.extrude(amount=2.5)

        # Output spline shaft boss (Z = +4.5 .. +9.0)
        with bd.BuildSketch(bd.Plane.XY.offset(z_flange_top + 9.0)), bd.Locations(P_GEAR_L):
            bd.Circle(3.0)
        bd.extrude(amount=4.5)

    part = bp.part
    part.label = "MG996R_Servo_COTS"
    part.color = bd.Color("#22252a")
    return part


# ==============================================================================
# FULL ASSEMBLY AT ANY ANGLE THETA
# ==============================================================================
def build_assembly(theta_deg: float = PARAMS["theta_neutral_deg"], include_servo: bool = True):
    """Build and position all parts at angle theta_deg. Returns dict of positioned parts + Compound."""
    base = build_base_plate()
    top = build_top_retainer_plate()

    drive_local = build_gear_with_crank(is_drive=True)
    driven_local = build_gear_with_crank(is_drive=False)
    link_local = build_parallel_link()
    jaw_r_local = build_gripper_jaw("R")
    jaw_l_local = build_gripper_jaw("L")

    z_gear = PARAMS["gear_z0"]

    # Position Drive Gear (Left): rotate +theta (CCW -> arm goes to -X/+Y), translate to (P_GEAR_L, z_gear)
    drive_pos = drive_local.rotate(bd.Axis.Z, theta_deg).translate((P_GEAR_L[0], P_GEAR_L[1], z_gear))
    drive_pos.label = "Drive_Gear"

    # Position Driven Gear (Right): rotate -theta (CW -> arm goes to +X/+Y), translate to (P_GEAR_R, z_gear)
    driven_pos = driven_local.rotate(bd.Axis.Z, -theta_deg).translate((P_GEAR_R[0], P_GEAR_R[1], z_gear))
    driven_pos.label = "Driven_Gear"

    # Position Parallel Links
    link_l_pos = link_local.rotate(bd.Axis.Z, theta_deg).translate((P_LINK_L[0], P_LINK_L[1], z_gear))
    link_l_pos.label = "Parallel_Link_L"

    link_r_pos = link_local.rotate(bd.Axis.Z, -theta_deg).translate((P_LINK_R[0], P_LINK_R[1], z_gear))
    link_r_pos.label = "Parallel_Link_R"

    # Position Jaws at Q_inner (pure translation, zero rotation!)
    q_in_l, _ = jaw_pivots(theta_deg, "L")
    q_in_r, _ = jaw_pivots(theta_deg, "R")

    jaw_l_pos = jaw_l_local.translate((q_in_l[0], q_in_l[1], 0.0))
    jaw_l_pos.label = "Gripper_Jaw_L"

    jaw_r_pos = jaw_r_local.translate((q_in_r[0], q_in_r[1], 0.0))
    jaw_r_pos.label = "Gripper_Jaw_R"

    parts = {
        "Base_Plate": base,
        "Top_Retainer_Plate": top,
        "Drive_Gear": drive_pos,
        "Driven_Gear": driven_pos,
        "Parallel_Link_L": link_l_pos,
        "Parallel_Link_R": link_r_pos,
        "Gripper_Jaw_L": jaw_l_pos,
        "Gripper_Jaw_R": jaw_r_pos,
    }
    if include_servo:
        parts["MG996R_Servo_COTS"] = build_mg996r_reference()

    assy = bd.Compound(children=list(parts.values()), label="Servo_Gripper_Assembly")
    local_parts = {
        "Base_Plate": base,
        "Top_Retainer_Plate": top,
        "Drive_Gear": drive_local,
        "Driven_Gear": driven_local,
        "Parallel_Link": link_local,
        "Gripper_Jaw_R": jaw_r_local,
        "Gripper_Jaw_L": jaw_l_local,
    }
    return assy, parts, local_parts


# ==============================================================================
# INTERFERENCE & KINEMATICS VERIFICATION
# ==============================================================================
def verify_interferences():
    print("=== KINEMATICS & INTERFERENCE VERIFICATION ===")
    for name, th in [
        ("CLOSED", PARAMS["theta_closed_deg"]),
        ("NEUTRAL", PARAMS["theta_neutral_deg"]),
        ("OPEN", PARAMS["theta_open_deg"]),
    ]:
        _, parts, _ = build_assembly(th, include_servo=True)
        opening = jaw_opening(th)
        print(f"\nPose {name} (theta={th} deg) -> Jaw Opening = {opening:.2f} mm")

        names = list(parts.keys())
        collisions = 0
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                n1, n2 = names[i], names[j]
                # Skip known servo shaft entering drive gear spline hole (clearance check still good)
                bb1 = parts[n1].bounding_box()
                bb2 = parts[n2].bounding_box()
                # Quick AABB overlap check
                if (bb1.max.X < bb2.min.X or bb2.max.X < bb1.min.X or
                    bb1.max.Y < bb2.min.Y or bb2.max.Y < bb1.min.Y or
                    bb1.max.Z < bb2.min.Z or bb2.max.Z < bb1.min.Z):
                    continue
                inter = parts[n1].intersect(parts[n2])
                vol = inter.volume if inter else 0.0
                if vol > 0.05:  # > 0.05 mm^3
                    print(f"  [COLLISION] {n1} <-> {n2}: volume = {vol:.3f} mm^3")
                    collisions += 1
        if collisions == 0:
            print(f"  [PASS] Zero collisions detected across all {len(names)} parts!")


# ==============================================================================
# EXPORT 3D FILES (STEP, STL, GLB)
# ==============================================================================
def export_all(out_root: Path):
    step_dir = out_root / "3d" / "step"
    stl_dir = out_root / "3d" / "stl"
    glb_dir = out_root / "3d" / "glb"
    for d in (step_dir, stl_dir, glb_dir):
        d.mkdir(parents=True, exist_ok=True)

    assy, _parts, local_parts = build_assembly(PARAMS["theta_neutral_deg"], include_servo=True)
    assy_closed, _, _ = build_assembly(PARAMS["theta_closed_deg"], include_servo=True)
    assy_open, _, _ = build_assembly(PARAMS["theta_open_deg"], include_servo=True)

    # Export assemblies
    bd.export_step(assy, str(step_dir / "Servo_Gripper_Assembly.step"))
    bd.export_gltf(assy, str(glb_dir / "Servo_Gripper_Assembly.glb"), binary=True)
    bd.export_stl(assy, str(stl_dir / "Servo_Gripper_Assembly_Reference.stl"))

    # Export individual manufactured parts (in print-ready flat orientation!)
    summary = {"parts": {}, "assembly": {}}
    for pname, part in local_parts.items():
        bd.export_step(part, str(step_dir / f"{pname}.step"))
        bd.export_stl(part, str(stl_dir / f"{pname}.stl"))
        bb = part.bounding_box()
        summary["parts"][pname] = {
            "bbox_mm": [round(bb.size.X, 2), round(bb.size.Y, 2), round(bb.size.Z, 2)],
            "volume_cm3": round(part.volume / 1000.0, 2),
        }

    bb_n = assy.bounding_box()
    bb_c = assy_closed.bounding_box()
    bb_o = assy_open.bounding_box()
    summary["assembly"] = {
        "neutral_bbox_mm": [round(bb_n.size.X, 2), round(bb_n.size.Y, 2), round(bb_n.size.Z, 2)],
        "closed_bbox_mm": [round(bb_c.size.X, 2), round(bb_c.size.Y, 2), round(bb_c.size.Z, 2)],
        "open_bbox_mm": [round(bb_o.size.X, 2), round(bb_o.size.Y, 2), round(bb_o.size.Z, 2)],
        "jaw_opening_min_mm": round(jaw_opening(PARAMS["theta_closed_deg"]), 2),
        "jaw_opening_neutral_mm": round(jaw_opening(PARAMS["theta_neutral_deg"]), 2),
        "jaw_opening_max_mm": round(jaw_opening(PARAMS["theta_open_deg"]), 2),
    }

    with open(out_root / "design_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== EXPORT SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    out_root = Path(__file__).resolve().parent.parent
    verify_interferences()
    export_all(out_root)
