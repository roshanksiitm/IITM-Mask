"""Build five single-size rows of IIT Madras emblems from the original GDS."""
from pathlib import Path

import gdsfactory as gf
from gdsfactory._kcl import temporary_kcl
from gdsfactory.gpdk import PDK
from klayout import db


SOURCE = Path("IITM_Logo_4_Row_Mask.gds")
OUTPUT = Path("IITM_Logo_5_Single_Size_Rows.gds")
SIZES_UM = (200, 400, 600, 800, 1000)
ROW_LAYERS = (1, 2, 3, 4, 5)
COPIES_PER_ROW = 5
GAP_UM = 300
LABEL_GAP_UM = 25


def build_mask(source=SOURCE, output=OUTPUT):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError("Select a different output path.")
    PDK.activate()
    artwork = db.Layout()
    artwork.read(str(source))
    source_layer = artwork.find_layer(1, 0)
    if source_layer is None:
        raise ValueError("The original GDS must contain the emblem on layer 1/0.")

    with temporary_kcl("iitm_five_layers") as kcl:
        mask = gf.Component("IITM_LOGO_5_LAYERS", kcl=kcl)
        styles = {}
        for size in SIZES_UM:
            original = artwork.cell(f"IITM_{1000 if size == 600 else size}UM")
            box = original.bbox(source_layer)
            region = db.Region(original.begin_shapes_rec(source_layer))
            styles[size] = (region, box)

        y = 0
        for layer, size in reversed(tuple(zip(ROW_LAYERS, SIZES_UM))):
            row = gf.Component(f"IITM_ROW_L{layer}", kcl=kcl)
            layer_index = kcl.layout.layer(layer, 0)
            x = 0
            group = gf.Component(f"IITM_{size}UM_L{layer}", kcl=kcl)
            shapes = group.kdb_cell.shapes(layer_index)
            region, box = styles[size]
            for polygon in region.each():
                points = [
                    db.DPoint((p.x - box.left) * size / box.width(),
                              (p.y - box.bottom) * size / box.height())
                    for p in polygon.resolved_holes().each_point_hull()
                ]
                shapes.insert(db.DPolygon(points))
            label = gf.components.text(f"{size} x {size} um", size=15, layer=(layer, 0))
            label_box = label.dbbox()
            dx = (size - label_box.left - label_box.right) / 2
            dy = -LABEL_GAP_UM - label_box.top
            label_polygons = label.get_polygons_points(by="tuple")[(layer, 0)]
            for polygon in label_polygons:
                shapes.insert(db.DPolygon([db.DPoint(px + dx, py + dy) for px, py in polygon]))
            for _ in range(COPIES_PER_ROW):
                ref = row.add_ref(group)
                ref.dxmin = x
                ref.dymin = 0
                x = ref.dxmax + GAP_UM
            row_ref = mask.add_ref(row)
            row_ref.dymin = y
            y = row_ref.dymax + GAP_UM

        mask.write_gds(output, with_metadata=False)

    exported = db.Layout()
    exported.read(str(output))
    assert {(info.layer, info.datatype) for info in exported.layer_infos()} == {
        (layer, 0) for layer in ROW_LAYERS
    }
    rows = sorted(exported.top_cell().each_inst(), key=lambda ref: -ref.bbox().bottom)
    assert len(rows) == len(ROW_LAYERS)
    assert len({ref.bbox().left for ref in rows}) == 1
    for above, below in zip(rows, rows[1:]):
        assert (above.bbox().bottom - below.bbox().top) * exported.dbu >= GAP_UM
    for row_ref, layer, size in zip(rows, ROW_LAYERS, SIZES_UM):
        assert row_ref.cell.name == f"IITM_ROW_L{layer}"
        layer_index = exported.find_layer(layer, 0)
        groups = sorted(row_ref.cell.each_inst(), key=lambda ref: ref.bbox().left)
        assert len(groups) == COPIES_PER_ROW
        assert all(ref.cell.name == f"IITM_{size}UM_L{layer}" for ref in groups)
        assert len({ref.bbox().bottom for ref in groups}) == 1
        for left, right in zip(groups, groups[1:]):
            assert (right.bbox().left - left.bbox().right) * exported.dbu >= GAP_UM
        for ref in groups:
            artwork_box = db.Box()
            label_box = db.Box()
            for shape in ref.cell.shapes(layer_index).each():
                box = shape.bbox()
                if box.bottom >= 0:
                    artwork_box += box
                else:
                    label_box += box
            assert abs(artwork_box.width() * exported.dbu - size) < 1e-8
            assert abs(artwork_box.height() * exported.dbu - size) < 1e-8
            assert not label_box.empty() and label_box.top * exported.dbu == -LABEL_GAP_UM
    print(f"Verified 25 logos on five layers with {GAP_UM} µm separation.")


if __name__ == "__main__":
    build_mask()
