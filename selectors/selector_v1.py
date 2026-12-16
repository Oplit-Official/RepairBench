# Written by claude-opus-5-5 (claude -p, reasoning effort high) on 2026-12-06 02:44 (UTC+1), from prompts/selector_v1.prompt.txt. Not edited.
import time

_C = {'env': None, 'st': None}

_DEADLINE_TYPES = ('class_deadline', 'class_window', 'job_deadline')


def _n(v):
    try:
        if isinstance(v, float) and v.is_integer():
            v = int(v)
    except Exception:
        pass
    return str(v).strip()


def _num(v, default=None):
    try:
        return float(v)
    except Exception:
        return default


def _static(env):
    if _C.get('env') is env and _C.get('st') is not None:
        return _C['st']
    st = {}
    free = list(env.free)
    st['free'] = free
    st['fset'] = set(free)
    jobs = env.jobs
    nxt, prv = {}, {}
    for j, ops in jobs.items():
        for i, o in enumerate(ops):
            if i + 1 < len(ops):
                nxt[o] = ops[i + 1]
            if i > 0:
                prv[o] = ops[i - 1]
    st['nxt'] = nxt
    st['prv'] = prv
    jstr = {}
    for j in jobs:
        s = _n(j)
        jstr[s] = j
        dg = ''.join(ch for ch in s if ch.isdigit())
        if dg:
            jstr.setdefault(dg, j)
            jstr.setdefault('J' + dg, j)
    st['jstr'] = jstr
    natt, cls = {}, {}
    for o, d in env.attrs.items():
        nd = {a: _n(v) for a, v in d.items()}
        natt[o] = nd
        for a, v in nd.items():
            cls.setdefault((a, v), []).append(o)
    st['natt'] = natt
    st['cls'] = cls
    elig = {o: list(d.keys()) for o, d in env.dur.items()}
    st['elig'] = elig
    mstr = {}
    for o, ms in elig.items():
        for m in ms:
            mstr[_n(m)] = m
    st['mstr'] = mstr
    durs = sorted(min(env.dur[o].values()) for o in free if env.dur.get(o))
    st['med'] = max(1.0, float(durs[len(durs) // 2])) if durs else 10.0
    rules = {}
    for r in env.rules:
        try:
            rid, typ, p = r[0], r[1], r[2]
            rules[rid] = (typ, p if isinstance(p, dict) else {})
        except Exception:
            pass
    st['rules'] = rules
    st['seen'] = {}
    _C['env'] = env
    _C['st'] = st
    return st


def _select(env, S, viol, k, rng):
    tst = time.perf_counter()
    st = _static(env)
    free = st['free']
    fset = st['fset']
    nfree = len(free)
    try:
        k = int(k)
    except Exception:
        k = 50
    k = max(1, k)
    if k >= nfree:
        return set(free)
    natt = st['natt']
    cls = st['cls']
    elig = st['elig']
    nxt = st['nxt']
    prv = st['prv']
    rules = st['rules']
    med = st['med']
    mstr = st['mstr']
    jstr = st['jstr']
    jobs = env.jobs
    job_of = env.job_of
    try:
        T0 = float(env.t0)
    except Exception:
        T0 = 0.0
    ev = env.event if isinstance(getattr(env, 'event', None), dict) else {}

    seq = {}
    for o, rec in S.items():
        seq.setdefault(rec[0], []).append(o)
    for l in seq.values():
        l.sort(key=lambda o: (S[o][1], S[o][2]))
    pos = {}
    for l in seq.values():
        for i, o in enumerate(l):
            pos[o] = i

    def M(m):
        if m in seq:
            return m
        return mstr.get(_n(m), m)

    def ops_on(m):
        return seq.get(M(m), [])

    def J(j):
        if j is None:
            return None
        if j in jobs:
            return j
        return jstr.get(_n(j))

    def jobs_of(lst):
        if lst is None:
            return set()
        if not isinstance(lst, (list, tuple, set)):
            lst = [lst]
        out = set()
        for j in lst:
            jj = J(j)
            if jj is not None:
                out.add(jj)
        return out

    def cl(attr, value):
        return cls.get((attr, _n(value)), [])

    def isv(o, attr, nv):
        return natt.get(o, {}).get(attr) == nv

    W = med * (0.6 + rng.random())

    # ---------------- core computation per rule ----------------
    def core_of(rid):
        typ, p = rules.get(rid, (None, {}))
        core = {}
        extra = set()
        rush = False

        def C(o, fl):
            core[o] = core.get(o, '') + fl

        g = p.get
        if typ == 'assignment_ban':
            a = g('attr'); v = _n(g('value'))
            for o in ops_on(g('machine')):
                if isv(o, a, v):
                    C(o, 'm')
        elif typ == 'dedicated_machine':
            a = g('attr'); v = _n(g('value'))
            for o in ops_on(g('machine')):
                if not isv(o, a, v):
                    C(o, 'm')
        elif typ == 'group_assignment_ban':
            js = jobs_of(g('jobs'))
            for o in ops_on(g('machine')):
                if job_of.get(o) in js:
                    C(o, 'm')
        elif typ == 'machine_downtime':
            a = _num(g('a'), 0); b = _num(g('b'), 0)
            for o in ops_on(g('machine')):
                s, e = S[o][1], S[o][2]
                if s < b and e > a:
                    C(o, 'ml')
                elif a - med <= s <= b + 2 * med:
                    extra.add(o)
        elif typ in ('class_deadline', 'class_release', 'class_window'):
            at = g('attr'); v = g('value')
            if typ == 'class_deadline':
                lo, hi = None, _num(g('d'))
            elif typ == 'class_release':
                lo, hi = _num(g('r')), None
            else:
                lo, hi = _num(g('a')), _num(g('b'))
            for o in cl(at, v):
                s, e = S[o][1], S[o][2]
                if hi is not None and e > hi:
                    C(o, 'em')
                if lo is not None and s < lo:
                    C(o, 'l')
        elif typ in ('job_deadline', 'job_release'):
            j = J(g('unit', g('job')))
            if j is None and str(rid).startswith('E-'):
                j = J(ev.get('job'))
            ops = jobs.get(j, []) if j is not None else []
            if typ == 'job_deadline':
                d = _num(g('d', g('deadline')))
                if d is None:
                    d = _num(ev.get('deadline'))
                if ops and d is not None and S[ops[-1]][2] > d:
                    for o in ops:
                        C(o, 'em')
                    rush = True
            else:
                r = _num(g('r'))
                if r is not None:
                    for o in ops:
                        if S[o][1] < r:
                            C(o, 'l')
        elif typ in ('class_order_machine', 'group_order_machine', 'conditional_class_order'):
            l = ops_on(g('machine'))
            if typ == 'class_order_machine':
                at = g('attr'); va = _n(g('a')); vb = _n(g('b'))
                A = [i for i, o in enumerate(l) if isv(o, at, va)]
                B = [i for i, o in enumerate(l) if isv(o, at, vb)]
            elif typ == 'group_order_machine':
                g1 = jobs_of(g('g1')); g2 = jobs_of(g('g2'))
                A = [i for i, o in enumerate(l) if job_of.get(o) in g1]
                B = [i for i, o in enumerate(l) if job_of.get(o) in g2]
            else:
                a1 = g('a1'); v1 = _n(g('v1')); a2 = g('a2'); v2 = _n(g('v2')); w = _n(g('w'))
                A = [i for i, o in enumerate(l) if isv(o, a1, v1) and isv(o, a2, v2)]
                As = set(A)
                B = [i for i, o in enumerate(l) if isv(o, a1, w) and i not in As]
            if A and B:
                mxA = max(S[l[i]][1] for i in A)
                mnB = min(S[l[i]][1] for i in B)
                if mxA >= mnB:
                    lo = min(min(B), max(A)); hi = max(max(A), min(B))
                    As = set(A); Bs = set(B)
                    for i in range(lo, hi + 1):
                        o = l[i]
                        if i in As or i in Bs:
                            C(o, 'm')
                        else:
                            extra.add(o)
        elif typ == 'family_setup':
            l = ops_on(g('machine')); at = g('attr'); gap = _num(g('g'), 0)
            for i in range(len(l) - 1):
                x, y = l[i], l[i + 1]
                if natt.get(x, {}).get(at) != natt.get(y, {}).get(at) and S[y][1] - S[x][2] < gap:
                    C(x, 'm'); C(y, 'lm')
        elif typ == 'forbidden_transition':
            l = ops_on(g('machine')); at = g('attr'); a = _n(g('a')); b = _n(g('b'))
            for i in range(len(l) - 1):
                x, y = l[i], l[i + 1]
                if isv(x, at, a) and isv(y, at, b):
                    C(x, 'm'); C(y, 'm')
                    if i > 0:
                        extra.add(l[i - 1])
                    if i + 2 < len(l):
                        extra.add(l[i + 2])
        elif typ in ('campaign', 'job_group_block'):
            l = ops_on(g('machine'))
            if typ == 'campaign':
                at = g('attr'); v = _n(g('value'))
                I = [i for i, o in enumerate(l) if isv(o, at, v)]
            else:
                js = jobs_of(g('jobs'))
                I = [i for i, o in enumerate(l) if job_of.get(o) in js]
            if I and I[-1] - I[0] + 1 > len(I):
                for i in range(I[0], I[-1] + 1):
                    C(l[i], 'm')
        elif typ == 'max_changes':
            l = ops_on(g('machine')); at = g('attr')
            for i, o in enumerate(l):
                va = natt.get(o, {}).get(at)
                ch = (i > 0 and natt.get(l[i - 1], {}).get(at) != va) or \
                     (i + 1 < len(l) and natt.get(l[i + 1], {}).get(at) != va)
                if ch:
                    C(o, 'm')
                else:
                    extra.add(o)
        elif typ == 'machine_spread':
            at = g('attr'); v = g('value'); kk = int(_num(g('k'), 1))
            ops = cl(at, v)
            bym = {}
            for o in ops:
                bym.setdefault(S[o][0], []).append(o)
            if len(bym) > kk:
                def keyf(m):
                    fr = sum(1 for o in bym[m] if o not in fset)
                    ec = sum(1 for o in ops if m in elig.get(o, ()))
                    return (-fr, -len(bym[m]), -ec, rng.random())
                ms = sorted(bym, key=keyf)
                for m in ms[kk:]:
                    for o in bym[m]:
                        C(o, 'm')
        elif typ == 'wip_cap':
            ops = cl(g('attr'), g('value')); kk = int(_num(g('k'), 1))
            for o in ops:
                s = S[o][1]
                act = [x for x in ops if S[x][1] <= s < S[x][2]]
                if len(act) > kk:
                    for x in act:
                        C(x, 'elm')
        elif typ == 'shift_start_cap':
            ops = cl(g('attr'), g('value')); n = int(_num(g('n'), 1)); L = _num(g('S'), 0)
            if L and L > 0:
                bk = {}
                for o in ops:
                    bk.setdefault(int(S[o][1] // L), []).append(o)
                for b, lst in bk.items():
                    if len(lst) > n:
                        for o in lst:
                            C(o, 'elm')
        elif typ == 'shift_load':
            l = ops_on(g('machine')); L = _num(g('L'), 0); Sh = _num(g('S'), 0)
            if Sh and Sh > 0:
                bk = {}
                for o in l:
                    bk.setdefault(int(S[o][1] // Sh), []).append(o)
                for b, lst in bk.items():
                    if sum(S[o][2] - S[o][1] for o in lst) > L:
                        for o in lst:
                            C(o, 'elm')
        elif typ in ('group_completion_order', 'job_completion_order'):
            if typ == 'group_completion_order':
                g1 = jobs_of(g('g1')); g2 = jobs_of(g('g2'))
            else:
                g1 = jobs_of(g('j1')); g2 = jobs_of(g('j2'))
            c1 = {j: S[jobs[j][-1]][2] for j in g1 if jobs.get(j)}
            c2 = {j: S[jobs[j][-1]][2] for j in g2 if jobs.get(j)}
            if c1 and c2:
                mx = max(c1.values()); mn = min(c2.values())
                if mx >= mn:
                    for j, c in c1.items():
                        if c >= mn:
                            C(jobs[j][-1], 'em')
                            if len(jobs[j]) > 1:
                                extra.add(jobs[j][-2])
                    for j, c in c2.items():
                        if c <= mx:
                            C(jobs[j][-1], 'l')
        elif typ == 'group_start_order':
            g1 = jobs_of(g('g1')); g2 = jobs_of(g('g2'))
            s1 = {j: S[jobs[j][0]][1] for j in g1 if jobs.get(j)}
            s2 = {j: S[jobs[j][0]][1] for j in g2 if jobs.get(j)}
            if s1 and s2:
                mx = max(s1.values()); mn = min(s2.values())
                if mx >= mn:
                    for j, s in s1.items():
                        if s >= mn:
                            C(jobs[j][0], 'em')
                    for j, s in s2.items():
                        if s <= mx:
                            C(jobs[j][0], 'l')
        elif typ == 'group_no_overlap':
            ops = [o for o in (g('ops') or []) if o in S]
            for i in range(len(ops)):
                x = ops[i]
                for j in range(i + 1, len(ops)):
                    y = ops[j]
                    if S[x][1] < S[y][2] and S[y][1] < S[x][2]:
                        C(x, 'elm'); C(y, 'elm')
        elif typ in ('job_max_wait', 'job_min_gap'):
            j = J(g('unit'))
            ops = jobs.get(j, []) if j is not None else []
            if typ == 'job_max_wait':
                w = _num(g('w'), 0)
                for i in range(len(ops) - 1):
                    x, y = ops[i], ops[i + 1]
                    if S[y][1] - S[x][2] > w:
                        C(y, 'em'); C(x, 'l')
            else:
                gg = _num(g('g'), 0)
                for i in range(len(ops) - 1):
                    x, y = ops[i], ops[i + 1]
                    if S[y][1] - S[x][2] < gg:
                        C(y, 'lm'); C(x, 'e')
            if core:
                extra |= set(ops)
        return core, extra, rush

    # ---------------- expansion (ops that must make room) ----------------
    def expand(o, flags, out, rush):
        def put(x, pr):
            if x is not None and x in fset:
                if pr < out.get(x, 1e18):
                    out[x] = pr
        rec = S[o]
        m, s, e = rec[0], rec[1], rec[2]
        l = seq.get(m, ())
        i = pos.get(o, 0)
        put(prv.get(o), 1.1)
        put(nxt.get(o), 1.1)
        if i > 0:
            put(l[i - 1], 1.2)
        if i + 1 < len(l):
            put(l[i + 1], 1.2)
        if 'e' in flags:
            nb = (10 if rush else 3) + rng.randint(0, 3)
            for d in range(1, nb + 1):
                j = i - d
                if j < 0:
                    break
                x = l[j]
                if x not in fset:
                    break
                put(x, 1.0 + 0.25 * d)
                if d <= 2:
                    put(prv.get(x), 2.0 + 0.25 * d)
            x = o
            d = 0
            while True:
                x = prv.get(x)
                if x is None or x not in fset:
                    break
                d += 1
                put(x, 1.0 + 0.2 * d)
                mx = S[x][0]
                jx = pos.get(x, 0)
                if jx > 0:
                    put(seq[mx][jx - 1], 1.6 + 0.2 * d)
        if 'l' in flags:
            nb = 2 + rng.randint(0, 2)
            for d in range(1, nb + 1):
                j = i + d
                if j >= len(l):
                    break
                put(l[j], 1.3 + 0.3 * d)
            x = o
            d = 0
            while True:
                x = nxt.get(x)
                if x is None:
                    break
                d += 1
                put(x, 1.2 + 0.25 * d)
        if 'm' in flags or rush:
            lo = s - W
            hi = e + W
            if 'e' in flags:
                lo = s - 2 * W
            if rush:
                lo = T0
            if 'l' in flags:
                hi = e + 2 * W
            span = max(1.0, W)
            for m2 in elig.get(o, ()):
                if m2 == m:
                    continue
                for x in seq.get(m2, ()):
                    xs, xe = S[x][1], S[x][2]
                    if xs >= hi:
                        break
                    if xe > lo:
                        dist = max(0.0, xs - e, s - xe) / span
                        put(x, 1.4 + min(dist, 2.0))

    def rank(core, extra, rush, do_expand):
        out = {}
        for o in extra:
            if o in fset:
                out[o] = 0.5 + 0.3 * rng.random()
        for o in core:
            if o in fset:
                out[o] = 0.2 * rng.random()
        if do_expand:
            for o, fl in core.items():
                if o in fset:
                    expand(o, fl, out, rush)
        for o in out:
            if out[o] >= 1.0:
                out[o] += 0.35 * rng.random()
        return sorted(out, key=out.get)

    # ---------------- gather violated rules ----------------
    info = {}
    seen = st['seen']
    for rid in list(viol):
        if time.perf_counter() - tst > 0.025:
            break
        try:
            if rid in rules:
                core, extra, rush = core_of(rid)
            else:
                core, extra, rush = {}, set(), False
        except Exception:
            core, extra, rush = {}, set(), False
        fcore = [o for o in core if o in fset]
        if not fcore:
            try:
                sc = [o for o in env.scope(rid, S) if o in fset]
            except Exception:
                sc = []
            fe = [o for o in extra if o in fset]
            if not sc and not fe:
                continue
            rng.shuffle(sc)
            extra = set(fe) | set(sc[:2 * k])
            core = {}
        typ = rules.get(rid, (None, {}))[0]
        w = 1.0
        if str(rid).startswith('E-'):
            w = 3.0
        elif typ in _DEADLINE_TYPES:
            w = 1.5
        try:
            w *= 1.0 + 0.2 * min(5.0, max(0.0, float(viol[rid]) - 1.0))
        except Exception:
            pass
        w /= (1.0 + len(fcore) / float(max(1, k)))
        w /= (1.0 + 0.35 * seen.get(rid, 0))
        w = max(w, 1e-3)
        info[rid] = (core, extra, rush, fcore, w)

    scope = set()
    smach = set()

    if info:
        remaining = dict(info)
        target_rules = min(len(info), max(1, k // 12))
        share = max(8, k // target_rules)
        cap_total = int(1.3 * k) + 2
        ranked_lists = []
        first = True
        while remaining and len(scope) < k:
            best = None
            bk = -1.0
            for rid, val in remaining.items():
                fcore = val[3]
                w = val[4]
                aff = 0.0
                if smach and fcore:
                    aff = sum(1 for o in fcore if S[o][0] in smach) / float(len(fcore))
                key = rng.random() ** (1.0 / (w * (1.0 + 2.0 * aff)))
                if key > bk:
                    bk = key
                    best = rid
            core, extra, rush, fcore, w = remaining.pop(best)
            room = k - len(scope)
            if not first and len(fcore) > room + 4:
                continue
            take = max(share, min(len(fcore) + 4, cap_total - len(scope)))
            take = min(take, cap_total - len(scope))
            if take <= 0:
                break
            do_exp = (time.perf_counter() - tst < 0.035) and len(fcore) < take + 4
            ranked = rank(core, extra, rush, do_exp)
            added = 0
            for o in ranked:
                if o in scope:
                    continue
                scope.add(o)
                smach.add(S[o][0])
                added += 1
                if added >= take:
                    break
            ranked_lists.append(ranked)
            if first:
                seen[best] = seen.get(best, 0) + 1
            first = False
        # round-robin leftovers of the chosen rules
        idxs = [0] * len(ranked_lists)
        progress = True
        while len(scope) < k and progress:
            progress = False
            for t, rl in enumerate(ranked_lists):
                while idxs[t] < len(rl) and rl[idxs[t]] in scope:
                    idxs[t] += 1
                if idxs[t] < len(rl):
                    scope.add(rl[idxs[t]])
                    idxs[t] += 1
                    progress = True
                    if len(scope) >= k:
                        break

    # neighbourhood fill
    if scope and len(scope) < k:
        nb = []
        for o in list(scope):
            m = S[o][0]
            l = seq.get(m, ())
            i = pos.get(o, 0)
            for d in (-2, -1, 1, 2):
                j = i + d
                if 0 <= j < len(l):
                    nb.append(l[j])
            nb.append(prv.get(o))
            nb.append(nxt.get(o))
        rng.shuffle(nb)
        for x in nb:
            if len(scope) >= k:
                break
            if x is not None and x in fset and x not in scope:
                scope.add(x)

    # time-window fill
    if len(scope) < k:
        if scope:
            T = sum(S[o][1] for o in scope) / float(len(scope))
        else:
            mx = max((S[o][1] for o in free), default=T0)
            T = rng.uniform(T0, max(T0, mx))
        cand = sorted((abs(S[o][1] - T) + rng.random() * med, o)
                      for o in free if o not in scope)
        for _, o in cand:
            if len(scope) >= k:
                break
            scope.add(o)

    return scope


def select_scope(env, S, viol, k, rng):
    try:
        res = _select(env, S, viol, k, rng)
        if res:
            return res
    except Exception:
        pass
    try:
        free = list(env.free)
        fs = set(free)
        try:
            kk = min(len(free), max(1, int(k)))
        except Exception:
            kk = min(len(free), 50)
        out = set()
        for rid in list(viol):
            try:
                out |= (set(env.scope(rid, S)) & fs)
            except Exception:
                pass
            if len(out) >= kk:
                break
        if len(out) < kk:
            rest = [o for o in free if o not in out]
            rng.shuffle(rest)
            for o in rest:
                if len(out) >= kk:
                    break
                out.add(o)
        return out
    except Exception:
        try:
            return set(env.free)
        except Exception:
            return set()
