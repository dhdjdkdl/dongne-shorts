"""Additional original airframes. The nose of each model faces -Y."""
import math

from airplane import (
    _cyl, _lamp, door_seams, glazing, loft, main_wing, material, mesh_object, ring, smooth_profile,
    turbofan, wing, wing_root_fairing,
)


REGIONAL_BODY = [
    (-16, .05, .06, -.05), (-15.8, .45, .41, -.03), (-15.2, .94, .83, 0),
    (-14.5, 1.25, 1.15, 0), (-13.3, 1.48, 1.44, 0), (-11.4, 1.55, 1.58, 0),
    (8, 1.55, 1.58, 0), (11.0, 1.39, 1.44, .08), (13.2, 1.02, 1.05, .36),
    (15.1, .49, .50, .72), (16, .12, .14, .92),
]
TURBOPROP_BODY = [
    (-13.8, .07, .09, -.18), (-13.55, .51, .44, -.16), (-12.9, .97, .81, -.10),
    (-12.1, 1.24, 1.13, -.04), (-11, 1.44, 1.43, 0), (-9.2, 1.49, 1.53, 0),
    (6.4, 1.49, 1.53, 0), (8.8, 1.34, 1.41, .15), (11.7, .86, .99, .53),
    (13.2, .43, .52, .84), (13.8, .14, .18, 1.05),
]
CARGO_BODY = [
    (-33.4, .09, .12, -.67), (-33.1, .73, .54, -.63), (-32.5, 1.51, 1.09, -.47),
    (-31.5, 2.30, 1.73, -.30), (-29.7, 2.97, 2.54, -.09), (-27.1, 3.54, 3.19, .03),
    (-24, 3.73, 3.52, 0), (12.5, 3.73, 3.52, 0), (18.8, 3.52, 3.21, .22),
    (24.6, 2.73, 2.51, .85), (29.2, 1.58, 1.61, 1.54), (32, .65, .74, 2.03),
    (33.4, .16, .19, 2.23),
]
DELTA_BODY = [
    (-12.3, .035, .04, -.18), (-11.85, .13, .12, -.16), (-11.1, .29, .24, -.12),
    (-10.1, .46, .39, -.05), (-8.95, .68, .60, .02), (-7.5, .89, .85, .07),
    (-5.85, 1.02, .96, .04), (-3.2, 1.10, .87, 0), (2.7, 1.12, .83, -.02),
    (6.2, .97, .83, .01), (9.0, .67, .68, .13), (11.15, .37, .43, .22), (12.3, .16, .20, .32),
]


def surfaces(livery, paint=(.88, .9, .94)):
    return (
        material('Airframe paint', paint, .28, coat=.32),
        material('Airline paint', livery, .3, coat=.32),
        material('Brushed alloy', (.52, .55, .59), .32, .78),
        material('Tinted glazing', (.018, .031, .044), .2, .25),
        material('Fan and propeller blades', (.12, .13, .16), .38, .45),
    )


def fuselage(profile, white, accent, dark, cockpit_y, cockpit_length, cabin, *,
             exponent=1, accent_cutoff=-.48, doors=(), canopy=False):
    profile = smooth_profile(profile)
    body = loft('Fuselage', [ring(*station, exponent=exponent) for station in profile], [white, accent])
    for face in list(body.data.polygons)[:-2]:
        angle = math.tau * (face.index % 48 + .5) / 48
        if math.sin(angle) < accent_cutoff:
            face.material_index = 1
    windows = glazing(dark, profile, cockpit_y=cockpit_y, cockpit_length=cockpit_length,
                      cabin=cabin, exponent=exponent, canopy=canopy)
    parts = [body, windows]
    if doors:
        parts.append(door_seams(profile, doors, exponent))
    return parts


def undercarriage(alloy, *, nose, main, radius, main_axles=(0,)):
    rubber = material('Tyres', (.025, .026, .03), .74)
    parts = []
    for x, y, z in [nose, main, (-main[0], main[1], main[2])]:
        parts.append(_cyl('Wheel strut', radius * .22, radius * 4, (x, y, z + radius * 2.3),
                          (0, 0, 0), alloy))
        axles = main_axles if x else (0,)
        if len(axles) > 1:
            parts.append(_cyl('Bogie beam', radius * .18, axles[-1] - axles[0], (x, y, z),
                              (math.pi / 2, 0, 0), alloy))
        for axle in axles:
            for offset in (-.55, .55):
                parts.append(_cyl('Wheel', radius, radius * .70, (x + radius * offset, y + axle, z),
                                  (0, math.pi / 2, 0), rubber))
    return parts


def tip_lights(span, y, z, size):
    return [
        _lamp('Nav light red', (-span, y, z), (1, .08, .05), 22, size),
        _lamp('Nav light green', (span, y, z), (.10, 1, .25), 22, size),
    ]


def regional(livery, gear_down):
    white, accent, alloy, dark, fan = surfaces(livery)
    parts = fuselage(REGIONAL_BODY, white, accent, dark, -14.15, .88,
                     [i * .79 for i in range(-13, 12)], accent_cutoff=-.24,
                     doors=[(-11.45, .41, .46), (9.9, .40, .43)])
    parts.append(wing_root_fairing(.1, 8.8, 1.69, -.84, .78, accent))
    parts.append(wing('T-tail vertical fin', [
        (.65, 9, 0, 6.1, .63), (3.4, 11.35, 0, 4.05, .43),
        (5.9, 13.4, 0, 2.3, .22), (6.15, 13.8, 0, 1.7, .16),
    ], accent, vertical=True))
    for side in (-1, 1):
        parts.extend(main_wing('Regional swept main wing', [
            (.9, -3.25, -.69, 6.4, .76), (3.7, -2.2, -.50, 4.8, .56),
            (8.15, .65, .22, 2.45, .29), (10.85, 2.00, .62, 1.28, .12),
            (11.30, 2.33, 1.28, .61, .07),
        ], white, side, tracks=(.31, .61), tip_surface=accent))
        parts.append(wing('Top-mounted stabilizer', [
            (.04, 12.8, 5.82, 2.8, .32), (2.75, 13.7, 5.87, 1.8, .17),
            (4.3, 14.82, 5.94, .88, .08),
        ], white, side))
        parts.append(wing('Rear engine mount', [
            (1.07, 7.1, .12, 3.7, .45), (2.60, 7.2, .29, 2.7, .32),
        ], alloy, side))
        parts.extend(turbofan(2.64 * side, .48, accent, alloy, dark, fan, offset_y=11.25, scale=.75))
    parts.extend(tip_lights(11.27, 2.48, 1.18, .075))
    if gear_down:
        parts.extend(undercarriage(alloy, nose=(0, -11.5, -2.18), main=(2.1, 1.36, -2.28), radius=.31))
    return parts


def propeller(x, y, z, side, dark, tip):
    radius = 1.86
    vertices, faces, tips = [], [], []
    # Six swept blades with a bright outer section. The object origin is the hub.
    for index in range(6):
        angle = index * math.tau / 6
        start = len(vertices)
        for distance, sweep, half_width, depth in ((.22, 0, .065, .075), (.76, .02, .135, .052),
                                                   (1.53, .14, .106, .030), (radius, .29, .052, .014)):
            for pitch, across in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                theta = angle + side * sweep + across * half_width / distance
                vertices.append((distance * math.cos(theta), pitch * depth, distance * math.sin(theta)))
        for section in range(3):
            for j in range(4):
                a = start + 4 * section
                k = (j + 1) % 4
                faces.append((a + j, a + k, a + 4 + k, a + 4 + j))
                if section == 2:
                    tips.append(len(faces) - 1)
        faces.append(tuple(range(start + 3, start - 1, -1)))
        faces.append(tuple(range(start + 12, start + 16)))
        tips.append(len(faces) - 1)
    obj = mesh_object('Turboprop rotor', vertices, faces, [dark, tip])
    for index in tips:
        obj.data.polygons[index].material_index = 1
    obj.location = (x, y, z)
    obj['propeller_radius'] = radius
    obj['propeller_direction'] = side
    return obj


def turboprop(livery, gear_down):
    white, accent, alloy, dark, fan = surfaces(livery, (.94, .89, .73))
    parts = fuselage(TURBOPROP_BODY, white, accent, dark, -11.75, .78,
                     [i * .76 for i in range(-12, 10)], accent_cutoff=-.16,
                     doors=[(-10.45, .39, .43), (8.20, .47, .44)])
    parts.append(wing_root_fairing(-.45, 6.2, 1.56, 1.06, .54, white))
    tip = material('Propeller tips', (.93, .79, .18), .42)
    parts.append(wing('Tall turboprop fin', [
        (.92, 7.3, 0, 5.5, .60), (3.2, 9.3, 0, 3.7, .4), (5.3, 10.8, 0, 2.3, .19),
    ], accent, vertical=True))
    for side in (-1, 1):
        parts.extend(main_wing('High mounted main wing', [
            (.72, -3.0, 1.32, 4.6, .56), (4.5, -2.8, 1.43, 3.9, .41),
            (9.8, -2.05, 1.6, 2.65, .31), (13.9, -1.42, 1.75, 1.22, .14),
        ], white, side, tracks=(.42, .63), tip_surface=accent))
        parts.append(wing('High mounted tailplane', [
            (.10, 10.3, 4.94, 2.92, .32), (2.95, 10.85, 5.0, 1.95, .23),
            (4.6, 11.47, 5.09, 1.02, .12),
        ], white, side))
        x, z = side * 4.28, 1.22
        nacelle = [(-4.72, .34), (-4.4, .57), (-3.65, .68), (-2.2, .66), (.10, .52), (1.2, .34), (1.72, .13)]
        parts.append(loft('Turboprop nacelle', [ring(y, r, r * .89, z, x) for y, r in nacelle], [accent]))
        parts.append(loft('Propeller spinner', [ring(y, r, r, z, x) for y, r in (
            (-5.40, .025), (-5.30, .19), (-5.03, .34), (-4.72, .35),
        )], [accent]))
        parts.append(propeller(x, -4.94, z, side, fan, tip))
    parts.extend(tip_lights(13.82, -1.1, 1.74, .08))
    if gear_down:
        parts.extend(undercarriage(alloy, nose=(0, -9.5, -2.20), main=(1.65, .6, -2.4), radius=.32))
    return parts


def cargo(livery, gear_down):
    paint, accent, alloy, dark, fan = surfaces(livery, (.28, .33, .39))
    parts = fuselage(CARGO_BODY, paint, accent, dark, -29.5, 1.72, (), exponent=.68, accent_cutoff=-.62,
                     doors=[(-24.8, .62, .34), (15.0, 2.95, .41)])
    parts.append(wing_root_fairing(.5, 23.0, 4.18, 2.38, 1.36, paint))
    parts.append(wing('Heavy cargo vertical fin', [
        (2.25, 15.8, 0, 13.2, 1.20), (7.4, 20.45, 0, 9.52, .83),
        (11.95, 23.85, 0, 6.03, .59), (12.6, 24.5, 0, 5.2, .38),
    ], accent, vertical=True))
    for side in (-1, 1):
        parts.extend(main_wing('Heavy cargo high wing', [
            (1.75, -8.0, 2.55, 17.0, 2.20), (7.2, -6.7, 2.77, 13.6, 1.68),
            (16.7, -2.15, 3.01, 9.1, 1.01), (25.7, 2.15, 3.24, 5.3, .58),
            (32.1, 5.50, 3.56, 2.52, .29), (33.42, 6.45, 3.94, 1.18, .12),
        ], paint, side, tracks=(.23, .40, .57, .73), tip_surface=accent))
        parts.append(wing('Cargo top-mounted stabilizer', [
            (.17, 22.8, 11.7, 7.85, .83), (6.65, 24.3, 11.85, 5.76, .60),
            (10.85, 27.4, 12.05, 3.05, .34),
        ], paint, side))
        for x, y, z, scale in ((9.05, -2.82, .1, 1.31), (18.83, 1.65, .35, 1.20)):
            parts.append(wing('Cargo engine pylon', [
                (z + 1.25, y - 4.1, x * side, 4.3, .64),
                (z + 2.80, y - 4.25, x * side, 4.9, .66),
            ], alloy, vertical=True))
            parts.extend(turbofan(x * side, z, paint, alloy, dark, fan, offset_y=y, scale=scale))
    parts.extend(tip_lights(33.29, 6.7, 3.90, .15))
    if gear_down:
        parts.extend(undercarriage(alloy, nose=(0, -24, -4.60), main=(3.7, 3.2, -4.80), radius=.65,
                                   main_axles=(-1.42, 0, 1.42)))
    return parts


def delta(livery, gear_down):
    paint, accent, alloy, dark, fan = surfaces(livery, (.72, .76, .81))
    parts = fuselage(DELTA_BODY, paint, accent, dark, -7.6, 1.75, (), accent_cutoff=-.14, canopy=True)
    parts.append(wing_root_fairing(.7, 11.3, 1.43, -.32, .58, accent))
    parts.extend(turbofan(0, -.94, accent, alloy, dark, fan, offset_y=9.8, scale=.58))
    for side in (-1, 1):
        parts.append(wing('Civil delta wing', [
            (.65, -7.15, -.22, 15.45, .76), (3.18, -4.14, -.27, 12.65, .50),
            (6.58, .56, -.17, 8.0, .30), (8.55, 3.45, -.04, 4.30, .14),
            (8.80, 4.08, .02, 3.46, .065),
        ], paint, side, tip_surface=accent))
        parts.append(wing('Canted tail', [
            (.42, 7.12, .53, 4.05, .46), (1.48, 7.95, 1.76, 3.32, .28),
            (2.85, 9.10, 3.42, 1.73, .15),
        ], accent, side))
    parts.extend(tip_lights(8.73, 4.35, .03, .066))
    if gear_down:
        parts.extend(undercarriage(alloy, nose=(0, -8.2, -1.60), main=(2.45, 3.3, -1.74), radius=.24))
    return parts


BUILDERS = {'regional': regional, 'turboprop': turboprop, 'cargo': cargo, 'delta': delta}
