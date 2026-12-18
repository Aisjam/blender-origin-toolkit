# Origin Toolkit 1.0.0

Setting an object’s origin is one of those jobs that has me jumping all over Blender. I’m in the Object menu one minute, digging through Options for Affect Only Origins the next, then hopping into Edit Mode to snap the 3D cursor to a selection.

When I’m building game assets, I do this a lot. I want a column to spawn with its base on the ground, a door to swing on its hinges and a floating platform to keep its landing surface at the same height when I scale it.

So I built Origin Toolkit to put the controls I use most in one panel. I can snap an origin straight to the bounds of an object, a world axis or the centre of selected geometry, all while leaving the mesh and my 3D cursor where I put them.

[Download the Blender extension](https://github.com/Aisjam/blender-origin-toolkit/raw/refs/heads/main/dist/origin_toolkit-1.0.0.zip) · [Download the example scene](https://github.com/Aisjam/blender-origin-toolkit/raw/refs/heads/main/examples/Origin_Toolkit_Examples.blend)

![Column base, door hinge and floating platform pivots](examples/Origin_Toolkit_Pivots.png)

## Install

1. In Blender, open **Edit → Preferences → Get Extensions**.
2. Open the menu at the top right, choose **Install from Disk** and select the original ZIP. Enable **Origin Toolkit** if necessary.
3. In a 3D Viewport, press **N** and open the **Origin** tab. The panel changes when you enter Mesh Edit Mode.

The extension targets Blender 4.2 and later. Tested in Blender 4.3.2. It runs locally using Blender's Python libraries and needs no network access. The Python source, licence and regression tests are inside the ZIP.

## Try a spawn point

Select a prop in Object Mode. Leave **Affect Only Origins**, **Axis Only** and **Shared Bounds** off. Choose **World → −Z Base**. Its bottom centre becomes the origin. The object stays where you modelled it.

To test the result on a separate, unparented prop with no delta transforms, duplicate it with **Shift D**, right-click to cancel the translation, then press **Alt G**. The duplicate's base should meet the world origin. Delete the test duplicate when finished. A different export root, an exporter that bakes transforms, or an engine import setting can affect which point the engine ultimately uses. Test one exported asset before processing a library.

### Three examples

The companion scene contains three editable meshes. Each is ready to try. Its **Start here** text block contains the exercises.

| Object | How to recreate the pivot | Quick check |
| --- | --- | --- |
| Fluted column | Bounds Center, then −Z Base | S Z 1.5 keeps the plinth on the ground. |
| Temple door | Bounds Center, then Tab. Select the Hinge barrels vertex group and use Mean → Origin to Selection. Tab back. | R Z 45 swings the door around the pins. |
| Floating platform | Bounds Center, then +Z Top | S Z 0.65 changes the thickness below the landing point. |

## Set Origin

- **Affect Only Origins** is Blender's normal toggle for manual transforms in Object Mode. Use G to move the origin manually. Switch it off again before positioning or testing a prop. The custom buttons work with it off.
- **To Geometry** uses Blender's median geometry centre. **To 3D Cursor** uses the cursor location. **Mass · Surface** and **Mass · Volume** call Blender's centre-of-mass tools. Use a closed mesh for volume.
- **To Active Origin** matches the last selected object's origin. A reference empty also works. The reference stays in place.
- **Move Geometry to Origin** is deliberately different. This built-in Blender command moves the geometry itself.

## Bounds

**−X, +X, −Y, +Y, −Z and +Z** select the centre of a bounding-box face. **Bounds Center** uses the midpoint on all three axes. An empty corner or a gap in an irregular model can lie at the centre of a box face. Use a mesh selection when the pivot needs to be on a specific contact patch.

- **World** measures the actual vertex extents along the scene axes. **Local** follows the object's own axes, which is useful for a tilted prop. Negative scale can reverse their apparent direction.
- **Axis Only** changes just the chosen coordinate. Start at Bounds Center, enable Axis Only, then press −X, −Y, −Z to create a modular tile with a corner pivot. Click −Z alone to keep an existing horizontal offset.
- **Shared Bounds** measures all selected pieces together in world space. Leave Axis Only off for one identical pivot on every piece. It does not join or reparent objects. If any piece is unsupported, the complete group operation is cancelled.
- **Include Modifiers** appears for objects with modifiers or shape keys. It measures the evaluated mesh before the edit. Instances may need realising first. Mirror, Screw, Geometry Nodes, deformers and procedural materials that use local coordinates can change appearance when the origin changes. Inspect the result.

## World coordinates

For a pivot starting at **(2, 3, 4)**, these commands give different results.

| Button | New pivot | Use |
| --- | --- | --- |
| X = 0, Y = 0, Z = 0 | (0, 3, 4), (2, 0, 4), (2, 3, 0) | Project onto a world plane. |
| To X Axis, To Y Axis, To Z Axis | (2, 0, 0), (0, 3, 0), (0, 0, 4) | Set a rotation axis for a dial, wheel or turntable. |
| World Origin | (0, 0, 0) | Give separate parts a common world reference. |
| Set Z with Z set to 1.25 | (2, 3, 1.25) | Set an absolute world height in scene units. |

**Z = 0** always uses the world floor. **−Z Base** follows the object, even if it is suspended above that floor.

## Selected geometry

Press **Tab** on a mesh, select vertices, edges or faces, then choose **Mean** or **Bounds** and click **Origin to Selection**. A single vertex gives an exact snap. An edge gives its midpoint. A circular loop can define an axle or socket. Multi-object Edit Mode computes one centre per edited mesh.

**Mean** counts each visible selected vertex once, so denser parts have greater influence. **Bounds** takes the centre of the selection's world-aligned box. Neither method weights faces by area. The command returns to Edit Mode. Keep **Global Undo** on for full undo of origin and geometry. Redo can return to Object Mode. Use Tab to resume editing.

## Scope and safeguards

The custom Object Mode buttons support editable meshes and traditional 3D curves. Curve bounds use sampled geometry. The selected-geometry command is for meshes. Custom operations preserve ordinary object-parented children's world positions and translate shape keys with the mesh.

Custom snaps skip shared data, library overrides, locked location channels, zero scale, active constraints, rigid bodies, object animation or drivers, and unsupported parenting. **Make Data Single User** gives the selected objects independent data if you choose to break an intentional link. Manual transforms and native Blender commands use Blender's own behaviour. Place pivots before rigging or adding animation.

## Development

With the package contents extracted into a folder named `origin_toolkit`, run the following from the directory containing that folder. The tests require a disposable factory scene and never save the test scene.

```sh
blender --background --factory-startup --python-exit-code 1 --python origin_toolkit/tests/test_pivots.py
blender --command extension validate origin_toolkit
blender --command extension build --source-dir origin_toolkit
```

[Blender object origins](https://docs.blender.org/manual/en/latest/scene_layout/object/origin.html) · [Installing extensions](https://docs.blender.org/manual/en/4.3/editors/preferences/extensions.html)

GPL-3.0-or-later. See LICENSE.
