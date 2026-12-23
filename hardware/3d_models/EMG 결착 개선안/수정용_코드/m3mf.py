"""3MF 파일에서 물체를 읽음 -> {번호: (이름, 메시)}."""
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import trimesh

NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}


def load(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    out = {}
    for o in root.find("m:resources", NS).findall("m:object", NS):
        mesh = o.find("m:mesh", NS)
        if mesh is None:
            continue
        v = np.array([[float(p.get(k)) for k in "xyz"] for p in mesh.find("m:vertices", NS)])
        f = np.array([[int(p.get(k)) for k in ("v1", "v2", "v3")] for p in mesh.find("m:triangles", NS)])
        out[int(o.get("id"))] = (o.get("name"), trimesh.Trimesh(v, f, process=True))
    return out
