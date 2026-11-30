"""Models from the proposal, on the stimuli stored with each trial.

All models share (as the proposal states):
  * the same location prior: each object's true center is uniform over its displayed region;
  * the same budget of two reveals;
  * the same response rule: answer with the more probable of fits / collides under the current posterior.
They differ only in WHICH unrevealed object they check next:
  * uniform       - an unrevealed object at random;
  * nearest       - the unrevealed object whose estimated center is closest to the cued site;
  * task_directed - the object with the greatest expected reduction in fit/collision error,
                    recomputed after each reveal (ties broken at random).

Added after two participants described their strategy this way (not in the proposal):
  * overlap_area  - the unrevealed object whose shaded region overlaps the collision boundary disk by the
                    largest AREA. This is p * pi * u^2, so unlike the collision probability p it favours big regions.

STOP_WHEN_CERTAIN (not in the proposal, added for the "answer once the belief is settled" hypothesis):
when True, every model stops checking as soon as the posterior is 0 or 1. It changes how many reveals a
model makes, never its accuracy or its first check.
"""
import math
import random

BOUND = 2.0
MAX_CHECKS = 2
SITES = {"L": (5.5, 6.0), "R": (14.5, 6.0), "C": (10.0, 6.0)}
STOP_WHEN_CERTAIN = True
MODELS = ("task_directed", "overlap_area", "nearest", "uniform")


def p_inside(d, u, b=BOUND):
    """P(center within b of the site) for a center uniform in a disk of radius u at distance d."""
    if d >= u + b:
        return 0.0
    if d <= b - u:
        return 1.0
    if d <= u - b:
        return b * b / (u * u)
    a = u * u * math.acos((d * d + u * u - b * b) / (2 * d * u))
    c = b * b * math.acos((d * d + b * b - u * u) / (2 * d * b))
    k = 0.5 * math.sqrt((-d + u + b) * (d + u - b) * (d - u + b) * (d + u + b))
    return (a + c - k) / (math.pi * u * u)


def prepare(objects, cue):
    """Per-object quantities relative to the cued site: estimated distance d, prior collision probability p, truth hit."""
    sx, sy = SITES[cue]
    out = []
    for o in objects:
        d = math.hypot(o["ex"] - sx, o["ey"] - sy)
        out.append({
            "id": o["id"], "role": o["role"], "side": o["side"], "u": o["u"], "d": d,
            "p": p_inside(d, o["u"]),
            "area": p_inside(d, o["u"]) * math.pi * o["u"] ** 2,  # region area inside the boundary
            "hit": math.hypot(o["tx"] - sx, o["ty"] - sy) < BOUND,
        })
    return out


def p_collide(objs, revealed):
    """Posterior P(collides) after revealing the objects whose ids are in `revealed`."""
    if any(o["hit"] for o in objs if o["id"] in revealed):
        return 1.0
    q = 1.0
    for o in objs:
        if o["id"] not in revealed:
            q *= 1.0 - o["p"]
    return 1.0 - q


def error(pc):
    """Error probability of the best response."""
    return min(pc, 1.0 - pc)


def expected_error_after(objs, revealed, i):
    """Expected error of the best response if object i is revealed next (before knowing what the reveal shows)."""
    o = next(x for x in objs if x["id"] == i)
    q_rest = 1.0
    for x in objs:
        if x["id"] not in revealed and x["id"] != i:
            q_rest *= 1.0 - x["p"]
    return (1.0 - o["p"]) * error(1.0 - q_rest)  # a hit (prob p) leaves no error


def next_check_distribution(model, objs, revealed):
    """{object id: probability} for the model's next check; empty when the model stops."""
    left = [o for o in objs if o["id"] not in revealed]
    if not left or len(revealed) >= MAX_CHECKS:
        return {}
    pc = p_collide(objs, revealed)
    if STOP_WHEN_CERTAIN and error(pc) < 1e-12:
        return {}
    if model == "uniform":
        return {o["id"]: 1.0 / len(left) for o in left}
    if model == "nearest":
        best = min(left, key=lambda o: o["d"])
        return {best["id"]: 1.0}
    if model == "overlap_area":
        top = max(o["area"] for o in left)
        ties = [o["id"] for o in left if top - o["area"] < 1e-9]
        return {i: 1.0 / len(ties) for i in ties}
    if model == "task_directed":
        gain = {o["id"]: error(pc) - expected_error_after(objs, revealed, o["id"]) for o in left}
        top = max(gain.values())
        if top < 1e-12:
            return {}  # no check can reduce the error
        ties = [i for i, g in gain.items() if top - g < 1e-9]
        return {i: 1.0 / len(ties) for i in ties}
    raise ValueError(model)


def respond(objs, revealed, rng):
    pc = p_collide(objs, revealed)
    if abs(pc - 0.5) < 1e-12:
        return rng.choice(["collides", "fits"])
    return "collides" if pc > 0.5 else "fits"


def simulate(model, objs, rng):
    """One simulated trial: returns (list of revealed ids in order, response)."""
    revealed = []
    while True:
        dist = next_check_distribution(model, objs, revealed)
        if not dist:
            break
        ids, w = zip(*dist.items())
        revealed.append(rng.choices(ids, weights=w)[0])
    return revealed, respond(objs, revealed, rng)


def model_summary(model, objs, n_sim=2000, seed=0):
    """First-check distribution (exact) plus accuracy and mean number of reveals (simulated on the true locations)."""
    rng = random.Random(seed)
    truth = "collides" if any(o["hit"] for o in objs) else "fits"
    first = next_check_distribution(model, objs, [])
    deterministic = model != "uniform" and all(v == 1.0 for v in first.values())
    n = 1 if deterministic and not _tie_later(model, objs) else n_sim
    acc = checks = 0.0
    for _ in range(n):
        rev, resp = simulate(model, objs, rng)
        acc += resp == truth
        checks += len(rev)
    return {"first": first, "accuracy": acc / n, "n_checks": checks / n}


def _tie_later(model, objs):
    """Cheap test for randomness after the first check (ties or a 50/50 response): just simulate a few times."""
    rng = random.Random(1)
    runs = {tuple(simulate(model, objs, rng)[0]) + (simulate(model, objs, rng)[1],) for _ in range(12)}
    return len(runs) > 1
