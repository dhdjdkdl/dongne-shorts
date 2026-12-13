"""Render one HDRI background and only visible foreground regions with Cycles CPU.

Usage: python scene.py JOB ASSET_DIR OUT_DIR [START END]
"""
import argparse
import json
import math
from itertools import product
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageOps

import airplane
from aircraft_models import BUILDERS
from reel_job import background_details


FPS, WIDTH, HEIGHT = 30, 1080, 1920
CAMERA_POSITION = (0, 0, 1.6)
FULL_FRAME = (0.0, 0.0, 1.0, 1.0)


TONES = {  # 같은 PNG도 매번 다른 느낌이 나게 하는 색감 (곱할 RGB 비율)
    'warm': (1.06, 1.0, .9), 'cool': (.93, .98, 1.07), 'dusk': (1.08, .93, .88), 'haze': (1.0, 1.0, 1.0),
}


def vary_plate(plate, background):
    """job의 background.variation(뒤집기·확대·색감)을 PNG에 적용하고, 바뀐 sky_bottom·햇빛 방향을 돌려준다."""
    var = background.get('variation') or {}
    if var.get('flip'):
        plate = ImageOps.mirror(plate)
        light = dict(background.get('lighting', {}))
        if 'sun_direction' in light:
            x, y, z = light['sun_direction']
            light['sun_direction'] = [-x, y, z]
            background = background | {'lighting': light}
    zoom = float(var.get('zoom', 1))
    if zoom > 1:  # 위쪽을 기준으로 확대하고 좌우는 pan(0~1) 위치를 보여 준다
        w, h = plate.size
        cw, ch = round(w / zoom), round(h / zoom)
        left = round((w - cw) * min(max(float(var.get('pan', .5)), 0), 1))
        plate = plate.crop((left, 0, left + cw, ch))
        if background.get('sky_bottom'):
            background = background | {'sky_bottom': min(1.0, background['sky_bottom'] * zoom)}
    tone = TONES.get(var.get('tone'))
    if tone:
        r, g, b = plate.split()
        plate = Image.merge('RGB', [c.point(lambda v, k=k: min(255, round(v * k))) for c, k in zip((r, g, b), tone)])
        if var.get('tone') == 'haze':
            plate = Image.blend(plate, Image.new('RGB', plate.size, (222, 226, 232)), .12)
    return plate, background


def make_scene(background, asset_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.render.fps = FPS
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.compression = 15
    scene.render.use_persistent_data = True
    scene.cycles.device = 'CPU'
    scene.cycles.use_denoising = True
    scene.cycles.adaptive_threshold = .06
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'

    world = bpy.data.worlds.new('Environment')
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    sky = nodes['Background']
    if background.get('png'):
        # Match the model's light to the still image supplying the plate.
        lighting = background.get('lighting', {})
        atmosphere = nodes.new('ShaderNodeTexSky')
        atmosphere.sky_type = 'NISHITA'
        atmosphere.sun_disc = False
        atmosphere.sun_elevation = math.radians(lighting.get('elevation_deg', 36))
        atmosphere.sun_rotation = math.radians(215)
        sky.inputs['Strength'].default_value = lighting.get('sky_strength', .32)
        links.new(atmosphere.outputs['Color'], sky.inputs['Color'])
        bpy.ops.object.light_add(type='SUN')
        sun = bpy.context.object
        sun.data.energy = lighting.get('sun_energy', 1.65)
        sun.data.color = lighting.get('sun_color', (1, .91, .78))
        sun.data.angle = math.radians(lighting.get('sun_angle_deg', 1.5))
        direction = Vector(lighting.get('sun_direction', (.82, .58, -.72)))
        sun.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    else:
        environment = nodes.new('ShaderNodeTexEnvironment')
        environment.image = bpy.data.images.load(str(asset_dir / 'bg.hdr'))
        mapping = nodes.new('ShaderNodeMapping')
        coordinates = nodes.new('ShaderNodeTexCoord')
        mapping.inputs['Rotation'].default_value[2] = math.radians(background.get('rotation_deg', 0))
        links.new(coordinates.outputs['Generated'], mapping.inputs['Vector'])
        links.new(mapping.outputs['Vector'], environment.inputs['Vector'])
        links.new(environment.outputs['Color'], sky.inputs['Color'])

    bpy.ops.object.camera_add(location=CAMERA_POSITION)
    camera = bpy.context.object
    scene.camera = camera
    camera.rotation_euler.x = math.radians(97)
    camera.data.lens = 22
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.sensor_height = 36
    camera.data.clip_end = 5000
    return scene


def load_model(model, asset_dir, scene):
    if model.get('procedural') == 'airplane':
        variant = model.get('variant', 'narrowbody')
        builder = airplane.build if variant == 'narrowbody' else BUILDERS.get(variant)
        if builder is None:
            raise ValueError(f'등록된 비행기 종류가 아니에요: {variant}')
        objects = builder(tuple(model.get('livery', (.05, .18, .55))), gear_down=model.get('gear_down', True))
    else:
        camera = scene.camera
        existing = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(asset_dir / 'model.glb'))
        scene.camera = camera
        objects = [obj for obj in scene.objects if obj not in existing]
        for obj in objects:
            if obj.type == 'LIGHT' or (
                obj.type == 'MESH' and any(name in obj.name for name in model.get('remove_parts', []))
            ):
                obj.hide_render = True

    meshes = [obj for obj in objects if obj.type == 'MESH' and not obj.hide_render]
    if not meshes:
        raise ValueError('렌더할 모델 메시가 없어요')
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    corners = []
    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        bounds = evaluated.bound_box
        if radius := obj.get('propeller_radius'):
            # Account for the swept area when the blades rotate between frames.
            depths = [corner[1] for corner in bounds]
            bounds = product((-radius, radius), (min(depths), max(depths)), (-radius, radius))
        corners.extend(evaluated.matrix_world @ Vector(corner) for corner in bounds)
    bounds = [Vector([bound(point[i] for point in corners) for i in range(3)]) for bound in (min, max)]
    size = bounds[1] - bounds[0]
    center = (bounds[0] + bounds[1]) / 2
    length = size.y if model.get('procedural') == 'airplane' else max(size.x, size.y)
    if length <= 0:
        raise ValueError('모델의 가로 또는 세로 길이가 0이에요')
    scale = model.get('length_m', 4.3) / length
    yaw = math.pi / 2 if size.x > size.y and not model.get('procedural') else 0.0

    # Keep imported parent transforms intact, including nested glTF nodes.
    root = bpy.data.objects.new('Flight path', None)
    origin = bpy.data.objects.new('Centered model', None)
    scene.collection.objects.link(root)
    scene.collection.objects.link(origin)
    origin.parent = root
    origin.location = -center
    for obj in objects:
        if obj.parent is None:
            obj.parent = origin
    return root, [point - center for point in corners], scale, yaw


def render_region(corners, to_camera, slopes, near, far):
    points = [to_camera @ point for point in corners]
    depths = [-point.z for point in points]
    if max(depths) <= near or min(depths) >= far:
        return None
    low_x, low_y, high_x, high_y = slopes
    if min(depths) <= near:
        # Perspective division is unsafe across the near plane. Reject a model
        # beyond a frustum side before falling back to the full render region.
        if (all(p.x < -p.z * low_x for p in points) or all(p.x > -p.z * high_x for p in points)
                or all(p.y < -p.z * low_y for p in points) or all(p.y > -p.z * high_y for p in points)):
            return None
        return FULL_FRAME
    xs = [(p.x / -p.z - low_x) / (high_x - low_x) for p in points]
    ys = [(p.y / -p.z - low_y) / (high_y - low_y) for p in points]
    margin_x, margin_y = 16 / WIDTH, 16 / HEIGHT
    left = max(0.0, min(xs) - margin_x)
    right = min(1.0, max(xs) + margin_x)
    bottom = max(0.0, min(ys) - margin_y)
    top = min(1.0, max(ys) + margin_y)
    if left >= right or bottom >= top:
        return None
    return left, bottom, right, top


def plan_frames(scene, motion, corners, scale, base_yaw, *, sky_bottom=None, follow_path=False):
    nf = round(motion['duration_s'] * FPS)
    start, passed = motion['start_s'], motion['pass_s']
    if passed <= start:
        raise ValueError('pass_s는 start_s보다 커야 해요')
    begin, finish = Vector(motion['from']), Vector(motion['to'])
    camera = scene.camera
    camera_position = camera.matrix_world.translation
    view = camera.matrix_world.normalized().inverted()
    plane = [point / -point.z for point in camera.data.view_frame(scene=scene)]
    slopes = tuple(bound(point[axis] for point in plane) for bound in (min, max) for axis in (0, 1))
    rotation = motion.get('rotation', {})
    roll = rotation.get('roll', 8)
    # 실제 비행기처럼 자연스러운 변화만: 최종 접근선으로 부드럽게 돌아 들어오기(curve), 살짝 감속(ease).
    curve = motion.get('curve') or {}
    offset_m = float(curve.get('offset_m', 0))
    until = min(max(float(curve.get('until', .8)), .2), 1)
    ease = min(max(float(motion.get('ease', 0)), 0), .3)
    max_bank = min(abs(float(curve.get('bank_deg', 12))), 18)

    def path(t):
        """경로 위치와 진행 방향. 옆 오프셋은 접근선에 합류(until)할 때 0이 되고 기울기도 0이 된다."""
        k = max(0.0, 1 - t / until)
        point = begin.lerp(finish, t) + Vector((offset_m * k * k, 0, 0))
        tangent = (finish - begin) + Vector((-2 * offset_m * k / until if k > 0 else 0, 0, 0))
        return point, tangent

    if follow_path:
        travel = finish - begin
        if not travel.length_squared:
            raise ValueError('비행기의 출발점과 도착점은 달라야 해요')
        # Every procedural airframe has its nose along local -Y. Banking around
        # local Y preserves the nose direction while keeping the wings mobile.
        heading = travel.to_track_quat('-Y', 'Z').to_matrix().to_4x4()
    else:
        pitch_start, pitch_end = rotation.get('pitch', (-12, 8))
        yaw_start, yaw_end = rotation.get('yaw', (20, -50))
    frames = {}
    distances = {}
    for frame in range(nf):
        u = (frame / FPS - start) / (passed - start)
        if not 0 <= u <= 1:
            continue
        t = u * (1 + ease) - ease * u * u   # 감속: 처음 빠르고 끝에 조금 느림
        position, tangent = path(t)
        bank = math.radians(roll * math.sin(u * 5))
        if follow_path:
            if offset_m:
                # 선회 중엔 도는 쪽으로 기울고, 접근선에 맞춰지며 수평으로 돌아온다 (+Y 축 기울기 = 왼쪽 선회).
                turn = 1 if offset_m > 0 else -1   # +X(왼쪽)에서 가운데로 펴지는 건 왼쪽 선회
                level = max(0.0, 1 - t / until)
                bank = math.radians(turn * max_bank * min(1.0, 3 * level) + roll * .3 * math.sin(u * 5))
                heading = tangent.to_track_quat('-Y', 'Z').to_matrix().to_4x4()
            attitude = heading @ Matrix.Rotation(bank, 4, 'Y')
        else:
            attitude = Euler((
                math.radians(pitch_start + (pitch_end - pitch_start) * u),
                bank,
                base_yaw + math.radians(yaw_start + (yaw_end - yaw_start) * u),
            )).to_matrix().to_4x4()
        matrix = Matrix.Translation(position) @ attitude @ Matrix.Scale(scale, 4)
        region = render_region(corners, view @ matrix, slopes, camera.data.clip_start, camera.data.clip_end)
        if region is not None:
            frames[frame] = (matrix, region)
        distances[frame] = abs((position - camera_position).length - motion['target_distance_m'])
    if not distances:
        raise ValueError('움직임 구간에 영상 프레임이 없어요')
    target = min(distances, key=distances.get)
    if target not in frames:
        raise ValueError(f'정답 프레임 {target}에서 모델이 화면 밖에 있어요')
    if sky_bottom is not None:
        if not 0 < sky_bottom <= 1:
            raise ValueError('sky_bottom은 화면 위에서부터의 비율로 지정하세요 (0 초과, 1 이하)')
        left, bottom, right, top = frames[target][1]
        if left <= 0 or right >= 1 or bottom <= 0 or top >= 1:
            raise ValueError(f'정답 프레임 {target}에서 모델의 윤곽이 화면 끝에 닿아요')
        if 1 - bottom > sky_bottom:
            raise ValueError(f'정답 프레임 {target}에서 모델이 배경의 하늘 영역을 벗어나요')
    return frames, {
        'target_frame': target, 'frames': nf, 'first': min(frames), 'last': max(frames), 'fps': FPS,
    }


def render_frames(scene, root, frames, output, start, end, settings):
    render = scene.render
    background = output / 'bg.png'
    if not background.exists():
        hidden = [obj for obj in scene.objects if obj.type == 'MESH' and not obj.hide_render]
        for obj in hidden:
            obj.hide_render = True
        render.film_transparent = False
        scene.cycles.samples = 1
        scene.cycles.use_denoising = False
        render.filepath = str(background)
        bpy.ops.render.render(write_still=True)
        for obj in hidden:
            obj.hide_render = False

    render.film_transparent = True
    # 67% is 723 × 1286. Composition upscales the foreground only.
    render.resolution_percentage = settings.get('foreground_percent', 67)
    render.use_crop_to_border = False
    scene.cycles.samples = settings.get('samples', 10)
    scene.cycles.use_denoising = True
    propellers = [obj for obj in scene.objects if obj.get('propeller_direction')]
    for frame, (matrix, region) in frames.items():
        path = output / f'obj_{frame:03d}.png'
        if not start <= frame < end or path.exists():
            continue
        root.matrix_world = matrix
        for obj in propellers:
            obj.rotation_euler.y = math.radians(frame * 47 % 360) * obj['propeller_direction']
        render.use_border = region != FULL_FRAME
        render.border_min_x, render.border_min_y, render.border_max_x, render.border_max_y = region
        render.filepath = str(path)
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path)
    parser.add_argument('assets', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('start', type=int, nargs='?', default=0)
    parser.add_argument('end', type=int, nargs='?')
    args = parser.parse_args()
    job = json.loads(args.job.read_text(encoding='utf-8'))
    background = background_details(job['background'])
    model = {'gear_down': not background.get('png')} | job['model']
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if background.get('png'):
        with Image.open(args.assets / 'bg.png') as plate:
            plate, background = vary_plate(plate.convert('RGB'), background)
            ImageOps.fit(plate, (WIDTH, HEIGHT), Image.Resampling.LANCZOS).save(output / 'bg.png')
    scene = make_scene(background, args.assets.resolve())
    root, corners, scale, yaw = load_model(model, args.assets.resolve(), scene)
    frames, info = plan_frames(scene, job['motion'], corners, scale, yaw,
                              sky_bottom=background.get('sky_bottom'),
                              follow_path=model.get('procedural') == 'airplane')
    (output / 'info.json').write_text(json.dumps(info), encoding='utf-8')
    print(f'{len(frames)}/{info["frames"]} foreground frames, target {info["target_frame"]}', flush=True)
    end = info['frames'] if args.end is None else args.end
    render_frames(scene, root, frames, output, args.start, end, job.get('render', {}))


if __name__ == '__main__':
    main()
