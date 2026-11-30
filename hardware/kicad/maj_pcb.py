#!/usr/bin/env python3
"""
Mise à jour INCRÉMENTALE du circuit imprimé à partir de la description du circuit
(hardware/netlist/gen_netlist.py), sans toucher au placement ni au routage existants :

  1. supprime les empreintes retirées, remplace celles dont le boîtier a changé (même
     position, même orientation) ;
  2. place les nouvelles empreintes au plus près des composants auxquels elles sont
     reliées, à un endroit libre (cours, pistes et vias existantes évitées) ;
  3. met à jour l'équipotentielle de chaque pastille et le lien avec le schéma ;
  4. efface les pistes des seules équipotentielles modifiées (et celles qui touchaient
     les empreintes retirées ou remplacées) ;
  5. option --router <freerouting.jar> : route uniquement ces équipotentielles avec
     Freerouting, tout le routage existant étant verrouillé ; puis vias de masse et DRC.

Usage : /usr/bin/python3 maj_pcb.py [--router <freerouting.jar>]
"""
import math
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(ICI, "..", "netlist"))
import gen_netlist                 # noqa: E402
from empreintes import EMPREINTES  # noqa: E402
import route_auto                  # noqa: E402

PCB = os.path.join(ICI, "alarme32", "alarme32.kicad_pcb")
BIBLI = os.path.join(ICI, "alarme32", "alarme32.pretty")
mm, FMM = pcbnew.ToMM, pcbnew.FromMM


def chemins_schema():
    from sexpr import parse, find, findall
    net = os.path.join(tempfile.mkdtemp(), "sch.net")
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net,
                    os.path.join(ICI, "alarme32", "alarme32.kicad_sch")], capture_output=True, check=True)
    out = {}
    for comp in findall(find(parse(open(net, encoding="utf-8").read())[0], "components"), "comp"):
        ts = find(comp, "tstamps") or find(comp, "tstamp")
        out[str(find(comp, "ref")[1])] = str(find(find(comp, "sheetpath"), "tstamps")[1]) + str(ts[1])
    return out


def bbox_mm(item):
    b = item.GetBoundingBox()
    return mm(b.GetLeft()), mm(b.GetTop()), mm(b.GetRight()), mm(b.GetBottom())


def cour(fp):
    bb = None
    for it in fp.GraphicalItems():
        if it.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            b = it.GetBoundingBox()
            if bb is None:
                bb = b
            else:
                bb.Merge(b)
    if bb is None:
        bb = fp.GetBoundingBox(False, False)
    return mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())


ETAT = os.path.join(tempfile.gettempdir(), "maj_pcb_etat.json")


def charger_etat():
    import json
    return json.load(open(ETAT)) if os.path.exists(ETAT) else {"a_reroute": [], "zones": []}


def sauver_etat(e):
    import json
    json.dump(e, open(ETAT, "w"))


def charger_fp(c, chemins):
    nom = EMPREINTES[c.empreinte][1]
    fp = pcbnew.FootprintLoad(BIBLI, nom)
    fp.SetFPID(pcbnew.LIB_ID("alarme32", nom))
    fp.SetReference(c.ref)
    fp.SetValue(c.valeur)
    if c.ref in chemins:
        fp.SetPath(pcbnew.KIID_PATH(chemins[c.ref]))
    return fp


def etape_retirer():
    """1. Empreintes retirées de la description."""
    B, e = gen_netlist.B, charger_etat()
    board = pcbnew.LoadBoard(PCB)
    refs = [f.GetReference() for f in board.GetFootprints()]
    for ref in sorted(r for r in refs if not r.startswith("H") and r not in B.composants):
        fp = board.FindFootprintByReference(ref)
        for p in fp.Pads():
            if p.GetNetname():
                e["a_reroute"].append(p.GetNetname())
            e["zones"].append(bbox_mm(p))
        board.Remove(fp)
        print(f"Retiré : {ref}")
    pcbnew.SaveBoard(PCB, board)
    sauver_etat(e)


def etape_remplacer():
    """2. Boîtiers changés : remplacement sur place (un seul par processus)."""
    B, e = gen_netlist.B, charger_etat()
    board = pcbnew.LoadBoard(PCB)
    for f in board.GetFootprints():
        ref = f.GetReference()
        if ref.startswith("H") or ref not in B.composants:
            continue
        nom = EMPREINTES[B.composants[ref].empreinte][1]
        if f.GetFPIDAsString().split(":")[-1] != nom:
            for p in f.Pads():
                e["zones"].append(bbox_mm(p))
            neuf = charger_fp(B.composants[ref], chemins_schema())
            neuf.SetOrientation(f.GetOrientation())
            neuf.SetPosition(f.GetPosition())
            board.Remove(f)
            board.Add(neuf)
            pcbnew.SaveBoard(PCB, board)
            sauver_etat(e)
            print(f"Boîtier remplacé : {ref} -> {nom}")
            print("ENCORE")
            return


def etape_ajouter():
    """3. Nouvelles empreintes, placées au plus près de leurs voisins, à un endroit libre."""
    B = gen_netlist.B
    board = pcbnew.LoadBoard(PCB)
    for c in B.composants.values():
        for n in c.net.values():
            if n and n != "?" and board.FindNet(n) is None:
                board.Add(pcbnew.NETINFO_ITEM(board, n))
    presents = {f.GetReference() for f in board.GetFootprints()}
    nouveaux = [c for c in B.composants.values() if c.ref not in presents]
    if not nouveaux:
        return
    obst = [cour(f) for f in board.GetFootprints()]
    for t in board.GetTracks():
        x0, y0, x1, y1 = bbox_mm(t)
        obst.append((x0 - 0.3, y0 - 0.3, x1 + 0.3, y1 + 0.3))
    bord = board.GetBoardEdgesBoundingBox()
    bx0, by0, bx1, by1 = mm(bord.GetLeft()) + 1, mm(bord.GetTop()) + 1, mm(bord.GetRight()) - 1, mm(bord.GetBottom()) - 1
    # position des pastilles existantes par équipotentielle (pour l'ancrage)
    pos_net = {}
    for f in board.GetFootprints():
        for p in f.Pads():
            pos_net.setdefault(p.GetNetname(), []).append((mm(p.GetPosition().x), mm(p.GetPosition().y)))
    # les équipotentielles des pastilles existantes seront mises à jour à l'étape 4 : on part de la description
    for c in B.composants.values():
        if c.ref in presents:
            continue
    libre = lambda r: (r[0] >= bx0 and r[1] >= by0 and r[2] <= bx1 and r[3] <= by1 and
                       all(r[2] <= o[0] or r[0] >= o[2] or r[3] <= o[1] or r[1] >= o[3] for o in obst))
    chemins = chemins_schema()
    for c in nouveaux:
        fp = charger_fp(c, chemins)
        fp.SetPosition(pcbnew.VECTOR2I(0, 0))
        x0, y0, x1, y1 = cour(fp)
        w, h = x1 - x0, y1 - y0
        voisins = []
        for n in set(c.net.values()) - {"GND", "P3V3", "P5V", "VIN", "?", ""}:
            for autre in B.composants.values():
                if autre.ref in presents and n in autre.net.values():
                    f = board.FindFootprintByReference(autre.ref)
                    voisins.append((mm(f.GetPosition().x), mm(f.GetPosition().y)))
        ax, ay = (sum(v[0] for v in voisins) / len(voisins), sum(v[1] for v in voisins) / len(voisins)) \
            if voisins else ((bx0 + bx1) / 2, (by0 + by1) / 2)
        trouve = None
        for i in range(0, 160):
            rayon = i * 0.5
            npts = max(1, int(rayon * 4))
            for k in range(npts):
                ang = 2 * math.pi * k / npts
                cx, cy = ax + rayon * math.cos(ang), ay + rayon * math.sin(ang)
                r = (cx - w / 2 - 0.3, cy - h / 2 - 0.3, cx + w / 2 + 0.3, cy + h / 2 + 0.3)
                if libre(r):
                    trouve = (cx - (x0 + x1) / 2, cy - (y0 + y1) / 2, r)
                    break
            if trouve:
                break
        if not trouve:
            sys.exit(f"Pas de place libre pour {c.ref}")
        fp.SetPosition(pcbnew.VECTOR2I(FMM(trouve[0]), FMM(trouve[1])))
        board.Add(fp)
        obst.append(trouve[2])
        presents.add(c.ref)
        print(f"Ajouté : {c.ref} ({c.valeur}) près de ({ax - 20:.1f} ; {ay - 20:.1f}) mm")
    pcbnew.SaveBoard(PCB, board)


def etape_nets():
    """4. Équipotentielles des pastilles, liens schéma, effacement des pistes concernées."""
    B, e = gen_netlist.B, charger_etat()
    chemins = chemins_schema()
    board = pcbnew.LoadBoard(PCB)
    a_reroute = set(e["a_reroute"])
    for f in board.GetFootprints():
        ref = f.GetReference()
        if ref not in B.composants:
            continue
        c = B.composants[ref]
        if ref in chemins and f.GetPath().AsString() != chemins[ref]:
            f.SetPath(pcbnew.KIID_PATH(chemins[ref]))
        if f.GetValue() != c.valeur:
            f.SetValue(c.valeur)
        for p in f.Pads():
            n = p.GetNumber()
            if n not in c.net:
                continue
            voulu = "" if c.net[n] == "?" else c.net[n]
            if p.GetNetname() != voulu:
                a_reroute |= {x for x in (p.GetNetname(), voulu) if x}
                if voulu and board.FindNet(voulu) is None:
                    board.Add(pcbnew.NETINFO_ITEM(board, voulu))
                p.SetNet(board.FindNet(voulu))
    proteges = {"GND"} | route_auto.ALIMENTATIONS
    effacer = {n for n in a_reroute if n not in proteges}
    zones = e["zones"]
    dans = lambda pt, r: r[0] - 0.05 <= mm(pt.x) <= r[2] + 0.05 and r[1] - 0.05 <= mm(pt.y) <= r[3] + 0.05
    nb = 0
    for t in list(board.GetTracks()):
        if t.GetClass() == "PCB_TRACK":
            touche = any(dans(t.GetStart(), r) or dans(t.GetEnd(), r) for r in zones)
        else:
            touche = any(dans(t.GetPosition(), r) for r in zones)
        if t.GetNetname() in effacer or touche:
            board.Remove(t)
            nb += 1
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    open(os.path.join(tempfile.gettempdir(), "maj_pcb_nets.txt"), "w").write("\n".join(sorted(effacer)))
    print(f"{nb} pistes/vias effacées ; à re-router : {', '.join(sorted(effacer)) or 'aucune'}")


def main():
    if os.path.exists(ETAT):
        os.remove(ETAT)
    lancer = lambda *a: subprocess.run([sys.executable, __file__] + list(a), check=True, capture_output=True, text=True).stdout
    afficher = lambda s: print("\n".join(l for l in s.splitlines() if l != "ENCORE"))
    afficher(lancer("--etape", "retirer"))
    while True:
        out = lancer("--etape", "remplacer")
        afficher(out)
        if "ENCORE" not in out:
            break
    afficher(lancer("--etape", "ajouter"))
    afficher(lancer("--etape", "nets"))
    if "--router" in sys.argv:
        jar = sys.argv[sys.argv.index("--router") + 1]
        afficher(lancer("--router-seulement", jar))
        afficher(subprocess.run([sys.executable, os.path.join(ICI, "route_auto.py"), "--vias-masse"],
                                check=True, capture_output=True, text=True).stdout)


def router(jar, nets):
    """Route uniquement `nets` ; tout le cuivre existant est verrouillé (type protect)."""
    tmp = tempfile.mkdtemp()
    dsn, ses = os.path.join(tmp, "maj.dsn"), os.path.join(tmp, "maj.ses")
    pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard(PCB), dsn)
    txt = open(dsn, encoding="utf-8").read()
    txt = re.sub(r"(\(layer In1\.Cu\s+\(type )signal\)", r"\1power)", txt)
    txt = re.sub(r"\(plane GND \(polygon B\.Cu[^)]*\)\)\s*", "", txt)
    a, b = txt.index("  (network"), txt.index("  (wiring")
    # Freerouting doit connaître toutes les équipotentielles déjà câblées (sinon il ne converge pas) ;
    # leurs pistes sont verrouillées et seules celles de `nets` seront importées.
    cablees = set(re.findall(r"\(net (\S+)", txt[b:]))
    garde = [(n, p) for n, p in re.findall(r"\(net (\S+)\s+\(pins ([^)]*)\)\s*\)", txt[a:b])
             if n.strip('"') in nets or n in cablees]
    lignes = ["  (network"] + [f"    (net {n}\n      (pins {' '.join(p.split())})\n    )" for n, p in garde]
    lignes.append(f'    (class signal "" {" ".join(n for n, _ in garde)}\n      (circuit (use_via Via[0-3]_600:300_um))\n'
                  "      (rule (width 200) (clearance 200))\n    )\n  )\n")
    cablage = txt[b:]
    # Verrouille tout le routage existant
    cablage = re.sub(r"\(wire (\(path [^)]*\))", r"(wire \1 (type protect)", cablage)
    cablage = re.sub(r"(\(via \"[^\"]+\" [-\d.]+ [-\d.]+)", r"\1 (type protect)", cablage)
    txt = txt[:a] + "\n".join(lignes) + cablage
    open(dsn, "w", encoding="utf-8").write(txt)
    env = dict(os.environ, JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 "
               "-Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9")
    cmd = ["java", "-jar", jar, "-de", dsn, "-do", ses, "-mp", "4", "-mt", "2", "-da"]
    if not os.environ.get("DISPLAY"):
        cmd = ["xvfb-run", "-a"] + cmd
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=1200, env=env, cwd=tmp)
    except subprocess.TimeoutExpired:
        print("Freerouting : délai dépassé")
    if not os.path.exists(ses):
        sys.exit("Freerouting n'a pas produit de session")
    # Import des seules nouvelles pistes
    from sexpr import parse, find, findall
    routes = find(parse(open(ses, encoding="utf-8").read())[0], "routes")
    res = find(routes, "resolution")
    ech = {"um": 1e-3, "mm": 1.0, "mil": 0.0254}[str(res[1])] / float(res[2])
    board = pcbnew.LoadBoard(PCB)
    couches = {board.GetLayerName(l): l for l in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)}
    pt = lambda x, y: pcbnew.VECTOR2I(FMM(float(x) * ech), FMM(-float(y) * ech))
    n_seg = n_via = 0
    for net in findall(find(routes, "network_out"), "net"):
        nom = str(net[1])
        if nom not in nets:
            continue
        ni = board.FindNet(nom)
        for w in findall(net, "wire"):
            if any(isinstance(x, list) and x and x[0] == "type" and str(x[1]) == "protect" for x in w):
                continue
            ch = find(w, "path")
            xy = ch[3:]
            pts = [pt(xy[i], xy[i + 1]) for i in range(0, len(xy) - 1, 2)]
            for p0, p1 in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(p0); t.SetEnd(p1); t.SetWidth(FMM(float(ch[2]) * ech))
                t.SetLayer(couches[str(ch[1])]); t.SetNet(ni)
                board.Add(t); n_seg += 1
        for v in findall(net, "via"):
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(pt(v[2], v[3])); via.SetWidth(FMM(0.6)); via.SetDrill(FMM(0.3))
            via.SetViaType(pcbnew.VIATYPE_THROUGH); via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); via.SetNet(ni)
            board.Add(via); n_via += 1
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    print(f"Routage des équipotentielles modifiées : {n_seg} segments, {n_via} vias")


if __name__ == "__main__":
    if "--etape" in sys.argv:
        {"retirer": etape_retirer, "remplacer": etape_remplacer, "ajouter": etape_ajouter,
         "nets": etape_nets}[sys.argv[sys.argv.index("--etape") + 1]]()
    elif "--router-seulement" in sys.argv:
        jar = sys.argv[sys.argv.index("--router-seulement") + 1]
        nets = set(open(os.path.join(tempfile.gettempdir(), "maj_pcb_nets.txt")).read().split())
        router(jar, nets)
    else:
        main()
