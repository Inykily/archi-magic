#! python3
# -*- coding: utf-8 -*-
"""Setback: an original game that runs inside the Rhino 8 viewport.

Part of the archi-magic mod am-rhino-setback. The game logic lives in game/parts/<name>.py
and has no Rhino import. This file holds the part loader, the headless run, and the thin
Rhino layer: one display conduit, chunked mesh caches, three cameras, one modal Eto
control bar and the self-playing demo. Rhino is imported only inside functions.

The game adds no document objects, never saves, and restores the view on exit. It runs
only when the user starts it, and it leaves nothing running.
"""
import importlib.util
import json
import math
import os
import sys
import time

TITLE = "SETBACK"
RESULT_PREFIX = "AM_RESULT "
STICKY_KEY = "am_rhino_setback.conduit"
PART_ORDER = ("geom", "species", "city", "view", "hud", "world", "monsters", "car", "foot", "game")
INPUTS = globals().get("INPUTS") or {}

RESULT_KEYS = ("ok", "mode", "error", "months", "health", "population", "peak_population",
               "recruited", "scrapped", "monsters_active", "states_seen", "scale_switches",
               "auto_switches", "grid_size", "frames", "measured_fps", "fps_by_scale",
               "frame_ms_p95", "chunk_rebuilds", "camera_restore_error",
               "doc_modified_before", "doc_modified_after", "doc_objects_before",
               "doc_objects_after", "conduit_enabled_after", "sticky_left",
               "timer_running_after", "unit_scale", "capture")


def game_dir(ns):
    """Return the folder of ns["__file__"]."""
    path = ns.get("__file__") if ns else None
    if not path:
        raise RuntimeError("setback.py needs __file__ in its namespace. "
                           "Run the file from disk, or pass \"__file__\" in ns.")
    return os.path.dirname(os.path.abspath(path))


def load_parts(folder, names=PART_ORDER):
    """Load parts/<name>.py in order as module am_setback_<name>. Missing files are skipped."""
    for key in [k for k in sys.modules if k.startswith("am_setback_")]:
        sys.modules.pop(key, None)
    loaded = {}
    parts_dir = os.path.join(folder, "parts")
    for name in names:
        path = os.path.join(parts_dir, name + ".py")
        if not os.path.isfile(path):
            continue
        mod_name = "am_setback_" + name
        spec = importlib.util.spec_from_file_location(mod_name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(mod_name, None)
            raise
        loaded[name] = mod
    return loaded


def result_keys():
    """The keys of the demo result line. "error" is present only on an error."""
    return RESULT_KEYS


def frame_guard(fn, result, close):
    """Wrap one frame tick. On an exception, record the error in result once, mark the
    result not ok, and call close() once. Later ticks do nothing. Pure Python."""
    state = {"closed": False}

    def guarded(*args):
        if state["closed"]:
            return None
        try:
            return fn(*args)
        except Exception as ex:
            state["closed"] = True
            result["ok"] = False
            result.setdefault("error", "%s: %s" % (type(ex).__name__, ex))
            close()
            return None

    return guarded


def _percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * q))
    return round(ordered[index], 2)


def _headless_main():
    """No Rhino: run the autopilot for 240 game seconds and report one result line."""
    parts = load_parts(game_dir(globals()))
    game_mod = parts["game"]
    game = game_mod.Game(seed=1)
    dt = 1.0 / 30.0
    frames = 0
    for _ in range(int(240 / dt)):
        game.step(dt, game_mod.autopilot(game))
        frames += 1
    result = dict(game.metrics())
    result.update({"ok": True, "mode": "headless", "frames": frames})
    print(RESULT_PREFIX + json.dumps(result))


# ---------------------------------------------------------------------------------------------
# Rhino layer. Everything below runs only inside Rhino 8.
# ---------------------------------------------------------------------------------------------
ZONE_RGB = {".": (236, 234, 226), "#": (74, 74, 72), "R": (247, 222, 128),
            "C": (228, 120, 108), "V": (118, 154, 212), "G": (146, 192, 124)}
BLDG_RGB = {"R": (250, 244, 222), "C": (244, 222, 216), "V": (222, 230, 244)}
RUIN_RGB = (120, 116, 110)
INK = (24, 24, 22)
INK_2 = (96, 96, 92)
PAPER = (248, 247, 242)
STATE_RGB = {"roaming": (120, 120, 116), "attacking": (200, 60, 50),
             "fleeing": (230, 140, 40), "cornered": (150, 70, 190),
             "fighting": (220, 30, 30), "beaten": (60, 160, 80)}
KEYS_BY_SCALE = {"plan": "mouse pick  B bias  F defense  X repair  Enter respond",
                 "street": "W S drive  A D steer  1 plan  3 ground",
                 "ground": "W A S D move  mouse look  click fire  R reload"}
BAR_BY_SCALE = {"plan": "1 plan   2 street   3 ground   B bias   F defense   X repair   "
                        "Enter respond   E recruit   Q scrap   Tab follower   Esc exit",
                "street": "W S drive   A D steer   ram a monster 3 times   1 plan   "
                          "3 ground   E recruit   Q scrap   Tab follower   Esc exit",
                "ground": "W A S D move   mouse look   click / Space fire   R reload   "
                          "1 plan   2 street   E recruit   Q scrap   Tab follower   Esc exit"}


def _rhino_main():
    import ctypes
    from ctypes import wintypes

    import Rhino
    import Rhino.Display as rd
    import scriptcontext as sc
    from Rhino.Geometry import (BoundingBox, Circle, Line, Mesh, Plane, Point2d, Point3d,
                                Transform, Vector3d)
    from System.Drawing import Color, Point as DrawingPoint, Rectangle

    doc = globals().get("__rhino_doc__") or Rhino.RhinoDoc.ActiveDoc
    view = doc.Views.ActiveView if doc else None
    if view is None:
        print(RESULT_PREFIX + json.dumps({"ok": False, "error": "no active view"}))
        return
    vp = view.ActiveViewport
    vp_id = vp.Id
    scale = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, doc.ModelUnitSystem)
    demo_seconds = float(INPUTS.get("demo_seconds") or 0)
    capture = INPUTS.get("capture")

    parts = load_parts(game_dir(globals()))
    if "game" not in parts:
        print(RESULT_PREFIX + json.dumps({"ok": False, "error": "game part not found"}))
        return
    city_p = parts["city"]
    world_p = parts["world"]
    species_p = parts["species"]
    view_p = parts["view"]
    hud_p = parts["hud"]
    foot_p = parts["foot"]
    game_mod = parts["game"]
    game = game_mod.Game(seed=INPUTS.get("seed"))
    cell = city_p.CELL

    def P(x, y, z):
        return Point3d(x * scale, y * scale, z * scale)

    def col(rgb):
        return Color.FromArgb(rgb[0], rgb[1], rgb[2])

    c_ink, c_ink2, c_paper = col(INK), col(INK_2), col(PAPER)
    c_centre = Color.FromArgb(220, 216, 196)
    c_tree = Color.FromArgb(60, 110, 60)
    c_storey = Color.FromArgb(150, 150, 144)
    c_defense = Color.FromArgb(70, 110, 190)
    mat_ground = dict((k, rd.DisplayMaterial(col(v))) for k, v in ZONE_RGB.items())
    mat_ground["ruin"] = rd.DisplayMaterial(col(RUIN_RGB))
    mat_bldg = dict((k, rd.DisplayMaterial(col(v))) for k, v in BLDG_RGB.items())
    mat_car = rd.DisplayMaterial(Color.FromArgb(40, 90, 170))

    scene = {"chunks": {}, "rebuilds": 0, "last_scale": None, "wire": {}}
    ui = {"timer_running": False, "cursor_hidden": False, "user32": None, "fps": 0.0}
    stats = {"frames": 0, "frame_ms": [], "frames_by_scale": {}, "time_by_scale": {}}

    def add_quad(mesh, x0, y0, x1, y1, z):
        i = mesh.Vertices.Count
        for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            mesh.Vertices.Add(P(x, y, z))
        mesh.Faces.AddFace(i, i + 1, i + 2, i + 3)

    def rebuild_chunk(chunk):
        ground = {}
        bldg = {}
        centre, storeys, trees = [], [], []
        c0, r0 = chunk[0] * world_p.CHUNK, chunk[1] * world_p.CHUNK
        for r in range(r0, min(r0 + world_p.CHUNK, game.city.h)):
            for c in range(c0, min(c0 + world_p.CHUNK, game.city.w)):
                kind = game.city.zone[r][c]
                ruin = game.city.ruin[r][c]
                x0, y0 = c * cell, r * cell
                g = 0.0 if kind == city_p.ROAD else 0.8
                key = "ruin" if ruin else kind
                mesh = ground.setdefault(key, Mesh())
                add_quad(mesh, x0 + g, y0 + g, x0 + cell - g, y0 + cell - g, 0.0)
                if kind == city_p.ROAD and not ruin:
                    mx, my = x0 + cell / 2.0, y0 + cell / 2.0
                    for nc, nr in ((c + 1, r), (c, r + 1)):
                        if game.city.inside(nc, nr) and game.city.zone[nr][nc] == city_p.ROAD:
                            centre.append(Line(P(mx, my, 0.05),
                                               P(nc * cell + cell / 2.0,
                                                 nr * cell + cell / 2.0, 0.05)))
                for _tid, box in game.world.tree_boxes(c, r):
                    tx, ty = (box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0
                    trees.append(Circle(Plane(P(tx, ty, 0.1), Vector3d.ZAxis), 3.2 * scale))
                box = game.world.building_box(c, r)
                if box is not None and kind in BLDG_RGB:
                    mesh = bldg.setdefault(kind, Mesh())
                    mesh.Append(Mesh.CreateFromBox(
                        BoundingBox(P(box[0], box[1], box[2]), P(box[3], box[4], box[5])),
                        1, 1, 1))
                    for f in range(1, game.city.floors(c, r)):
                        z = f * city_p.STOREY
                        pts = [P(box[0], box[1], z), P(box[3], box[1], z),
                               P(box[3], box[4], z), P(box[0], box[4], z)]
                        for i in range(4):
                            storeys.append(Line(pts[i], pts[(i + 1) % 4]))
        for mesh in list(ground.values()) + list(bldg.values()):
            mesh.Normals.ComputeNormals()
        scene["chunks"][chunk] = {"ground": ground, "bldg": bldg, "centre": centre,
                                  "storeys": storeys, "trees": trees}
        scene["rebuilds"] += 1

    def rebuild_dirty(first=False):
        # The first frame builds every chunk. Later frames build at most the cache budget.
        budget = 100000 if first else None
        for chunk in game.world.cache.take(budget):
            rebuild_chunk(chunk)

    def monster_wire(name):
        if name not in scene["wire"]:
            lines, eyes = species_p.creature_wire(name)
            b = species_p.wire_bounds(name)
            cx, cy = (b[0] + b[3]) / 2.0, (b[1] + b[4]) / 2.0
            segs = []
            for pl in lines:
                pts = [(x - cx, y - cy, z) for (x, y, z) in pl]
                for a, bb in zip(pts[:-1], pts[1:]):
                    segs.append(Line(Point3d(*a), Point3d(*bb)))
            eye_segs = []
            for (x, y, z) in eyes:
                x, y = x - cx, y - cy
                eye_segs.append(Line(Point3d(x - 0.08, y, z), Point3d(x + 0.08, y, z)))
                eye_segs.append(Line(Point3d(x, y, z - 0.08), Point3d(x, y, z + 0.08)))
            scene["wire"][name] = (segs, eye_segs)
        return scene["wire"][name]

    car_mesh = Mesh()
    for b in ((-2.2, -1.0, 0.2, 2.2, 1.0, 0.9), (-0.9, -0.85, 0.9, 0.7, 0.85, 1.45)):
        car_mesh.Append(Mesh.CreateFromBox(
            BoundingBox(Point3d(b[0], b[1], b[2]), Point3d(b[3], b[4], b[5])), 1, 1, 1))
    car_mesh.Normals.ComputeNormals()

    def draw_monster(d, m):
        ring = Circle(Plane(P(m.x, m.y, 0.1), Vector3d.ZAxis), (m.radius + 1.0) * scale)
        d.DrawCircle(ring, col(STATE_RGB.get(m.state, INK)), 2)
        segs, eye_segs = monster_wire(m.species)
        theta = m.yaw + math.pi / 2.0     # the wire front face looks along -Y locally
        xf = Transform.Multiply(
            Transform.Scale(Point3d.Origin, scale * species_p.MONSTER_SCALE),
            Transform.Multiply(Transform.Translation(Vector3d(m.x, m.y, 0.0)),
                               Transform.Rotation(theta, Vector3d.ZAxis, Point3d.Origin)))
        d.PushModelTransform(xf)
        d.DrawLines(segs, c_ink, 2)
        d.DrawLines(eye_segs, Color.FromArgb(200, 60, 50), 2)
        d.PopModelTransform()
        frac = max(0.0, min(1.0, m.hp / m.max_hp)) if m.max_hp else 0.0
        r = m.radius
        d.DrawLine(P(m.x - r, m.y - r - 1.0, m.height + 1.0),
                   P(m.x + r, m.y - r - 1.0, m.height + 1.0), c_ink2, 3)
        if frac > 0:
            d.DrawLine(P(m.x - r, m.y - r - 1.0, m.height + 1.0),
                       P(m.x - r + 2.0 * r * frac, m.y - r - 1.0, m.height + 1.0),
                       Color.FromArgb(60, 160, 80), 3)

    def draw_world(d):
        for chunk in scene["chunks"].values():
            for key, mesh in chunk["ground"].items():
                if mesh.Vertices.Count:
                    d.DrawMeshShaded(mesh, mat_ground[key])
            if chunk["centre"]:
                d.DrawLines(chunk["centre"], c_centre, 1)
            for circ in chunk["trees"]:
                d.DrawCircle(circ, c_tree, 2)
            for key, mesh in chunk["bldg"].items():
                if mesh.Vertices.Count:
                    d.DrawMeshShaded(mesh, mat_bldg[key])
                    d.DrawMeshWires(mesh, c_ink)
            if chunk["storeys"]:
                d.DrawLines(chunk["storeys"], c_storey, 1)
        w_m, h_m = game.city.w * cell, game.city.h * cell
        border = [Line(P(0, 0, 0.1), P(w_m, 0, 0.1)), Line(P(w_m, 0, 0.1), P(w_m, h_m, 0.1)),
                  Line(P(w_m, h_m, 0.1), P(0, h_m, 0.1)), Line(P(0, h_m, 0.1), P(0, 0, 0.1))]
        d.DrawLines(border, c_ink, 2)
        if game.scale == "plan":
            for dist, level in list(game.world.defense.items()):
                if level <= 0:
                    continue
                x0, y0 = dist[0] * 8 * cell, dist[1] * 8 * cell
                x1, y1 = x0 + 8 * cell, y0 + 8 * cell
                rect = [Line(P(x0, y0, 0.2), P(x1, y0, 0.2)), Line(P(x1, y0, 0.2), P(x1, y1, 0.2)),
                        Line(P(x1, y1, 0.2), P(x0, y1, 0.2)), Line(P(x0, y1, 0.2), P(x0, y0, 0.2))]
                d.DrawLines(rect, c_defense, 1 + level)
            if game.pick is not None:
                c, r = game.pick
                x0, y0, x1, y1 = c * cell, r * cell, (c + 1) * cell, (r + 1) * cell
                rect = [Line(P(x0, y0, 0.3), P(x1, y0, 0.3)), Line(P(x1, y0, 0.3), P(x1, y1, 0.3)),
                        Line(P(x1, y1, 0.3), P(x0, y1, 0.3)), Line(P(x0, y1, 0.3), P(x0, y0, 0.3))]
                d.DrawLines(rect, c_ink, 3)
        for m in game.monsters:
            draw_monster(d, m)
        member = game.follower_member()
        if member is not None and game.follower is not None and game.follower.x is not None \
                and game.scale != "plan":
            fx, fy = game.follower.x, game.follower.y
            ring = Circle(Plane(P(fx, fy, 0.1), Vector3d.ZAxis), 4.0 * scale)
            d.DrawCircle(ring, Color.FromArgb(60, 160, 80), 2)
            segs, eye_segs = monster_wire(member["species"])
            theta = game.walker.yaw + math.pi / 2.0
            xf = Transform.Multiply(
                Transform.Scale(Point3d.Origin, scale * species_p.MONSTER_SCALE * 0.8),
                Transform.Multiply(Transform.Translation(Vector3d(fx, fy, 0.0)),
                                   Transform.Rotation(theta, Vector3d.ZAxis, Point3d.Origin)))
            d.PushModelTransform(xf)
            d.DrawLines(segs, Color.FromArgb(40, 110, 60), 2)
            d.DrawLines(eye_segs, c_ink, 2)
            d.PopModelTransform()
        xf = Transform.Multiply(
            Transform.Scale(Point3d.Origin, scale),
            Transform.Multiply(Transform.Translation(Vector3d(game.car.x, game.car.y, 0.0)),
                               Transform.Rotation(game.car.heading, Vector3d.ZAxis,
                                                  Point3d.Origin)))
        d.PushModelTransform(xf)
        d.DrawMeshShaded(car_mesh, mat_car)
        d.DrawMeshWires(car_mesh, c_ink)
        d.PopModelTransform()
        for tr in game.walker.tracers:
            d.DrawLine(P(*tr[0]), P(*tr[1]), c_ink if tr[3] else c_ink2, 2 if tr[3] else 1)

    def text(d, s, x, y, size, color=None, center=False):
        d.Draw2dText(s, color or c_ink, Point2d(x, y), center, size, "Consolas")

    def draw_hud(d, view_w, view_h):
        boxes = hud_p.layout(view_w, view_h, game.scale)
        size = hud_p.text_size(view_w, view_h)
        line_h = int(size * hud_p.LINE_K) + 2

        def panel(name, lines):
            if name not in boxes:
                return
            x, y, w, h = boxes[name]
            d.Draw2dRectangle(Rectangle(x, y, w, h), c_paper, 1, c_paper)
            for i, line in enumerate(lines):
                if y + 4 + i * line_h + size > y + h:
                    break
                text(d, hud_p.fit_text(line, size, w - 16), x + 8, y + 4 + i * line_h,
                     size, c_ink2 if i == 0 else c_ink)

        met = game.metrics()
        panel("status", [TITLE,
                         "health %d   month %d" % (met["health"], met["months"]),
                         "budget %d   pop %d" % (met["budget"], met["population"])])
        panel("scale", [game.scale.upper() + " SCALE",
                        KEYS_BY_SCALE[game.scale],
                        "monsters %d   fps %d" % (met["monsters_active"], int(ui["fps"]))])
        party_lines = ["PARTY %d/%d" % (len(game.party), game_mod.PARTY_MAX)]
        for i, member in enumerate(game.party):
            mark = ">" if i == game.follower_index else " "
            party_lines.append("%s %s %s" % (mark, member["species"],
                                             species_p.TAG[member["material"]]))
        if not game.party:
            party_lines.append("party empty")
        panel("party", party_lines)
        note = game.note
        if game.pending_choice is not None:
            note = "E recruit   Q scrap.  " + note
        if game.paused:
            note = "PAUSED. Click the bar at the bottom of this view to play."
        chars = max(10, int((boxes["note"][2] - 16) / (size * hud_p.CHAR_W)))
        panel("note", ["NOTE"] + [line for line, _new in
                                  hud_p.wrap_lines([note], chars, 2)])
        if "pick" in boxes:
            if game.pick is not None:
                c, r = game.pick
                kind = game.city.zone[r][c]
                dist = game.city.district_of(c, r)
                line = "plot %s  %s  district bias %s  defense %d" % (
                    city_p.plot_name(c, r), city_p.LABEL[kind],
                    game.city.bias[dist].replace("_", " "), game.world.defense[dist])
                if game.city.ruin[r][c]:
                    line += "  RUIN"
            else:
                line = "Move the mouse over a block to pick it."
            panel("pick", ["PICK", line])
        if "speed" in boxes:
            panel("speed", ["speed %d km/h" % int(abs(game.car.speed) * 3.6)])
        if "crosshair" in boxes:
            x, y, w, h = boxes["crosshair"]
            cx, cy = x + w // 2, y + h // 2
            for (ax, ay, bx, by) in ((cx - 14, cy, cx - 5, cy), (cx + 5, cy, cx + 14, cy),
                                     (cx, cy - 14, cx, cy - 5), (cx, cy + 5, cx, cy + 14)):
                d.Draw2dLine(DrawingPoint(ax, ay), DrawingPoint(bx, by), c_ink, 1)
            ammo = "reloading" if game.walker.reload_timer > 0 else \
                "ammo %d / %d" % (game.walker.ammo, foot_p.MAG_SIZE)
            text(d, ammo, cx, cy + h // 2 - size, size, c_ink, True)
        if game.state == "over":
            lines = hud_p.end_screen_lines(met["months"], met["peak_population"],
                                           met["recruited"])
            bw = min(view_w - 16, 520)
            bh = (len(lines) + 1) * line_h + 16
            x, y = (view_w - bw) // 2, (view_h - bh) // 2
            d.Draw2dRectangle(Rectangle(x, y, bw, bh), c_ink, 1, c_paper)
            for i, line in enumerate(lines):
                text(d, line, view_w // 2, y + 8 + i * line_h, size + 2, c_ink, True)
            text(d, "Enter plays again. Esc exits.", view_w // 2,
                 y + 8 + len(lines) * line_h, size, c_ink2, True)

    class SetbackConduit(rd.DisplayConduit):
        def _is_game_view(self, e):
            try:
                return e.Viewport.Id == vp_id
            except Exception:
                return False

        def ObjectCulling(self, e):
            if self._is_game_view(e):
                e.CullObject = True     # hide the user's objects in the game view only

        def CalculateBoundingBox(self, e):
            if self._is_game_view(e):
                e.IncludeBoundingBox(BoundingBox(
                    P(-5, -5, -1), P(game.city.w * cell + 5, game.city.h * cell + 5,
                                     12 * city_p.STOREY)))

        def PostDrawObjects(self, e):
            if self._is_game_view(e):
                draw_world(e.Display)

        def DrawForeground(self, e):
            if self._is_game_view(e):
                rect = e.Viewport.Bounds
                draw_hud(e.Display, rect.Width, rect.Height)

    def place_camera():
        if game.scale != scene["last_scale"]:
            scene["last_scale"] = game.scale
            if game.scale == "plan":
                vp.ChangeToParallelProjection(True)
            else:
                vp.ChangeToPerspectiveProjection(True, view_p.LENS_PERSPECTIVE)
            vp.CameraUp = Vector3d.ZAxis
            if game.scale == "plan":
                vp.ZoomBoundingBox(BoundingBox(
                    P(-40, -40, 0), P(game.city.w * cell + 40, game.city.h * cell + 40, 30)))
        if game.scale == "plan":
            target, location = view_p.plan_camera(game.city.w, game.city.h)
        elif game.scale == "street":
            target, location = view_p.chase_camera(game.car.x, game.car.y, game.car.heading)
        else:
            target, location = view_p.eye_camera(game.walker.x, game.walker.y,
                                                 game.walker.yaw, game.walker.pitch)
        vp.SetCameraLocations(P(*target), P(*location))

    def frame(dt, inp):
        t0 = time.perf_counter()
        game.step(dt, inp)
        rebuild_dirty()
        place_camera()
        view.Redraw()
        stats["frames"] += 1
        stats["frame_ms"].append((time.perf_counter() - t0) * 1000.0)
        stats["frames_by_scale"][game.scale] = stats["frames_by_scale"].get(game.scale, 0) + 1
        stats["time_by_scale"][game.scale] = stats["time_by_scale"].get(game.scale, 0.0) + dt
        if dt > 0:
            ui["dt"] = ui["dt"] * 0.9 + dt * 0.1 if ui.get("dt") else dt
            ui["fps"] = 1.0 / ui["dt"]

    result = {"ok": True, "mode": "demo" if demo_seconds > 0 else "interactive"}
    saved_view = view_p.save_view(vp, Rhino.DocObjects.ViewportInfo(vp))
    saved_mode = vp.DisplayMode
    saved_flags = (vp.ConstructionGridVisible, vp.ConstructionAxesVisible,
                   vp.WorldAxesVisible)
    was_modified = doc.Modified
    objects_before = doc.Objects.Count
    conduit = None
    try:
        old = sc.sticky.pop(STICKY_KEY, None)
        if old is not None:
            try:
                old.Enabled = False     # a stale conduit from an earlier run
            except Exception:
                pass
        conduit = SetbackConduit()
        sc.sticky[STICKY_KEY] = conduit
        conduit.Enabled = True
        vp.ConstructionGridVisible = False
        vp.ConstructionAxesVisible = False
        vp.WorldAxesVisible = False
        shaded = rd.DisplayModeDescription.FindByName("Shaded")
        if shaded is not None:
            vp.DisplayMode = shaded
        rebuild_dirty(first=True)
        place_camera()
        view.Redraw()
        if demo_seconds > 0:
            _run_demo(game, game_mod, frame, view, demo_seconds, capture, result, Rhino)
        else:
            _run_interactive(game, frame, view, vp, scale, ui, result, Rhino, ctypes, wintypes,
                             view_p, hud_p)
    except Exception as ex:
        result["ok"] = False
        result.setdefault("error", "%s: %s" % (type(ex).__name__, ex))
    finally:
        if ui["cursor_hidden"] and ui["user32"] is not None:
            try:
                ui["user32"].ShowCursor(True)
            except Exception:
                pass
            ui["cursor_hidden"] = False
        if conduit is not None:
            try:
                conduit.Enabled = False
            except Exception as ex:
                result.setdefault("cleanup_errors", []).append(str(ex))
        sc.sticky.pop(STICKY_KEY, None)
        try:
            result["camera_restore_error"] = view_p.restore_view(vp, saved_view)
            vp.DisplayMode = saved_mode
            vp.ConstructionGridVisible, vp.ConstructionAxesVisible, \
                vp.WorldAxesVisible = saved_flags
            view.Redraw()
        except Exception as ex:
            result.setdefault("cleanup_errors", []).append(str(ex))
    fps_by_scale = {}
    for name in game_mod.SCALES:
        secs = stats["time_by_scale"].get(name, 0.0)
        fps_by_scale[name] = round(stats["frames_by_scale"].get(name, 0) / secs, 1) \
            if secs > 0 else None
    result.update(game.metrics())
    result.update({"frames": stats["frames"], "fps_by_scale": fps_by_scale,
                   "frame_ms_p95": _percentile(stats["frame_ms"], 0.95),
                   "chunk_rebuilds": scene["rebuilds"],
                   "doc_modified_before": was_modified, "doc_modified_after": doc.Modified,
                   "doc_objects_before": objects_before,
                   "doc_objects_after": doc.Objects.Count,
                   "conduit_enabled_after": bool(conduit.Enabled) if conduit else False,
                   "sticky_left": STICKY_KEY in sc.sticky,
                   "timer_running_after": bool(ui["timer_running"]),
                   "unit_scale": scale, "capture": result.get("capture")})
    print(RESULT_PREFIX + json.dumps(result))


def _run_demo(game, game_mod, frame, view, seconds, capture, result, Rhino):
    """Self-playing demo, no input read. Pumps Rhino messages between frames."""
    state = {"closed": False}

    def close():
        state["closed"] = True

    start = last = time.perf_counter()
    frames = 0
    while not state["closed"]:
        now = time.perf_counter()
        if now - start >= seconds:
            break
        dt = min(max(now - last, 0.0), 0.05)
        last = now
        tick = frame_guard(lambda: frame(dt, game_mod.autopilot(game)), result, close)
        tick()
        frames += 1
        Rhino.RhinoApp.Wait()
    elapsed = time.perf_counter() - start
    result["measured_fps"] = round(frames / elapsed, 1) if elapsed > 0 else None
    if capture and result.get("ok"):
        view.Redraw()
        bmp = view.CaptureToBitmap()
        if bmp is not None:
            bmp.Save(capture)
            result["capture"] = capture


def _run_interactive(game, frame, view, vp, unit_scale, ui, result, Rhino, ctypes, wintypes,
                     view_p, hud_p):
    """One modal Eto control bar along the bottom of the view. The bar holds focus; keys
    are polled with GetAsyncKeyState. When the bar is not in front, the game pauses."""
    import Eto.Drawing as ed
    import Eto.Forms as ef
    from Rhino.Geometry import Point2d

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    ui["user32"] = user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.ShowCursor.argtypes = [wintypes.BOOL]
    my_pid = ctypes.windll.kernel32.GetCurrentProcessId()
    main_hwnd = int(Rhino.RhinoApp.MainWindowHandle().ToInt64())

    def down(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def foreground():
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return hwnd if pid.value == my_pid else None

    def set_cursor_hidden(hide):
        if hide != ui["cursor_hidden"]:
            user32.ShowCursor(not hide)
            ui["cursor_hidden"] = hide

    rect = view.ScreenRectangle
    try:
        dpi = float(ef.Screen.PrimaryScreen.LogicalPixelSize) or 1.0
    except Exception:
        dpi = 1.0
    dlg = ef.Dialog()
    dlg.Title = TITLE
    dlg.WindowStyle = getattr(ef.WindowStyle, "None")
    dlg.Resizable = False
    dlg.Minimizable = False
    dlg.Maximizable = False
    dlg.ShowInTaskbar = False
    dlg.BackgroundColor = ed.Color.FromArgb(10, 10, 10)
    label = ef.Label()
    label.Text = "%s    %s" % (TITLE, BAR_BY_SCALE[game.scale])
    label.TextColor = ed.Color.FromArgb(244, 244, 241)
    label.VerticalAlignment = ef.VerticalAlignment.Center
    label.TextAlignment = ef.TextAlignment.Center
    dlg.Content = label
    dlg.ClientSize = ed.Size(max(320, int(rect.Width / dpi)), hud_p.BAR_H)
    dlg.Location = ed.Point(int(rect.Left / dpi), int(rect.Bottom / dpi) - hud_p.BAR_H)

    keys = {"esc": 0x1B, "enter": 0x0D, "tab": 0x09, "space": 0x20, "click": 0x01,
            "1": 0x31, "2": 0x32, "3": 0x33, "b": 0x42, "f": 0x46, "x": 0x58,
            "e": 0x45, "q": 0x51, "r": 0x52, "w": 0x57, "a": 0x41, "s": 0x53, "d": 0x44,
            "left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28}
    state = {"last": time.perf_counter(), "anchor": None, "was_active": False,
             "prev": {}, "closing": False, "label_scale": game.scale, "last_scale": None}
    sens = 0.0025
    turn_rate = 2.2
    timer = ef.UITimer()
    timer.Interval = 0.012

    def close_dialog():
        if state["closing"]:
            return
        state["closing"] = True
        timer.Stop()
        ui["timer_running"] = False
        set_cursor_hidden(False)
        dlg.Close()

    def pick_plot():
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        client = view_p.screen_to_client(
            (pt.x, pt.y), (rect.Left, rect.Top, rect.Width, rect.Height), dpi)
        if client is None:
            return None
        ray = vp.ClientToWorld(Point2d(client[0], client[1]))
        origin = (ray.From.X / unit_scale, ray.From.Y / unit_scale, ray.From.Z / unit_scale)
        direction = (ray.Direction.X, ray.Direction.Y, ray.Direction.Z)
        hit = view_p.ray_ground(origin, direction)
        if hit is None:
            return None
        return view_p.plot_at(hit[0], hit[1], game.city.w, game.city.h)

    def tick(sender, e):
        if state["closing"]:
            return
        now = time.perf_counter()
        dt = min(max(now - state["last"], 0.0), 0.05)
        state["last"] = now
        hwnd = foreground()
        active = hwnd is not None and int(hwnd) != main_hwnd
        if not active:
            game.paused = True
            set_cursor_hidden(False)
            state["was_active"] = False
            state["prev"] = {}
            view.Redraw()
            return
        game.paused = False
        if state["anchor"] is None:
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            state["anchor"] = ((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        is_down = dict((name, down(vk)) for name, vk in keys.items())
        edge = dict((name, is_down[name] and not state["prev"].get(name)) for name in keys)
        state["prev"] = is_down
        if edge["esc"]:
            game.request_exit()
            close_dialog()
            return
        inp = {}
        for name in ("1", "2", "3"):
            if edge[name]:
                inp["switch"] = ("plan", "street", "ground")[int(name) - 1]
        if edge["tab"]:
            inp["cycle_follower"] = True
        if edge["e"]:
            inp["choose"] = True
        if edge["q"]:
            inp["choose"] = False
        if edge["enter"]:
            if game.state == "over":
                inp["restart"] = True
            elif game.scale == "plan" and game.pick is not None:
                inp["decide"] = ("respond", game.pick)
        if game.scale == "plan":
            plot = pick_plot()
            if plot is not None:
                inp["pick"] = plot
            for key, kind in (("b", "bias"), ("f", "defense"), ("x", "repair")):
                if edge[key] and game.pick is not None:
                    inp["decide"] = (kind, game.pick)
        elif game.scale == "street":
            inp["throttle"] = (1.0 if is_down["w"] else 0.0) - (1.0 if is_down["s"] else 0.0)
            inp["steer"] = (1.0 if is_down["a"] else 0.0) - (1.0 if is_down["d"] else 0.0)
        else:
            inp["forward"] = (1.0 if is_down["w"] else 0.0) - (1.0 if is_down["s"] else 0.0)
            inp["strafe"] = (1.0 if is_down["d"] else 0.0) - (1.0 if is_down["a"] else 0.0)
            inp["fire"] = is_down["click"] or is_down["space"]
            inp["reload"] = is_down["r"]
            if state["was_active"] and state["last_scale"] == "ground" and state["anchor"]:
                pt = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                ax, ay = state["anchor"]
                inp["yaw"] = -(pt.x - ax) * sens
                inp["pitch"] = -(pt.y - ay) * sens
            if is_down["left"]:
                inp["yaw"] = inp.get("yaw", 0.0) + turn_rate * dt
            if is_down["right"]:
                inp["yaw"] = inp.get("yaw", 0.0) - turn_rate * dt
            if is_down["up"]:
                inp["pitch"] = inp.get("pitch", 0.0) + turn_rate * 0.6 * dt
            if is_down["down"]:
                inp["pitch"] = inp.get("pitch", 0.0) - turn_rate * 0.6 * dt
        set_cursor_hidden(game.scale == "ground")
        if game.scale == "ground" and state["anchor"]:
            user32.SetCursorPos(state["anchor"][0], state["anchor"][1])
        state["was_active"] = True
        state["last_scale"] = game.scale
        frame(dt, inp)
        if game.scale != state["label_scale"]:
            state["label_scale"] = game.scale
            label.Text = "%s    %s" % (TITLE, BAR_BY_SCALE[game.scale])
        if game.state == "exit":
            close_dialog()

    timer.Elapsed += frame_guard(tick, result, close_dialog)

    def on_shown(sender, e):
        state["last"] = time.perf_counter()
        ui["timer_running"] = True
        timer.Start()

    dlg.Shown += on_shown
    try:
        dlg.ShowModal(Rhino.UI.RhinoEtoApp.MainWindow)
    finally:
        timer.Stop()
        ui["timer_running"] = False
        set_cursor_hidden(False)


if __name__ == "__main__":
    try:
        import Rhino  # noqa: F401
        _in_rhino = True
    except ImportError:
        _in_rhino = False
    if _in_rhino:
        _rhino_main()
    else:
        _headless_main()
