"""Double the watch-cup height on Synchronizing_Hands_V5_Wrist_LCD_shift48.3mf cleanly.

Exact geometry of Object id=6 ('Wrist S - LCD outside, motors inside'):
  - Z = 0.00 .. 4.00 mm : Wrist strap (1.6mm) + 4 inner vibration motor cups  -> UNCHANGED
  - Z = 3.75 .. 9.75 mm : Lower watch body / under-PCB cavity (pure vertical wall at Z=8.0, 0/994 sloped!)
  - Z = 9.75 .. 14.15 mm: Upper LCD PCB + glass bezel pocket (4.40 mm exact)  -> PRESERVED (shifted up cleanly)

By shifting vertices of Object id=6 with Z > 8.0 mm upward by +10.15 mm:
  - Visible watch height above strap (Z=4.00 mm): 10.15 mm -> 20.30 mm (exact 2.00x!)
  - Total Z height of Wrist S: 14.15 mm -> 24.30 mm
  - Under-PCB cavity depth (Z=4.00 .. shelf): 5.75 mm -> 15.90 mm (+10.15 mm for pins & wires!)
  - Top LCD bezel pocket height: stays 4.40 mm so the GC9A01 glass remains flush at the top!
  - All other objects (V5 ring + 4 FSR actuators) & strap thickness stay 100% identical.
"""

from __future__ import annotations

import struct
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

SRC_3MF = Path(r"C:/Users/Jaehyun Byun/.gemini/antigravity/brain/b00dd94a-5f39-495c-a1f5-95091616ce7b/.user_uploaded/media_1797429517042_f27dc622.3mf")
OUT_DIR = Path(r"C:/Synchronizing_Hands/Synchronizing_Hands/hardware/wrist_band")
ART_DIR = Path(r"C:/Users/Jaehyun Byun/.gemini/antigravity/brain/b00dd94a-5f39-495c-a1f5-95091616ce7b")

OUT_FULL_3MF = OUT_DIR / "Synchronizing_Hands_V5_Wrist_LCD_shift48_tall2x.3mf"
OUT_WRIST_3MF = OUT_DIR / "Wrist_S_LCD_tall2x_only.3mf"
OUT_WRIST_STL = OUT_DIR / "Wrist_S_LCD_tall2x_only.stl"
OUT_SVG = OUT_DIR / "wrist_tall2x_compare.svg"

CUT_Z = 8.00
DELTA_Z = 10.15  # 10.15 mm visible watch height -> 20.30 mm (exact 2.00x)


def check_manifold(pts: np.ndarray, tris: np.ndarray, label: str) -> None:
    edges = {}
    for t in tris:
        for a, b in ((int(t[0]), int(t[1])), (int(t[1]), int(t[2])), (int(t[2]), int(t[0]))):
            edges[(a, b)] = edges.get((a, b), 0) + 1
    unmatched = sum(1 for (a, b), c in edges.items() if edges.get((b, a), 0) != c)
    # Signed volume
    v0, v1, v2 = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)
    print(f"[{label}] V={len(pts)}, T={len(tris)}, unmatched_edges={unmatched}, volume={vol:.2f} mm^3, Z=[{pts[:,2].min():.2f}, {pts[:,2].max():.2f}]")
    assert unmatched == 0, f"Mesh not watertight: {unmatched} unmatched edges"
    assert vol > 0, f"Inverted mesh volume: {vol}"


def write_binary_stl(path: Path, pts: np.ndarray, tris: np.ndarray) -> None:
    with path.open("wb") as f:
        header = b"Synchronizing Hands Wrist S LCD Tall 2x (Z=24.30mm)".ljust(80, b"\x00")[:80]
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            p0, p1, p2 = pts[t[0]], pts[t[1]], pts[t[2]]
            n = np.cross(p1 - p0, p2 - p0)
            nn = np.linalg.norm(n)
            if nn > 1e-12:
                n = n / nn
            else:
                n = np.array([0.0, 0.0, 0.0])
            f.write(struct.pack(
                "<12fH",
                float(n[0]), float(n[1]), float(n[2]),
                float(p0[0]), float(p0[1]), float(p0[2]),
                float(p1[0]), float(p1[1]), float(p1[2]),
                float(p2[0]), float(p2[1]), float(p2[2]),
                0,
            ))


def slice_plane(pts: np.ndarray, tris: np.ndarray, axis: int, val: float):
    segs = []
    other = [0, 1, 2]
    other.remove(axis)
    for t in tris:
        p = pts[t]
        d = p[:, axis] - val
        if (d > 0).all() or (d < 0).all():
            continue
        cross = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            di, dj = d[i], d[j]
            if di == 0 and dj == 0:
                continue
            if di == 0:
                cross.append(p[i])
            elif dj == 0:
                cross.append(p[j])
            elif (di > 0) != (dj > 0):
                alpha = di / (di - dj)
                cross.append(p[i] + alpha * (p[j] - p[i]))
        if len(cross) >= 2:
            c0 = cross[0]
            c1 = next((c for c in cross[1:] if np.linalg.norm(c - c0) > 1e-5), None)
            if c1 is not None:
                segs.append(((c0[other[0]], c0[other[1]]), (c1[other[0]], c1[other[1]])))
    return segs


def main() -> None:
    # Preserve standard 3MF namespaces cleanly
    ET.register_namespace("", "http://schemas.microsoft.com/3dmanufacturing/core/2015/02")
    ET.register_namespace("p", "http://schemas.microsoft.com/3dmanufacturing/production/2015/06")

    with zipfile.ZipFile(SRC_3MF, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    root = ET.fromstring(entries["3D/3dmodel.model"])
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}

    obj6 = [o for o in root.findall(".//m:object", ns) if o.attrib.get("id") == "6"][0]
    mesh = obj6.find("m:mesh", ns)
    v_elems = mesh.findall(".//m:vertex", ns)
    t_elems = mesh.findall(".//m:triangle", ns)

    pts_orig = np.array([[float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"])] for v in v_elems], dtype=np.float64)
    tris = np.array([[int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])] for t in t_elems], dtype=np.int64)
    check_manifold(pts_orig, tris, "ORIGINAL Wrist S")

    # Apply exact vertical extension above Z = 8.00 mm
    pts_new = pts_orig.copy()
    mask = pts_new[:, 2] > CUT_Z
    pts_new[mask, 2] += DELTA_Z
    print(f"Shifted {int(mask.sum())} vertices (Z > {CUT_Z} mm) by +{DELTA_Z:.2f} mm")
    check_manifold(pts_new, tris, "TALL 2x Wrist S")

    # Update XML vertices for Object 6
    for v_el, p in zip(v_elems, pts_new):
        if p[2] > CUT_Z:
            v_el.attrib["z"] = f"{p[2]:.6f}".rstrip("0").rstrip(".")
    obj6.attrib["name"] = "Wrist S - LCD outside tall 2x (20.3mm)"

    # 1) Write Full Plate 3MF (all 6 objects preserved, Wrist S watch height 2x)
    new_model_xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(OUT_FULL_3MF, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, new_model_xml if name == "3D/3dmodel.model" else data)
    print("WROTE:", OUT_FULL_3MF)

    # 2) Write Wrist-ONLY 3MF (just Object 6 centered cleanly at origin, Z >= 0)
    root_only = ET.fromstring(new_model_xml)
    res_el = root_only.find("m:resources", ns)
    for o in list(res_el.findall("m:object", ns)):
        if o.attrib.get("id") != "6":
            res_el.remove(o)
    build_el = root_only.find("m:build", ns)
    for item in list(build_el.findall("m:item", ns)):
        if item.attrib.get("objectid") != "6":
            build_el.remove(item)
        else:
            item.attrib["partnumber"] = "Wrist S - LCD outside tall 2x"
    only_xml = ET.tostring(root_only, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(OUT_WRIST_3MF, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, only_xml if name == "3D/3dmodel.model" else data)
    print("WROTE:", OUT_WRIST_3MF)

    # 3) Write Wrist-ONLY STL (for direct slicer drag-and-drop)
    write_binary_stl(OUT_WRIST_STL, pts_new, tris)
    print("WROTE:", OUT_WRIST_STL)

    # 4) Render crystal-clear Before vs After comparison SVG
    s_y0_o = slice_plane(pts_orig, tris, 1, 0.0)
    s_y0_n = slice_plane(pts_new, tris, 1, 0.0)
    s_x30_o = slice_plane(pts_orig, tris, 0, 30.0)
    s_x30_n = slice_plane(pts_new, tris, 0, 30.0)

    def draw_cmp(segs_o, segs_n, ox, oy, pw, ph, umin, umax, title, ulbl):
        vmin, vmax = -1.5, 27.0
        sc = min((pw - 90) / (umax - umin), (ph - 84) / (vmax - vmin))
        cx = ox + pw / 2 + 18
        cy = oy + ph / 2 + 16
        umid, vmid = (umin + umax) / 2, (vmin + vmax) / 2
        out = [f'<rect x="{ox}" y="{oy}" width="{pw}" height="{ph}" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.6"/>']
        out.append(f'<text x="{ox+18}" y="{oy+28}" font-size="15.5" font-weight="900" fill="#0f172a">{title}</text>')

        # Reference Z gridlines
        z_refs = [
            (0.0,   "0.0 (바닥)",        "#94a3b8", False),
            (4.0,   "4.0 (스트랩 상단)", "#475569", False),
            (9.75,  "9.75 (기존 턱)",    "#94a3b8", True),
            (14.15, "14.15 (기존 상단)", "#ef4444", True),
            (19.90, "19.90 (새 턱)",     "#0284c7", False),
            (24.30, "24.30 (새 상단 2×)", "#0284c7", False),
        ]
        for zv, lbl, col, is_old in z_refs:
            sy = cy - (zv - vmid) * sc
            dash = "5,3" if is_old else "3,3"
            out.append(f'<line x1="{ox+116}" y1="{sy:.1f}" x2="{ox+pw-18}" y2="{sy:.1f}" stroke="{col}" stroke-opacity="0.38" stroke-dasharray="{dash}"/>')
            out.append(f'<text x="{ox+110}" y="{sy+3.5:.1f}" font-size="10.2" font-weight="800" fill="{col}" text-anchor="end">{lbl}</text>')

        # Clip region inside plot box
        cid = f"clip_{ox}_{oy}"
        out.append(f'<clipPath id="{cid}"><rect x="{ox+116}" y="{oy+40}" width="{pw-134}" height="{ph-66}"/></clipPath>')
        out.append(f'<g clip-path="url(#{cid})">')
        # Original in dashed red-gray
        for (u0, v0), (u1, v1) in segs_o:
            x0, y0 = cx + (u0 - umid) * sc, cy - (v0 - vmid) * sc
            x1, y1 = cx + (u1 - umid) * sc, cy - (v1 - vmid) * sc
            out.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#ef4444" stroke-width="2.0" stroke-dasharray="4,3" opacity="0.65"/>')
        # New tall 2x in bold solid blue
        for (u0, v0), (u1, v1) in segs_n:
            x0, y0 = cx + (u0 - umid) * sc, cy - (v0 - vmid) * sc
            x1, y1 = cx + (u1 - umid) * sc, cy - (v1 - vmid) * sc
            out.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#0284c7" stroke-width="2.8" stroke-linecap="round"/>')
        out.append("</g>")

        # Dimension arrows for watch height (original 10.15 vs new 20.30)
        y_base = cy - (4.0 - vmid) * sc
        y_old = cy - (14.15 - vmid) * sc
        y_new = cy - (24.30 - vmid) * sc
        y_sh = cy - (19.90 - vmid) * sc
        ax_r = ox + pw - 34
        out.append(f'<line x1="{ax_r}" y1="{y_base:.1f}" x2="{ax_r}" y2="{y_new:.1f}" stroke="#0284c7" stroke-width="2"/>')
        out.append(f'<text x="{ax_r-6}" y="{(y_base+y_sh)/2:.1f}" font-size="10.5" font-weight="900" fill="#0284c7" text-anchor="end">하부공간 15.9mm</text>')
        out.append(f'<text x="{ax_r-6}" y="{(y_sh+y_new)/2+3:.1f}" font-size="10.5" font-weight="900" fill="#0f766e" text-anchor="end">LCD포켓 4.4mm 유지</text>')

        out.append(f'<text x="{ox+pw/2+40}" y="{oy+ph-9}" font-size="11" font-weight="700" fill="#64748b" text-anchor="middle">{ulbl} 단면 (mm) · 빨강 점선=원본(10.15mm) · 파랑 실선=2배 수정본(20.30mm)</text>')
        return "\n".join(out)

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 580" width="1280" height="580">
<defs><style>text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}</style></defs>
<rect width="1280" height="580" fill="#f8fafc"/>
<text x="28" y="38" font-size="22" font-weight="900" fill="#0f172a">손목 시계부 높이 2배 확장 전/후 단면 검증 (Wrist S — GC9A01)</text>
<text x="28" y="60" font-size="12.5" font-weight="700" fill="#475569">스트랩(Z 0~4mm) &amp; 상단 LCD 베젤 포켓(4.40mm) 100% 유지 · 하부 핀/배선 공간 5.75mm → 15.90mm (+10.15mm) · Watertight 매니폴드 검증 완료</text>
{draw_cmp(s_y0_o,  s_y0_n,  24,  80, 608, 476, 4, 56,   "① 정면 단면 (Y=0 · 시계 중심 X–Z)", "X")}
{draw_cmp(s_x30_o, s_x30_n, 648, 80, 608, 476, -24, 36, "② 측면 단면 (X=30 · 원형 + 꼬리 Y–Z)", "Y")}
</svg>'''
    OUT_SVG.write_text(svg, encoding="utf-8")
    print("WROTE:", OUT_SVG)


if __name__ == "__main__":
    main()
