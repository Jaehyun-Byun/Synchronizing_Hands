"""공용 치수, 도형 도우미, 가짜 부품(간섭 검사용), STL/3MF 저장.

좌표 (모든 자리 공통, 자리 기준):  x = 팔 바깥쪽(+), y = 팔 둘레 방향, z = 팔 길이 방향(+ = 팔꿈치, 잭 쪽)
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import manifold3d as mf
import numpy as np
import trimesh

mf.CircularQuality  # 존재 확인
SEG = 48

# ---- 실물 치수 (사용자가 잰 값: 예전 make_emg_band.py) ----
PCB_W, PCB_L, PCB_T = 22.5, 33.5, 1.6
EL_W, EL_L, EL_P, EL_H = 13.5, 6.3, 11.7, 2.0
JACK_W, JACK_L, JACK_H = 5.0, 15.0, 4.6
IMU_W, IMU_L, IMU_T = 21.2, 16.4, 1.6
FSR_D, FSR_T, FSR_TAIL = 15.8, 0.45, 7.5
# 플러그 몸통은 재지 않은 값(추정): 지름 9, 길이 20
PLUG_D, PLUG_L = 9.0, 20.0

# ---- V5 링 (3MF에서 잰 값) ----
RING_C = np.array([46.72, 52.60])
RING_H = 35.7


def box(x0, x1, y0, y1, z0, z1):
    return mf.Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def prism(poly, z0, z1):
    """xy 다각형을 z 방향으로 뽑음 (출력할 때 서포트가 필요 없는 방향)."""
    p = np.asarray(poly, float)
    a = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
    if a < 0:
        p = p[::-1]
    return mf.Manifold.extrude(mf.CrossSection([p]), z1 - z0).translate((0, 0, z0))


def prism_y(poly_xz, y0, y1):
    """xz 다각형을 y 방향으로 뽑음."""
    p = [(x, z) for x, z in poly_xz]
    m = prism([(x, -z) for x, z in p], 0, y1 - y0)      # (x, -z, h)
    return m.rotate((-90, 0, 0)).translate((0, y0, 0))  # y' = h, z' = z


def prism_x(poly_yz, x0, x1):
    """yz 다각형을 x 방향으로 뽑음."""
    m = prism(poly_yz, 0, x1 - x0)                      # (y, z, h)
    t = np.array([[0, 0, 1, x0], [1, 0, 0, 0], [0, 1, 0, 0]], float)
    return m.transform(t)


def rod(p0, p1, d, seg=SEG):
    """p0 -> p1 원기둥."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    v = p1 - p0
    L = np.linalg.norm(v)
    m = mf.Manifold.cylinder(L, d / 2, d / 2, seg)
    w = v / L
    a = np.array([1, 0, 0]) if abs(w[0]) < 0.9 else np.array([0, 1, 0])
    u = np.cross(a, w); u /= np.linalg.norm(u)
    vv = np.cross(w, u)
    t = np.column_stack([u, vv, w, p0])
    return m.transform(t)


def union(parts):
    return mf.Manifold.batch_boolean(list(parts), mf.OpType.Add)


def slot_x(y, z, w, h, x0, x1):
    """x 방향으로 뚫린 세로 긴 구멍 (폭 w, 높이 h, 양 끝 둥글게)."""
    r = w / 2
    return mf.Manifold.batch_hull([
        rod((x0, y, z - h / 2 + r), (x1, y, z - h / 2 + r), w, 32),
        rod((x0, y, z + h / 2 - r), (x1, y, z + h / 2 - r), w, 32)])


# ---- 가짜 부품 : 간섭 검사와 그림에만 씀 ----
def emg_module(plug=True):
    """EMG 모듈. 원점 = 기판 앞면(전극 붙은 면)의 가운데. 부품별 dict."""
    d = {"pcb": box(0, PCB_T, -PCB_W / 2, PCB_W / 2, -PCB_L / 2, PCB_L / 2),
         "el": union([box(-EL_H, 0.0, -EL_W / 2, EL_W / 2, k * EL_P - EL_L / 2, k * EL_P + EL_L / 2)
                      for k in (-1, 0, 1)]),
         "jack": box(PCB_T, PCB_T + JACK_H, -JACK_W / 2, JACK_W / 2, PCB_L / 2 - JACK_L, PCB_L / 2)}
    if plug:
        xc = PCB_T + JACK_H / 2
        d["plug"] = rod((xc, 0, PCB_L / 2), (xc, 0, PCB_L / 2 + PLUG_L), PLUG_D)
    return d


def place(parts, tilt_y=0.0, tilt_z=0.0, about=(0, 0, 0), move=(0, 0, 0)):
    """tilt_y = 앞뒤(팔 길이 방향) 기울기, tilt_z = 좌우 기울기 (도)."""
    a = np.asarray(about, float)
    return {k: m.translate(tuple(-a)).rotate((0, tilt_y, tilt_z)).translate(tuple(a)).translate(tuple(move))
            for k, m in parts.items()}


# ---- 변환, 저장 ----
def from_trimesh(t):
    m = mf.Manifold(mf.Mesh(np.asarray(t.vertices, np.float32), np.asarray(t.faces, np.uint32)))
    assert m.status() == mf.Error.NoError, m.status()
    return m


def to_trimesh(m):
    a = m.to_mesh()
    return trimesh.Trimesh(np.asarray(a.vert_properties)[:, :3], np.asarray(a.tri_verts), process=True)


def on_bed(m):
    b = m.bounding_box()
    return m.translate((-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, -b[2]))


def save_stl(m, path):
    t = to_trimesh(m)
    t.export(str(path))
    return t


def save_3mf(items, path):
    """items = [(이름, manifold, (x, y))]. 물체마다 이름이 붙은 표준 3MF."""
    objs, builds = [], []
    for i, (name, m, (px, py)) in enumerate(items, 1):
        t = to_trimesh(on_bed(m))
        vs = "".join(f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in t.vertices)
        fs = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in t.faces)
        objs.append(f'<object id="{i}" type="model" name="{escape(name)}"><mesh><vertices>{vs}</vertices>'
                    f'<triangles>{fs}</triangles></mesh></object>')
        builds.append(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {px:.3f} {py:.3f} 0"/>')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="ko-KR" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>'
             + "".join(objs) + "</resources><build>" + "".join(builds) + "</build></model>")
    ct = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rel = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
           '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rel)
        z.writestr("3D/3dmodel.model", model)


# ---- 검사 ----
def overlap(a, b):
    return (a ^ b).volume()


def one_body(m):
    return [round(p.volume(), 2) for p in m.decompose()]


def overhang_area(m, limit=45.0, z_min=0.3):
    """수직에서 limit 도 넘게 아래로 누운 면의 넓이(mm^2) (바닥면 제외)."""
    t = to_trimesh(on_bed(m))
    n, a, c = t.face_normals, t.area_faces, t.triangles_center
    bad = (n[:, 2] < -np.sin(np.radians(limit)) - 1e-3) & (c[:, 2] > z_min)
    return float(a[bad].sum()), t, np.where(bad)[0]
