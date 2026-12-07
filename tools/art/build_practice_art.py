"""Build the Practice Mode art with Blender 5.3. Run from the repository root.

blender -b --factory-startup -P tools/art/build_practice_art.py -- [Environment|LandingMarker|Tile ...]
"""

from math import cos, radians, sin, sqrt, tau
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector


REPO = Path(__file__).resolve().parents[2]
PRACTICE = REPO / "games" / "practice"
RESOURCES = PRACTICE / "unity" / "Runtime" / "Resources" / "Games" / "practice"
SOURCE = PRACTICE / "art" / "src"
PREVIEWS = PRACTICE / "art" / "previews"
COURT_X = 10.97 / 2
COURT_DEPTH = 23.77 / 2
CLEAR_X = COURT_X + 4
CLEAR_DEPTH = COURT_DEPTH + 4

BOX_FACES = (
    (3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
    (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
)


def xyz(x, depth, height):
    """Court space to Blender; -Y is forward, -X is camera-right, +Z is up."""
    return (-x, -depth, height)


def linear_channel(channel):
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def rgba(hex_color):
    channels = (int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return (*map(linear_channel, channels), 1.0)


def material(name, hex_color, roughness=0.7, emission=0.0, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = rgba(hex_color)
    mat.roughness = roughness
    mat.metallic = metallic
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Emission Color"].default_value = mat.diffuse_color
    shader.inputs["Emission Strength"].default_value = emission
    return mat


def mesh_object(name, vertices, faces, materials, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for mat in materials:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def collection(name):
    group = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    return group


def box(group, name, x, depth, height, width, length, thickness, mat, angle=0):
    w, l, h = width / 2, length / 2, thickness / 2
    vertices = [(-w, -l, -h), (w, -l, -h), (w, l, -h), (-w, l, -h),
                (-w, -l, h), (w, -l, h), (w, l, h), (-w, l, h)]
    obj = mesh_object(name, vertices, BOX_FACES, [mat], group)
    obj.location = xyz(x, depth, height)
    obj.rotation_euler.y = radians(-angle)
    return obj


def arena():
    structure = collection("Arena structure")
    barriers = collection("Padded perimeter")
    fixtures = collection("Perimeter light rigs")
    shell = material("Arena Shell", "202C3A", roughness=0.87)
    rib = material("Arena Steel", "435569", roughness=0.62, metallic=0.18)
    panel = material("Arena Acoustic Panel", "2B3D50", roughness=0.94)
    inset = material("Arena Recess", "0E1620", roughness=0.94)
    rubber = material("Arena Padding", "253743", roughness=0.89)
    apron = material("Arena Apron", "172430", roughness=0.88)
    lime = material("Arena Lime Inlay", "809B36", emission=0.22)
    lamp = material("Arena Lamp Face", "B1D2EB", emission=0.75)

    # All venue geometry lies outside the full-height court and run-off footprint.
    box(structure, "Far wall shell", 0, 19.35, 7.25, 27, 0.70, 14.5, shell)
    box(structure, "Far wall lower recess", 0, 18.96, 1.37, 26.5, 0.16, 2.74, inset)
    box(structure, "Far wall upper recess", 0, 18.88, 10.56, 26.5, 0.16, 6.32, inset)
    box(structure, "Far wall header", 0, 18.67, 7.45, 26.7, 0.66, 0.34, rib)
    box(structure, "Far wall sill", 0, 18.65, 2.78, 26.65, 0.38, 0.28, rib)
    box(structure, "Far wall cap", 0, 18.72, 13.95, 27, 1.15, 0.55, rib)
    box(structure, "Back crown soffit", 0, 17.77, 13.72, 27, 3.40, 0.42, inset)
    box(structure, "Far run-off apron", 0, 18.25, -0.09, 27, 4.55, 0.16, apron)

    for i in range(-5, 6):
        x = i * 2.35
        box(structure, "Far acoustic bay", x, 18.87, 5.07, 2.18, 0.16, 4.28, panel)
        box(structure, "Far upper louver inset", x, 18.76, 10.32, 2.18, 0.14, 5.27, shell)
        for level in (8.48, 9.40, 10.32, 11.24, 12.16):
            box(structure, "Far louver blade", x, 18.58, level, 2.10, 0.32, 0.14, rib)
        box(structure, "Far acoustic bay mullion", x - 1.16, 18.62, 5.08, 0.15, 0.55, 4.50, shell)

        box(barriers, "Far pad", x, 17.35, 0.44, 2.31, 0.38, 0.88, rubber)
        box(barriers, "Far pad recessed toe", x, 17.32, 0.10, 2.31, 0.48, 0.20, inset)
        box(barriers, "Far pad cap", x, 17.35, 0.87, 2.31, 0.42, 0.11, rib)
        if abs(i) in (2, 3, 4, 5):
            box(structure, "Far wall lime inlay", x, 18.428, 2.78, 2.18, 0.065, 0.073, lime)

    for side in (-1, 1):
        box(structure, "Side shell", side * 13.15, 0.6, 6.8, 0.64, 37.6, 13.6, shell)
        box(structure, "Side wall recess", side * 12.80, 0.6, 4.74, 0.15, 37.5, 4.70, inset)
        box(structure, "Side wall header", side * 12.55, 0.6, 7.20, 0.68, 37.55, 0.27, rib)
        box(structure, "Side wall sill", side * 12.61, 0.6, 2.17, 0.44, 37.58, 0.24, rib)
        box(structure, "Side walk apron", side * 11.34, -1.15, -0.09, 3.61, 34.15, 0.16, apron)
        box(structure, "Side roof return", side * 11.61, 0.6, 12.92, 3.26, 37.65, 0.46, inset)

        for i in range(8):
            depth = -15.2 + i * 4.50
            box(structure, "Side acoustic bay", side * 12.69, depth, 4.66, 0.20, 4.30, 4.48, panel)
            box(structure, "Side wall column", side * 12.49, depth + 2.20, 5.45, 0.66, 0.24, 10.9, rib)
            box(structure, "Side wall lime inlay", side * 12.356, depth, 2.17, 0.075, 3.79, 0.073, lime)
            box(barriers, "Side pad", side * 10.48, depth, 0.44, 0.38, 4.35, 0.88, rubber)
            box(barriers, "Side pad recessed toe", side * 10.48, depth, 0.10, 0.47, 4.38, 0.20, inset)
            box(barriers, "Side pad cap", side * 10.48, depth, 0.87, 0.42, 4.37, 0.11, rib)
            box(fixtures, "Side rig drop", side * 11.93, depth, 9.3, 0.22, 0.22, 4.7, rib)
            box(fixtures, "Side rig housing", side * 11.93, depth, 7.07, 0.58, 2.63, 0.37, inset, side * -19)
            box(fixtures, "Side rig diffuser", side * 11.88, depth, 6.87, 0.39, 2.33, 0.10, lamp, side * -19)

    for x in (-9.05, -5.43, -1.81, 1.81, 5.43, 9.05):
        box(fixtures, "Far rig bracket", x, 18.64, 7.52, 0.36, 1.33, 0.35, rib)
        box(fixtures, "Far rig housing", x, 18.02, 7.23, 1.89, 0.55, 0.37, inset)
        box(fixtures, "Far rig diffuser", x, 17.727, 7.20, 1.63, 0.095, 0.21, lamp)

    bpy.context.view_layer.update()
    return [obj for group in (structure, barriers, fixtures) for obj in group.objects]


def annulus(group, name, x, depth, base, radius, width, thickness, segments, mat):
    vertices = []
    for inner, top in ((False, False), (True, False), (False, True), (True, True)):
        r = radius - width if inner else radius
        z = base + thickness if top else base
        for i in range(segments):
            a = tau * i / segments
            vertices.append(xyz(x + r * cos(a), depth + r * sin(a), z))

    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        outer_i, outer_j = 2 * segments + i, 2 * segments + j
        inner_i, inner_j = 3 * segments + i, 3 * segments + j
        faces.extend(((outer_i, outer_j, inner_j, inner_i),
                      (i, segments + i, segments + j, j),
                      (i, j, outer_j, outer_i),
                      (segments + j, segments + i, inner_i, inner_j)))

    obj = mesh_object(name, vertices, faces, [mat], group)
    for face in obj.data.polygons:
        face.use_smooth = face.index % 4 in (2, 3)
    return obj


def set_up_scene(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.name = name
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 6
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 60
    scene.view_settings.view_transform = "AgX"
    scene.world = bpy.data.worlds.new("Dark indoor ambient")
    scene.world.use_nodes = True
    world = scene.world.node_tree.nodes.get("Background")
    world.inputs[0].default_value = rgba("647FA1")
    world.inputs[1].default_value = 0.34
    return scene


def aim(obj, target):
    obj.rotation_euler = (Vector(xyz(*target)) - obj.location).to_track_quat("-Z", "Y").to_euler()


def camera(group, position, target, lens):
    cam = bpy.data.cameras.new("Player viewpoint")
    cam.lens = lens
    cam.sensor_fit = "HORIZONTAL"
    cam.clip_start = 0.04
    obj = bpy.data.objects.new(cam.name, cam)
    group.objects.link(obj)
    obj.location = xyz(*position)
    aim(obj, target)
    bpy.context.scene.camera = obj
    return obj


def light(group, name, position, target, energy, color, size, size_y=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.size = size
    if size_y is not None:
        data.shape = "RECTANGLE"
        data.size_y = size_y
    obj = bpy.data.objects.new(name, data)
    group.objects.link(obj)
    obj.location = xyz(*position)
    aim(obj, target)


def reference_court():
    group = collection("Reference court • preview geometry")
    floor = material("Reference Outer Floor", "192832", roughness=0.76)
    run_off = material("Reference Run-off", "265354", roughness=0.80)
    blue = material("Reference Acrylic", "3C6584", roughness=0.72)
    alley = material("Reference Alleys", "305872", roughness=0.76)
    paint = material("Reference Chalk", "CEDBE2", roughness=0.77)
    net = material("Reference Net Cord", "121D25", roughness=0.90)
    tape = material("Reference Net Tape", "A2B4C0", roughness=0.87)

    box(group, "Dark surround", 0, 0, -0.16, 40, 64, 0.20, floor)
    box(group, "Reference run-off", 0, 0, -0.054, 2 * CLEAR_X, 2 * CLEAR_DEPTH, 0.10, run_off)
    box(group, "Doubles acrylic", 0, 0, -0.023, 10.97, 23.77, 0.045, alley)
    box(group, "Singles acrylic", 0, 0, -0.0228, 8.23, 23.77, 0.045, blue)

    for x in (-COURT_X + 0.025, -4.115 + 0.025, 4.115 - 0.025, COURT_X - 0.025):
        box(group, "Sideline", x, 0, 0.001, 0.05, 23.77, 0.002, paint)
    for side in (-1, 1):
        box(group, "Baseline", 0, side * (COURT_DEPTH - 0.04), 0.002, 10.97, 0.08, 0.002, paint)
        box(group, "Service line", 0, side * (6.40 - 0.025), 0.002, 8.23, 0.05, 0.002, paint)
        box(group, "Center mark", 0, side * (COURT_DEPTH - 0.13), 0.002, 0.05, 0.10, 0.002, paint)
        box(group, "Net post", side * 6.399, 0, 0.535, 0.095, 0.095, 1.07, net)
        box(group, "Net post cap", side * 6.399, 0, 1.07, 0.105, 0.105, 0.045, tape)
    box(group, "Center service line", 0, 0, 0.002, 0.05, 12.80, 0.002, paint)

    net_half = 6.399
    net_height = lambda x: 0.914 + (1.07 - 0.914) * (x / net_half) ** 2
    top = [(x, 0, net_height(x)) for x in np.linspace(-net_half, net_half, 49)]
    tube(group, "Sagged top tape", top, 0.023, tape)
    for x in np.linspace(-net_half, net_half, 129):
        height = net_height(x)
        box(group, "Vertical net cord", float(x), 0, height / 2, 0.009, 0.008, height, net)
    for ratio in np.linspace(0.06, 0.96, 12):
        thread = [(x, 0, net_height(x) * ratio) for x in np.linspace(-net_half, net_half, 33)]
        tube(group, "Horizontal net cord", thread, 0.005, net, resolution=0)
    return group


def tube(group, name, points, radius, mat, resolution=3, radii=None):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = resolution
    curve.use_fill_caps = True
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for i, (point, position) in enumerate(zip(spline.points, points)):
        point.co = (*xyz(*position), 1.0)
        if radii is not None:
            point.radius = radii[i]
    obj = bpy.data.objects.new(name, curve)
    group.objects.link(obj)
    curve.materials.append(mat)
    return spline


def arena_lighting(group):
    light(group, "Near overhead softbox", (-2.0, -10.5, 10.5), (0, -4, 0), 2950, (0.69, 0.82, 1.0), 11, 7)
    light(group, "Far overhead softbox", (2.0, 7.5, 9.0), (0, 9, 0), 3800, (0.76, 0.88, 1.0), 10, 8)
    light(group, "Long sidelight", (8.5, 3, 5.2), (0, 3, 0), 900, (0.60, 0.82, 1.0), 4, 11)
    light(group, "Far wall wash", (0, 14.8, 4.5), (0, 19.0, 4.5), 430, (0.57, 0.74, 1.0), 10, 4)


def compositor(scene, wash=False):
    group = bpy.data.node_groups.new("Practice card finish" if wash else "Fixture glow", "CompositorNodeTree")
    scene.compositing_node_group = group
    group.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers = group.nodes.new("CompositorNodeRLayers")
    layers.location = (-530, 100)
    glare = group.nodes.new("CompositorNodeGlare")
    glare.location = (-300, 100)
    glare.inputs["Type"].default_value = "Fog Glow"
    glare.inputs["Threshold"].default_value = 0.9
    glare.inputs["Strength"].default_value = 0.45 if wash else 0.16
    group.links.new(layers.outputs["Image"], glare.inputs["Image"])
    final = glare.outputs["Image"]
    if wash:
        width, height = scene.render.resolution_x, scene.render.resolution_y
        mask = bpy.data.images.new("Title wash • linear strength", width, height, alpha=True, float_buffer=True)
        mask.colorspace_settings.name = "Non-Color"
        _, x = np.ogrid[0:1:complex(height), 0:1:complex(width)]
        t = np.clip((x - 0.37) / 0.33, 0, 1)
        keep = 0.065 + 0.935 * t * t * (3 - 2 * t)
        pixels = np.ones((height, width, 4), dtype=np.float32)
        pixels[:, :, :3] = keep[:, :, None]
        mask.pixels.foreach_set(pixels.ravel())
        mask.pack()
        ramp = group.nodes.new("CompositorNodeImage")
        ramp.location = (-300, -200)
        ramp.image = mask
        mix = group.nodes.new("ShaderNodeMix")
        mix.location = (-50, 100)
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        active_inputs = {socket.identifier: socket for socket in mix.inputs if socket.enabled}
        active_inputs["Factor_Float"].default_value = 1.0
        group.links.new(final, active_inputs["A_Color"])
        group.links.new(ramp.outputs["Image"], active_inputs["B_Color"])
        final = next(socket for socket in mix.outputs if socket.identifier == "Result_Color")
    output = group.nodes.new("NodeGroupOutput")
    output.location = (220, 100)
    group.links.new(final, output.inputs["Image"])


def save_source(name, focus):
    scene = bpy.context.scene
    scene.render.filepath = f"//../previews/{name}.png"
    if name == "Tile":
        scene.render.filepath = "//../../unity/Runtime/Resources/Games/practice/Tile.png"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
    bpy.ops.object.select_all(action="DESELECT")
    focus.select_set(True)
    bpy.context.view_layer.objects.active = focus
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / f"{name}.blend"), compress=True)


def render(scene, path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def export_fbx(obj, name, triangle_limit):
    obj.data.calc_loop_triangles()
    triangles = len(obj.data.loop_triangles)
    assert triangles <= triangle_limit, (name, triangles)
    assert obj.matrix_world == Matrix.Identity(4), obj.matrix_world
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=str(RESOURCES / f"{name}.fbx"),
        use_selection=True,
        object_types={"MESH"},
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_UNITS",
        axis_forward="-Z",
        axis_up="Y",
        bake_space_transform=True,
        use_triangles=True,
        bake_anim=False,
    )
    print(f"{name}: {triangles} triangles, {len(obj.data.materials)} materials, 0 textures", flush=True)


def joined_environment(objects, group):
    vertices, faces, materials, material_indices = [], [], [], []
    for obj in objects:
        world_vertices = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        xs, ys, _ = zip(*world_vertices)
        assert min(xs) > CLEAR_X or max(xs) < -CLEAR_X or min(ys) > CLEAR_DEPTH or max(ys) < -CLEAR_DEPTH, obj.name
        offset = len(vertices)
        vertices.extend(world_vertices)
        faces.extend(tuple(i + offset for i in face.vertices) for face in obj.data.polygons)
        mat = obj.data.materials[0]
        if mat not in materials:
            materials.append(mat)
        material_indices.extend([materials.index(mat)] * len(obj.data.polygons))
    merged = mesh_object("Environment", vertices, faces, materials, group)
    for face, index in zip(merged.data.polygons, material_indices):
        face.material_index = index
    return merged


def build_environment():
    scene = set_up_scene("Practice Environment")
    pieces = arena()
    export_group = collection("FBX export mesh")
    merged = joined_environment(pieces, export_group)
    export_fbx(merged, "Environment", 150000)
    bpy.data.objects.remove(merged, do_unlink=True)
    bpy.data.collections.remove(export_group)

    preview = collection("Preview cameras and lighting")
    reference_court()
    arena_lighting(preview)
    camera(preview, (0, -COURT_DEPTH, 1.6), (0, 11, 1.9), 30)
    compositor(scene)
    save_source("Environment", pieces[0])
    render(scene, PREVIEWS / "Environment.png")


def build_marker():
    scene = set_up_scene("Practice Landing Marker")
    group = collection("LandingMarker • export mesh")
    white = material("LandingMarker", "FFFFFF", roughness=0.78)
    marker = annulus(group, "LandingMarker", 0, 0, 0, 0.30, 0.10, 0.01, 60, white)
    export_fbx(marker, "LandingMarker", 500)
    preview = collection("Preview cameras and lighting")
    ground = material("Preview court acrylic", "274556", roughness=0.84)
    box(preview, "Preview floor", 0, 0, -0.028, 8, 8, 0.05, ground)
    camera(preview, (0.36, -0.89, 0.86), (0, 0, 0), 49)
    light(preview, "Key", (-0.48, -0.41, 0.85), (0, 0, 0), 46, (0.81, 0.91, 1.0), 0.71)
    light(preview, "Fill", (0.66, 0.27, 0.57), (0, 0, 0), 17, (0.52, 0.72, 1.0), 0.52)
    save_source("LandingMarker", marker)
    render(scene, PREVIEWS / "LandingMarker.png")


def tile_ball(group, center):
    ball_mat = material("Card optic-yellow felt", "C6F432", roughness=0.92, emission=0.12)
    ball_shader = ball_mat.node_tree.nodes.get("Principled BSDF")
    noise = ball_mat.node_tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 110
    noise.location = (-540, 20)
    bump = ball_mat.node_tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.37
    bump.inputs["Distance"].default_value = 0.00035
    bump.location = (-270, 20)
    ball_mat.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    ball_mat.node_tree.links.new(bump.outputs["Normal"], ball_shader.inputs["Normal"])

    radius = 0.0335
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=radius, location=xyz(*center))
    ball = bpy.context.object
    ball.name = "Card tennis ball"
    for original in list(ball.users_collection):
        original.objects.unlink(ball)
    group.objects.link(ball)
    ball.data.materials.append(ball_mat)
    for face in ball.data.polygons:
        face.use_smooth = True

    border = material("Felt seam shadow", "6C852C", roughness=0.97)
    ivory = material("Felt seam ivory", "E5EAC1", roughness=0.93)
    seam_rotation = Matrix.Rotation(radians(27), 3, "Y") @ Matrix.Rotation(radians(-31), 3, "X")
    for name, r, line_width, mat in (("Recessed seam edge", radius * 1.001, 0.00120, border),
                                      ("Ivory felt seam", radius * 1.016, 0.00070, ivory)):
        points = []
        for a in np.linspace(0, tau, 128, endpoint=False):
            elevation = 0.55 * cos(2 * a) + 0.13 * sin(a)
            x, y, z = seam_rotation @ Vector((cos(elevation) * cos(a), cos(elevation) * sin(a), sin(elevation)))
            points.append((center[0] + r * x, center[1] + r * y, center[2] + r * z))
        spline = tube(group, name, points, line_width, mat, resolution=2)
        spline.use_cyclic_u = True
    return ball


def shot_art(group):
    start = (-1.84, -10.85, 2.25)
    target = (3.94, 9.15, 0.024)
    ball = tile_ball(group, start)
    core = material("Shot trajectory lime", "C6F432", emission=3.5)
    ring_mat = material("Card landing pulse", "C6F432", emission=5.0)
    echo = material("Card landing pulse echo", "9DCD4B", emission=1.10)

    points = []
    for t in np.linspace(0.003, 1.0, 125):
        x = start[0] + (target[0] - start[0]) * t ** 1.5
        depth = start[1] + (target[1] - start[1]) * t
        height = start[2] + (target[2] - start[2]) * t + 7.10 * t * (1 - t)
        points.append((x, depth, height))
    widths = [0.54 + 4.90 * sqrt(t) for t in np.linspace(0, 1, len(points))]
    tube(group, "Luminous ball flight", points, 0.0085, core, radii=widths)
    annulus(group, "Landing pulse", *target, 1.10, 0.19, 0.014, 96, ring_mat)
    annulus(group, "Landing pulse echo", *target, 1.43, 0.07, 0.009, 96, echo)
    annulus(group, "Landing pulse core", *target, 0.22, 0.17, 0.009, 48, ring_mat)
    return ball, start, target


def build_tile():
    scene = set_up_scene("Practice Tile")
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.cycles.samples = 28
    arena()
    reference_court()
    stage = collection("Card lighting and camera")
    shot = collection("Graphic ball flight and landing")
    ball, start, target = shot_art(shot)
    arena_lighting(stage)
    camera(stage, (-1.9, -12, 2.08), (-2.10, 9, 1.80), 34)
    light(stage, "Ball softbox", (-2.08, -11.18, 2.55), start, 2.8, (0.93, 1.0, 0.74), 0.35)
    light(stage, "Ball edge", (-1.63, -10.65, 2.38), start, 0.75, (0.70, 0.88, 1.0), 0.21)
    light(stage, "Landing light spill", (target[0], target[1], 0.31), target, 16.0, (0.52, 1.0, 0.13), 0.60)
    compositor(scene, wash=True)
    save_source("Tile", ball)
    tile_path = RESOURCES / "Tile.png"
    render(scene, tile_path)
    image = bpy.data.images.load(str(tile_path), check_existing=False)
    image.scale(640, 360)
    image.filepath_raw = str(PREVIEWS / "Tile.png")
    image.save()


if __name__ == "__main__":
    builders = {"Environment": build_environment, "LandingMarker": build_marker, "Tile": build_tile}
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for asset in arguments or builders:
        builders[asset]()
