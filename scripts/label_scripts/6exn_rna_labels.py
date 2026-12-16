#!/usr/bin/env python3
"""Create RNA feature labels as one ChimeraX model per label.

This helper is called from generated ChimeraX command scripts.  The standard
`label` command stores all residue labels for one structure in a single child
model, which prevents toggling individual labels in the Model Panel.
"""

from __future__ import annotations

import json
import sys

from chimerax.core.colors import Color
from chimerax.core.commands import ObjectsArg
from chimerax.core.models import Model
from chimerax.label.label3d import ObjectLabels, ResidueLabel


class OutlinedResidueLabel(ResidueLabel):
    """Paint a text halo into the label texture instead of copying 3D models."""

    def __init__(self, *args, outline_color=(255, 255, 255, 255), outline_width=3, **kwargs):
        super().__init__(*args, **kwargs)
        self.outline_color = outline_color
        self.outline_width = outline_width

    def _label_image(self):
        from math import ceil
        from Qt.QtCore import Qt
        from Qt.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
        from chimerax.graphics import qimage_to_numpy

        font = QFont(self.font, self.size)
        path = QPainterPath()
        path.addText(0, 0, font, self.text)
        bounds = path.boundingRect()
        pad = max(1, ceil(self.outline_width)) + 2
        width = max(1, ceil(bounds.width()) + 2 * pad)
        height = max(1, ceil(bounds.height()) + 2 * pad)
        path.translate(pad - bounds.left(), pad - bounds.top())

        image = QImage(width, height, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(*self.outline_color), 2 * self.outline_width,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(QColor(*self.color))
        painter.drawPath(path)
        painter.end()
        self._label_size = width, height
        return qimage_to_numpy(image)


def _id_tuple(model_id: str) -> tuple[int, ...]:
    return tuple(int(part) for part in str(model_id).split(".") if part)


def _model_by_id(session, model_id: str):
    models = session.models.list(model_id=_id_tuple(model_id))
    return models[0] if models else None


def _parent_model_id(model_id: str) -> str | None:
    parts = str(model_id).split(".")
    return ".".join(parts[:-1]) if len(parts) > 1 else None


def _parse_residues(session, atomspec: str):
    objects, _used, rest = ObjectsArg.parse(atomspec, session)
    if rest.strip():
        raise ValueError(f"Could not parse complete atom specifier: {atomspec!r}")
    return list(objects.residues)


def _color_uint8(color_spec: str):
    return Color(color_spec).uint8x4()


def _category_key(label: dict) -> str:
    return label.get("category_key") or "other_RNA_features"


def _category_name(label: dict) -> str:
    return label.get("category_name") or _category_key(label).replace("_", " ")


def create_label_models(session, spec_path: str) -> None:
    with open(spec_path, "r", encoding="utf-8") as handle:
        spec = json.load(handle)
    bind = getattr(session, '_splicevis_bind_spec', None)
    if bind is not None:
        spec = bind(spec)

    structure_id = spec["structure_model_id"]
    structure = _model_by_id(session, structure_id)
    if structure is None:
        raise ValueError(f"Structure model #{structure_id} is not open")

    group_id = spec.get("label_group_model_id") or f"{structure_id}.{spec.get('label_group_child_id', 90)}"
    cleanup_ids = [group_id] + spec.get("cleanup_model_ids", [])
    for cleanup_id in cleanup_ids:
        old_group = _model_by_id(session, cleanup_id)
        if old_group is not None:
            session.models.close([old_group])

    group = Model(spec.get("label_group_name", "RNA_feature_labels"), session)
    group.id = _id_tuple(group_id)
    parent_id = _parent_model_id(group_id)
    parent = _model_by_id(session, parent_id) if parent_id else None
    if parent is None:
        parent = structure
    if parent is not structure:
        group.position = structure.position
    session.models.add([group], parent=parent)

    view = session.main_view
    height = spec.get("height", 3)
    size = spec.get("size", 96)
    outline_color = _color_uint8(spec.get("outline_color", "#ffffff"))
    outline_width = spec.get("outline_width", 3)
    visible_category_keys = set(spec.get("default_visible_category_keys", []))
    visible_category_names = set(spec.get("default_visible_category_names", []))

    category_models = {}
    category_counts = {}
    created = 0
    for label in spec.get("labels", []):
        residues = _parse_residues(session, label["atomspec"])
        if not residues:
            session.logger.warning(f"No residues found for RNA label atom specifier {label['atomspec']!r}")
            continue

        category_key = _category_key(label)
        if category_key not in category_models:
            category_index = len(category_models) + 1
            category_name = _category_name(label)
            category_group = Model(category_name, session)
            category_group.id = _id_tuple(f"{group_id}.{category_index}")
            session.models.add([category_group], parent=group)
            if visible_category_keys or visible_category_names:
                category_group.display = category_key in visible_category_keys or category_name in visible_category_names
            category_models[category_key] = (category_group, category_index)
            category_counts[category_key] = 0

        category_group, category_index = category_models[category_key]
        category_counts[category_key] += 1
        feature_index = category_counts[category_key]
        feature_id = f"{group_id}.{category_index}.{feature_index}"

        foreground_model = ObjectLabels(session)
        foreground_model.name = label["model_name"]
        foreground_model.id = _id_tuple(feature_id)
        session.models.add([foreground_model], parent=category_group)
        foreground_settings = {
            "text": label["text"],
            "color": _color_uint8(label["color"]),
            "background": None,
            "height": height,
            "size": size,
            "position": "centroid",
            "outline_color": outline_color,
            "outline_width": outline_width,
        }
        foreground_model.add_labels(residues, OutlinedResidueLabel, view, foreground_settings, on_top=True)
        created += 1

    session.logger.info(f"Created {created} independently togglable RNA feature label models under #{group_id}")

# Embedded label specification for remote execution from GitHub.
_EMBEDDED_SPEC_JSON = '{"background":"none","cleanup_model_ids":["424.1.90"],"default_visible_category_keys":["pre_mRNA_features","snRNA_pre_mRNA_regions"],"default_visible_category_names":["pre-mRNA features","snRNA-pre-mRNA regions"],"height":3.35,"label_group_model_id":"424.2","label_group_name":"RNA_feature_labels","labels":[{"atomspec":"#424.1/E:17","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#E67E00","default_visible":true,"feature":"ligated_exons","index":1,"label_model_id":"424.2.1.1","model_name":"label_01_ligated_exons_res_14_13_12_11_10_9_8_7_6_5_4_3_2_1_1_2_3_4_5_6_7_8_9_10_11_12_13_15_19","selector_name":"P_6EXN_ligated_exons","text":"ligated exons (res. -14,-13,-12,-11,-10,-9,-8,-7,-6,-5,-4,-3,-2,-1,1,2,3,4,5,6,7,8,9,10,11,12,13;15-19)"},{"atomspec":"#424.1/E:-8","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#FF9D00","default_visible":true,"feature":"exon_5","index":2,"label_model_id":"424.2.1.2","model_name":"label_02_5_exon_res_14_1","selector_name":"P_6EXN_5exon","text":"5\' exon (res. -14--1)"},{"atomspec":"#424.1/E:7","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#C65D00","default_visible":true,"feature":"exon_3","index":3,"label_model_id":"424.2.1.3","model_name":"label_03_3_exon_res_1_13_15_19","selector_name":"P_6EXN_3exon","text":"3\' exon (res. 1-13;15-19)"},{"atomspec":"#424.1/I:4","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#303030","default_visible":true,"feature":"five_prime_splice_site","index":4,"label_model_id":"424.2.1.4","model_name":"label_04_5_SS_res_1_6","selector_name":"P_6EXN_5SS","text":"5\'SS (res. 1-6)"},{"atomspec":"#424.1/I:64","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#303030","default_visible":true,"feature":"intron","index":5,"label_model_id":"424.2.1.5","model_name":"label_05_intron_res_1_16_56_73_91_95","selector_name":"P_6EXN_intron","text":"intron (res. 1-16;56-73;91-95)"},{"atomspec":"#424.1/I:64","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#303030","default_visible":true,"feature":"intron_lariat","index":6,"label_model_id":"424.2.1.6","model_name":"label_06_lariat_res_1_16_56_73_91_95","selector_name":"P_6EXN_intron_lariat","text":"lariat (res. 1-16;56-73;91-95)"},{"atomspec":"#424.1/I:67","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#303030","default_visible":true,"feature":"branch_point_region","index":7,"label_model_id":"424.2.1.7","model_name":"label_07_BP_region_res_62_72","selector_name":"P_6EXN_branch_region","text":"BP region (res. 62-72)"},{"atomspec":"#424.1/I:70","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#303030","default_visible":true,"feature":"branch_point_adenosine","index":8,"label_model_id":"424.2.1.8","model_name":"label_08_BP_A_res_70","selector_name":"P_6EXN_branch_A","text":"BP-A (res. 70)"},{"atomspec":"#424.1/I:94","category_key":"pre_mRNA_features","category_model_id":"424.2.1","category_name":"pre-mRNA features","color":"#303030","default_visible":true,"feature":"three_prime_splice_site","index":9,"label_model_id":"424.2.1.9","model_name":"label_09_3_SS_res_93_95","selector_name":"P_6EXN_3SS","text":"3\'SS (res. 93-95)"},{"atomspec":"#424.1/2:28","category_key":"snRNA_snRNA_regions","category_model_id":"424.2.2","category_name":"snRNA-snRNA interacting regions","color":"#047857","default_visible":false,"feature":"U2_U6_helix_I_partner","index":10,"label_model_id":"424.2.2.1","model_name":"label_10_U2_U6_helix_I_res_26_30","selector_name":"P_6EXN_U2_U6_helix_I_partner","text":"U2/U6 helix I (res. 26-30)"},{"atomspec":"#424.1/2:38","category_key":"snRNA_pre_mRNA_regions","category_model_id":"424.2.3","category_name":"snRNA-pre-mRNA regions","color":"#0B6E2D","default_visible":true,"feature":"U2_branchpoint_pairing_region","index":11,"label_model_id":"424.2.3.1","model_name":"label_11_U2_BP_pairing_res_33_42","selector_name":"P_6EXN_U2_branchpoint_pairing_region","text":"U2 BP pairing (res. 33-42)"},{"atomspec":"#424.1/2:57","category_key":"internal_stem_loops","category_model_id":"424.2.4","category_name":"internal stem loops","color":"#167A38","default_visible":false,"feature":"U2_stem_IIa","index":12,"label_model_id":"424.2.4.1","model_name":"label_12_U2_stem_IIa_res_46_48_54_60","selector_name":"P_6EXN_U2_stem_IIa","text":"U2 stem IIa (res. 46-48;54-60)"},{"atomspec":"#424.1/5:97","category_key":"snRNA_pre_mRNA_regions","category_model_id":"424.2.3","category_name":"snRNA-pre-mRNA regions","color":"#1B3CD0","default_visible":true,"feature":"U5_loop_I","index":13,"label_model_id":"424.2.3.2","model_name":"label_13_U5_loop_I_res_93_101","selector_name":"P_6EXN_U5_loop_I","text":"U5 loop I (res. 93-101)"},{"atomspec":"#424.1/6:16","category_key":"internal_stem_loops","category_model_id":"424.2.4","category_name":"internal stem loops","color":"#DC143C","default_visible":false,"feature":"U6_5prime_terminal_stem_loop","index":14,"label_model_id":"424.2.4.2","model_name":"label_14_U6_5_terminal_SL_res_1_30","selector_name":"P_6EXN_U6_5_terminal_stem_loop","text":"U6 5\' terminal SL (res. 1-30)"},{"atomspec":"#424.1/6:54","category_key":"snRNA_snRNA_regions","category_model_id":"424.2.2","category_name":"snRNA-snRNA interacting regions","color":"#D0183C","default_visible":false,"feature":"U6_U2_helix_I_partner","index":15,"label_model_id":"424.2.2.2","model_name":"label_15_U2_U6_helix_I_res_41_66","selector_name":"P_6EXN_U6_U2_helix_I_partner","text":"U2/U6 helix I (res. 41-66)"},{"atomspec":"#424.1/6:50","category_key":"snRNA_pre_mRNA_regions","category_model_id":"424.2.3","category_name":"snRNA-pre-mRNA regions","color":"#E01842","default_visible":true,"feature":"U6_5SS_upstream_contact","index":16,"label_model_id":"424.2.3.3","model_name":"label_16_U6_5_SS_contact_res_44_55","selector_name":"P_6EXN_U6_5SS_upstream_contact","text":"U6 5\'SS contact (res. 44-55)"},{"atomspec":"#424.1/6:50","category_key":"other_snRNA_regions","category_model_id":"424.2.5","category_name":"other snRNA regions","color":"#DC143C","default_visible":false,"feature":"U6_ACAGAGA_box","index":17,"label_model_id":"424.2.5.1","model_name":"label_17_U6_ACAGAGA_res_47_53","selector_name":"P_6EXN_U6_ACAGAGA_box","text":"U6 ACAGAGA (res. 47-53)"},{"atomspec":"#424.1/6:60","category_key":"catalytic_core_regions","category_model_id":"424.2.6","category_name":"catalytic core regions","color":"#C91236","default_visible":false,"feature":"U6_AGC_catalytic_triad","index":18,"label_model_id":"424.2.6.1","model_name":"label_18_U6_AGC_triad_res_59_61","selector_name":"P_6EXN_U6_AGC_catalytic_triad","text":"U6 AGC triad (res. 59-61)"},{"atomspec":"#424.1/6:74","category_key":"internal_stem_loops","category_model_id":"424.2.4","category_name":"internal stem loops","color":"#D61A3D","default_visible":false,"feature":"U6_ISL","index":19,"label_model_id":"424.2.4.3","model_name":"label_19_U6_ISL_res_62_85","selector_name":"P_6EXN_U6_ISL","text":"U6 ISL (res. 62-85)"}],"outline_color":"#ffffff","outline_width":3,"size":144,"structure_model_id":"424.1"}'
_EMBEDDED_SPEC = json.loads(_EMBEDDED_SPEC_JSON)

import os as _os
import tempfile as _tempfile
_fd, _spec_path = _tempfile.mkstemp(prefix='spliceosome_rna_labels_', suffix='.json')
try:
    with _os.fdopen(_fd, 'w', encoding='utf-8') as _handle:
        json.dump(_EMBEDDED_SPEC, _handle)
    create_label_models(session, _spec_path)
finally:
    try:
        _os.remove(_spec_path)
    except OSError:
        pass
