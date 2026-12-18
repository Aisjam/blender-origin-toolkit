# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender operators. Selection snaps have a separate Edit Mode undo path."""

from collections import Counter

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from bpy.types import Operator, PropertyGroup
from mathutils import Vector

from .placement import (
    Skip, apply_moves, bound_point, check_object, child_map, combined_extents,
    edit_offset, object_extents, plan_move, world_point,
)


SPACES = (
    ('WORLD', "World", "Use axes aligned with the scene", 'ORIENTATION_GLOBAL', 0),
    ('LOCAL', "Local", "Use each object's own axes before rotation and scale", 'ORIENTATION_LOCAL', 1),
)
CENTERS = (
    ('MEDIAN', "Mean", "Average all unique visible selected vertices"),
    ('BOUNDS', "Bounds", "Center of the world-aligned box around the selected vertices"),
)
TARGETS = [
    ('WORLD', "World Origin", "Put the origin at world (0, 0, 0)"),
    ('HEIGHT', "Set Z", "Set world height and preserve the current world X and Y"),
    ('ACTIVE', "To Active", "Match the active object's origin, keeping that object unchanged"),
    ('CENTER', "Bounds Center", "Center the origin on all three extents"),
]
for axis in 'XYZ':
    TARGETS.append(('ZERO_' + axis, axis + " = 0",
                    f"Set world {axis} to zero and keep the other coordinates"))
    TARGETS.append(('AXIS_' + axis, "To " + axis + " Axis",
                    f"Keep world {axis} and zero the other two coordinates"))
    for side, sign, name in [('MIN_', '−', 'minimum'), ('MAX_', '+', 'maximum')]:
        TARGETS.append((side + axis, sign + axis,
                        f"Place the origin on the {name} {axis} bound"))
TARGET_INFO = {key: (label, tip) for key, label, tip in TARGETS}
BOUND_TARGETS = {key for key in TARGET_INFO if key.startswith(('MIN_', 'MAX_'))} | {'CENTER'}


def distance_property():
    return FloatProperty(name="Z", description="Desired world height in scene units",
                         default=0.0, unit='LENGTH', subtype='DISTANCE', precision=4)


def only_property():
    return BoolProperty(name="Axis Only",
                        description="Change just the chosen coordinate. Combine clicks for edges and corners")


def group_property():
    return BoolProperty(name="Shared Bounds",
                        description="Use one world-aligned box for all selected objects")


def evaluated_property():
    return BoolProperty(name="Include Modifiers",
                        description="Measure evaluated vertices before the move. Origin-dependent modifiers can change afterwards")


class ORIGINTK_PG_settings(PropertyGroup):
    space: EnumProperty(name="Space", items=SPACES, default='WORLD')
    axis_only: only_property()
    together: group_property()
    evaluated: evaluated_property()
    z_value: distance_property()
    center: EnumProperty(name="Selection Center", items=CENTERS, default='MEDIAN')


def report_results(operator, moves, skipped, unchanged, *, abort=False):
    if skipped:
        prefix = "Shared bounds cancelled" if abort else f"{len(moves)} moved"
        if len(skipped) == 1:
            name, reason = skipped[0]
            detail = f"{name} ({reason})"
        else:
            counts = Counter(reason for _, reason in skipped)
            detail = ", ".join(f"{n} ({msg})" for msg, n in counts.items())
        operator.report({'WARNING'}, f"{prefix}. Skipped {detail}")
    elif moves:
        suffix = f", {unchanged} already placed" if unchanged else ""
        what = "1 origin" if len(moves) == 1 else f"{len(moves)} origins"
        operator.report({'INFO'}, f"Moved {what}{suffix}")
    else:
        operator.report({'INFO'}, "Origins already at target" if unchanged else "Select an editable object")
    return {'FINISHED'} if moves and not abort else {'CANCELLED'}


class ORIGINTK_OT_snap(Operator):
    """Position selected object origins without translating their base geometry"""
    bl_idname = "origin_toolkit.snap"
    bl_label = "Snap Origin"
    bl_options = {'REGISTER', 'UNDO'}

    target: EnumProperty(name="Target", items=TARGETS, default='MIN_Z')
    space: EnumProperty(name="Space", items=SPACES, default='WORLD')
    axis_only: only_property()
    together: group_property()
    evaluated: evaluated_property()
    z_value: distance_property()

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(context.selected_objects)

    @classmethod
    def description(cls, context, properties):
        key = properties.target
        tip = TARGET_INFO[key][1]
        if key in BOUND_TARGETS:
            tip += " in " + ("world" if properties.together or properties.space == 'WORLD' else "local") + " space"
            if key != 'CENTER':
                tip += ". " + ("Keep other coordinates" if properties.axis_only else "Center the other coordinates")
        return tip

    def draw(self, context):
        self.layout.prop(self, "target")
        if self.target in BOUND_TARGETS:
            if not self.together:
                self.layout.prop(self, "space", expand=True)
            if self.target != 'CENTER':
                self.layout.prop(self, "axis_only")
            self.layout.prop(self, "together")
            self.layout.prop(self, "evaluated")
        elif self.target == 'HEIGHT':
            self.layout.prop(self, "z_value")

    def execute(self, context):
        context.view_layer.update()
        objects = list(context.selected_objects)
        active = context.active_object
        if self.target == 'ACTIVE':
            if active not in objects or len(objects) < 2:
                self.report({'WARNING'}, "Select the reference object last, with at least one other object")
                return {'CANCELLED'}
            objects.remove(active)
        is_bounds = self.target in BOUND_TARGETS
        group = is_bounds and self.together
        world = group or self.space == 'WORLD'
        deps = context.evaluated_depsgraph_get() if is_bounds and self.evaluated else None
        children = child_map(objects)
        valid, skipped, moves = [], [], []
        unchanged = 0
        for obj in objects:
            try:
                inv = check_object(obj, children[obj])
                box = object_extents(obj, deps, world) if is_bounds else None
                valid.append((obj, inv, box))
            except (Skip, RuntimeError) as exc:
                skipped.append((obj.name, str(exc)))
        # A partial box is misleading when all parts must share one anchor.
        if group and skipped:
            return report_results(self, [], skipped, 0, abort=True)
        shared = combined_extents([entry[2] for entry in valid]) if group else None
        for obj, inv, box in valid:
            old = obj.matrix_world.translation.copy()
            try:
                if not is_bounds:
                    offset = inv @ (world_point(self.target, old, active, self.z_value) - old)
                elif world:
                    point = bound_point(self.target, shared or box, old, self.axis_only)
                    offset = inv @ (point - old)
                else:
                    offset = bound_point(self.target, box, Vector(), self.axis_only)
                move = plan_move(obj, offset, children[obj])
                if move:
                    moves.append(move)
                else:
                    unchanged += 1
            except Skip as exc:
                skipped.append((obj.name, str(exc)))
        if group and skipped:
            return report_results(self, [], skipped, 0, abort=True)
        if moves:
            apply_moves(context, moves)
        return report_results(self, moves, skipped, unchanged)


class ORIGINTK_OT_selection(Operator):
    """Set each origin from selected vertices, edges or faces and stay in Edit Mode"""
    bl_idname = "origin_toolkit.selection"
    bl_label = "Origin to Selected Geometry"
    # An Edit Mesh undo step only records vertices. Store one Object Mode
    # snapshot explicitly so Undo restores the object transform as well.
    bl_options = {'REGISTER'}

    center: EnumProperty(name="Center", items=CENTERS, default='MEDIAN')

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        context.view_layer.update()
        objects = list(context.objects_in_mode_unique_data)
        children = child_map(objects)
        moves, skipped, unchanged = [], [], 0
        for obj in objects:
            try:
                inv = check_object(obj, children[obj])
                delta = edit_offset(obj, inv, self.center)
                move = plan_move(obj, delta, children[obj])
                if move:
                    moves.append(move)
                else:
                    unchanged += 1
            except Skip as exc:
                skipped.append((obj.name, str(exc)))
        if moves:
            if bpy.ops.object.mode_set(mode='OBJECT') != {'FINISHED'}:
                self.report({'WARNING'}, "Could not leave Edit Mode")
                return {'CANCELLED'}
            try:
                apply_moves(context, moves)
                if context.preferences.edit.use_global_undo and bpy.ops.ed.undo_push.poll():
                    bpy.ops.ed.undo_push(message=self.bl_label)
            finally:
                bpy.ops.object.mode_set(mode='EDIT')
        return report_results(self, moves, skipped, unchanged)
