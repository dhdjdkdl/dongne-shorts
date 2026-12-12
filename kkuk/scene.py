"""블렌더(bpy)로 장면을 그린다: 실사 배경(HDRI) 1장 + 날아오는 물체만 투명 배경으로 프레임마다.
사용: python scene.py JOB ASSET_DIR OUT_DIR [A B]
목표 프레임(윤곽선과 딱 맞는 프레임)은 OUT_DIR/info.json 에 적는다."""
import bpy, json, math, os, sys
from mathutils import Vector, Euler
job = json.load(open(sys.argv[1], encoding='utf-8')); D, OUT = sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
mo = job['motion']; FPS = 30
DUR, T0, T1 = mo['duration_s'], mo['start_s'], mo['pass_s']
CAM = Vector((0, 0, 1.6)); P0, P1 = Vector(mo['from']), Vector(mo['to'])
def pos(u): return P0.lerp(P1, u)
def u_of(f): return (f / FPS - T0) / (T1 - T0)
NF = int(DUR * FPS)
frames = [f for f in range(NF) if 0 <= u_of(f) <= 1]
TF = min(frames, key=lambda f: abs((pos(u_of(f)) - CAM).length - mo['target_distance_m']))
A, B = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (0, NF)
json.dump({'target_frame': TF, 'frames': NF, 'first': frames[0], 'last': frames[-1], 'fps': FPS}, open(f'{OUT}/info.json', 'w'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree
env = nt.nodes.new('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(f'{D}/bg.hdr')
mp = nt.nodes.new('ShaderNodeMapping'); tc = nt.nodes.new('ShaderNodeTexCoord')
mp.inputs['Rotation'].default_value[2] = math.radians(job['background'].get('rotation_deg', 0))
nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
nt.links.new(env.outputs['Color'], nt.nodes['Background'].inputs['Color'])

bpy.ops.object.camera_add(location=CAM); cam = bpy.context.object; sc.camera = cam
cam.rotation_euler = Euler((math.radians(97), 0, 0)); cam.data.lens = 22
cam.data.sensor_fit = 'VERTICAL'; cam.data.sensor_height = 36; cam.data.clip_end = 5000

if job['model'].get('procedural') == 'airplane':   # 블렌더에서 직접 만든 여객기
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import airplane; airplane.build(tuple(job['model'].get('livery', (0.05, 0.18, 0.55))))
else:
    bpy.ops.import_scene.gltf(filepath=f'{D}/model.glb')
    drop = job['model'].get('remove_parts', [])
    for o in list(bpy.context.selected_objects):
        if o.type != 'MESH' or any(k in o.name for k in drop):
            bpy.data.objects.remove(o, do_unlink=True)
objs = [o for o in sc.objects if o.type == 'MESH']
mins = Vector((1e9,) * 3); maxs = Vector((-1e9,) * 3)
for o in objs:
    for c in o.bound_box:
        v = o.matrix_world @ Vector(c); mins = Vector(map(min, mins, v)); maxs = Vector(map(max, maxs, v))
size = maxs - mins; center = (mins + maxs) / 2
bpy.ops.object.empty_add(location=(0, 0, 0)); root = bpy.context.object
for o in objs:
    if o.parent is None:
        o.parent = root; o.location -= center
s = job['model'].get('length_m', 4.3) / (size.y if job['model'].get('procedural') else max(size.x, size.y)); root.scale = (s, s, s)
base_yaw = 0.0 if (job['model'].get('procedural') or size.y >= size.x) else math.radians(90)

if not os.path.exists(f'{OUT}/bg.png'):   # 배경만 한 장
    for o in objs: o.hide_render = True
    sc.render.film_transparent = False; sc.cycles.samples = 64
    sc.render.filepath = f'{OUT}/bg.png'; bpy.ops.render.render(write_still=True)
    for o in objs: o.hide_render = False
sc.render.film_transparent = True; sc.cycles.samples = 32
for F in range(A, B):
    u = u_of(F); p = f'{OUT}/obj_{F:03d}.png'
    if not (0 <= u <= 1) or os.path.exists(p): continue
    root.location = pos(u)
    rp = mo.get('rotation', {'pitch': [-12, 8], 'roll': 8, 'yaw': [20, -50]})
    root.rotation_euler = Euler((math.radians(rp['pitch'][0] + (rp['pitch'][1] - rp['pitch'][0]) * u), math.radians(rp['roll'] * math.sin(u * 5)), base_yaw + math.radians(rp['yaw'][0] + (rp['yaw'][1] - rp['yaw'][0]) * u)))
    sc.render.filepath = p; bpy.ops.render.render(write_still=True)
print('scene done')
