"""Create an IITM text GDS with one text width per row and layer."""
from pathlib import Path

import gdsfactory as gf
from gdsfactory.gpdk import PDK
from klayout import db
import numpy as np


WIDTHS_UM = (200, 400, 600, 800, 1000)
COPIES = 5
GAP_UM = 300
LABEL_GAP_UM = 25
OUTPUT = Path("IITM_Text_5_Single_Width_Rows.gds")


def build_mask(output=OUTPUT):
    PDK.activate()
    mask = gf.Component()
    mask.name = "IITM_TEXT_SINGLE_WIDTH_ROWS"
    letters = gf.components.text("IITM", size=100, layer=(1, 0))
    polygons = letters.get_polygons_points(by="tuple")[(1, 0)]
    vertices = np.vstack(polygons)
    origin = vertices.min(axis=0)
    native_width = vertices[:, 0].max() - origin[0]

    y = 0
    for layer, width in reversed(tuple(enumerate(WIDTHS_UM, start=1))):
        row = gf.Component()
        group = gf.Component()
        text = gf.Component()
        for polygon in polygons:
            text.add_polygon((polygon - origin) * width / native_width, layer=(layer, 0))
        group.add_ref(text)
        label = group.add_ref(gf.components.text(f"{width} um wide", size=15, layer=(layer, 0)))
        label.dxmin = (width - label.dxsize) / 2
        label.dymax = -LABEL_GAP_UM

        x = 0
        for _ in range(COPIES):
            ref = row.add_ref(group)
            ref.dxmin = x
            ref.dymin = 0
            x = ref.dxmax + GAP_UM
        ref = mask.add_ref(row)
        ref.dymin = y
        y = ref.dymax + GAP_UM

    mask.write_gds(output, with_metadata=False)

    layout = db.Layout()
    layout.read(str(output))
    rows = sorted(layout.top_cell().each_inst(), key=lambda ref: -ref.bbox().bottom)
    assert len(rows) == len(WIDTHS_UM)
    expected_layers = {(layer, 0) for layer in range(1, len(rows) + 1)}
    assert {(info.layer, info.datatype) for info in layout.layer_infos()} == expected_layers
    for upper, lower in zip(rows, rows[1:]):
        assert (upper.bbox().bottom - lower.bbox().top) * layout.dbu == GAP_UM

    for layer, (row, width) in enumerate(zip(rows, WIDTHS_UM), start=1):
        groups = sorted(row.cell.each_inst(), key=lambda ref: ref.bbox().left)
        assert len(groups) == COPIES
        assert len({ref.cell_index for ref in groups}) == 1
        for left, right in zip(groups, groups[1:]):
            assert (right.bbox().left - left.bbox().right) * layout.dbu == GAP_UM
        layer_index = layout.find_layer(layer, 0)
        text_and_label = sorted(groups[0].cell.each_inst(), key=lambda ref: -ref.bbox().top)
        text, label = (ref.bbox(layer_index) for ref in text_and_label)
        assert not text.empty() and not label.empty()
        assert text.width() * layout.dbu == width
        assert (text.bottom - label.top) * layout.dbu == LABEL_GAP_UM
        assert all(row.cell.bbox(i).empty() for i in layout.layer_indexes() if i != layer_index)
    print(f"Verified {len(rows) * COPIES} IITM patterns on {len(rows)} layers.")


if __name__ == "__main__":
    build_mask()
