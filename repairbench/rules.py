"""The 27 plant rule types: one check function per type.

Each check gets the instance, the schedule and the true parameters of one rule (key/<instance>/rules.json). It
returns the number of violations: 0 means that the rule holds. docs/rule_types.md gives an example sentence for
each type.

Operation attributes (colour, material, family, customer, crew, priority) are the attributes of the job of the
operation, as data/instances/<instance>/problem.json gives them.
"""
from __future__ import annotations

import bisect
from collections import defaultdict


class Instance:
    """The indexes of one instance that the checks use."""

    def __init__(self, problem: dict):
        self.ops = [o["id"] for o in problem["operations"]]
        self.job = {o["id"]: o["job"] for o in problem["operations"]}
        self.dur = {o["id"]: dict(o["durations"]) for o in problem["operations"]}
        self.prec = [tuple(x) for x in problem["precedences"]]
        self.by_job = defaultdict(list)  # job -> its operations, in route order
        for o in sorted(problem["operations"], key=lambda o: o["position"]):
            self.by_job[o["job"]].append(o["id"])
        jobs = problem["attributes"]["jobs"]
        self.attr = {o: jobs[self.job[o]] for o in self.ops}
        self.cls = defaultdict(list)  # (attribute, value) -> operations
        for o in self.ops:
            for k, v in self.attr[o].items():
                self.cls[(k, v)].append(o)


class Schedule:
    """A schedule {operation: (machine, start, end)} and its machine sequences."""

    def __init__(self, S: dict):
        self.S = S
        self.by_machine = defaultdict(list)
        for o, (m, s, e) in S.items():
            self.by_machine[m].append(o)
        for lst in self.by_machine.values():
            lst.sort(key=lambda o: (S[o][1], S[o][2], o))

    def seq(self, m):
        return self.by_machine.get(m, [])

    def mach(self, o):
        return self.S[o][0]

    def start(self, o):
        return self.S[o][1]

    def end(self, o):
        return self.S[o][2]


def _ops_of(I, p):
    """The operations that a rule names: a class (attr, value), a list of jobs, or one job (unit)."""
    if "attr" in p and "value" in p:
        return I.cls[(p["attr"], p["value"])]
    if "jobs" in p:
        return [o for j in p["jobs"] for o in I.by_job[j]]
    return I.by_job[p["unit"]]


def _run(seq, ops):
    """Operations of a machine sequence that are not in one block: (last - first + 1) - count."""
    pos = [i for i, o in enumerate(seq) if o in ops]
    return 0 if len(pos) < 2 else (pos[-1] - pos[0] + 1) - len(pos)


def _waits(I, X, j):
    ops = I.by_job[j]
    return [X.start(b) - X.end(a) for a, b in zip(ops, ops[1:])]


def _job_time(I, X, j, which):
    ops = I.by_job[j]
    return X.end(ops[-1]) if which == "end" else X.start(ops[0])


# ---- commitment
def job_deadline(I, X, p):
    return sum(1 for o in I.by_job[p["unit"]] if X.end(o) > p["d"])


def job_release(I, X, p):
    return sum(1 for o in I.by_job[p["unit"]] if X.start(o) < p["r"])


def class_deadline(I, X, p):
    return sum(1 for o in _ops_of(I, p) if X.end(o) > p["d"])


def class_release(I, X, p):
    return sum(1 for o in _ops_of(I, p) if X.start(o) < p["r"])


def class_window(I, X, p):
    return sum(1 for o in _ops_of(I, p) if X.start(o) < p["a"] or X.end(o) > p["b"])


# ---- calendar
def machine_downtime(I, X, p):
    return sum(1 for o in X.seq(p["machine"]) if X.start(o) < p["b"] and X.end(o) > p["a"])


def shift_load(I, X, p):
    load = defaultdict(int)
    for o in X.seq(p["machine"]):
        load[X.start(o) // p["S"]] += X.end(o) - X.start(o)
    return sum(1 for v in load.values() if v > p["L"])


def shift_start_cap(I, X, p):
    n = defaultdict(int)
    for o in _ops_of(I, p):
        n[X.start(o) // p["S"]] += 1
    return sum(1 for v in n.values() if v > p["n"])


# ---- eligibility
def assignment_ban(I, X, p):
    return sum(1 for o in _ops_of(I, p) if X.mach(o) == p["machine"])


def group_assignment_ban(I, X, p):
    return sum(1 for o in _ops_of(I, p) if X.mach(o) == p["machine"])


def dedicated_machine(I, X, p):
    own = set(_ops_of(I, p))
    return sum(1 for o in X.seq(p["machine"]) if o not in own)


# ---- sequencing
def class_order_machine(I, X, p):
    A = [X.start(o) for o in X.seq(p["machine"]) if I.attr[o][p["attr"]] == p["a"]]
    B = [X.start(o) for o in X.seq(p["machine"]) if I.attr[o][p["attr"]] == p["b"]]
    return sum(1 for x in A for y in B if not x < y)


def group_order_machine(I, X, p):
    A = [X.start(o) for o in X.seq(p["machine"]) if I.job[o] in p["g1"]]
    B = [X.start(o) for o in X.seq(p["machine"]) if I.job[o] in p["g2"]]
    return sum(1 for x in A for y in B if not x < y)


def conditional_class_order(I, X, p):
    A = [o for o in I.ops if I.attr[o][p["a1"]] == p["v1"] and I.attr[o][p["a2"]] == p["v2"]]
    B = [o for o in I.ops if I.attr[o][p["a1"]] == p["w"]]
    M = p.get("machine")
    return sum(1 for x in A for y in B
               if X.mach(x) == X.mach(y) and (M is None or X.mach(x) == M) and not X.start(x) < X.start(y))


def job_completion_order(I, X, p):
    def done(j):  # the end of the last operation of the job to finish
        return max(X.end(o) for o in I.by_job[j])
    return int(not done(p["j1"]) < done(p["j2"]))


def group_completion_order(I, X, p):
    return sum(1 for a in p["g1"] for b in p["g2"] if not _job_time(I, X, a, "end") < _job_time(I, X, b, "end"))


def group_start_order(I, X, p):
    return sum(1 for a in p["g1"] for b in p["g2"]
               if not _job_time(I, X, a, "start") < _job_time(I, X, b, "start"))


# ---- changeover
def forbidden_transition(I, X, p):
    seq, at = X.seq(p["machine"]), p["attr"]
    return sum(1 for a, b in zip(seq, seq[1:]) if I.attr[a][at] == p["a"] and I.attr[b][at] == p["b"])


def family_setup(I, X, p):
    seq, at = X.seq(p["machine"]), p["attr"]
    return sum(1 for a, b in zip(seq, seq[1:])
               if I.attr[a][at] != I.attr[b][at] and X.start(b) < X.end(a) + p["g"])


def max_changes(I, X, p):
    seq, at = X.seq(p["machine"]), p["attr"]
    return int(sum(1 for a, b in zip(seq, seq[1:]) if I.attr[a][at] != I.attr[b][at]) > p["k"])


# ---- campaign
def campaign(I, X, p):
    return _run(X.seq(p["machine"]), set(_ops_of(I, p)))


def job_group_block(I, X, p):
    return _run(X.seq(p["machine"]), set(_ops_of(I, p)))


# ---- flow
def job_max_wait(I, X, p):
    return sum(1 for w in _waits(I, X, p["unit"]) if w > p["w"])


def job_min_gap(I, X, p):
    return sum(1 for w in _waits(I, X, p["unit"]) if w < p["g"])


# ---- capacity
def group_no_overlap(I, X, p):
    G = p["ops"]
    return sum(1 for i in range(len(G)) for k in range(i + 1, len(G))
               if X.start(G[i]) < X.end(G[k]) and X.start(G[k]) < X.end(G[i]))


def wip_cap(I, X, p):
    """Count the operations of the class at whose start more than k operations of the class are in progress."""
    ops = _ops_of(I, p)
    st = sorted(X.start(o) for o in ops)
    en = sorted(X.end(o) for o in ops)
    return sum(1 for o in ops if bisect.bisect_right(st, X.start(o)) - bisect.bisect_right(en, X.start(o)) > p["k"])


# ---- spread
def machine_spread(I, X, p):
    return int(len({X.mach(o) for o in _ops_of(I, p)}) > p["k"])


CHECKS = {f.__name__: f for f in (
    job_deadline, job_release, class_deadline, class_release, class_window, machine_downtime, shift_load,
    shift_start_cap, assignment_ban, group_assignment_ban, dedicated_machine, class_order_machine,
    group_order_machine, conditional_class_order, job_completion_order, group_completion_order, group_start_order,
    forbidden_transition, family_setup, max_changes, campaign, job_group_block, job_max_wait, job_min_gap,
    group_no_overlap, wip_cap, machine_spread)}
