"""Build the shared tennis ball with Blender's bundled Python and NumPy.

Run from the repository root with Blender -b -P tools/art/build_tennis_ball.py.
"""

from math import cos, pi, sin
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


RADIUS = 0.0335
SEGMENTS = 32
RINGS = 32
TEXTURE_SIZE = 1024
PREVIEW_SIZE = 512
PACKAGE = Path(__file__).resolve().parents[2] / "platform/unity/com.dropshot.art"
RESOURCE = PACKAGE / "Runtime/Resources/DropShot"
SOURCE = PACKAGE / "art-src~"


def smoothstep(start, end, value):
    mix = np.clip((value - start) / (end - start), 0.0, 1.0)
    return mix * mix * (3.0 - 2.0 * mix)


def lattice_values(x, y, z, seed):
    hashed = (x * 73856093) ^ (y * 19349663) ^ (z * 83492791) ^ seed
    hashed = (hashed ^ (hashed >> 16)) * np.uint32(0x7FEB352D)
    hashed = (hashed ^ (hashed >> 15)) * np.uint32(0x846CA68B)
    return ((hashed ^ (hashed >> 16)) >> 8).astype(np.float32) / (1 << 24)


def value_noise(x, y, z, scale, seed):
    # Evaluate in 3D so the felt wraps continuously across the UV cut and poles.
    coordinates = [(axis + 1.1) * frequency for axis, frequency in zip((x, y, z), scale)]
    cells = [axis.astype(np.uint32) for axis in coordinates]
    weights = [smoothstep(0.0, 1.0, axis - cell) for axis, cell in zip(coordinates, cells)]
    value = np.zeros_like(x)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                corner = lattice_values(cells[0] + dx, cells[1] + dy, cells[2] + dz, seed)
                wx, wy, wz = [weight if offset else 1.0 - weight
                              for weight, offset in zip(weights, (dx, dy, dz))]
                value += corner * wx * wy * wz
    return value


def save_texture(name, rgb, colorspace):
    path = RESOURCE / f"{name}.png"
    image = bpy.data.images.new(name, width=TEXTURE_SIZE, height=TEXTURE_SIZE, alpha=False)
    image.colorspace_settings.name = colorspace
    rgba = np.ones((TEXTURE_SIZE, TEXTURE_SIZE, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(path)
    image.file_format = 'PNG'
    image.save()
    image.pack()
    return image


def make_textures():
    centers = (np.arange(TEXTURE_SIZE, dtype=np.float32) + 0.5) / TEXTURE_SIZE
    longitude, latitude = np.meshgrid(centers * (2 * pi), (centers - 0.5) * pi)
    x = np.cos(longitude) * np.cos(latitude)
    y = np.sin(longitude) * np.cos(latitude)
    z = np.sin(latitude)

    # One continuous seam makes two opposing lobes around the felt panels.
    phase = 2.0 * (longitude + 0.20)
    seam_latitude = 0.93 * np.sin(phase)
    seam_slope = 1.86 * np.cos(phase) / np.cos(seam_latitude)
    distance = (latitude - seam_latitude) * RADIUS / np.sqrt(1.0 + seam_slope ** 2)

    mottling = value_noise(x, y, z, (16, 16, 16), 17)
    pile = value_noise(x, y, z, (68, 178, 132), 1049)
    cross_pile = value_noise(x, y, z, (164, 93, 192), 2039)
    grains = value_noise(x, y, z, (282, 282, 282), 4093)
    fiber = 0.50 * pile + 0.32 * cross_pile + 0.18 * grains

    # An off-white seam sits slightly below the ragged edges of the felt.
    edge = np.abs(distance + (pile - 0.5) * 0.00036)
    felt_mask = smoothstep(0.00118, 0.00155, edge)
    lip = smoothstep(0.00125, 0.00155, edge) * (1 - smoothstep(0.00165, 0.00208, edge))
    shade = 0.11 * (mottling - 0.5) + 0.35 * (fiber - 0.5) - 0.12 * lip
    felt = np.array((0.80, 0.87, 0.16), dtype=np.float32) + shade[:, :, None]
    seam = np.array((0.83, 0.84, 0.71), dtype=np.float32) + (0.13 * (grains - 0.5))[:, :, None]
    base_color = seam + felt_mask[:, :, None] * (felt - seam)

    height = felt_mask * (0.00015 + 0.00012 * (fiber - 0.5)) + 0.000018 * (grains - 0.5)
    du = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * (TEXTURE_SIZE / 2)
    dv = np.gradient(height, 1 / TEXTURE_SIZE, axis=0)
    east = -du / (2 * pi * RADIUS * np.maximum(np.cos(latitude), 0.12))
    north = -dv / (pi * RADIUS)
    length = np.sqrt(east ** 2 + north ** 2 + 1)
    normal = np.stack((east / length, north / length, 1 / length), axis=2) * 0.5 + 0.5

    return (save_texture("TennisBall_BaseColor", base_color, 'sRGB'),
            save_texture("TennisBall_Normal", normal, 'Non-Color'))


def make_ball(material, collection):
    vertices = [(0.0, 0.0, -RADIUS)]
    for ring in range(1, RINGS):
        latitude = pi * (ring / RINGS - 0.5)
        for segment in range(SEGMENTS):
            longitude = 2 * pi * segment / SEGMENTS
            vertices.append((RADIUS * cos(latitude) * cos(longitude),
                             RADIUS * cos(latitude) * sin(longitude),
                             RADIUS * sin(latitude)))
    vertices.append((0.0, 0.0, RADIUS))

    faces = []
    face_uvs = []
    for ring in range(RINGS):
        for segment in range(SEGMENTS):
            left = segment / SEGMENTS
            right = (segment + 1) / SEGMENTS
            bottom = ring / RINGS
            top = (ring + 1) / RINGS
            middle = (left + right) / 2
            next_segment = (segment + 1) % SEGMENTS
            if ring == 0:
                faces.append((0, 1 + next_segment, 1 + segment))
                face_uvs.append(((middle, bottom), (right, top), (left, top)))
            elif ring == RINGS - 1:
                start = 1 + (ring - 1) * SEGMENTS
                faces.append((start + segment, start + next_segment, len(vertices) - 1))
                face_uvs.append(((left, bottom), (right, bottom), (middle, top)))
            else:
                start = 1 + (ring - 1) * SEGMENTS
                corners = (start + segment, start + next_segment,
                           start + SEGMENTS + next_segment, start + SEGMENTS + segment)
                uvs = ((left, bottom), (right, bottom), (right, top), (left, top))
                for triangle in ((0, 1, 2), (0, 2, 3)):
                    faces.append(tuple(corners[index] for index in triangle))
                    face_uvs.append(tuple(uvs[index] for index in triangle))

    mesh = bpy.data.meshes.new("TennisBall")
    mesh.from_pydata(vertices, [], faces, shade_flat=False)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uv_layer.uv.foreach_set("vector", [value for face in face_uvs for uv in face for value in uv])
    mesh.normals_split_custom_set_from_vertices([Vector(vertex).normalized() for vertex in vertices])
    mesh.materials.append(material)
    mesh.update()

    ball = bpy.data.objects.new("TennisBall", mesh)
    collection.objects.link(ball)
    assert len(mesh.polygons) == 1984 and all(poly.normal.dot(poly.center) > 0 for poly in mesh.polygons)
    assert all(abs(diameter - 2 * RADIUS) < 1e-7 for diameter in ball.dimensions)
    return ball


def add_studio(scene):
    studio = bpy.data.collections.new("Preview studio (not exported)")
    scene.collection.children.link(studio)

    bpy.ops.mesh.primitive_plane_add(size=200 * RADIUS, location=(0, 0, -RADIUS - 0.0001))
    ground = bpy.context.object
    ground.name = "Matte backdrop"
    studio.objects.link(ground)
    for collection in list(ground.users_collection):
        if collection != studio:
            collection.objects.unlink(ground)
    backdrop = bpy.data.materials.new("Matte slate")
    slate = (0.032, 0.040, 0.052, 1.0)
    backdrop.diffuse_color = slate
    backdrop.node_tree.nodes.get("Principled BSDF").inputs['Base Color'].default_value = slate
    backdrop.node_tree.nodes.get("Principled BSDF").inputs['Roughness'].default_value = 0.92
    ground.data.materials.append(backdrop)

    camera_data = bpy.data.cameras.new("Product camera")
    camera = bpy.data.objects.new("Product camera", camera_data)
    studio.objects.link(camera)
    camera.location = (-0.033, -0.163, 0.051)
    camera.rotation_euler = (Vector((0, 0, -0.002)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera_data.lens = 62
    camera_data.clip_start = 0.005
    scene.camera = camera

    lights = (
        ("Key softbox", (-0.065, -0.078, 0.129), 0.82, 0.095, (1.0, 0.97, 0.89)),
        ("Fill softbox", (0.098, -0.073, 0.038), 0.28, 0.10, (0.77, 0.88, 1.0)),
        ("Rim softbox", (0.022, 0.105, 0.094), 0.80, 0.064, (0.88, 0.95, 1.0)),
    )
    for name, position, power, size, color in lights:
        data = bpy.data.lights.new(name, 'AREA')
        data.energy = power
        data.shape = 'DISK'
        data.size = size
        data.color = color
        light = bpy.data.objects.new(name, data)
        studio.objects.link(light)
        light.location = position
        light.rotation_euler = (-light.location).to_track_quat('-Z', 'Y').to_euler()

    scene.world = bpy.data.worlds.new("Studio ambience")
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs['Color'].default_value = (0.16, 0.19, 0.26, 1.0)
    background.inputs['Strength'].default_value = 0.22
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = 'Khronos PBR Neutral'
    scene.render.resolution_x = PREVIEW_SIZE
    scene.render.resolution_y = PREVIEW_SIZE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'


def main():
    RESOURCE.mkdir(parents=True, exist_ok=True)
    preview = SOURCE / "previews/TennisBall.png"
    preview.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    collection = bpy.data.collections.new("TennisBall asset")
    scene.collection.children.link(collection)

    color, normal = make_textures()
    felt = bpy.data.materials.new("TennisBall_Felt")
    felt.diffuse_color = (1.0, 1.0, 1.0, 1.0)
    nodes = felt.node_tree.nodes
    links = felt.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs['Base Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    shader.inputs['Roughness'].default_value = 0.84
    shader.inputs['Specular IOR Level'].default_value = 0.25
    color_node = nodes.new('ShaderNodeTexImage')
    color_node.image = color
    color_node.location = (-560, 290)
    links.new(color_node.outputs['Color'], shader.inputs['Base Color'])
    normal_node = nodes.new('ShaderNodeTexImage')
    normal_node.image = normal
    normal_node.location = (-560, -30)
    normal_map = nodes.new('ShaderNodeNormalMap')
    normal_map.location = (-240, -30)
    links.new(normal_node.outputs['Color'], normal_map.inputs['Color'])
    links.new(normal_map.outputs['Normal'], shader.inputs['Normal'])

    ball = make_ball(felt, collection)
    bpy.context.view_layer.objects.active = ball
    ball.select_set(True)
    bpy.ops.export_scene.fbx(
        filepath=str(RESOURCE / "TennisBall.fbx"), use_selection=True, object_types={'MESH'},
        global_scale=1.0, apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS',
        axis_forward='-Z', axis_up='Y', bake_space_transform=True,
        mesh_smooth_type='OFF', use_tspace=True, path_mode='RELATIVE', bake_anim=False,
    )

    add_studio(scene)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = ball
    ball.select_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
                area.spaces.active.shading.color_type = 'TEXTURE'
    scene.render.filepath = "//previews/TennisBall.png"
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / "TennisBall.blend"))
    bpy.ops.render.render(write_still=True)
    print(f"TennisBall delivered at {2 * RADIUS:.3f} m with {len(ball.data.polygons)} triangles.")


if __name__ == "__main__":
    main()
