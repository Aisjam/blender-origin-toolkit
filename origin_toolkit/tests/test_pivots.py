# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender --background --factory-startup --python-exit-code 1 --python tests/test_pivots.py"""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector


def close(actual, expected):
    assert (actual - Vector(expected)).length < 5e-5, (tuple(actual), tuple(expected))


def make_mesh(location=(2, 3, 4)):
    mesh = bpy.data.meshes.new("Tetrahedron")
    mesh.from_pydata([(1, 1, 1), (5, 1, 1), (1, 3, 1), (1, 1, 7)], [],
                     [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)])
    mesh.update()
    obj = bpy.data.objects.new("Test", mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (0.3, -0.5, 0.7)
    obj.scale = (1.5, -2, 0.75)
    return obj


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[-1]
    bpy.context.view_layer.update()


def positions(obj):
    return [obj.matrix_world @ v.co for v in obj.data.vertices]


def verify(obj, origin, vertices):
    close(obj.matrix_world.translation, origin)
    assert len(obj.data.vertices) == len(vertices)
    for actual, expected in zip(positions(obj), vertices):
        close(actual, expected)


def snap(target, **options):
    result = bpy.ops.origin_toolkit.snap(target=target, **options)
    assert result == {'FINISHED'}, (target, result)
    bpy.context.view_layer.update()
    close(bpy.context.scene.cursor.location, (10, 11, 12))


def world_targets():
    targets = dict(WORLD=(0, 0, 0), HEIGHT=(2, 3, -1.25),
                   ZERO_X=(0, 3, 4), ZERO_Y=(2, 0, 4), ZERO_Z=(2, 3, 0),
                   AXIS_X=(2, 0, 0), AXIS_Y=(0, 3, 0), AXIS_Z=(0, 0, 4))
    for target, expected in targets.items():
        obj = make_mesh()
        select(obj)
        before = positions(obj)
        snap(target, **({'z_value': -1.25} if target == 'HEIGHT' else {}))
        verify(obj, expected, before)

    obj, anchor = make_mesh(), make_mesh((-4, 1, 7))
    select(obj, anchor)
    before, fixed = positions(obj), positions(anchor)
    snap('ACTIVE')
    verify(obj, (-4, 1, 7), before)
    verify(anchor, (-4, 1, 7), fixed)

    obj = make_mesh()
    obj.scale.x = 0
    select(obj)
    before = positions(obj)
    assert bpy.ops.origin_toolkit.snap(target='WORLD') == {'CANCELLED'}
    bpy.context.view_layer.update()
    verify(obj, (2, 3, 4), before)


def bounds():
    # The rotated tetrahedron's world bounds differ from its transformed local box.
    for space in ('LOCAL', 'WORLD'):
        for target in ('MIN_X', 'MAX_X', 'MIN_Y', 'MAX_Y', 'MIN_Z', 'MAX_Z', 'CENTER'):
            for axis_only in ((False,) if target == 'CENTER' else (False, True)):
                obj = make_mesh()
                select(obj)
                before = positions(obj)
                points = before if space == 'WORLD' else [v.co.copy() for v in obj.data.vertices]
                expected = Vector((min(c) + max(c)) / 2 for c in zip(*points))
                if axis_only:
                    expected = obj.matrix_world.translation.copy() if space == 'WORLD' else Vector()
                if target != 'CENTER':
                    i = 'XYZ'.index(target[-1])
                    extreme = min if target.startswith('MIN') else max
                    expected[i] = extreme(p[i] for p in points)
                if space == 'LOCAL':
                    expected = obj.matrix_world @ expected
                snap(target, space=space, axis_only=axis_only)
                verify(obj, expected, before)


def hierarchy():
    parent, child, grandchild = [make_mesh((i, -i, 1)) for i in range(1, 4)]
    child.parent, grandchild.parent = parent, child
    child.shape_key_add(name="Basis")
    key = child.shape_key_add(name="Raised")
    key.data[1].co.z += 1
    select(parent, child)
    before = [positions(obj) for obj in (parent, child, grandchild)]
    old_key = child.matrix_world @ key.data[1].co
    old_grandchild = grandchild.matrix_world.translation.copy()
    snap('WORLD')
    verify(parent, (0, 0, 0), before[0])
    verify(child, (0, 0, 0), before[1])
    verify(grandchild, old_grandchild, before[2])
    close(child.matrix_world @ child.data.shape_keys.key_blocks["Raised"].data[1].co, old_key)


def edit_selection():
    first, second = make_mesh(), make_mesh((-7, 2, 0))
    select(first, second)
    before = [positions(first), positions(second)]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    for obj in (first, second):
        bm = bmesh.from_edit_mesh(obj.data)
        for v in bm.verts:
            v.select_set(v.index < 3)
        bmesh.update_edit_mesh(obj.data)
    for center in ('MEDIAN', 'BOUNDS'):
        assert bpy.ops.origin_toolkit.selection(center=center) == {'FINISHED'}
        bpy.context.view_layer.update()
        close(bpy.context.scene.cursor.location, (10, 11, 12))
        assert bpy.context.mode == 'EDIT_MESH' and bpy.context.active_object == second
        for obj, verts in zip((first, second), before):
            selected = {v.index for v in bmesh.from_edit_mesh(obj.data).verts if v.select}
            assert selected == {0, 1, 2}, selected
            if center == 'MEDIAN':
                expected = sum(verts[:3], Vector()) / 3
            else:
                expected = Vector((min(c) + max(c)) / 2 for c in zip(*verts[:3]))
            close(obj.matrix_world.translation, expected)
    bpy.ops.object.mode_set(mode='OBJECT')
    for obj, verts in zip((first, second), before):
        verify(obj, obj.matrix_world.translation, verts)



def assembly():
    left, right = make_mesh((-3, 2, 5)), make_mesh((6, 1, 8))
    select(left, right)
    a, b = positions(left), positions(right)
    expected = Vector((min(c)+max(c))/2 for c in zip(*(a+b)))
    expected.z = min(v.z for v in a+b)
    snap('MIN_Z', together=True)
    verify(left, expected, a)
    verify(right, expected, b)

    # A shared mesh is skipped even when just one of its users is selected.
    duplicate = left.copy()
    bpy.context.collection.objects.link(duplicate)
    duplicate.location.x += 1
    select(left)
    d = positions(duplicate)
    old = duplicate.matrix_world.translation.copy()
    assert bpy.ops.origin_toolkit.snap(target='WORLD') == {'CANCELLED'}
    verify(left, expected, a)
    verify(duplicate, old, d)
    select(left, right)
    assert bpy.ops.origin_toolkit.snap(target='CENTER', together=True) == {'CANCELLED'}
    verify(right, expected, b)


def modifiers_and_curves():
    obj = make_mesh()
    select(obj)
    mod = obj.modifiers.new("Array", 'ARRAY')
    mod.count = 3
    mod.relative_offset_displace = (0, 0, -1)
    bpy.context.view_layer.update()
    before = positions(obj)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts = positions(evaluated)
    expected = Vector((min(c)+max(c))/2 for c in zip(*pts))
    expected.z = min(v.z for v in pts)
    snap('MIN_Z', evaluated=True)
    verify(obj, expected, before)

    bpy.ops.curve.primitive_bezier_curve_add(location=(2, -3, 6))
    curve = bpy.context.object
    curve.data.dimensions = '3D'
    curve.data.bevel_depth = 0.1
    select(curve)
    pts = [curve.matrix_world @ p.co for p in curve.data.splines[0].bezier_points]
    snap('WORLD')
    close(curve.matrix_world.translation, (0, 0, 0))
    for p, expected in zip(curve.data.splines[0].bezier_points, pts):
        close(curve.matrix_world @ p.co, expected)


def edit_undo():
    # Undo can invalidate every Python datablock reference. Always run last.
    obj = make_mesh()
    select(obj)
    start = obj.matrix_world.translation.copy()
    bpy.ops.ed.undo_push(message="Object before edit")
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    vert = next(iter(bm.verts))
    vert.co.x += 0.25
    vert.select_set(True)
    target = obj.matrix_world @ vert.co
    bmesh.update_edit_mesh(obj.data)
    bpy.ops.ed.undo_push(message="Selected point")
    assert bpy.ops.origin_toolkit.selection(center='MEDIAN') == {'FINISHED'}
    close(obj.matrix_world.translation, target)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    obj = bpy.context.object
    close(obj.matrix_world.translation, start)
    restored = next(v for v in bmesh.from_edit_mesh(obj.data).verts if v.select)
    close(obj.matrix_world @ restored.co, target)
    assert bpy.ops.ed.redo() == {'FINISHED'}
    obj = bpy.context.object
    close(obj.matrix_world.translation, target)
    if obj.mode == 'EDIT':
        bpy.ops.object.mode_set(mode='OBJECT')
    close(obj.matrix_world @ obj.data.vertices[0].co, target)


if __name__ == "__main__":
    if not bpy.app.background or '--factory-startup' not in sys.argv or bpy.data.filepath:
        raise RuntimeError("Run only in a fresh Blender background session with --factory-startup")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import origin_toolkit

    origin_toolkit.register()
    try:
        bpy.context.scene.cursor.location = (10, 11, 12)
        world_targets()
        bounds()
        hierarchy()
        edit_selection()
        assembly()
        modifiers_and_curves()
        edit_undo()
        print("Origin Toolkit pivot checks passed")
    finally:
        origin_toolkit.unregister()
