"""Generate 30mm watch-cup height version of Synchronizing_Hands_V5_Wrist_LCD_shift48.3mf.

Exact dimensions on Object id=6 ('Wrist S - LCD outside, motors inside'):
  - Strap (Z = 0.00 .. 4.00 mm): UNCHANGED
  - Watch housing height above strap (Z = 4.00 .. 34.00 mm): 30.00 mm (DELTA_Z = +19.85 mm)
    * Under-PCB pin & wire cavity (Z = 4.00 .. 29.60 mm): 25.60 mm
    * Upper GC9A01 LCD bezel pocket (Z = 29.60 .. 34.00 mm): 4.40 mm (preserved flush!)
"""

from __future__ import annotations

import struct
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

SRC_3MF = Path(r"C:/Users/Jaehyun Byun/.gemini/antigravity/brain/b00dd94a-5f39-495c-a1f5-95091616ce7b/.user_uploaded/media_1797429517042_f27dc622.3mf")
OUT_DIR = Path(r"C:/Synchronizing_Hands/Synchronizing_Hands/hardware/wrist_band")

OUT_FULL_3MF = OUT_DIR / "Synchronizing_Hands_V5_Wrist_LCD_shift48_h30mm.3mf"
OUT_WRIST_3MF = OUT_DIR / "Wrist_S_LCD_h30mm_only.3mf"
OUT_WRIST_STL = OUT_DIR / "Wrist_S_LCD_h30mm_only.stl"

CUT_Z = 8.00
DELTA_Z = 19.85  # 10.15 mm -> 30.00 mm above strap (total Z: 14.15 -> 34.00 mm)


def check_manifold(pts: np.ndarray, tris: np.ndarray, label: str) -> None:
    edges = {}
    for t in tris:
        for a, b in ((int(t[0]), int(t[1])), (int(t[1]), int(t[2])), (int(t[2]), int(t[0]))):
            edges[(a, b)] = edges.get((a, b), 0) + 1
    unmatched = sum(1 for (a, b), c in edges.items() if edges.get((b, a), 0) != c)
    v0, v1, v2 = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)
    print(f"[{label}] V={len(pts)}, T={len(tris)}, unmatched_edges={unmatched}, volume={vol:.2f} mm^3, Z=[{pts[:,2].min():.2f}, {pts[:,2].max():.2f}]")
    assert unmatched == 0, f"Not watertight: {unmatched}"
    assert vol > 0, f"Inverted volume: {vol}"


def write_binary_stl(path: Path, pts: np.ndarray, tris: np.ndarray) -> None:
    with path.open("wb") as f:
        header = b"Synchronizing Hands Wrist S LCD H30mm (Z=34.00mm)".ljust(80, b"\x00")[:80]
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            p0, p1, p2 = pts[t[0]], pts[t[1]], pts[t[2]]
            n = np.cross(p1 - p0, p2 - p0)
            nn = np.linalg.norm(n)
            n = (n / nn) if nn > 1e-12 else np.zeros(3)
            f.write(struct.pack(
                "<12fH",
                float(n[0]), float(n[1]), float(n[2]),
                float(p0[0]), float(p0[1]), float(p0[2]),
                float(p1[0]), float(p1[1]), float(p1[2]),
                float(p2[0]), float(p2[1]), float(p2[2]),
                0,
            ))


def main() -> None:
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

    pts = np.array([[float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"])] for v in v_elems], dtype=np.float64)
    tris = np.array([[int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])] for t in t_elems], dtype=np.int64)

    mask = pts[:, 2] > CUT_Z
    pts[mask, 2] += DELTA_Z
    check_manifold(pts, tris, "H30mm Wrist S")

    for v_el, p in zip(v_elems, pts):
        if p[2] > CUT_Z:
            v_el.attrib["z"] = f"{p[2]:.6f}".rstrip("0").rstrip(".")
    obj6.attrib["name"] = "Wrist S - LCD outside h30mm (Z=34.0mm)"

    new_xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(OUT_FULL_3MF, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, new_xml if name == "3D/3dmodel.model" else data)
    print("WROTE:", OUT_FULL_3MF)

    root_only = ET.fromstring(new_xml)
    res_el = root_only.find("m:resources", ns)
    for o in list(res_el.findall("m:object", ns)):
        if o.attrib.get("id") != "6":
            res_el.remove(o)
    build_el = root_only.find("m:build", ns)
    for item in list(build_el.findall("m:item", ns)):
        if item.attrib.get("objectid") != "6":
            build_el.remove(item)
        else:
            item.attrib["partnumber"] = "Wrist S - LCD outside h30mm"
    only_xml = ET.tostring(root_only, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(OUT_WRIST_3MF, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, only_xml if name == "3D/3dmodel.model" else data)
    print("WROTE:", OUT_WRIST_3MF)

    write_binary_stl(OUT_WRIST_STL, pts, tris)
    print("WROTE:", OUT_WRIST_STL)


if __name__ == "__main__":
    main()
