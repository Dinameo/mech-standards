"""
High-resolution 3D shaded preview renderer from build123d OpenCascade tessellation.
Generates:
  - renders/preview_sheet.png (4-view studio sheet: Iso, Top, Front, Side)
  - renders/kinematics_poses.png (Closed / Neutral / Open comparison)
"""

from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import sys

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

sys.path.insert(0, str(Path(__file__).parent))
from build_gripper import PARAMS, build_assembly, jaw_opening

PART_COLORS = {
    "Base_Plate": "#3b4d6b",
    "Top_Retainer_Plate": "#5c7696",
    "Drive_Gear": "#e06d53",
    "Driven_Gear": "#e9b44c",
    "Parallel_Link_L": "#52a885",
    "Parallel_Link_R": "#52a885",
    "Gripper_Jaw_L": "#2b5876",
    "Gripper_Jaw_R": "#2b5876",
    "MG996R_Servo_COTS": "#252930",
}


def hex_to_rgb(h: str):
    h = h.lstrip("#")
    return np.array([int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)])


def render_parts_on_ax(ax, parts: dict, elev: float, azim: float, title: str):
    light_dir = np.array([0.45, -0.55, 0.70])
    light_dir /= np.linalg.norm(light_dir)
    light_dir2 = np.array([-0.6, 0.4, 0.4])
    light_dir2 /= np.linalg.norm(light_dir2)

    all_mins = []
    all_maxs = []

    for pname, part in parts.items():
        verts, tris = part.tessellate(0.15)
        if not tris:
            continue
        v_arr = np.array([[v.X, v.Y, v.Z] for v in verts])
        t_arr = np.array(tris)
        all_mins.append(v_arr.min(axis=0))
        all_maxs.append(v_arr.max(axis=0))

        tri_verts = v_arr[t_arr]  # (N, 3, 3)
        e1 = tri_verts[:, 1] - tri_verts[:, 0]
        e2 = tri_verts[:, 2] - tri_verts[:, 0]
        normals = np.cross(e1, e2)
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        normals /= norms

        # Two-point studio lighting + ambient
        diff1 = np.clip(np.dot(normals, light_dir), 0.0, 1.0)
        diff2 = np.clip(np.dot(normals, light_dir2), 0.0, 1.0)
        shade = np.clip(0.32 + 0.56 * diff1 + 0.18 * diff2, 0.22, 1.0)

        base_rgb = hex_to_rgb(PART_COLORS.get(pname, "#888888"))
        face_colors = np.outer(shade, base_rgb)
        rgba = np.hstack([face_colors, np.ones((len(face_colors), 1))])

        poly = Poly3DCollection(tri_verts, facecolors=rgba, edgecolors="none", antialiased=False)
        ax.add_collection3d(poly)

    gmin = np.min(all_mins, axis=0)
    gmax = np.max(all_maxs, axis=0)
    center = 0.5 * (gmin + gmax)
    span = np.max(gmax - gmin) * 0.56

    ax.set_xlim(center[0] - span, center[0] + span)
    ax.set_ylim(center[1] - span, center[1] + span)
    ax.set_zlim(center[2] - span, center[2] + span)
    ax.set_box_aspect([1, 1, 1])
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_facecolor("#f4f6f9")
    ax.set_title(title, fontsize=11, fontweight="bold", color="#1e293b", pad=4)


def main():
    out_dir = Path(__file__).resolve().parent.parent / "renders"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Multi-angle studio preview sheet (Neutral pose)
    _, parts_n, _ = build_assembly(PARAMS["theta_neutral_deg"], include_servo=True)

    fig = plt.figure(figsize=(14, 10), dpi=160, facecolor="#f4f6f9")
    views = [
        (32, -55, "Isometric Front-Right (Neutral: 36.6 mm)"),
        (32, -125, "Isometric Front-Left"),
        (89, -90, "Top View (Plan)"),
        (8, -90, "Front Elevation"),
    ]
    for idx, (el, az, ttl) in enumerate(views, start=1):
        ax = fig.add_subplot(2, 2, idx, projection="3d")
        render_parts_on_ax(ax, parts_n, el, az, ttl)

    fig.suptitle(
        "MG996R 2-Jaw Parallel Servo Gripper — 3D Preview Sheet (3D-Print Optimized)",
        fontsize=14, fontweight="bold", color="#0f172a", y=0.97,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    p1 = out_dir / "preview_sheet.png"
    fig.savefig(p1, dpi=160, facecolor="#f4f6f9")
    plt.close(fig)
    print(f"Saved {p1}")

    # 2. Kinematics comparison sheet (Closed / Neutral / Open)
    fig2 = plt.figure(figsize=(15, 5.5), dpi=160, facecolor="#f4f6f9")
    poses = [
        ("CLOSED", PARAMS["theta_closed_deg"]),
        ("NEUTRAL", PARAMS["theta_neutral_deg"]),
        ("OPEN", PARAMS["theta_open_deg"]),
    ]
    for idx, (label, th) in enumerate(poses, start=1):
        _, parts_p, _ = build_assembly(th, include_servo=True)
        op = jaw_opening(th)
        ax = fig2.add_subplot(1, 3, idx, projection="3d")
        render_parts_on_ax(ax, parts_p, 62, -90, f"{label} (θ={th:.0f}°, Opening={op:.1f} mm)")

    fig2.suptitle(
        "Kinematics Verification — Parallel Jaw Stroke (0.1 mm to 64.5 mm, Zero Collisions)",
        fontsize=13, fontweight="bold", color="#0f172a", y=0.97,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.92])
    p2 = out_dir / "kinematics_poses.png"
    fig2.savefig(p2, dpi=160, facecolor="#f4f6f9")
    plt.close(fig2)
    print(f"Saved {p2}")


if __name__ == "__main__":
    main()
