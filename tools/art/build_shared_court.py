"""Build the shared court FBX, editable Blender scenes, and night-court home art."""

from math import ceil, cos, pi, sin
from pathlib import Path

import bpy
from mathutils import Vector


PACKAGE = Path(__file__).resolve().parents[2] / "platform/unity/com.dropshot.art"
RESOURCE = PACKAGE / "Runtime/Resources/DropShot"
SOURCE = PACKAGE / "art-src~"
PREVIEWS = SOURCE / "previews"
DOUBLES = 10.97 / 2
SINGLES = 8.23 / 2
BASELINE = 23.77 / 2
SERVICE = 6.40
POST = DOUBLES + 0.914
SURROUND_X, SURROUND_Y = 18.29 / 2, 36.57 / 2
POST_HEIGHT, CENTRE_HEIGHT = 1.07, 0.914


def material(name, hex_color, roughness=0.82, emission=0):
    rgba = tuple(int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4))
    color = tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgba) + (1,)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs['Base Color'].default_value = color
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Emission Color'].default_value = color
    shader.inputs['Emission Strength'].default_value = emission
    return mat


class MeshParts:
    def __init__(self):
        self.vertices = []
        self.faces = []

    def add(self, vertices, faces):
        offset = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(i + offset for i in face) for face in faces)

    def floor(self, left, right, near, far, z):
        self.add(((left, near, z), (right, near, z), (right, far, z), (left, far, z)), ((0, 1, 2, 3),))

    def box(self, left, right, near, far, bottom, top):
        self.add(
            [(x, y, z) for z in (bottom, top) for x, y in ((left, near), (right, near), (right, far), (left, far))],
            ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)),
        )

    def cylinder(self, x, y, bottom, top, radius, sides=16):
        vertices = [(x + radius * cos(2 * pi * i / sides), y + radius * sin(2 * pi * i / sides), z)
                    for z in (bottom, top) for i in range(sides)]
        faces = [tuple(reversed(range(sides))), tuple(range(sides, sides * 2))]
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((i, j, j + sides, i + sides))
        self.add(vertices, faces)

    def object(self, name, mat, collection):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(mat)
        mesh.update()
        model = bpy.data.objects.new(name, mesh)
        collection.objects.link(model)
        return model


def court_surface(collection):
    surround = MeshParts()
    surround.box(-SURROUND_X, SURROUND_X, -SURROUND_Y, SURROUND_Y, -0.12, -0.005)
    for left, right, near, far in (
        (-SURROUND_X, -DOUBLES, -SURROUND_Y, SURROUND_Y),
        (DOUBLES, SURROUND_X, -SURROUND_Y, SURROUND_Y),
        (-DOUBLES, DOUBLES, -SURROUND_Y, -BASELINE),
        (-DOUBLES, DOUBLES, BASELINE, SURROUND_Y),
    ):
        surround.floor(left, right, near, far, 0)
    surround.object("Green acrylic runoff", material("Court_Runoff", "254744"), collection)

    hardcourt = MeshParts()
    hardcourt.floor(-SINGLES, SINGLES, -BASELINE, BASELINE, 0)
    hardcourt.object("Blue acrylic singles court", material("Court_Blue", "24568A"), collection)
    alleys = MeshParts()
    alleys.floor(-DOUBLES, -SINGLES, -BASELINE, BASELINE, 0)
    alleys.floor(SINGLES, DOUBLES, -BASELINE, BASELINE, 0)
    alleys.object("Doubles alleys", material("Court_Alleys", "224B73"), collection)

    paint = MeshParts()
    width = 0.05
    base_width = 0.08
    z = 0.001
    # ITF dimensions are measured to the outer edge of each painted line.
    for near, far in ((-BASELINE, -BASELINE + base_width), (BASELINE - base_width, BASELINE)):
        paint.floor(-DOUBLES, DOUBLES, near, far, z)
    for left, right in ((-DOUBLES, -DOUBLES + width), (-SINGLES, -SINGLES + width),
                        (SINGLES - width, SINGLES), (DOUBLES - width, DOUBLES)):
        paint.floor(left, right, -BASELINE + base_width, BASELINE - base_width, z)
    for near, far in ((-SERVICE, -SERVICE + width), (SERVICE - width, SERVICE)):
        paint.floor(-SINGLES + width, SINGLES - width, near, far, z)
    paint.floor(-width / 2, width / 2, -SERVICE + width, SERVICE - width, z)
    paint.floor(-width / 2, width / 2, -BASELINE + base_width, -BASELINE + base_width + 0.10, z)
    paint.floor(-width / 2, width / 2, BASELINE - base_width - 0.10, BASELINE - base_width, z)
    white = material("Court_White", "F2F5F7")
    paint.object("ITF court lines", white, collection)
    return white


def net_height(x):
    return CENTRE_HEIGHT + (POST_HEIGHT - CENTRE_HEIGHT) * (x / POST) ** 2


def net_assembly(collection, white):
    posts = MeshParts()
    for x in (-POST, POST):
        posts.cylinder(x, 0, 0, 1.085, 0.0635)
        posts.cylinder(x, 0, 0, 0.024, 0.074)
    posts.object("Doubles net posts", material("Court_Posts", "273942", 0.55), collection)

    tape = MeshParts()
    tape_depth = 0.0635
    slices = 24
    for i in range(slices + 1):
        x = POST * (2 * i / slices - 1)
        top = net_height(x)
        tape.vertices.extend(((x, -0.018, top - tape_depth), (x, 0.018, top - tape_depth),
                              (x, 0.018, top), (x, -0.018, top)))
    for i in range(slices):
        for edge in range(4):
            start = 4 * i + edge
            end = 4 * i + (edge + 1) % 4
            tape.faces.append((start, end, end + 4, start + 4))
    tape.faces.extend(((0, 3, 2, 1), tuple(4 * slices + i for i in range(4))))
    tape.box(-0.025, 0.025, -0.012, 0.012, 0, CENTRE_HEIGHT - 0.025)
    tape.object("White headband and centre strap", white, collection)

    netting = MeshParts()
    cells = ceil(2 * POST / 0.046)
    half_cord = 0.004
    bottom = 0.008
    for i in range(1, cells):
        x = POST * (2 * i / cells - 1)
        top = net_height(x) - tape_depth + 0.002
        netting.add([(x + offset, y, z) for y in (-0.0005, 0.0005)
                     for offset, z in ((-half_cord, bottom), (half_cord, bottom),
                                       (half_cord, top), (-half_cord, top))],
                    ((0, 1, 2, 3), (7, 6, 5, 4)))
    for row in range(20):
        fraction = row / 20
        start = len(netting.vertices)
        for i in range(slices + 1):
            x = POST * (2 * i / slices - 1)
            z = bottom + fraction * (net_height(x) - tape_depth - bottom)
            netting.vertices.extend(((x, -0.001, z - half_cord), (x, -0.001, z + half_cord),
                                     (x, 0.001, z - half_cord), (x, 0.001, z + half_cord)))
        for i in range(slices):
            a = start + 4 * i
            netting.faces.extend(((a, a + 4, a + 5, a + 1), (a + 3, a + 7, a + 6, a + 2)))
    netting.object("Open-weave net", material("Court_Net", "17262D"), collection)


def camera(scene, position, aim, lens, ortho=False):
    data = bpy.data.cameras.new(scene.name)
    obj = bpy.data.objects.new(scene.name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(aim) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    if ortho:
        data.type = 'ORTHO'
        data.ortho_scale = lens
    else:
        data.lens = lens
    scene.camera = obj


def light(scene, name, location, aim, power, size, rgb):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = power
    data.size = size
    data.color = rgb
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(aim) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def render_settings(scene, width, height, sky, strength, samples):
    scene.world = bpy.data.worlds.new(scene.name)
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (*sky, 1)
    bg.inputs['Strength'].default_value = strength
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'AgX'


def court_preview(scene):
    ground = MeshParts()
    ground.floor(-100, 100, -100, 100, -0.123)
    ground.object("Preview surround", material("Preview backdrop", "141C29"), scene.collection)
    camera(scene, (15, -22, 29), (0, 0, 0), 42, ortho=True)
    render_settings(scene, 800, 640, (0.49, 0.60, 0.84), 0.58, 24)
    light(scene, "Daylight", (-8, -12, 21), (0, 0, 0), 6000, 14, (1, 0.93, 0.83))
    light(scene, "Sky fill", (8, 12, 16), (0, 0, 0), 3000, 12, (0.70, 0.84, 1))


def night_environment(scene):
    architecture = MeshParts()
    pavement = MeshParts()
    fixtures = MeshParts()
    strips = MeshParts()
    pavement.floor(-65, 65, -65, 65, -0.123)
    pavement.object("Asphalt beyond the court", material("Night_Asphalt", "172632", 0.48), scene.collection)
    architecture.box(-11.5, 11.5, 16.2, 16.48, 0, 2.65)
    architecture.box(-11.52, 11.52, 16.14, 16.54, 2.56, 2.71)
    for side in (-1, 1):
        outer = side * 9.50
        architecture.box(outer - 0.35, outer + 0.35, -27, 16.3, 0, 0.44)
        architecture.box(outer - 0.035, outer + 0.035, -17, 16.2, 3.65, 3.74)
        architecture.box(outer - 0.029, outer + 0.029, -17, 16.2, 1.22, 1.28)
        for y in (-14, -6, 2, 10, 16.2):
            architecture.box(outer - 0.10, outer + 0.10, y - 0.10, y + 0.10, 0, 4.3)
        for y, length in ((-3.2, 3.3), (6, 1.7), (14, 1.7)):
            x = side * 8.98
            fixtures.box(x - 0.045, x + 0.045, y - length / 2, y + length / 2, 0.15, 0.31)
            strips.box(x - 0.047, x + 0.047, y - length / 2 + 0.08, y + length / 2 - 0.08, 0.22, 0.26)
            light(scene, "Lime spill", (x, y, 0.35), (side * 7.6, y + 1, 0), 42, length, (0.59, 1, 0.19))
        x = side * 8.2
        strips.box(x - 0.075, x + 0.075, 16.18, 16.21, 0.55, 2.27)
        light(scene, "Entrance light", (x, 15.8, 1.8), (x, 16.2, 1.1), 26, 0.55, (0.47, 1, 0.23))
        light(scene, "Side flood", (side * 9.6, -10, 5.4), (side * 4.3, -4, 0), 550, 5, (0.38, 0.56, 1))
        light(scene, "Far flood", (side * 9.3, 13, 5.0), (side * 5.5, 9, 0), 380, 4, (0.36, 0.49, 1))
    architecture.object("Perimeter walls and posts", material("Night_Architecture", "202B39"), scene.collection)
    fixtures.object("Low light housings", material("Night_Housings", "273141", 0.55), scene.collection)
    strips.object("Lime perimeter lighting", material("Night_Lime", "C6F432", 0.50, emission=3.5), scene.collection)


def night_sky(world):
    tree = world.node_tree
    background = tree.nodes.get('Background')
    coordinates = tree.nodes.new('ShaderNodeTexCoord')
    split = tree.nodes.new('ShaderNodeSeparateXYZ')
    altitude = tree.nodes.new('ShaderNodeMath')
    altitude.operation = 'MULTIPLY'
    altitude.inputs[1].default_value = -1
    ramp = tree.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'EASE'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.017, 0.027, 0.045, 1)
    ramp.color_ramp.elements[1].position = 0.21
    ramp.color_ramp.elements[1].color = (0.004, 0.007, 0.014, 1)
    camera_background = tree.nodes.new('ShaderNodeBackground')
    camera_ray = tree.nodes.new('ShaderNodeLightPath')
    mix = tree.nodes.new('ShaderNodeMixShader')
    tree.links.new(coordinates.outputs['Normal'], split.inputs['Vector'])
    tree.links.new(split.outputs['Z'], altitude.inputs[0])
    tree.links.new(altitude.outputs[0], ramp.inputs['Fac'])
    tree.links.new(ramp.outputs['Color'], camera_background.inputs['Color'])
    tree.links.new(camera_ray.outputs['Is Camera Ray'], mix.inputs[0])
    tree.links.new(background.outputs['Background'], mix.inputs[1])
    tree.links.new(camera_background.outputs['Background'], mix.inputs[2])
    tree.links.new(mix.outputs['Shader'], tree.nodes.get('World Output').inputs['Surface'])


def bloom(scene):
    tree = bpy.data.node_groups.new("Perimeter light bloom", 'CompositorNodeTree')
    scene.compositing_node_group = tree
    tree.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    layers = tree.nodes.new('CompositorNodeRLayers')
    layers.scene = scene
    glow = tree.nodes.new('CompositorNodeGlare')
    glow.location.x = 260
    glow.inputs['Type'].default_value = 'Fog Glow'
    glow.inputs['Threshold'].default_value = 0.38
    glow.inputs['Strength'].default_value = 0.48
    glow.inputs['Size'].default_value = 0.46
    output = tree.nodes.new('NodeGroupOutput')
    output.location.x = 510
    tree.links.new(layers.outputs['Image'], glow.inputs['Image'])
    tree.links.new(glow.outputs['Image'], output.inputs['Image'])


def render_night(scene, file, width, height):
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.filepath = str(file)
    bpy.ops.render.render(scene=scene.name, write_still=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    (RESOURCE / 'UI').mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    scene.name = "Court | asset and overview"
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    geometry = bpy.data.collections.new("Court FBX geometry")
    scene.collection.children.link(geometry)
    white = court_surface(geometry)
    net_assembly(geometry, white)

    # Collapse the export to one centred, unrotated model, keeping separate editable parts in the source.
    copies = []
    triangles = 0
    for obj in geometry.objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
        duplicate = obj.copy()
        duplicate.data = obj.data.copy()
        scene.collection.objects.link(duplicate)
        duplicate.select_set(True)
        copies.append(duplicate)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    model = bpy.context.object
    model.name = 'Court'
    bpy.ops.export_scene.fbx(
        filepath=str(RESOURCE / 'Court.fbx'), use_selection=True, object_types={'MESH'},
        global_scale=1, apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS',
        axis_forward='-Z', axis_up='Y', bake_space_transform=True, use_triangles=True,
        bake_anim=False,
    )
    bpy.data.objects.remove(model, do_unlink=True)
    bpy.data.orphans_purge(do_recursive=True)

    court_preview(scene)
    scene.render.filepath = '//previews/Court.png'
    night = bpy.data.scenes.new("Home | night court")
    night.collection.children.link(geometry)
    camera(night, (1.10, -17.6, 2.22), (-0.55, 12, 1.8), 24)
    render_settings(night, 1920, 1080, (0.20, 0.30, 0.52), 0.045, 32)
    night_sky(night.world)
    night_environment(night)
    bloom(night)
    night.render.filepath = '//../Runtime/Resources/DropShot/UI/HomeBackground.png'
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
                area.spaces.active.shading.color_type = 'MATERIAL'

    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / 'Court.blend'))
    bpy.ops.render.render(scene=scene.name, write_still=True)
    render_night(night, RESOURCE / 'UI/HomeBackground.png', 1920, 1080)
    render_night(night, PREVIEWS / 'HomeBackground.png', 640, 360)
    print(f"Court exported with {triangles:,} triangles and {len(geometry.objects)} editable parts.")


if __name__ == '__main__':
    main()
