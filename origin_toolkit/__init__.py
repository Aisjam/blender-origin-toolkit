# SPDX-License-Identifier: GPL-3.0-or-later
"""Origin Toolkit for Blender. Open Viewport > Sidebar > Origin."""

import bpy
from bpy.props import PointerProperty

from .operators import ORIGINTK_PG_settings, ORIGINTK_OT_snap, ORIGINTK_OT_selection
from .ui import PANELS

CLASSES = (ORIGINTK_PG_settings, ORIGINTK_OT_snap, ORIGINTK_OT_selection, *PANELS)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.origin_toolkit = PointerProperty(type=ORIGINTK_PG_settings)


def unregister():
    del bpy.types.WindowManager.origin_toolkit
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
