#! python3
# -*- coding: utf-8 -*-
"""Plot Twist: a small zoning game that runs inside the Rhino 8 viewport.

Part of the archi-magic mod am-rhino-city. Original game: you are the planner of an empty
16 x 16 plot site with one existing street on its south edge. Lay out streets, zone plots for
housing, shops, civic buildings and parks, and watch buildings grow inside their setbacks
month by month. Density (floors, and so FAR) rises with street access, civic and park reach,
and demand. Reach the goal before the budget runs dry or the deadline passes.

How it runs
  - Run this file in Rhino 8 (ScriptEditor > Run, or _-RunPythonScript with the file path).
  - The game draws through display pipeline events (a "display conduit"). It adds no objects,
    deletes nothing and never saves. It hides your objects in the game view only while it runs.
  - Clicks are read with a Rhino point pick (GetPoint), which picks a location and never
    selects or changes your objects. The options on the command line pick the tool.
  - Esc ends the game. The camera, projection, display mode, grid and axes of the view come
    back as they were.

Optional inputs: put a line `INPUTS = {...}` before this script (for example from rhino-mcp
run_python). With "demo_seconds" the planner plays itself and prints one AM_RESULT line.
  demo_seconds    run the self-playing demo for this many seconds (default: off = interactive)
  month_seconds   demo time per game month (default 0.05)
  capture         path of a .png to write at the end of the demo (optional)

The pure game logic at the top has no Rhino imports, so tests load this file with plain Python
(tests/test_plot_twist.py). The Rhino part runs only inside Rhino.

No code, names, rules text, look, sounds or art come from any commercial city-building game.
"""
import json
import math
import time

INPUTS = globals().get("INPUTS") or {}
RESULT_PREFIX = "AM_RESULT "
TITLE = "PLOT TWIST"

# ---------------------------------------------------------------------------------------------
# Site and zoning code (meters). The Rhino layer scales everything to the document unit.
# ---------------------------------------------------------------------------------------------
W = 16                  # plots east-west
H = 16                  # plots north-south; row 0 is the south edge
CELL = 30.0             # a plot is 30 x 30 m
STOREY = 3.5            # floor-to-floor height

EMPTY = "."
ROAD = "#"
RES = "R"
COM = "C"
CIV = "V"
GRN = "G"

# (option name, zone) in the order of the command-line Tool list
TOOLS = [("Street", ROAD), ("Housing", RES), ("Shops", COM), ("Civic", CIV), ("Park", GRN),
         ("Clear", EMPTY)]
LABEL = {EMPTY: "vacant plot", ROAD: "street", RES: "housing", COM: "shops + offices",
         CIV: "civic (school, library, clinic)", GRN: "park"}
COST = {ROAD: 10, RES: 20, COM: 30, CIV: 150, GRN: 25, EMPTY: 5}   # one-off, per plot
UPKEEP = {ROAD: 1.0, CIV: 12.0, GRN: 2.0}                           # per plot per month
SETBACK = {RES: 5.0, COM: 3.0, CIV: 6.0}                            # on every side of the plot
FLOORS = {RES: (0, 1, 2, 4, 6), COM: (0, 1, 3, 6, 10)}              # floors per density level
CIVIC_FLOORS = 2
MAX_LEVEL = 4
M2_PER_RESIDENT = 40.0
M2_PER_JOB = 30.0
CIVIC_REACH = 4         # plots (walking distance along the grid)
PARK_REACH = 3
SHOP_REACH = 3          # shops grow faster with housing this close
GROW_PER_TICK = 6       # building permits per month
TAX_RESIDENT = 0.2      # per resident per month
TAX_JOB = 0.15          # per job per month
START_BUDGET = 1500
GOAL_POP = 2000
GOAL_HAPPY = 70
MAX_MONTHS = 240
DEBT_LIMIT = -500


def footprint(kind):
    """Building footprint in m2 after the setback on all four sides."""
    side = CELL - 2.0 * SETBACK[kind]
    return side * side


def plot_name(c, r):
    """Grid-line style name: column letter A.. and row number 1.. (row 1 is south)."""
    return "%s-%d" % ("ABCDEFGHIJKLMNOP"[c], r + 1)


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class City(object):
    def __init__(self):
        self.reset()

    def reset(self):
        self.zone = [[EMPTY] * W for _ in range(H)]     # zone[r][c]
        self.level = [[0] * W for _ in range(H)]
        for c in range(W):
            self.zone[0][c] = ROAD                       # the existing street, south edge
        self.locked = set((c, 0) for c in range(W))
        self.budget = float(START_BUDGET)
        self.month = 0
        self.state = "play"                              # play | won | lost
        self.reason = ""
        self.last_income = 0.0
        self.last_upkeep = 0.0
        self.happy = 0
        self.rev = 0                                     # bumps on every change (redraw cache)

    # ---- queries -----------------------------------------------------------------------------
    @staticmethod
    def inside(c, r):
        return 0 <= c < W and 0 <= r < H

    def cells(self, kind):
        return [(c, r) for r in range(H) for c in range(W) if self.zone[r][c] == kind]

    def road_network(self):
        """Street plots connected to a street on the site edge (the city's way out)."""
        stack = [(c, r) for (c, r) in self.cells(ROAD) if c in (0, W - 1) or r in (0, H - 1)]
        net = set(stack)
        while stack:
            c, r = stack.pop()
            for nc, nr in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
                if self.inside(nc, nr) and (nc, nr) not in net and self.zone[nr][nc] == ROAD:
                    net.add((nc, nr))
                    stack.append((nc, nr))
        return net

    @staticmethod
    def access(c, r, net):
        return any(n in net for n in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)))

    def floors(self, c, r):
        k = self.zone[r][c]
        if k in FLOORS:
            return FLOORS[k][self.level[r][c]]
        return CIVIC_FLOORS if k == CIV else 0

    def gfa(self, c, r):
        """Gross floor area of the building on a plot, m2."""
        k = self.zone[r][c]
        if k not in SETBACK:
            return 0.0
        return footprint(k) * self.floors(c, r)

    def far(self, c, r):
        return self.gfa(c, r) / (CELL * CELL)

    def population(self):
        return int(sum(self.gfa(c, r) for (c, r) in self.cells(RES)) / M2_PER_RESIDENT)

    def jobs(self):
        return int(sum(self.gfa(c, r) for (c, r) in self.cells(COM)) / M2_PER_JOB)

    def site_far(self):
        total = sum(self.gfa(c, r) for r in range(H) for c in range(W))
        return total / (W * H * CELL * CELL)

    def demand(self):
        """(housing, shops) demand. Positive means the market wants more of it."""
        pop, jobs = self.population(), self.jobs()
        return jobs * 2 + 200 - pop, pop * 0.6 + 60 - jobs

    def analyze(self):
        """Per zoned plot: access, civic reach, park reach and the density it wants (target)."""
        net = self.road_network()
        civic = [p for p in self.cells(CIV) if self.access(p[0], p[1], net)]
        parks = self.cells(GRN)
        homes = [p for p in self.cells(RES) if self.level[p[1]][p[0]] >= 1]
        d_res, d_com = self.demand()
        info = {}
        for kind in (RES, COM):
            for p in self.cells(kind):
                acc = self.access(p[0], p[1], net)
                sc = any(manhattan(p, q) <= CIVIC_REACH for q in civic)
                sp = any(manhattan(p, q) <= PARK_REACH for q in parks)
                if not acc:
                    target = 0
                elif kind == RES:
                    target = 1 + int(sc) + int(sp) + int(d_res > 0)
                else:
                    near_homes = any(manhattan(p, q) <= SHOP_REACH for q in homes)
                    target = 1 + int(sc) + int(d_com > 0) + int(near_homes)
                info[p] = {"access": acc, "civic": sc, "park": sp,
                           "target": min(target, MAX_LEVEL)}
        return net, info

    def happiness(self, info=None):
        """Residents' share of civic and park reach, 0-100, weighted by residents."""
        if info is None:
            info = self.analyze()[1]
        total = score = 0.0
        for p in self.cells(RES):
            people = self.gfa(p[0], p[1]) / M2_PER_RESIDENT
            if people <= 0:
                continue
            i = info[p]
            s = 100 if (i["civic"] and i["park"]) else (60 if (i["civic"] or i["park"]) else 25)
            total += people
            score += people * s
        return int(round(score / total)) if total else 0

    def upkeep(self):
        return sum(UPKEEP.get(self.zone[r][c], 0.0) for r in range(H) for c in range(W))

    def metrics(self):
        d_res, d_com = self.demand()
        return {"month": self.month, "budget": round(self.budget, 1),
                "income": round(self.last_income, 1), "upkeep": round(self.last_upkeep, 1),
                "population": self.population(), "jobs": self.jobs(), "happiness": self.happy,
                "site_far": round(self.site_far(), 3), "demand_housing": round(d_res),
                "demand_shops": round(d_com), "state": self.state, "reason": self.reason}

    # ---- actions -----------------------------------------------------------------------------
    def paint(self, c, r, kind):
        """Zone one plot (or build a street, or clear it). Returns (ok, message)."""
        if self.state != "play":
            return False, "the round is over: Restart or Esc"
        if not self.inside(c, r):
            return False, "outside the site"
        if (c, r) in self.locked:
            return False, "the existing street stays"
        if self.zone[r][c] == kind:
            return False, "%s is already %s" % (plot_name(c, r), LABEL[kind])
        cost = COST[kind]
        if self.budget < cost:
            return False, "over budget: %s costs %d" % (LABEL[kind], cost)
        self.budget -= cost
        self.zone[r][c] = kind
        self.level[r][c] = 0
        self.happy = self.happiness()
        self.rev += 1
        return True, "%s: %s (-%d)" % (plot_name(c, r), LABEL[kind], cost)

    def paint_rect(self, a, b, kind):
        """Paint every plot in the rectangle a-b. Stops when the money runs out."""
        done = 0
        msg = "nothing to change"
        for r in range(min(a[1], b[1]), max(a[1], b[1]) + 1):
            for c in range(min(a[0], b[0]), max(a[0], b[0]) + 1):
                ok, m = self.paint(c, r, kind)
                if ok:
                    done += 1
                elif m.startswith("over budget"):
                    return done, m
        if done:
            msg = "%d plots: %s" % (done, LABEL[kind])
        return done, msg

    def tick(self):
        """One month: permits (growth and decline), then taxes and upkeep, then the goal."""
        if self.state != "play":
            return
        self.month += 1
        net, info = self.analyze()
        lvl = self.level
        grow = [(i["target"] - lvl[p[1]][p[0]], p) for p, i in info.items()
                if i["target"] > lvl[p[1]][p[0]]]
        shrink = [(lvl[p[1]][p[0]] - i["target"], p) for p, i in info.items()
                  if i["target"] < lvl[p[1]][p[0]]]
        for _, (c, r) in sorted(grow, key=lambda g: (-g[0], g[1][1], g[1][0]))[:GROW_PER_TICK]:
            lvl[r][c] += 1
        for _, (c, r) in sorted(shrink, key=lambda g: (-g[0], g[1][1], g[1][0]))[:GROW_PER_TICK]:
            lvl[r][c] -= 1
        pop, jobs = self.population(), self.jobs()
        self.last_income = pop * TAX_RESIDENT + jobs * TAX_JOB
        self.last_upkeep = self.upkeep()
        self.budget += self.last_income - self.last_upkeep
        self.happy = self.happiness(info)
        if pop >= GOAL_POP and self.happy >= GOAL_HAPPY and self.budget >= 0:
            self.state, self.reason = "won", "goal met in month %d" % self.month
        elif self.budget < DEBT_LIMIT:
            self.state, self.reason = "lost", "debt passed %d" % DEBT_LIMIT
        elif self.month >= MAX_MONTHS:
            self.state, self.reason = "lost", "month %d deadline" % MAX_MONTHS
        self.rev += 1


# ---------------------------------------------------------------------------------------------
# Self-playing planner, used by the demo and the tests
# ---------------------------------------------------------------------------------------------
# One band is two zoned rows between streets. Bands sit on street rows 3, 6, 9 and 12; the
# existing street on row 0 serves the first band. Upper row first, then lower row.
BAND_UPPER = "RRRRRRRCCRRRRRRR"
BAND_LOWER = "RRGRVRRRRRRVRGRR"


def city_plan():
    """Ordered list of (zone, c, r): each band's street, then civic, park, shops, housing."""
    order = {ROAD: 0, CIV: 1, GRN: 2, COM: 3, RES: 4}
    plan = []
    for band in range(4):
        street = 3 * band + 3
        lower, upper = street - 2, street - 1
        acts = [(ROAD, c, street) for c in range(W)]
        acts += [(BAND_LOWER[c], c, lower) for c in range(W)]
        acts += [(BAND_UPPER[c], c, upper) for c in range(W)]
        acts.sort(key=lambda a: (order[a[0]], abs(a[1] - 7.5)))
        plan += acts
    return plan


class Autopilot(object):
    def __init__(self, reserve=20):
        self.plan = city_plan()
        self.i = 0
        self.reserve = reserve

    def step(self, city):
        """Carry out the plan in order while the budget allows. Returns plots painted."""
        done = 0
        while self.i < len(self.plan):
            kind, c, r = self.plan[self.i]
            if city.zone[r][c] == kind:
                self.i += 1
                continue
            if city.budget < COST[kind] + self.reserve:
                break
            city.paint(c, r, kind)
            self.i += 1
            done += 1
        return done


# ---------------------------------------------------------------------------------------------
# Rhino part. Everything below runs only inside Rhino 8.
# ---------------------------------------------------------------------------------------------
ZONE_RGB = {EMPTY: (236, 234, 226), ROAD: (74, 74, 72), RES: (247, 222, 128),
            COM: (228, 120, 108), CIV: (118, 154, 212), GRN: (146, 192, 124)}
BLDG_RGB = {RES: (250, 244, 222), COM: (244, 222, 216), CIV: (222, 230, 244)}
INK = (24, 24, 22)
INK_2 = (96, 96, 92)
PAPER = (248, 247, 242)


# ---- save and restore the camera (pure Python: the viewport is passed in) -------------------
def save_view(vp, info):
    """Remember the camera before the game takes over the view. `info` is
    Rhino.DocObjects.ViewportInfo(vp). The target is kept as a separate value, because
    the ViewportInfo restore alone does not bring the target back."""
    return {"info": info, "target": vp.CameraTarget, "location": vp.CameraLocation,
            "direction": vp.CameraDirection, "up": vp.CameraUp}


def _gap(a, b):
    return math.sqrt((a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2)


def _turn(a, b):
    """Angle in radians between two vectors (0 when one of them has no length)."""
    la = math.sqrt(a.X * a.X + a.Y * a.Y + a.Z * a.Z)
    lb = math.sqrt(b.X * b.X + b.Y * b.Y + b.Z * b.Z)
    if la == 0 or lb == 0:
        return 0.0
    c = (a.X * b.X + a.Y * b.Y + a.Z * b.Z) / (la * lb)
    return math.acos(max(-1.0, min(1.0, c)))


def restore_view(vp, saved, tol=1e-6):
    """Put the camera back as save_view found it, then read it back.
    Returns the remaining errors: target and location in model units, direction and up in
    radians. All are 0 when the restore is exact."""
    # updateTargetLocation must be False. With True, Rhino puts a new target on the line of
    # sight: the picture stays the same, but the orbit pivot moves (seen after a game run).
    vp.SetViewProjection(saved["info"], False)
    if _gap(vp.CameraTarget, saved["target"]) > tol:
        vp.SetCameraTarget(saved["target"], False)
    if _turn(vp.CameraDirection, saved["direction"]) > tol:
        vp.SetCameraDirection(saved["direction"], False)
    if _turn(vp.CameraUp, saved["up"]) > tol:
        vp.CameraUp = saved["up"]
    return {"target": _gap(vp.CameraTarget, saved["target"]),
            "location": _gap(vp.CameraLocation, saved["location"]),
            "direction": _turn(vp.CameraDirection, saved["direction"]),
            "up": _turn(vp.CameraUp, saved["up"])}


def _rhino_main():
    import Rhino
    import Rhino.Display as rd
    from Rhino.Geometry import Point3d, Point2d, Line, BoundingBox, Mesh, Plane, Circle
    from System.Drawing import Color, Rectangle

    doc = globals().get("__rhino_doc__") or Rhino.RhinoDoc.ActiveDoc
    view = doc.Views.ActiveView if doc else None
    if view is None:
        print(RESULT_PREFIX + json.dumps({"ok": False, "error": "no active view"}))
        return
    vp = view.ActiveViewport
    vp_id = vp.Id
    scale = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, doc.ModelUnitSystem)
    demo_seconds = float(INPUTS.get("demo_seconds") or 0)
    city = City()
    ui = {"tool": 1, "clock": True, "fast": False, "area": False, "anchor": None,
          "hover": None, "note": "pick a tool on the command line, then click plots"}

    def P(x, y, z):
        return Point3d(x * scale, y * scale, z * scale)

    def col(rgb):
        return Color.FromArgb(rgb[0], rgb[1], rgb[2])

    def add_quad(mesh, x0, y0, x1, y1, z):
        i = mesh.Vertices.Count
        for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            mesh.Vertices.Add(P(x, y, z))
        mesh.Faces.AddFace(i, i + 1, i + 2, i + 3)

    # ---- geometry cache, rebuilt when the city changes -------------------------------------
    cache = {"rev": -1}

    def rebuild():
        ground = dict((k, Mesh()) for k in ZONE_RGB)
        bldg = dict((k, Mesh()) for k in BLDG_RGB)
        storeys, trees, centre = [], [], []
        for r in range(H):
            for c in range(W):
                k = city.zone[r][c]
                x0, y0 = c * CELL, r * CELL
                g = 0.0 if k == ROAD else 0.8
                add_quad(ground[k], x0 + g, y0 + g, x0 + CELL - g, y0 + CELL - g, 0.0)
                if k == ROAD:
                    mx, my = x0 + CELL / 2, y0 + CELL / 2
                    for nc, nr in ((c + 1, r), (c, r + 1)):
                        if City.inside(nc, nr) and city.zone[nr][nc] == ROAD:
                            centre.append(Line(P(mx, my, 0.05),
                                               P(nc * CELL + CELL / 2, nr * CELL + CELL / 2, 0.05)))
                elif k == GRN:
                    for (tx, ty) in ((8, 8), (22, 9), (10, 21), (21, 22), (15, 15)):
                        trees.append(Circle(Plane(P(x0 + tx, y0 + ty, 0.1),
                                                  Rhino.Geometry.Vector3d.ZAxis), 3.2 * scale))
                fl = city.floors(c, r)
                if k in SETBACK and fl > 0:
                    s = SETBACK[k]
                    bx0, by0, bx1, by1 = x0 + s, y0 + s, x0 + CELL - s, y0 + CELL - s
                    bb = BoundingBox(P(bx0, by0, 0.0), P(bx1, by1, fl * STOREY))
                    bldg[k].Append(Mesh.CreateFromBox(bb, 1, 1, 1))
                    for f in range(1, fl):
                        z = f * STOREY
                        pts = [P(bx0, by0, z), P(bx1, by0, z), P(bx1, by1, z), P(bx0, by1, z)]
                        for i in range(4):
                            storeys.append(Line(pts[i], pts[(i + 1) % 4]))
        for m in list(ground.values()) + list(bldg.values()):
            m.Normals.ComputeNormals()
        cache.update({"rev": city.rev, "ground": ground, "bldg": bldg, "storeys": storeys,
                      "trees": trees, "centre": centre})

    site_box = BoundingBox(P(-5, -5, -1), P(W * CELL + 5, H * CELL + 5, 12 * STOREY))
    mat_ground = dict((k, rd.DisplayMaterial(col(v))) for k, v in ZONE_RGB.items())
    mat_bldg = dict((k, rd.DisplayMaterial(col(v))) for k, v in BLDG_RGB.items())
    c_ink, c_ink2, c_paper = col(INK), col(INK_2), col(PAPER)
    c_storey = Color.FromArgb(150, 150, 144)
    c_tree = Color.FromArgb(60, 110, 60)
    c_centre = Color.FromArgb(220, 216, 196)
    c_hover = Color.FromArgb(20, 20, 20)
    border = [Line(P(0, 0, 0.1), P(W * CELL, 0, 0.1)), Line(P(W * CELL, 0, 0.1), P(W * CELL, H * CELL, 0.1)),
              Line(P(W * CELL, H * CELL, 0.1), P(0, H * CELL, 0.1)), Line(P(0, H * CELL, 0.1), P(0, 0, 0.1))]

    def cell_rect_lines(a, b):
        x0, x1 = min(a[0], b[0]) * CELL, (max(a[0], b[0]) + 1) * CELL
        y0, y1 = min(a[1], b[1]) * CELL, (max(a[1], b[1]) + 1) * CELL
        z = 0.3
        return [Line(P(x0, y0, z), P(x1, y0, z)), Line(P(x1, y0, z), P(x1, y1, z)),
                Line(P(x1, y1, z), P(x0, y1, z)), Line(P(x0, y1, z), P(x0, y0, z))]

    # ---- display pipeline handlers ----------------------------------------------------------
    def is_game_view(e):
        try:
            return e.Viewport.Id == vp_id
        except Exception:
            return False

    def on_cull(sender, e):
        if is_game_view(e):
            e.CullObject = True

    def on_bbox(sender, e):
        if is_game_view(e):
            e.IncludeBoundingBox(site_box)

    def on_post_draw(sender, e):
        if not is_game_view(e):
            return
        if cache["rev"] != city.rev:
            rebuild()
        d = e.Display
        for k, m in cache["ground"].items():
            if m.Vertices.Count:
                d.DrawMeshShaded(m, mat_ground[k])
        d.DrawLines(cache["centre"], c_centre, 1)
        for circ in cache["trees"]:
            d.DrawCircle(circ, c_tree, 2)
        for k, m in cache["bldg"].items():
            if m.Vertices.Count:
                d.DrawMeshShaded(m, mat_bldg[k])
                d.DrawMeshWires(m, c_ink)
        d.DrawLines(cache["storeys"], c_storey, 1)
        d.DrawLines(border, c_ink, 2)
        h = ui["hover"]
        if h is not None:
            a = ui["anchor"] if (ui["area"] and ui["anchor"]) else h
            d.DrawLines(cell_rect_lines(a, h), c_hover, 3)

    def text(d, s, x, y, size=13, color=None, center=False):
        d.Draw2dText(s, color or c_ink, Point2d(x, y), center, size, "Consolas")

    def on_foreground(sender, e):
        if not is_game_view(e):
            return
        d = e.Display
        rect = e.Viewport.Bounds
        w, h = rect.Width, rect.Height
        m = city.metrics()
        d.Draw2dRectangle(Rectangle(12, 12, 330, 132), c_paper, 1, c_paper)
        text(d, TITLE + "  -  a zoning game", 22, 18, 11, c_ink2)
        text(d, "month %d   (year %d)" % (m["month"], m["month"] // 12 + 1), 22, 36, 14)
        flow = m["income"] - m["upkeep"]
        text(d, "budget %7.0f   %+.0f / month" % (m["budget"], flow), 22, 56, 14)
        text(d, "residents %5d   jobs %5d" % (m["population"], m["jobs"]), 22, 76, 14)
        text(d, "happiness %3d%%   site FAR %.2f" % (m["happiness"], m["site_far"]), 22, 96, 14)
        text(d, "goal %d residents, %d%% happy, no debt, by month %d"
             % (GOAL_POP, GOAL_HAPPY, MAX_MONTHS), 22, 118, 11, c_ink2)
        name, kind = TOOLS[ui["tool"]]
        d.Draw2dRectangle(Rectangle(w - 262, 12, 250, 56), c_paper, 1, c_paper)
        text(d, "tool  %s  (%d)%s" % (name, COST[kind], "  area" if ui["area"] else ""),
             w - 252, 18, 13)
        clock = "paused" if not ui["clock"] else ("running fast" if ui["fast"] else "running")
        text(d, "clock %s" % clock, w - 252, 40, 13, c_ink2)
        lines = []
        hv = ui["hover"]
        if hv is not None:
            c, r = hv
            k = city.zone[r][c]
            s = "plot %s  %s" % (plot_name(c, r), LABEL[k])
            if k in SETBACK:
                s += "  %d floors  FAR %.2f" % (city.floors(c, r), city.far(c, r))
            lines.append(s)
            if k in (RES, COM):
                i = city.analyze()[1].get((c, r), {})
                lines.append("street %s   civic %s   park %s   wants level %d of %d" % (
                    "yes" if i.get("access") else "NO", "yes" if i.get("civic") else "no",
                    "yes" if i.get("park") else "no", i.get("target", 0), MAX_LEVEL))
        lines.append(ui["note"])
        bh = 14 + 20 * len(lines)
        d.Draw2dRectangle(Rectangle(12, h - bh - 12, 560, bh), c_paper, 1, c_paper)
        for n, s in enumerate(lines):
            text(d, s, 22, h - bh - 6 + 20 * n, 13, c_ink if n < len(lines) - 1 else c_ink2)
        msg = None
        if city.state == "won":
            msg = ("CERTIFICATE OF OCCUPANCY", "%d residents, %d%% happy, %s"
                   % (m["population"], m["happiness"], city.reason))
        elif city.state == "lost":
            msg = ("PERMIT EXPIRED", city.reason)
        if msg:
            cx, cy = w // 2, h // 2
            d.Draw2dRectangle(Rectangle(cx - 250, cy - 60, 500, 100), c_ink, 1, c_paper)
            text(d, msg[0], cx, cy - 44, 22, c_ink, True)
            text(d, msg[1], cx, cy - 14, 13, c_ink2, True)
            text(d, "Restart on the command line, or Esc to exit", cx, cy + 10, 12, c_ink2, True)

    def place_camera():
        vp.ChangeToParallelProjection(True)
        ctr = P(W * CELL / 2.0, H * CELL / 2.0, 0.0)
        cam = P(W * CELL / 2.0 - 300.0, H * CELL / 2.0 - 520.0, 420.0)
        vp.SetCameraLocations(ctr, cam)
        vp.CameraUp = Rhino.Geometry.Vector3d.ZAxis
        vp.ZoomBoundingBox(BoundingBox(P(-40, -40, 0), P(W * CELL + 40, H * CELL + 40, 30)))

    # ---- save the view state, then take over the view --------------------------------------
    saved_view = save_view(vp, Rhino.DocObjects.ViewportInfo(vp))
    saved_mode = vp.DisplayMode
    saved_flags = (vp.ConstructionGridVisible, vp.ConstructionAxesVisible, vp.WorldAxesVisible)
    was_modified = doc.Modified
    objects_before = doc.Objects.Count
    # Subscribe and unsubscribe on the class attribute itself (the form the sibling mod
    # am-rhino-fps verified in Rhino 8); a stored event binding in a variable is not used.
    attached = []
    result = {"ok": True, "mode": "demo" if demo_seconds > 0 else "interactive"}
    try:
        rd.DisplayPipeline.ObjectCulling += on_cull
        attached.append(0)
        rd.DisplayPipeline.CalculateBoundingBox += on_bbox
        attached.append(1)
        rd.DisplayPipeline.PostDrawObjects += on_post_draw
        attached.append(2)
        rd.DisplayPipeline.DrawForeground += on_foreground
        attached.append(3)
        vp.ConstructionGridVisible = False
        vp.ConstructionAxesVisible = False
        vp.WorldAxesVisible = False
        shaded = rd.DisplayModeDescription.FindByName("Shaded")
        if shaded is not None:
            vp.DisplayMode = shaded
        place_camera()
        view.Redraw()
        if demo_seconds > 0:
            _run_demo(city, ui, view, demo_seconds, result)
        else:
            _run_interactive(city, ui, view, scale)
    except Exception as ex:
        result["ok"] = False
        result["error"] = "%s: %s" % (type(ex).__name__, ex)
    finally:
        for i in attached:
            try:
                if i == 0:
                    rd.DisplayPipeline.ObjectCulling -= on_cull
                elif i == 1:
                    rd.DisplayPipeline.CalculateBoundingBox -= on_bbox
                elif i == 2:
                    rd.DisplayPipeline.PostDrawObjects -= on_post_draw
                else:
                    rd.DisplayPipeline.DrawForeground -= on_foreground
            except Exception as ex:
                result.setdefault("cleanup_errors", []).append(str(ex))
        try:
            result["camera_restore_error"] = restore_view(vp, saved_view)
            vp.DisplayMode = saved_mode
            vp.ConstructionGridVisible, vp.ConstructionAxesVisible, vp.WorldAxesVisible = saved_flags
            view.Redraw()
        except Exception as ex:
            result.setdefault("cleanup_errors", []).append(str(ex))
    result.update(city.metrics())
    result.update({"doc_modified_before": was_modified, "doc_modified_after": doc.Modified,
                   "doc_objects_before": objects_before, "doc_objects_after": doc.Objects.Count,
                   "unit_scale": scale})
    print(RESULT_PREFIX + json.dumps(result))


def _run_demo(city, ui, view, seconds, result):
    """Self-playing planner, no input read. Pumps Rhino messages between frames."""
    import Rhino
    pilot = Autopilot()
    month_s = float(INPUTS.get("month_seconds") or 0.05)
    capture = INPUTS.get("capture")
    ui["clock"] = True
    ui["note"] = "self-playing demo"
    frames = 0
    acc = 0.0
    start = last = time.perf_counter()
    while True:
        now = time.perf_counter()
        if now - start >= seconds:
            break
        acc += now - last
        last = now
        n = 0
        while acc >= month_s and n < 3 and city.state == "play":
            pilot.step(city)
            city.tick()
            acc -= month_s
            n += 1
        if city.state != "play":
            acc = 0.0
        hv = (int(now * 2) % W, (int(now * 2) // W) % 12 + 1)
        ui["hover"] = hv
        view.Redraw()
        frames += 1
        Rhino.RhinoApp.Wait()
    elapsed = time.perf_counter() - start
    result["frames"] = frames
    result["measured_fps"] = round(frames / elapsed, 1) if elapsed > 0 else None
    result["plan_done"] = "%d / %d" % (pilot.i, len(pilot.plan))
    if capture:
        ui["hover"] = None
        view.Redraw()
        bmp = view.CaptureToBitmap()
        if bmp is not None:
            bmp.Save(capture)
            result["capture"] = capture


def _run_interactive(city, ui, view, scale):
    """Command-line options pick the tool; a point pick on the ground picks the plot."""
    import Rhino
    import Rhino.Input as ri
    import Rhino.Input.Custom as ric
    import Eto.Forms as ef
    from Rhino.Geometry import Plane

    def to_cell(pt):
        c = int(pt.X / scale // CELL)
        r = int(pt.Y / scale // CELL)
        return (c, r) if City.inside(c, r) else None

    timer = ef.UITimer()
    timer.Interval = 1.2

    def on_timer(sender, e):
        if ui["clock"] and city.state == "play":
            city.tick()
            view.Redraw()

    def on_dynamic(sender, e):
        ui["hover"] = to_cell(e.CurrentPoint)

    timer.Elapsed += on_timer
    timer.Start()
    try:
        while True:
            gp = ric.GetPoint()
            name, kind = TOOLS[ui["tool"]]
            if ui["area"] and ui["anchor"]:
                prompt = "%s: click the opposite corner of the area" % name
            else:
                prompt = "%s: click a plot (Esc exits, Enter pauses or runs the clock)" % name
            gp.SetCommandPrompt(prompt)
            gp.Constrain(Plane.WorldXY, False)
            gp.PermitObjectSnap(False)          # your objects are hidden here: never snap to them
            gp.AcceptNothing(True)
            i_tool = gp.AddOptionList("Tool", [t[0] for t in TOOLS], ui["tool"])
            i_brush = gp.AddOptionList("Brush", ["Plot", "Area"], 1 if ui["area"] else 0)
            i_clock = gp.AddOptionList("Clock", ["Run", "Pause"], 0 if ui["clock"] else 1)
            i_speed = gp.AddOptionList("Speed", ["Normal", "Fast"], 1 if ui["fast"] else 0)
            i_restart = gp.AddOption("Restart")
            gp.DynamicDraw += on_dynamic
            res = gp.Get()
            if res == ri.GetResult.Option:
                idx = gp.OptionIndex()
                opt = gp.Option()
                if idx == i_tool:
                    ui["tool"] = opt.CurrentListOptionIndex
                    ui["anchor"] = None
                elif idx == i_brush:
                    ui["area"] = opt.CurrentListOptionIndex == 1
                    ui["anchor"] = None
                elif idx == i_clock:
                    ui["clock"] = opt.CurrentListOptionIndex == 0
                elif idx == i_speed:
                    ui["fast"] = opt.CurrentListOptionIndex == 1
                    timer.Interval = 0.35 if ui["fast"] else 1.2
                elif idx == i_restart:
                    city.reset()
                    ui["anchor"] = None
                    ui["note"] = "new site, new budget"
                view.Redraw()
                continue
            if res == ri.GetResult.Nothing:
                ui["clock"] = not ui["clock"]
                ui["note"] = "clock running" if ui["clock"] else "clock paused"
                view.Redraw()
                continue
            if res != ri.GetResult.Point:
                break
            cell = to_cell(gp.Point())
            if cell is None:
                ui["note"] = "that is outside the site"
            elif ui["area"]:
                if ui["anchor"] is None:
                    ui["anchor"] = cell
                    ui["note"] = "first corner %s" % plot_name(*cell)
                else:
                    n, ui["note"] = city.paint_rect(ui["anchor"], cell, kind)
                    ui["anchor"] = None
            else:
                ok, ui["note"] = city.paint(cell[0], cell[1], kind)
            view.Redraw()
    finally:
        timer.Stop()


if __name__ == "__main__":
    try:
        import Rhino  # noqa: F401
        _in_rhino = True
    except ImportError:
        _in_rhino = False
    if _in_rhino:
        _rhino_main()
    else:
        city = City()
        pilot = Autopilot()
        while city.state == "play":
            pilot.step(city)
            city.tick()
        print(RESULT_PREFIX + json.dumps(dict(city.metrics(), ok=True, mode="headless")))
