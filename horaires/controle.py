"""Relit une livraison d'horaires avant de la mettre en ligne : si quelque chose cloche, elle ne part pas, et l'appli garde celle d'avant.
Usage : python3 controle.py <idf de l'appli> <nat de l'appli> <livraison idf> <livraison nat>"""
import sys, json, gzip, pathlib, datetime, collections
AI, AN, NI, NN = map(pathlib.Path, sys.argv[1:5]); HOR = json.loads((AI / 'horaires.json').read_text()) if (AI / 'horaires.json').exists() else {}; fautes, notes = [], []
z = lambda f: json.loads(gzip.decompress(f.read_bytes())); j = lambda f: json.loads(f.read_text()); vieux = lambda base, v, neuf, origine: z(base / 'h' / v / f'{neuf}.gz') if v else j(base / origine)
def decode(s): return sum(1 for _ in lis(s))
def lis(s):
    v = lambda c: ord(c) - 35 - (ord(c) > 92); i = 0
    while i < len(s):
        if s[i] == '!': yield v(s[i + 1]) * 90 + v(s[i + 2]); i += 3
        else: yield v(s[i]); i += 1
def ordinaire(q, jours):                                                         # un mardi ou un jeudi ordinaire de cette livraison : le jour de semaine le plus fourni
    D = {f.name[:10]: f for f in jours}; S = [d for d in D if q['du'] <= d <= q['au'] and datetime.date.fromisoformat(d).weekday() in (1, 3)]; return max(S, key=lambda d: D[d].stat().st_size), D
def compte(q, f):
    C = collections.Counter(); T = f.read_bytes(); L = json.loads(gzip.decompress(T) if f.suffix == '.gz' else T)
    for m, t, *_ in L: C[q['suites'][q['motifs'][m][0]][0]] += len(t)
    return C
def juge(nom, a, ja, n, jn, mini, modes):
    da, Da = ordinaire(a, ja); dn, Dn = ordinaire(n, jn); ca, cn = compte(a, Da[da]), compte(n, Dn[dn]); print(f"{nom} : {sum(ca.values())} départs le {da}, {sum(cn.values())} le {dn} ; {a['du']} → {a['au']} devient {n['du']} → {n['au']}")
    if sum(cn.values()) < mini: fautes.append(f'{nom} : trop peu de départs ({sum(cn.values())})')
    if n['au'] < a['au']: fautes.append(f"{nom} : s'arrête avant l'ancienne ({n['au']})")
    if (datetime.date.fromisoformat(n['au']) - datetime.date.today()).days < 12: fautes.append(f"{nom} : ne va que jusqu'au {n['au']}")
    if n['lignes'][:len(a['lignes'])] and [x[0] for x in n['lignes'][:len(a['lignes'])]] != [x[0] for x in a['lignes']]: fautes.append(f'{nom} : les lignes ont changé de numéro')
    if [x[3] for x in n['quais'][:len(a['quais'])]] != [x[3] for x in a['quais']]: fautes.append(f'{nom} : les quais ont changé de numéro')
    if [x[:3] for x in n['suites'][:len(a['suites'])]] != [x[:3] for x in a['suites']]: fautes.append(f'{nom} : les suites ont changé de numéro')
    for l, x in enumerate(n['lignes']):
        if x[1] not in modes: continue
        r = cn[l] / max(1, ca[l])
        if x[1] in ('metro', 'rer') and cn[l] < 20: fautes.append(f'{nom} : plus rien sur {x[1]} {x[2]}')
        elif ca[l] > 40 and not .55 < r < 1.8: notes.append(f'{x[1]} {x[2]} {x[3][:30]} : {ca[l]} → {cn[l]} départs')
    for m in n['motifs'][:: max(1, len(n['motifs']) // 4000)]:
        k = len(n['suites'][m[0]][2])
        if decode(m[2]) != k or (len(m) > 3 and decode(m[3]) != k): fautes.append(f'{nom} : un parcours ne compte pas ses arrêts'); break
    return n
V = HOR.get('idf'); jours = lambda base, v, ori: sorted((base / 'h' / v / 'jours').glob('*') if v else (base / ori).glob('*'))
for nom, f, mini, modes in (('ferré', 'fer', 18000, ('metro', 'rer', 'train', 'tram')), ('bus', 'bus', 80000, ())):
    p = 'reseau.json' if f == 'fer' else 'bus.json'; n = juge(nom, vieux(AI, V, p, p), [x for x in jours(AI, V, 'jours') if f'-{f}.' in x.name], z(NI / f'{p}.gz'), sorted((NI / 'jours').glob(f'*-{f}.json.gz')), mini, modes)
    if f == 'fer':
        su = {n['motifs'][m][0] for g in (NI / 'jours').glob('*-fer.json.gz') for m, _ in z(g)}; ok = set()
        for l in {n['lignes'][n['suites'][s][0]][0] for s in su}:
            g = NI / 'chemins2' / f'{l}.json.gz'; o = AI / 'chemins2' / f'{l}.json'
            if g.exists() or o.exists(): ok |= {int(s) for s in (z(g) if g.exists() else j(o)).get('s', {})}
        sans = su - ok; print('suites en service :', len(su), '| sans tracé :', len(sans)); len(sans) > .03 * len(su) and fautes.append(f'ferré : {len(sans)} suites sans tracé')
W = HOR.get('nat'); juge('France', vieux(AN, W, 'nat.json', 'nat3.json'), jours(AN, W, 'jours'), z(NN / 'nat.json.gz'), sorted((NN / 'jours').glob('*.json.gz')), 8000, ('tgv', 'ouigo', 'ic', 'lyria', 'eurostar'))
print('\n'.join(['À regarder :', *notes[:25]]) if notes else 'Rien à signaler.')
if fautes: print('\n'.join(['LIVRAISON REFUSÉE', *fautes])); sys.exit(1)
print('Livraison bonne.')
