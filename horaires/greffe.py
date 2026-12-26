"""Greffe des horaires neufs sur le réseau de l'appli (Île-de-France).

Les horaires officiels sont publiés pour un mois. À chaque livraison, reseau-idf.py renumérote tout de zéro ; or les tracés sur les rails, les quais en 3D et les temps de correspondance
s'appuient sur les numéros des stations, des quais et des suites d'arrêts. Ici, tout ce qui existe garde son numéro, ce qui est nouveau s'ajoute à la fin, et les heures neuves se rangent dessus.

Une livraison tient dans un dossier, h/<version>/, compressé, qui ne change plus ensuite (le téléphone peut le garder) :
  reseau.json.gz, bus.json.gz   lignes, stations, quais, suites d'arrêts et parcours ; `neuf` : les lignes dont le tracé est dans ce dossier
  jours/J-fer.json.gz, …-bus    les départs du jour J
  corresp.json.gz, changements.json.gz    les correspondances officielles, et la marche d'un quai à l'autre
  chemins2/, traces/            les lignes où une suite d'arrêts est nouvelle (les autres restent dans les dossiers d'origine)
horaires.json (à côté de h/) dit à l'appli quelle livraison est la bonne.
Usage : python3 greffe.py <idf de l'appli> <idf neuf> <sortie> <version AAMMJJHH>"""
import sys, json, gzip, pathlib, math, collections, heapq, itertools
A, N, S, V = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4]; S.mkdir(parents=True, exist_ok=True)
HOR = json.loads((A / 'horaires.json').read_text()) if (A / 'horaires.json').exists() else {}; H = A / 'h' / HOR['idf'] if HOR.get('idf') else None      # la livraison d'avant, si l'appli en a déjà reçu une
lit = lambda f: json.loads(f.read_text() if f.suffix != '.gz' else gzip.decompress(f.read_bytes())); la = lambda n: n if n.exists() else None
def appli(n): return lit((H and la(H / f'{n}.gz')) or A / n)                    # un fichier de l'appli : celui de la dernière livraison, ou celui d'origine
def trace(d, l): return (H and la(H / d / f'{l}.json.gz')) or la(A / d / f'{l}.json')
def ecrit(n, d): f = S / f'{n}.gz'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(gzip.compress(json.dumps(d, ensure_ascii=False, separators=(',', ':')).encode(), 9, mtime=0))
KX, KY = 111320 * math.cos(math.radians(48.86)), 110574; hyp = math.hypot; dit = lambda *a: print(*a, flush=True)


def aligne(vieux, neuf, cle, maj=None):
    """Les numéros neufs, dans la numérotation de l'appli. `maj(vieux, neuf)` : ce qui se met à jour sur ce qui existait."""
    ou = {cle(x): i for i, x in enumerate(vieux)}; M = []; plus = 0
    for x in neuf:
        i = ou.get(cle(x))
        if i is None: i = ou[cle(x)] = len(vieux); vieux.append(x); plus += 1
        elif maj: vieux[i] = maj(vieux[i], x)
        M.append(i)
    return M, plus


def paquet(f, fer):
    a, n = appli(f), lit(N / f); vieux = [m[0] for m in a['motifs']]; avant = {k: len(a[k]) for k in ('lignes', 'gares', 'quais', 'tetes', 'suites')}
    L, _ = aligne(a['lignes'], n['lignes'], lambda x: x[0], lambda v, x: x)
    G, _ = aligne(a['gares'], n['gares'], lambda x: x[3], lambda v, x: [x[0], v[1], v[2], v[3]] if hyp((x[1] - v[1]) * KX, (x[2] - v[2]) * KY) < 400 else x)
    Q, _ = aligne(a['quais'], [[G[x[0]]] + x[1:] for x in n['quais']], lambda x: x[3], lambda v, x: [x[0], *(v[1:3] if fer else x[1:3]), v[3], *x[4:]])
    T, _ = aligne(a['tetes'], n['tetes'], lambda x: x)
    su = [[L[l], sens, [Q[q] for q in st]] + p for l, sens, st, *p in n['suites']]
    U, _ = aligne(a['suites'], su, lambda x: (x[0], x[1], tuple(x[2]), tuple(x[3]) if len(x) > 3 else ()))
    a['motifs'] = [[U[m[0]], T[m[1]], *m[2:]] for m in n['motifs']]; a.update(du=n['du'], au=n['au'], unite=n['unite'])
    plus = {k: len(a[k]) - avant[k] for k in avant}; dit(f, 'ajoutés :', plus, '| parcours', len(a['motifs']), '|', a['du'], '→', a['au']); return a, Q, avant['suites'], vieux


def pas(d): return [d[0]] + [y - x for x, y in zip(d, d[1:])]
def cumul(d): return list(itertools.accumulate(d))


# ---------- le ferré : une suite neuve se compose des morceaux de voie déjà connus ----------
# Un chemin, c'est un bout de voie avant la première gare, un morceau de gare en gare, un bout après la dernière (parcours.py). `r` : les gares d'où le train repart en sens inverse.
def rails(a, n0, vieux):
    par = collections.defaultdict(list); seules = collections.Counter()
    for s in range(n0, len(a['suites'])): par[a['suites'][s][0]].append(s)
    for l, x in enumerate(a['lignes']):                                         # quelques lignes (TER, câble, funiculaire) rangent un tracé entier par parcours, et non par suite d'arrêts
        f = trace('chemins2', x[0])
        if not f: continue
        c = lit(f)
        if 'h' in c: continue
        if 's' not in c: c['s'] = {str(vieux[int(m)]): t for m, t in c.pop('m').items()}
        cl = lambda s: tuple(a['quais'][q][0] for q in a['suites'][s][2]); G = {cl(int(s)): t for s, t in c['s'].items()}; n = 0
        for s in par.pop(l, []):
            st = cl(s); t = G.get(st)
            if t is None:                                                       # un train qui s'arrête un peu plus, ou un peu moins : le même chemin
                t = next((t for g, t in G.items() if g[0] == st[0] and g[-1] == st[-1] and (set(st) <= set(g) or set(g) <= set(st))), None)
            if t is None: seules[x[2]] += 1
            else: c['s'][str(s)] = t; n += 1
        ecrit(f'chemins2/{x[0]}.json', c); a['neuf'].append(x[0]); n and dit(f'  {x[2]} {x[3]} : {n} suites neuves')
    for l, L in par.items():
        nom = a['lignes'][l][0]; f = trace('chemins2', nom)
        if not f: dit('  ligne neuve, sans tracé :', a['lignes'][l][2]); seules[a['lignes'][l][2]] += len(L); continue
        c = lit(f); gq = lambda q: a['quais'][q][0]; P, PG, D, F, DG, FG, REV, VOIS = {}, {}, {}, {}, {}, {}, set(), collections.defaultdict(list)
        for s, m in c['s'].items():
            st = a['suites'][int(s)][2]; g = [gq(q) for q in st]; D.setdefault((st[0], st[1]), m[0]); F.setdefault((st[-2], st[-1]), m[-1]); DG.setdefault((g[0], g[1]), m[0]); FG.setdefault((g[-2], g[-1]), m[-1])
            for i, h in enumerate(m[1:-1]): P.setdefault((st[i], st[i + 1]), h); PG.setdefault((g[i], g[i + 1]), h)
            for i in c.get('r', {}).get(s, []): REV.add(tuple(g[i - 1:i + 2]))
        for (x, y), h in PG.items(): VOIS[x].append((y, h))
        u = c['u']; lg = {}
        def points(h): d, z = c['h'][h], c['z'][h] or [0] * (len(c['h'][h]) // 2); return list(zip(cumul(d[::2]), cumul(d[1::2]), cumul(z)))   # (0 : tout le morceau est au niveau de la rue)
        def ecart(p, q): return hyp((p[0] - q[0]) / u * KX, (p[1] - q[1]) / u * KY)
        def longueur(h):
            if h not in lg: p = points(h); lg[h] = sum(map(ecart, p, p[1:]))
            return lg[h]
        def ajoute(X, kb=(), ki=()):
            i = len(c['h']); c['h'].append([v for t in zip(pas([p[0] for p in X]), pas([p[1] for p in X])) for v in t]); c['z'].append(pas([p[2] for p in X]) if any(p[2] for p in X) else 0)
            if kb: c.setdefault('b', {})[str(i)] = list(kb)
            if ki: c.setdefault('i', {})[str(i)] = list(ki)
            return i
        def chaine(x, y):                                                       # d'une gare à l'autre sans s'arrêter entre les deux : les morceaux mis bout à bout
            T, B = [(0, x, ())], set()
            while T:
                d, g, m = heapq.heappop(T)
                if g == y and m: return m
                if g in B or len(m) > 25: continue
                B.add(g)
                for z, h in VOIS[g]: heapq.heappush(T, (d + longueur(h), z, m + (h,)))
        def soude(M):
            X, kb, ki, z0 = [], [], [], 0.0
            for h in M:
                p = points(h); saut = ecart(p[0], X[-1]) if X else 0; z0 += saut; kb += [round(v + z0) for v in c.get('b', {}).get(str(h), [])]; ki += [round(v + z0) for v in c.get('i', {}).get(str(h), [])]; X += p[1:] if X and saut < 0.05 else p; z0 += longueur(h)
            return ajoute(X, kb, ki)
        faits = 0; manque = collections.Counter()
        for s in L:
            st = a['suites'][s][2]; g = [gq(q) for q in st]; M = []
            for i in range(len(st) - 1):
                h = P.get((st[i], st[i + 1]), PG.get((g[i], g[i + 1])))
                if h is None:
                    m = chaine(g[i], g[i + 1]); h = soude(m) if m else None
                    if h is not None: P[st[i], st[i + 1]] = h
                    else: manque[a['gares'][g[i]][0], a['gares'][g[i + 1]][0]] += 1
                M.append(h)
            if None in M: seules[a['lignes'][l][2]] += 1; continue
            d = D.get((st[0], st[1]), DG.get((g[0], g[1]))); e = F.get((st[-2], st[-1]), FG.get((g[-2], g[-1])))
            if d is None: d = D[st[0], st[1]] = ajoute([points(M[0])[0]])       # rien de connu avant ce départ : la voie commence au quai
            if e is None: e = F[st[-2], st[-1]] = ajoute([points(M[-1])[-1]])
            c['s'][str(s)] = [d, *M, e]; faits += 1; r = [i for i in range(1, len(g) - 1) if tuple(g[i - 1:i + 2]) in REV]
            if r: c.setdefault('r', {})[str(s)] = r
        if faits: ecrit(f'chemins2/{nom}.json', c); a['neuf'].append(nom)
        dit(f"  {a['lignes'][l][1]} {a['lignes'][l][2]} : {len(L)} suites neuves, {faits} tracées", dict(manque.most_common(4)) or '')
    dit('ferré : suites sans tracé', dict(seules))


# ---------- les bus : une suite neuve prend le tracé officiel ----------
def places(C, st, a):
    """La place de chaque arrêt le long du tracé, dans l'ordre, en décimètres depuis l'arrêt d'avant."""
    P = [(x * KX / 1e6, y * KY / 1e6) for x, y in C]; cum = [0.0]
    for p, q in zip(P, P[1:]): cum.append(cum[-1] + hyp(q[0] - p[0], q[1] - p[1]))
    out, c0, i0 = [], 0.0, 1
    for j, s in enumerate(st):
        x, y = a['quais'][s][1] * KX, a['quais'][s][2] * KY; b, bc, bi = 1e18, c0, i0
        for i in range(i0, len(P)):
            (ax, ay), (bx, by) = P[i - 1], P[i]; dx, dy = bx - ax, by - ay; l2 = dx * dx + dy * dy or 1e-9; t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2)); d = (x - ax - dx * t) ** 2 + (y - ay - dy * t) ** 2; c = cum[i - 1] + math.sqrt(l2) * t
            if c < c0 - 1: continue
            if d < b - 25: b, bc, bi = d, c, i
            elif d > b + 4e6 and b < 1e4: break
        bc = max(c0, bc) if j else bc; out.append(round((bc - (c0 if j else 0)) * 10)); c0, i0 = bc, bi
    return out


def bus(a, n0):
    par = collections.defaultdict(list); lignes = tracees = 0
    for s in range(n0, len(a['suites'])): par[a['suites'][s][0]].append(s)
    ex = {}                                                                     # une suite neuve → un de ses parcours, dans la livraison
    for k, m in enumerate(a['motifs']): ex.setdefault(m[0], k)
    for l, L in par.items():
        nom = a['lignes'][l][0]; f, g = trace('traces', nom), N / 'traces' / f'{nom}.json'
        if not g.exists(): continue
        c = lit(f) if f else {'u': 1000000, 't': [], 's': {}, 'a': {}}; n = lit(g); vus = {}
        if 's' not in c: continue
        for s in L:
            i = n['m'].get(str(ex.get(s)))
            if i is None: continue
            if i not in vus:
                d = n['t'][i]; x = y = 0; C = []
                for j in range(0, len(d), 2): x += d[j]; y += d[j + 1]; C.append((x * 10, y * 10))
                if len(C) < 2: continue
                vus[i] = len(c['t']), C; c['t'].append([v for t in zip(pas([p[0] for p in C]), pas([p[1] for p in C])) for v in t])
            k, C = vus[i]; c['s'][str(s)] = k; c['a'][str(s)] = places(C, a['suites'][s][2], a); tracees += 1
        ecrit(f'traces/{nom}.json', c); a['neuf'].append(nom); lignes += 1
    dit('bus : suites neuves', sum(map(len, par.values())), '| tracées', tracees, '| lignes touchées', lignes)


# ---------- la marche d'un quai à l'autre (changements.py) : une suite neuve s'arrête aux mêmes quais que ses voisines ----------
def changements(a, n0):
    c = appli('changements.json'); gq = lambda q: a['quais'][q][0]; K = [{}, {}, {}]
    def cles(s, p): l, sens, st = a['suites'][s][:3]; v = gq(st[p - 1]) if p else -1, gq(st[p + 1]) if p + 1 < len(st) else -1; return (l, v, st[p]), (l, sens, st[p]), (l, sens, gq(st[p]))
    for s, L in c['s'].items():
        for p, x in zip(L[::2], L[1::2]):
            for k, m in zip(cles(int(s), p), K): m.setdefault(k, x)
    n = 0
    for s in range(n0, len(a['suites'])):
        L = []
        for p in range(len(a['suites'][s][2])):
            x = next((m[k] for k, m in zip(cles(s, p), K) if k in m), None)
            if x is not None: L += [p, x]
        if L: c['s'][str(s)] = L; n += 1
    dit('correspondances :', n, 'suites neuves placées sur leurs quais'); ecrit('changements.json', c)


def reprend(a, d):
    """Les tracés neufs de la livraison d'avant, que celle-ci n'a pas touchés : ils viennent avec, pour que l'ancien dossier puisse disparaître."""
    a['neuf'] = sorted(set(a['neuf'])); deja = set(a['neuf'])
    for f in sorted((H / d).glob('*.json.gz')) if H else []:
        l = f.name.split('.')[0]
        if l not in deja: (S / d).mkdir(exist_ok=True); (S / d / f.name).write_bytes(f.read_bytes()); a['neuf'].append(l)


fer, QF, n0, vieux = paquet('reseau.json', True); fer['neuf'] = []; rails(fer, n0, vieux); reprend(fer, 'chemins2'); ecrit('reseau.json', fer); changements(fer, n0)
b, QB, n0, _ = paquet('bus.json', False); b['neuf'] = []; bus(b, n0); reprend(b, 'traces'); ecrit('bus.json', b)
ecrit('corresp.json', [[QF[x], QF[y], t] for x, y, t in lit(N / 'corresp.json')])
for f in sorted((N / 'jours').glob('*.json')): ecrit(f'jours/{f.name}', lit(f))
dit('jours :', len(list((S / 'jours').glob('*.gz'))), '|', round(sum(f.stat().st_size for f in S.rglob('*') if f.is_file()) / 1e6, 1), 'Mo en tout')
