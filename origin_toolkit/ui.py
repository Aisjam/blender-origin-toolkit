# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact native sidebar panels for Object and Mesh Edit modes."""

import bpy

from .operators import BOUND_TARGETS, TARGET_INFO
from .placement import shared_data


def snap(layout, key, settings, label=None, icon='NONE'):
    button = layout.operator("origin_toolkit.snap", text=label or TARGET_INFO[key][0], icon=icon)
    button.target = key
    if key in BOUND_TARGETS:
        button.space = 'WORLD' if settings.together else settings.space
        button.axis_only = settings.axis_only
        button.together = settings.together
        button.evaluated = settings.evaluated
    elif key == 'HEIGHT':
        button.z_value = settings.z_value


def native(layout, key, label, icon='NONE'):
    button = layout.operator("object.origin_set", text=label, icon=icon)
    button.type = key
    button.center = 'MEDIAN'


def shared_notice(layout, edit=False):
    box = layout.box()
    box.label(text="Shared object data", icon='LINKED')
    if edit:
        box.label(text="Make single-user in Object Mode")
    else:
        box.label(text="Custom snaps skip linked copies")
        button = box.operator("object.make_single_user", text="Make Data Single User", icon='UNLINKED')
        button.type = 'SELECTED_OBJECTS'
        button.object = False
        button.obdata = True
        button.material = False
        button.animation = False
        button.obdata_animation = False


class OriginPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Origin"

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'


class VIEW3D_PT_origin_toolkit(OriginPanel, bpy.types.Panel):
    bl_idname = "VIEW3D_PT_origin_toolkit"
    bl_label = "Origin Toolkit"
    bl_order = 0

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_MESH'}

    def draw_header(self, context):
        self.layout.label(text="", icon='OBJECT_ORIGIN')

    def draw(self, context):
        layout = self.layout
        settings = context.window_manager.origin_toolkit
        edit = context.mode == 'EDIT_MESH'
        objects = context.objects_in_mode_unique_data if edit else context.selected_objects
        shared = any(shared_data(o) for o in objects if o.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'ARMATURE', 'LATTICE'})
        if edit:
            if shared:
                shared_notice(layout, edit=True)
            if not context.preferences.edit.use_global_undo:
                layout.label(text="Global Undo is off", icon='ERROR')
            layout.label(text="Selected Geometry", icon='EDITMODE_HLT')
            layout.row().prop(settings, "center", expand=True)
            row = layout.row()
            row.scale_y = 1.3
            row.operator("origin_toolkit.selection", text="Origin to Selection", icon='PIVOT_MEDIAN').center = settings.center
            layout.label(text="One origin per edited mesh")
            return

        tool = context.tool_settings
        row = layout.row()
        row.scale_y = 1.2
        row.prop(tool, "use_transform_data_origin", toggle=True,
                 text="Affect Only Origins", icon='TRANSFORM_ORIGINS')
        if tool.use_transform_data_origin:
            row = layout.row()
            row.alert = True
            row.label(text="Manual transforms affect origins", icon='INFO')
        if shared:
            shared_notice(layout)

        layout.label(text="Set Origin")
        col = layout.column(align=True)
        col_native = col.row(align=True)
        col_native.enabled = not shared
        native(col_native, 'ORIGIN_GEOMETRY', "To Geometry", 'MESH_DATA')
        native(col_native, 'ORIGIN_CURSOR', "To 3D Cursor", 'CURSOR')
        mass = col.row(align=True)
        mass.enabled = not shared
        native(mass, 'ORIGIN_CENTER_OF_MASS', "Mass · Surface")
        native(mass, 'ORIGIN_CENTER_OF_VOLUME', "Mass · Volume")
        row = col.row(align=True)
        row.enabled = len(objects) > 1 and context.active_object in objects
        snap(row, 'ACTIVE', settings, "To Active Origin", 'PIVOT_ACTIVE')
        row = col.row(align=True)
        row.enabled = not shared
        native(row, 'GEOMETRY_ORIGIN', "Move Geometry to Origin", 'ARROW_LEFTRIGHT')
        layout.label(text="Tab for selected geometry", icon='EDITMODE_HLT')


class VIEW3D_PT_origin_toolkit_bounds(OriginPanel, bpy.types.Panel):
    bl_idname = "VIEW3D_PT_origin_toolkit_bounds"
    bl_label = "Bounds"
    bl_order = 1

    def draw_header(self, context):
        self.layout.label(text="", icon='PIVOT_BOUNDBOX')

    def draw(self, context):
        layout = self.layout
        s = context.window_manager.origin_toolkit
        if s.together:
            layout.label(text="Shared world bounds", icon='ORIENTATION_GLOBAL')
        else:
            layout.row().prop(s, "space", expand=True)
        col = layout.column(align=True)
        col.scale_y = 1.1
        for axis in 'XYZ':
            row = col.row(align=True)
            for side in ('MIN_', 'MAX_'):
                key = side + axis
                title = TARGET_INFO[key][0]
                if axis == 'Z' and not s.axis_only:
                    title += "   Base" if side == 'MIN_' else "   Top"
                snap(row, key, s, title)
        snap(col, 'CENTER', s, icon='PIVOT_BOUNDBOX')
        row = layout.row(align=True)
        row.prop(s, "axis_only")
        row.prop(s, "together")
        if s.evaluated or any(o.modifiers or getattr(o.data, "shape_keys", None) for o in context.selected_objects):
            layout.prop(s, "evaluated")
        if any(m.show_viewport and m.type in {'MIRROR', 'SCREW', 'NODES', 'SIMPLE_DEFORM', 'ARMATURE'}
               for obj in context.selected_objects for m in obj.modifiers):
            layout.label(text="Check modifier results", icon='INFO')


class VIEW3D_PT_origin_toolkit_world(OriginPanel, bpy.types.Panel):
    bl_idname = "VIEW3D_PT_origin_toolkit_world"
    bl_label = "World Coordinates"
    bl_order = 2

    def draw_header(self, context):
        self.layout.label(text="", icon='ORIENTATION_GLOBAL')

    def draw(self, context):
        s = context.window_manager.origin_toolkit
        col = self.layout.column(align=True)
        col.scale_y = 1.1
        row = col.row(align=True)
        for axis in 'XYZ':
            snap(row, 'ZERO_' + axis, s)
        row = col.row(align=True)
        for axis in 'XYZ':
            snap(row, 'AXIS_' + axis, s)
        snap(col, 'WORLD', s, "World Origin   (0, 0, 0)", 'EMPTY_AXIS')
        split = self.layout.split(factor=0.65, align=True)
        split.prop(s, "z_value")
        snap(split, 'HEIGHT', s)


PANELS = (VIEW3D_PT_origin_toolkit, VIEW3D_PT_origin_toolkit_bounds, VIEW3D_PT_origin_toolkit_world)
