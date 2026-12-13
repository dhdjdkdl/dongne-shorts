"""Original procedural passenger jet. The nose points along -Y."""
import math

import bpy


# Y position, horizontal radius, vertical radius, vertical center (meters).
FUSELAGE = [
    (-19.0, .05, .06, -.22), (-18.85, .42, .37, -.20),
    (-18.5, .86, .70, -.15), (-17.9, 1.27, 1.02, -.09),
    (-17.0, 1.58, 1.40, -.02), (-15.8, 1.80, 1.73, .03),
    (-14.2, 1.91, 1.93, .02), (-11.8, 1.94, 2.02, 0),
    (8.0, 1.94, 2.02, 0), (12.0, 1.80, 1.79, .10),
    (15.2, 1.35, 1.37, .37), (17.6, .75, .80, .71),
    (18.7, .27, .32, .94), (19.0, .13, .16, .98),
]
AIRFOIL = [
    (0, 0), (.06, .47), (.18, .58), (.40, .50), (.70, .29),
    (1, 0), (.70, -.13), (.40, -.26), (.18, -.28), (.06, -.19),
]


def material(name, color, roughness, metallic=0, coat=0):
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    shader = result.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Coat Weight'].default_value = coat
    if coat:
        shader.inputs['Coat Roughness'].default_value = .24
        nodes = result.node_tree.nodes
        links = result.node_tree.links
        texture = nodes.new('ShaderNodeTexNoise')
        texture.inputs['Scale'].default_value = 34
        texture.inputs['Detail'].default_value = 2
        sheen = nodes.new('ShaderNodeMapRange')
        sheen.inputs['To Min'].default_value = roughness - .07
        sheen.inputs['To Max'].default_value = roughness + .08
        links.new(texture.outputs['Fac'], sheen.inputs['Value'])
        links.new(sheen.outputs['Result'], shader.inputs['Roughness'])
    return result


def mesh_object(name, vertices, faces, materials, smooth=True):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for surface in materials:
        mesh.materials.append(surface)
    for face in mesh.polygons:
        face.use_smooth = smooth
    return obj


def loft(name, sections, materials, *, loop=False, flip=False):
    """Connect successive equal-sized cross-sections."""
    count = len(sections[0])
    spans = len(sections) if loop else len(sections) - 1
    faces = []
    for i in range(spans):
        start = i * count
        end = ((i + 1) % len(sections)) * count
        for j in range(count):
            k = (j + 1) % count
            faces.append((start + j, end + j, end + k, start + k))
    if not loop:
        faces.append(tuple(range(count)))
        faces.append(tuple(reversed(range(spans * count, (spans + 1) * count))))
    if flip:
        faces = [face[::-1] for face in faces]
    obj = mesh_object(name, [vertex for section in sections for vertex in section], faces, materials)
    if not loop:
        for face in list(obj.data.polygons)[-2:]:
            face.use_smooth = False
    return obj


def rounded(value, exponent):
    return math.copysign(abs(value) ** exponent, value)


def smooth_profile(profile):
    """Round changes between fuselage stations without overshooting their radii."""
    columns = list(zip(*profile))
    positions = columns[0]
    steps = [right - left for left, right in zip(positions, positions[1:])]
    gradients = []
    for column in columns[1:]:
        slopes = [(right - left) / step for left, right, step in zip(column, column[1:], steps)]
        gradients.append([slopes[0], *[2 * left * right / (left + right) if left * right > 0 else 0
                                      for left, right in zip(slopes, slopes[1:])], slopes[-1]])
    stations = []
    for index, step in enumerate(steps):
        subdivisions = max(3, math.ceil(step / .75))
        for j in range(subdivisions):
            t = j / subdivisions
            eased = t * t * (3 - 2 * t)
            a = t * (1 - t) ** 2
            b = t * t * (t - 1)
            values = [column[index] * (1 - eased) + column[index + 1] * eased
                      + step * (a * gradient[index] + b * gradient[index + 1])
                      for column, gradient in zip(columns[1:], gradients)]
            stations.append((positions[index] + step * t, *values))
    return [*stations, profile[-1]]


def ring(y, rx, rz, z, x=0, segments=48, *, exponent=1):
    return [
        (x + rx * rounded(math.cos(angle), exponent), y, z + rz * rounded(math.sin(angle), exponent))
        for angle in (math.tau * i / segments for i in range(segments))
    ]


def skin(y, angle, profile, exponent, *, offset=.026):
    # Move the glazing a few centimeters outside the shell to keep the surfaces distinct.
    for front, rear in zip(profile, profile[1:]):
        if front[0] <= y <= rear[0]:
            u = (y - front[0]) / (rear[0] - front[0])
            rx, rz, z = [a + (b - a) * u for a, b in zip(front[1:], rear[1:])]
            return ((rx + offset) * rounded(math.cos(angle), exponent), y,
                    z + (rz + offset) * rounded(math.sin(angle), exponent))
    raise ValueError(f'Glazing position {y} is outside the fuselage')


def glazing(dark, profile=FUSELAGE, *, cockpit_y=-16.7, cockpit_length=1.04, cabin=None,
            exponent=1, canopy=False):
    vertices, faces, materials = [], [], []
    trim = material('Window seals', (.105, .13, .16), .38)
    cabin_glass = material('Cabin glazing', (.037, .057, .073), .28, .14)

    def panel(y, angle, half_length, half_angle, surface, offset):
        start = len(vertices)
        vertices.append(skin(y, angle, profile, exponent, offset=offset))
        for i in range(12):
            t = math.tau * i / 12
            vertices.append(skin(y + half_length * rounded(math.cos(t), .65),
                                 angle + half_angle * rounded(math.sin(t), .65), profile, exponent, offset=offset))
        for i in range(12):
            faces.append((start, start + i + 1, start + (i + 1) % 12 + 1))
            materials.append(surface)

    def windscreen(u, v):
        sweep = u * u
        start = -.89 + 1.18 * sweep
        end = .43 + 1.29 * sweep
        return cockpit_y + cockpit_length * (start + (end - start) * v), math.pi / 2 + 1.08 * u

    def bubble(u, v):
        along = 2 * v - 1
        width = .18 + .56 * math.sqrt(max(0, 1 - along * along))
        return cockpit_y + 1.32 * cockpit_length * along, math.pi / 2 + width * u

    def patch(project, left, right, front, rear, surface, offset):
        # Use small quads so the glass wraps along the same curvature as the skin.
        rows, columns = max(4, math.ceil((right - left) * 18)), 16
        start = len(vertices)
        for row in range(rows + 1):
            u = left + (right - left) * row / rows
            for column in range(columns + 1):
                v = front + (rear - front) * column / columns
                y, angle = project(u, v)
                vertices.append(skin(y, angle, profile, exponent, offset=offset))
        for row in range(rows):
            for column in range(columns):
                a = start + row * (columns + 1) + column
                b = a + columns + 1
                faces.append((a, a + 1, b + 1, b))
                materials.append(surface)

    if canopy:
        patch(bubble, -1, 1, 0, 1, 1, .034)
        patch(bubble, -.92, .92, .038, .965, 0, .046)
    else:
        patch(windscreen, -1, 1, 0, 1, 1, .028)
        dividers = (-1, -.64, -.34, 0, .34, .64, 1)
        for left, right in zip(dividers, dividers[1:]):
            patch(windscreen, left + .022, right - .022, .062, .932, 0, .040)
    if cabin is None:
        cabin = (-12.8, -11.9, -11.0, -10.1, -9.2, -8.3, -7.4, -6.5, -5.6,
                 -4.7, -3.8, -2.9, -2.0, 0, .9, 1.8, 2.7, 3.6, 4.5, 5.4, 6.3,
                 7.2, 8.1, 9.0, 9.9, 10.8)
    for sign in (1, -1):
        angle = .22 if sign == 1 else math.pi - .22
        for y in cabin:
            panel(y, angle, .175, .123, 1, .026)
            panel(y, angle, .145, .102, 2, .035)
    obj = mesh_object('Flight deck and cabin glazing', vertices, faces, [dark, trim, cabin_glass])
    for face, surface in zip(obj.data.polygons, materials):
        face.material_index = surface
    return obj


def door_seams(profile, doors, exponent=1):
    seam = material('Door seals', (.18, .21, .24), .55)
    vertices, faces = [], []
    for center, half_width, half_height in doors:
        for axis in (0, math.pi):
            start = len(vertices)
            for i in range(40):
                t = math.tau * i / 40
                along = rounded(math.cos(t), .35)
                around = rounded(math.sin(t), .35)
                for edge in (-1, 1):
                    vertices.append(skin(center + (half_width + edge * .022) * along,
                                         axis + (half_height + edge * .010) * around,
                                         profile, exponent, offset=.044))
            for i in range(40):
                a = start + i * 2
                b = start + ((i + 1) % 40) * 2
                faces.append((a, a + 1, b + 1, b))
    return mesh_object('Door and cargo hatch seals', vertices, faces, [seam])


def wing(name, stations, surface, side=1, vertical=False, *, tip_surface=None):
    # Each station gives span, leading edge Y, rise, chord and section thickness.
    sections = []
    for span, leading, rise, chord, thickness in stations:
        section = []
        for offset, profile in AIRFOIL:
            y = leading + offset * chord
            z = rise + profile * thickness
            section.append((z, y, span) if vertical else (span * side, y, z))
        sections.append(section)
    obj = loft(name, sections, [surface], flip=vertical or side < 0)
    if tip_surface is not None:
        obj.data.materials.append(tip_surface)
        for face in list(obj.data.polygons)[-len(AIRFOIL)-2:-2]:
            face.material_index = 1
        obj.data.polygons[-1].material_index = 1
    return obj


def main_wing(name, stations, surface, side, *, tracks=(), tip_surface=None):
    parts = [wing(name, stations, surface, side, tip_surface=tip_surface)]
    for fraction in tracks:
        span = stations[-1][0] * fraction
        for inner, outer in zip(stations, stations[1:]):
            if inner[0] <= span <= outer[0]:
                t = (span - inner[0]) / (outer[0] - inner[0])
                leading, rise, chord, thickness = [a + (b - a) * t for a, b in zip(inner[1:], outer[1:])]
                break
        # The flap-track fairing projects below the trailing half of the wing.
        sections = [ring(leading + chord * along, thickness * width, thickness * height,
                         rise - thickness * drop, side * span, segments=20)
                    for along, width, height, drop in ((.58, .05, .07, .11), (.65, .26, .30, .23),
                                                        (.78, .31, .34, .31), (.94, .20, .23, .30),
                                                        (1.025, .09, .10, .21), (1.06, .025, .035, .17))]
        parts.append(loft('Flap-track fairing', sections, [surface]))
    return parts


def wing_root_fairing(center, length, width, z, height, surface):
    stations = ((-.53, .03), (-.44, .39), (-.27, .85), (-.06, 1),
                (.18, .97), (.36, .66), (.51, .33), (.61, .04))
    sections = [ring(center + length * position, width * swell, height * swell, z, exponent=.85)
                for position, swell in stations]
    return loft('Wing to body fairing', sections, [surface])


def turbofan(x, z, white, alloy, dark, fan, *, offset_y=0, scale=1):
    def section(y, radius):
        return ring(offset_y + y * scale, radius * scale, radius * scale, z, x)

    profile = [(-4.30, 1.08, 1), (-4.36, 1.15, 1), (-4.32, 1.23, 1), (-4.16, 1.35, 0),
               (-3.86, 1.42, 0), (-3.28, 1.45, 0), (-2.48, 1.42, 0), (-1.42, 1.33, 0),
               (-.62, 1.17, 0), (-.13, .99, 1), (.17, .89, 1), (.39, .80, 1), (.40, .69, 2),
               (.15, .65, 2), (-.70, .70, 2), (-2.10, .83, 2), (-3.85, 1.01, 2), (-4.18, 1.04, 1)]
    nacelle = loft('Hollow nacelle', [section(y, radius) for y, radius, _ in profile],
                   [white, alloy, dark], loop=True)
    for face in nacelle.data.polygons:
        face.material_index = profile[face.index // 48][2]
    turbine = loft('Recessed turbine', [section(-3.63, 1.05), section(-3.50, 1.05)], [dark])
    spinner = loft('Spinner', [section(-3.99, .06), section(-3.65, .26)], [alloy])
    vertices, faces = [], []
    for i in range(18):
        angle = math.tau * i / 18
        start = len(vertices)
        for radius, sweep, y in ((.22, 0, -3.72), (.98, .22, -3.68),
                                 (.96, .34, -3.66), (.22, .18, -3.70)):
            vertices.append((x + scale * radius * math.cos(angle + sweep),
                             offset_y + y * scale, z + scale * radius * math.sin(angle + sweep)))
        faces.append(tuple(range(start, start + 4)))
    blades = mesh_object('Fan blades', vertices, faces, [fan], smooth=False)
    cone = loft('Tailpipe centerbody', [section(y, radius) for y, radius in ((-.63, .37), (.03, .36),
                                                                            (.43, .29), (.73, .17), (.87, .038))],
                [alloy])
    return [nacelle, turbine, spinner, blades, cone]


def build(livery=(.05, .18, .55), *, gear_down=True):
    white = material('Pearl paint', (.88, .9, .94), .3, coat=.35)
    blue = material('Airline paint', livery, .28, coat=.35)
    alloy = material('Brushed alloy', (.53, .57, .62), .32, .78)
    dark = material('Tinted glazing', (.022, .038, .054), .2, .25)
    fan = material('Turbofan blades', (.15, .16, .18), .43, .58)
    belly = material('Belly paint', (.62, .65, .69), .38, coat=.2)
    profile = smooth_profile(FUSELAGE)
    body = loft('Tapered fuselage', [ring(*station) for station in profile], [white, blue, belly])
    for face in list(body.data.polygons)[:-2]:
        angle = math.tau * (face.index % 48 + .5) / 48
        s_ = math.sin(angle)
        if s_ < -.55:
            face.material_index = 2          # 연회색 배
        elif -.16 < s_ < -.02:
            face.material_index = 1          # 창문 아래 파란 띠
    parts = [body, glazing(dark, profile), door_seams(profile, [(-13.85, .46, .48), (11.85, .46, .45)]),
             wing_root_fairing(.9, 12.2, 2.22, -1.03, 1.02, belly)]
    for side in (-1, 1):
        parts.extend(main_wing('Swept main wing', [
            (1.05, -4.8, -.77, 9.3, 1.18), (4.6, -3.45, -.52, 7.0, .75),
            (10.5, -.1, -.14, 4.7, .46), (15.9, 3.1, .40, 2.2, .24),
            (17.1, 4.1, .78, 1.55, .20), (17.6, 4.8, 1.6, 1.18, .15),
            (17.9, 5.3, 2.18, .56, .088),
        ], white, side, tracks=(.27, .50, .68)))
        parts.append(wing('Horizontal stabilizer', [
            (.35, 11.3, .8, 6.2, .66), (3.5, 13.4, 1.08, 3.65, .35),
            (6.65, 15.65, 1.52, 1.32, .13),
        ], white, side))
        parts.append(wing('Engine pylon', [
            (-2.08, -3.1, 5.3 * side, 4.15, .41),
            (-.50, -3.35, 5.3 * side, 3.40, .52),
        ], alloy, vertical=True))

        parts.extend(turbofan(5.3 * side, -2.42, white, alloy, dark, fan))
    parts.append(wing('Swept vertical tail', [
        (1.0, 9.9, 0, 8.15, .87), (3.3, 12.85, 0, 5.28, .52),
        (6.45, 15.2, 0, 2.84, .29), (6.8, 15.8, 0, 1.89, .18),
    ], blue, vertical=True))
    if gear_down:
        parts += landing_gear(alloy, dark)
    parts += lights(landing=gear_down)
    return parts


def _cyl(name, r, depth, loc, rot, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name; o.data.materials.append(mat)
    for f in o.data.polygons: f.use_smooth = True
    return o


def landing_gear(metal, dark):
    """착륙 중인 여객기처럼 바퀴를 내린다 (앞바퀴 1쌍, 주바퀴 2쌍)."""
    tyre = material('Tyre', (.02, .02, .022), .8)
    parts = []
    # 앞바퀴
    parts.append(_cyl('Nose strut', .09, 1.9, (0, -14.6, -2.55), (0, 0, 0), metal))
    for sx in (-.28, .28):
        parts.append(_cyl('Nose wheel', .42, .26, (sx, -14.6, -3.45), (0, math.radians(90), 0), tyre))
    # 주바퀴 (날개 뿌리 아래)
    for side in (-1, 1):
        x = 2.75 * side
        parts.append(_cyl('Main strut', .14, 2.4, (x, 1.2, -2.3), (0, 0, 0), metal))
        for dy in (-.75, .75):
            for dx in (-.33, .33):
                parts.append(_cyl('Main wheel', .58, .32, (x + dx, 1.2 + dy, -3.55), (0, math.radians(90), 0), tyre))
        # 바퀴 덮개 문
        bpy.ops.mesh.primitive_cube_add(location=(x + .55 * side, 1.2, -2.2)); d = bpy.context.object
        d.scale = (.03, 1.1, .7); d.data.materials.append(dark); parts.append(d)
    return parts


def _lamp(name, loc, color, strength, r):
    m = material(name, color, .2)
    sh = m.node_tree.nodes.get('Principled BSDF')
    sh.inputs['Emission Color'].default_value = (*color, 1); sh.inputs['Emission Strength'].default_value = strength
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc); o = bpy.context.object
    o.name = name; o.data.materials.append(m)
    return o


def lights(*, landing):
    """착륙등(앞으로 밝게), 왼쪽 빨강·오른쪽 초록 항법등."""
    parts = []
    if landing:
        parts = [_lamp('Landing light', (side * 3.4, -4.4, -.85), (1, .97, .9), 60, .22) for side in (-1, 1)]
        parts.append(_lamp('Taxi light', (0, -14.4, -1.75), (1, .97, .9), 40, .14))
    parts.append(_lamp('Nav light red', (-17.9, 5.0, 2.25), (1, .08, .05), 30, .12))
    parts.append(_lamp('Nav light green', (17.9, 5.0, 2.25), (.1, 1, .25), 30, .12))
    return parts
