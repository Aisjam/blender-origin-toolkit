# SPDX-License-Identifier: GPL-3.0-or-later
"""Spatial calculations and object-data translation for Origin Toolkit."""

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


class Skip(ValueError):
    """The requested edit cannot safely be applied to this object."""


def shared_data(obj):
    data = obj.data
    return data is not None and data.users - int(data.use_fake_user) > 1


def child_map(objects):
    # Scanning obj.children for every selected object is quadratic on large scenes.
    objects = set(objects)
    children = defaultdict(list)
    for child in bpy.data.objects:
        if child.parent in objects:
            children[child.parent].append(child)
    return children


def check_object(obj, children):
    if obj.type != 'MESH' and not (obj.type == 'CURVE' and obj.data.dimensions == '3D'):
        raise Skip("requires a mesh or 3D curve")
    if not obj.is_editable or not obj.data.is_editable or obj.override_library or obj.data.override_library:
        raise Skip("linked or overridden data")
    if shared_data(obj):
        raise Skip("shared data, make single-user first")
    if any(obj.lock_location):
        raise Skip("location is locked")
    if obj.parent and obj.parent_type != 'OBJECT':
        raise Skip("special parenting")
    if obj.parent and obj.parent.type == 'CURVE' and obj.parent.data.use_path:
        raise Skip("curve path parenting")
    if obj.rigid_body or any(not c.mute and c.influence for c in obj.constraints):
        raise Skip("rigid body or active constraint")
    anim = obj.animation_data
    if anim and (anim.action or anim.drivers or anim.nla_tracks):
        raise Skip("animated or driven object")
    for child in children:
        if child.parent_type != 'OBJECT' or (obj.type == 'CURVE' and obj.data.use_path):
            raise Skip("special child parenting")
        if not child.is_editable or child.override_library:
            raise Skip("child is read-only")
    try:
        return obj.matrix_world.to_3x3().inverted()
    except ValueError as exc:
        raise Skip("zero scale or singular transform") from exc


def extents(points, transform=None):
    """Compute tight bounds by projecting vertices, never a rotated local box."""
    if not len(points):
        raise Skip("no vertices")
    if transform is not None:
        # Use double precision for projection. Process axes one at a time to
        # avoid allocating a second full copy of dense, evaluated geometry.
        lo, hi = [], []
        for row in transform[:3]:
            col = np.einsum('ij,j->i', points, np.array(row[:3], dtype=np.float64))
            lo.append(float(col.min()) + row[3])
            hi.append(float(col.max()) + row[3])
    else:
        lo, hi = points.min(axis=0), points.max(axis=0)
    if not all(isfinite(v) for v in (*lo, *hi)):
        raise Skip("non-finite coordinates")
    return Vector(lo), Vector(hi)


def object_extents(obj, depsgraph, world):
    source = obj.evaluated_get(depsgraph) if depsgraph is not None else obj
    temporary = source.type != 'MESH' or depsgraph is not None
    mesh = source.to_mesh() if temporary else source.data
    try:
        if mesh is None:
            raise Skip("no mesh result")
        coords = np.empty(3 * len(mesh.vertices), dtype=np.float32)
        mesh.vertices.foreach_get("co", coords)
        return extents(coords.reshape(-1, 3), obj.matrix_world if world else None)
    finally:
        if temporary:
            source.to_mesh_clear()


def edit_offset(obj, inv, center):
    """Read the live edit mesh. Each visible selected vertex contributes once."""
    bm = bmesh.from_edit_mesh(obj.data)
    coords = [v.co[:] for v in bm.verts if v.select and not v.hide]
    if not coords:
        raise Skip("no selected vertices")
    points = np.asarray(coords, dtype=np.float64)
    if center == 'MEDIAN':
        return Vector(points.mean(axis=0))
    low, high = extents(points, obj.matrix_world)
    return inv @ ((low + high) * 0.5 - obj.matrix_world.translation)


def combined_extents(boxes):
    mins, maxs = zip(*boxes)
    return Vector(map(min, zip(*mins))), Vector(map(max, zip(*maxs)))


def bound_point(target, box, old, axis_only):
    low, high = box
    mid = (low + high) * 0.5
    if target == 'CENTER':
        return mid
    i = 'XYZ'.index(target[-1])
    result = old.copy() if axis_only else mid
    result[i] = (low if target.startswith('MIN_') else high)[i]
    return result


def world_point(target, old, active, height):
    if target == 'WORLD':
        return Vector()
    if target == 'ACTIVE':
        return active.matrix_world.translation.copy()
    if target == 'HEIGHT':
        return Vector((old.x, old.y, height))
    i = 'XYZ'.index(target[-1])
    if target.startswith('AXIS_'):
        point = Vector()
        point[i] = old[i]
    else:
        point = old.copy()
        point[i] = 0.0
    return point


@dataclass
class Move:
    obj: object
    delta: Vector
    location: Vector
    translation: Vector
    children: list


def plan_move(obj, offset, children):
    # Convert the local offset through the object's basis only. Parent space
    # and matrix_parent_inverse are already accounted for by the world inverse.
    change = obj.matrix_basis.to_3x3() @ offset
    if not all(isfinite(v) for v in (*offset, *change)):
        raise Skip("invalid transform")
    if not any(offset):
        return None
    return Move(obj, offset, obj.location.copy(), change,
                [(child, child.matrix_parent_inverse.copy()) for child in children])


def apply_moves(context, moves):
    """All offsets and child inverses must be captured before the first write."""
    changed = []
    try:
        for move in moves:
            obj = move.obj
            shift = Matrix.Translation(-move.delta)
            obj.data.transform(shift, shape_keys=True)
            changed.append(move)
            obj.location = move.location + move.translation
            # Preserve the effective parent matrix even with nonuniform scale,
            # shear or multiple selected generations. Leave child channels alone.
            for child, old_inverse in move.children:
                child.matrix_parent_inverse = shift @ old_inverse
            if obj.type == 'MESH':
                obj.data.update()
            else:
                obj.data.update_tag()
        context.view_layer.update()
    except Exception:
        for move in reversed(changed):
            obj = move.obj
            obj.location = move.location
            for child, old_inverse in move.children:
                child.matrix_parent_inverse = old_inverse
            obj.data.transform(Matrix.Translation(move.delta), shape_keys=True)
            if obj.type == 'MESH':
                obj.data.update()
            else:
                obj.data.update_tag()
        context.view_layer.update()
        raise
