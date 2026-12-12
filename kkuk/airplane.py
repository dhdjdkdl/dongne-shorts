"""블렌더 안에서 여객기를 직접 만든다 (외부 모델 없음, 라이선스 걱정 없음).
기체 앞(기수)이 -Y 를 향하고, 길이 약 38m·날개폭 약 36m."""
import bpy, math

def _mat(name, col, rough=0.3, metal=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = col + (1,); b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    for k in ('Coat Weight', 'Clearcoat'):
        if k in b.inputs: b.inputs[k].default_value = coat; break
    return m

def _smooth(o, lv=2):
    sd = o.modifiers.new('sd', 'SUBSURF'); sd.levels = sd.render_levels = lv
    for p in o.data.polygons: p.use_smooth = True

def build(livery=(0.05, 0.18, 0.55)):
    white = _mat('paint', (0.92, 0.93, 0.95), 0.25, 0.0, 0.6)
    blue = _mat('livery', livery, 0.3, 0.0, 0.6)
    grey = _mat('metal', (0.55, 0.57, 0.6), 0.35, 0.8)
    dark = _mat('window', (0.02, 0.025, 0.03), 0.05)
    parts = []
    # 동체: 원통을 늘리고 앞뒤를 좁힌다
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=2.0, depth=30, location=(0, 0, 0), rotation=(math.radians(90), 0, 0))
    fus = bpy.context.object; fus.data.materials.append(white); parts.append(fus)
    # 기수 (앞, -Y)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=2.0, location=(0, -15, -0.1))
    nose = bpy.context.object; nose.scale = (1, 2.4, 0.97); nose.data.materials.append(white); parts.append(nose)
    # 꼬리 원뿔 (뒤, +Y, 위로 살짝)
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=2.0, radius2=0.35, depth=9, location=(0, 19.5, 0.8), rotation=(math.radians(-96), 0, 0))
    tail = bpy.context.object; tail.data.materials.append(white); parts.append(tail)
    # 조종석 창 + 객실 창 띠
    bpy.ops.mesh.primitive_cube_add(location=(0, -17.6, 0.75)); cw = bpy.context.object
    cw.scale = (1.0, 0.9, 0.28); cw.rotation_euler = (math.radians(-28), 0, 0); cw.data.materials.append(dark); parts.append(cw)
    for sx in (-1, 1):
        bpy.ops.mesh.primitive_cube_add(location=(sx * 1.97, 0, 0.55)); wb = bpy.context.object
        wb.scale = (0.05, 13.5, 0.14); wb.data.materials.append(dark); parts.append(wb)
        bpy.ops.mesh.primitive_cube_add(location=(sx * 1.9, 0, -0.55)); st = bpy.context.object  # 파란 띠
        st.scale = (0.12, 14.5, 0.22); st.data.materials.append(blue); parts.append(st)
    # 주날개 (뒤로 젖힌 날개 + 상반각)
    for sx in (-1, 1):
        bpy.ops.mesh.primitive_cube_add(location=(sx * 9.5, 2.5, -1.0)); w = bpy.context.object
        w.scale = (8.5, 2.6, 0.14); w.rotation_euler = (0, sx * math.radians(-6), sx * math.radians(-25))
        w.data.materials.append(white); parts.append(w)
        bpy.ops.mesh.primitive_cube_add(location=(sx * 17.6, 6.2, 0.1)); wl = bpy.context.object  # 윙렛
        wl.scale = (0.1, 0.9, 1.2); wl.rotation_euler = (0, sx * math.radians(-12), 0); wl.data.materials.append(blue); parts.append(wl)
        # 엔진
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=1.15, depth=4.2, location=(sx * 6.0, -0.6, -2.2), rotation=(math.radians(90), 0, 0))
        e = bpy.context.object; e.data.materials.append(grey); parts.append(e)
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.95, depth=0.2, location=(sx * 6.0, -2.75, -2.2), rotation=(math.radians(90), 0, 0))
        ei = bpy.context.object; ei.data.materials.append(dark); parts.append(ei)
        # 수평 꼬리날개
        bpy.ops.mesh.primitive_cube_add(location=(sx * 4.2, 20.5, 1.3)); h = bpy.context.object
        h.scale = (3.6, 1.4, 0.1); h.rotation_euler = (0, sx * math.radians(-6), sx * math.radians(-28))
        h.data.materials.append(white); parts.append(h)
    # 수직 꼬리날개
    bpy.ops.mesh.primitive_cube_add(location=(0, 20.8, 4.6)); vf = bpy.context.object
    vf.scale = (0.12, 2.4, 3.6); vf.rotation_euler = (math.radians(-35), 0, 0); vf.data.materials.append(blue); parts.append(vf)
    for o in (fus, nose, tail): _smooth(o, 2)
    for o in parts:
        if o not in (fus, nose, tail):
            bv = o.modifiers.new('bv', 'BEVEL'); bv.width = 0.08; bv.segments = 3
            for p in o.data.polygons: p.use_smooth = True
    return parts
