#! python3
# -*- coding: utf-8 -*-
"""Setback car: a simple arcade car for the street scale. Pure Python, no Rhino.

Heading is in radians, 0 = +X, positive steer turns left (counter-clockwise).
"""
import math

import am_setback_geom as geom
import am_setback_world as world

CAR_R = 1.6
MAX_SPEED = 28.0
MAX_REVERSE = 8.0
ACCEL = 14.0
BRAKE = 30.0
DRAG = 6.0                   # coasting deceleration, m/s^2
TURN = 2.2                   # rad/s at full steer and speed >= 8 m/s
TURN_SPEED = 8.0
REPORT_SPEED = 5.0           # contacts slower than this are not reported
MAX_SUBSTEP = 0.05


def _get(inp, name):
    if isinstance(inp, dict):
        v = inp.get(name, 0.0)
    else:
        v = getattr(inp, name, 0.0)
    return max(-1.0, min(1.0, float(v or 0.0)))


class Car(object):
    def __init__(self, x, y, heading=0.0):
        self.x = float(x)
        self.y = float(y)
        self.heading = float(heading)
        self.speed = 0.0

    def _update_speed(self, dt, throttle):
        v = self.speed
        if throttle > 0:
            v += (BRAKE if v < 0 else ACCEL) * throttle * dt
        elif throttle < 0:
            v += (-BRAKE if v > 0 else -ACCEL) * -throttle * dt
        else:
            d = DRAG * dt
            v = 0.0 if abs(v) <= d else v - math.copysign(d, v)
        self.speed = max(-MAX_REVERSE, min(MAX_SPEED, v))

    def step(self, dt, inp, w, monster_boxes=()):
        """Advance dt seconds. Returns contacts: ("building", c, r, speed), ("tree", id, speed),
        ("monster", mid, speed). Only contacts at speed >= REPORT_SPEED are listed."""
        contacts = []
        remaining = float(dt)
        throttle = _get(inp, "throttle")
        steer = _get(inp, "steer")
        while remaining > 1e-9:
            h = min(remaining, MAX_SUBSTEP)
            remaining -= h
            self._update_speed(h, throttle)
            sign = 1.0 if self.speed >= 0 else -1.0
            self.heading += steer * TURN * min(1.0, abs(self.speed) / TURN_SPEED) * sign * h
            dx = math.cos(self.heading) * self.speed * h
            dy = math.sin(self.heading) * self.speed * h
            if dx == 0.0 and dy == 0.0:
                continue
            tx, ty = self.x + dx, self.y + dy
            boxes = {}
            for i in w.index.near(tx, ty, CAR_R):
                boxes[i] = w.index._boxes[i]
            hit = [i for i, b in boxes.items() if geom.circle_hits_box(tx, ty, CAR_R, b)]
            # A monster box that already holds the car centre does not block: the car must
            # be able to drive out (a scale switch can put it there). A ram at the edge
            # still blocks, because the centre is outside the box then.
            mhit = [(mid, b) for mid, b in monster_boxes
                    if geom.circle_hits_box(tx, ty, CAR_R, b)
                    and not (b[0] <= self.x <= b[3] and b[1] <= self.y <= b[4])]
            if hit or mhit:
                speed = abs(self.speed)
                if speed >= REPORT_SPEED:
                    for i in sorted(hit):
                        if i < world.TREE_ID0:
                            c, r = w.plot_of_id(i)
                            contacts.append(("building", c, r, speed))
                        else:
                            contacts.append(("tree", i, speed))
                    for mid, _ in mhit:
                        contacts.append(("monster", mid, speed))
                solid = list(boxes.values()) + [b for _, b in mhit]
                self.x, self.y = geom.move_circle(self.x, self.y, dx, dy, CAR_R, solid)
                self.speed = 0.0
            else:
                self.x, self.y = tx, ty
        return contacts
