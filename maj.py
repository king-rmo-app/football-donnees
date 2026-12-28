"""Exécuté par GitHub : matchs, probabilités et résultats -> donnees.json"""
import csv
import io
import json
import os
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from math import exp, factorial
from pathlib import Path
from urllib.request import Request, urlopen

CODES = {"PL": "E0", "PD": "SP1", "BL1": "D1", "SA": "I1", "FL1": "F1"}
NOMS = """manchester united=Man United;manchester city=Man City
nottingham=Nott'm Forest;tottenham=Tottenham;brighton=Brighton;leeds=Leeds
everton=Everton;coventry=Coventry;chelsea=Chelsea;arsenal=Arsenal;hull=Hull
brentford=Brentford;newcastle=Newcastle;crystal=Crystal Palace
bournemouth=Bournemouth;sunderland=Sunderland;fulham=Fulham;ipswich=Ipswich
aston villa=Aston Villa;liverpool=Liverpool;atletico=Ath Madrid
athletic=Ath Bilbao;rayo=Vallecano;valencia=Valencia;levante=Levante
sociedad=Sociedad;osasuna=Osasuna;espanyol=Espanol;barcelona=Barcelona
villarreal=Villarreal;sevilla=Sevilla;real madrid=Real Madrid;getafe=Getafe
santander=Santander;malaga=Malaga;elche=Elche;celta=Celta;coruna=La Coruna
betis=Betis;alaves=Alaves;internazionale=Inter;milan=Milan;cagliari=Cagliari
genoa=Genoa;fiorentina=Fiorentina;lazio=Lazio;torino=Torino;venezia=Venezia
roma=Roma;frosinone=Frosinone;monza=Monza;sassuolo=Sassuolo;como=Como
lecce=Lecce;udinese=Udinese;atalanta=Atalanta;parma=Parma;napoli=Napoli
bologna=Bologna;juventus=Juventus;brest=Brest;marseille=Marseille
monaco=Monaco;nice=Nice;lorient=Lorient;auxerre=Auxerre;troyes=Troyes
rennais=Rennes;toulouse=Toulouse;angers=Angers;le mans=Le Mans;lyonnais=Lyon
paris fc=Paris FC;paris saint=Paris SG;havre=Le Havre;lille=Lille
strasbourg=Strasbourg;lens=Lens;bayern=Bayern Munich;dortmund=Dortmund
leverkusen=Leverkusen;leipzig=RB Leipzig;frankfurt=Ein Frankfurt
stuttgart=Stuttgart;freiburg=Freiburg;hoffenheim=Hoffenheim
werder=Werder Bremen;augsburg=Augsburg;wolfsburg=Wolfsburg
monchengladbach=M'gladbach;mainz=Mainz;union berlin=Union Berlin
heidenheim=Heidenheim;pauli=St Pauli;hamburg=Hamburg;koln=FC Koln
schalke=Schalke 04;elversberg=Elversberg;paderborn=Paderborn;bochum=Bochum
kiel=Holstein Kiel"""
PAIRES = [x.split("=") for x in NOMS.replace("\n", ";").split(";")]


def trouver(nom):
    s = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore")
    s = s.decode().lower()
    return next((c for mot, c in PAIRES if mot in s), None)


def lire(url, entetes):
    for essai in range(5):
        try:
            with urlopen(Request(url, headers=entetes), timeout=40) as r:
                return r.read()
        except OSError as e:
            print("Nouvel essai :", e)
            time.sleep(10)
    raise SystemExit(f"Impossible de lire {url}")


def saisons(jour):
    debut = jour.year if jour.month >= 7 else jour.year - 1
    return [f"{a % 100:02d}{(a + 1) % 100:02d}" for a in range(debut - 4, debut + 1)]


def entier(texte):
    try:
        return int(texte)
    except (TypeError, ValueError):
        return None


def charger(code, jour):
    matchs = []
    for saison in saisons(jour):
        brut = lire(f"https://www.football-data.co.uk/mmz4281/{saison}/{code}.csv",
                    {"User-Agent": "Mozilla/5.0"})
        texte = brut.decode("utf-8-sig", errors="replace")
        for r in csv.DictReader(io.StringIO(texte)):
            if not r.get("FTHG") or not r.get("HomeTeam"):
                continue
            fmt = "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y"
            matchs.append({"date": datetime.strptime(r["Date"], fmt),
                           "dom": r["HomeTeam"], "ext": r["AwayTeam"],
                           "bd": int(r["FTHG"]), "be": int(r["FTAG"]),
                           "td": entier(r.get("HST")), "te": entier(r.get("AST"))})
    return sorted(matchs, key=lambda m: m["date"])


def forces(passe, jour):
    """Chaque match compte pour moitié avec ses buts, pour moitié avec ses tirs cadrés."""
    poids = [0.5 ** ((jour - m["date"]).days / 300) for m in passe]
    total = sum(poids)
    buts = sum(w * (m["bd"] + m["be"]) for w, m in zip(poids, passe))
    tirs = sum(w * (m["td"] + m["te"]) for w, m in zip(poids, passe)
               if m["td"] is not None and m["te"] is not None)
    conversion = buts / tirs if tirs else 0
    valeurs = []
    for m in passe:
        d, e = m["bd"], m["be"]
        if conversion and m["td"] is not None and m["te"] is not None:
            d = 0.5 * d + 0.5 * m["td"] * conversion
            e = 0.5 * e + 0.5 * m["te"] * conversion
        valeurs.append((d, e))
    moy_d = sum(w * v[0] for w, v in zip(poids, valeurs)) / total
    moy_e = sum(w * v[1] for w, v in zip(poids, valeurs)) / total
    eq = {}
    for p, m, (bd, be) in zip(poids, passe, valeurs):
        d = eq.setdefault(m["dom"], [0, 0, 0])
        e = eq.setdefault(m["ext"], [0, 0, 0])
        d[0] += p * bd / moy_d
        d[1] += p * be / moy_e
        d[2] += p
        e[0] += p * be / moy_e
        e[1] += p * bd / moy_d
        e[2] += p
    notes = {n: ((a + 5) / (t + 5), (b + 5) / (t + 5))
             for n, (a, b, t) in eq.items()}
    return moy_d, moy_e, notes


def predire(dom, ext, moy_d, moy_e, notes):
    def poisson(k, m):
        return exp(-m) * m ** k / factorial(k)
    ld = moy_d * notes[dom][0] * notes[ext][1]
    le = moy_e * notes[ext][0] * notes[dom][1]
    p = [0, 0, 0]
    for i in range(11):
        for j in range(11):
            p[0 if i > j else 1 if i == j else 2] += poisson(i, ld) * poisson(j, le)
    return [round(x / sum(p), 4) for x in p]


def forme(equipe, passe):
    liste = []
    for m in reversed(passe):
        if equipe not in (m["dom"], m["ext"]):
            continue
        chez = m["dom"] == equipe
        pour, contre = (m["bd"], m["be"]) if chez else (m["be"], m["bd"])
        liste.append({"r": "V" if pour > contre else "N" if pour == contre else "D",
                      "s": f"{pour}-{contre}", "adv": m["ext" if chez else "dom"]})
        if len(liste) == 5:
            break
    return liste


def virgule(x):
    return f"{x:.1f}".replace(".", ",")


def derniers(equipe, passe, nombre, lieu=None):
    """(buts pour, buts contre, tirs pour, tirs contre), du plus récent au plus ancien."""
    liste = []
    for m in reversed(passe):
        if m["dom"] == equipe and lieu in (None, "dom"):
            liste.append((m["bd"], m["be"], m["td"], m["te"]))
        elif m["ext"] == equipe and lieu in (None, "ext"):
            liste.append((m["be"], m["bd"], m["te"], m["td"]))
        if len(liste) == nombre:
            break
    return liste


def bilan(liste):
    v = sum(x[0] > x[1] for x in liste)
    n = sum(x[0] == x[1] for x in liste)
    return f"{v} V, {n} N, {len(liste) - v - n} D"


def analyse(dom, ext, nom_dom, nom_ext, passe):
    lignes = []
    for equipe, nom in ((dom, nom_dom), (ext, nom_ext)):
        l = derniers(equipe, passe, 5)
        if l:
            lignes.append(f"{nom}, {len(l)} derniers matchs : {bilan(l)}, "
                          f"buts {sum(x[0] for x in l)}-{sum(x[1] for x in l)}")
    for equipe, nom, lieu, mot in ((dom, nom_dom, "dom", "à domicile"),
                                   (ext, nom_ext, "ext", "à l'extérieur")):
        l = derniers(equipe, passe, 10, lieu)
        if l:
            lignes.append(f"{nom} {mot} ({len(l)} derniers) : {bilan(l)}, "
                          f"{virgule(sum(x[0] for x in l) / len(l))} but(s) marqué(s) et "
                          f"{virgule(sum(x[1] for x in l) / len(l))} encaissé(s) par match")
    for equipe, nom in ((dom, nom_dom), (ext, nom_ext)):
        l = [x for x in derniers(equipe, passe, 6) if x[2] is not None and x[3] is not None]
        if l:
            lignes.append(f"{nom}, tirs cadrés : {virgule(sum(x[2] for x in l) / len(l))} "
                          f"pour, {virgule(sum(x[3] for x in l) / len(l))} contre par match")
    face = [m for m in reversed(passe) if {m["dom"], m["ext"]} == {dom, ext}][:5]
    if face:
        a = sum((m["bd"] - m["be"]) * (1 if m["dom"] == dom else -1) > 0 for m in face)
        n = sum(m["bd"] == m["be"] for m in face)
        lignes.append(f"Face à face ({len(face)} derniers) : {nom_dom} {a} victoire(s), "
                      f"{n} nul(s), {nom_ext} {len(face) - a - n} victoire(s)")
    return lignes


SPORTS = {"PL": "soccer_epl", "PD": "soccer_spain_la_liga",
          "BL1": "soccer_germany_bundesliga", "SA": "soccer_italy_serie_a",
          "FL1": "soccer_france_ligue_one"}


def nom_cotes(nom):
    """Nom d'équipe tel que l'écrit The Odds API -> nom utilisé par le modèle."""
    s = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore").decode().lower()
    for mot, correct in (("inter milan", "Inter"), ("rennes", "Rennes"), ("lyon", "Lyon")):
        if mot in s:
            return correct
    return trouver(nom)


def extraire(evenement):
    """Cotes 1xBet d'un match : 1, N, 2 et plus / moins de 2,5 buts."""
    c = {}
    for livre in evenement.get("bookmakers", []):
        if livre.get("key") != "onexbet":
            continue
        for marche in livre.get("markets", []):
            for o in marche.get("outcomes", []):
                if marche.get("key") == "h2h":
                    nom = o.get("name")
                    cle = ("1" if nom == evenement.get("home_team") else
                           "2" if nom == evenement.get("away_team") else
                           "N" if nom == "Draw" else None)
                elif marche.get("key") == "totals" and o.get("point") == 2.5:
                    cle = {"Over": "plus", "Under": "moins"}.get(o.get("name"))
                else:
                    cle = None
                if cle:
                    c[cle] = o.get("price")
            c["maj"] = (marche.get("last_update") or c.get("maj")
                        or livre.get("last_update") or "")
    return c if "1" in c else None


def telecharger_cotes(sport, cle):
    url = (f"https://api.the-odds-api.com/v4/sports/{sport}/odds?apiKey={cle}"
           "&bookmakers=onexbet&markets=h2h,totals&oddsFormat=decimal")
    with urlopen(Request(url), timeout=40) as r:
        print("Crédits de cotes restants :", r.headers.get("x-requests-remaining"))
        return json.loads(r.read())


def ajouter_cotes(matchs, ancien, maintenant):
    """Ajoute les cotes. Une panne ici ne bloque jamais le reste de la mise à jour."""
    cle = os.environ.get("ODDS_KEY", "").strip()
    anciennes = {m["id"]: m["cotes"] for m in ancien.get("matchs", []) if m.get("cotes")}
    lus = dict(ancien.get("cotes_maj", {}))
    info = dict(ancien.get("cotes_info", {}))
    for ligue, sport in SPORTS.items():
        liste = [m for m in matchs if m["ligue"] == ligue]
        for m in liste:
            if m["id"] in anciennes:
                m["cotes"] = anciennes[m["id"]]
        # crédits limités : seulement si un match approche, et toutes les 11 h au plus
        proche = any(date_iso(m["date"]) <= maintenant + timedelta(hours=60) for m in liste)
        recent = ligue in lus and maintenant - date_iso(lus[ligue]) < timedelta(hours=11)
        if not cle or not proche or recent:
            continue
        try:
            evenements = telecharger_cotes(sport, cle)
        except Exception as e:  # jamais l'adresse dans le journal : elle contient la clé
            info[ligue] = f"erreur {getattr(e, 'code', type(e).__name__)}"
            print("Cotes indisponibles", ligue, info[ligue])
            continue
        lus[ligue] = maintenant.strftime("%Y-%m-%dT%H:%M:%SZ")
        trouves = 0
        for e in evenements:
            c = extraire(e)
            dom, ext = nom_cotes(e.get("home_team")), nom_cotes(e.get("away_team"))
            if not c or not dom or not ext:
                continue
            for m in liste:
                if (m["_dom"] == dom and m["_ext"] == ext and abs(
                        date_iso(m["date"]) - date_iso(e["commence_time"])) < timedelta(days=2)):
                    m["cotes"] = c
                    trouves += 1
        info[ligue] = f"{trouves} match(s) avec cotes sur {len(evenements)} reçus"
        print("Cotes", ligue, ":", info[ligue])
    for m in matchs:
        m.pop("_dom", None)
        m.pop("_ext", None)
    return lus, info


def date_iso(texte):
    return datetime.fromisoformat(texte.replace("Z", "+00:00"))


def nom_court(equipe):
    return equipe.get("shortName") or equipe.get("name") or "À déterminer"


def logo(equipe):
    url = equipe.get("crest") or ""
    return url[:-4] + ".png" if url.endswith(".svg") else url


def api(debut, fin):
    url = ("https://api.football-data.org/v4/matches?competitions="
           f"PL,PD,BL1,SA,FL1,CL&dateFrom={debut}&dateTo={fin}")
    return json.loads(lire(url, {"X-Auth-Token": os.environ["FOOTBALL_TOKEN"].strip()}))["matches"]


def main():
    maintenant = datetime.now(timezone.utc)
    jour = maintenant.date()
    fichier = Path("historique.json")
    histo = json.loads(fichier.read_text()) if fichier.exists() else {}

    graine = Path("graine.csv")
    ligues = {v: k for k, v in CODES.items()}
    if graine.exists():
        for r in csv.reader(graine.open(encoding="utf-8")):
            if len(r) == 9 and date_iso(r[1]) < date_iso(r[2]):
                histo.setdefault(r[0], {"date": r[2], "ligue": ligues[r[3]],
                                        "dom": r[4], "ext": r[5],
                                        "p": [float(x) for x in r[6:9]]})

    passes = {ligue: charger(code, jour) for ligue, code in CODES.items()}
    modeles = {}
    for ligue, passe in passes.items():
        modeles[ligue] = forces(passe, maintenant.replace(tzinfo=None))
    tout = [m for passe in passes.values() for m in passe]
    tout.sort(key=lambda m: m["date"])

    for m in api(jour - timedelta(days=9), jour):
        h = histo.get(str(m["id"]))
        but = m["score"]["fullTime"]
        if h and m["status"] == "FINISHED" and but["home"] is not None:
            reel = 0 if but["home"] > but["away"] else 1 if but["home"] == but["away"] else 2
            h["score"] = f"{but['home']} - {but['away']}"
            h["ok"] = h["p"].index(max(h["p"])) == reel

    matchs = []
    for m in api(jour, jour + timedelta(days=9)):
        if m["status"] not in ("SCHEDULED", "TIMED") or date_iso(m["utcDate"]) <= maintenant:
            continue
        ligue = m["competition"]["code"]
        dom, ext = m["homeTeam"], m["awayTeam"]
        cd, ce = trouver(dom.get("name")), trouver(ext.get("name"))
        p = None
        if ligue in modeles and cd in modeles[ligue][2] and ce in modeles[ligue][2]:
            p = predire(cd, ce, *modeles[ligue])
            histo[str(m["id"])] = {
                "date": m["utcDate"], "ligue": ligue, "dom": nom_court(dom),
                "ext": nom_court(ext), "p": p}
        matchs.append({"_dom": cd, "_ext": ce, "id": m["id"], "date": m["utcDate"], "ligue": ligue,
                       "dom": nom_court(dom), "ext": nom_court(ext),
                       "ld": logo(dom), "le": logo(ext), "p": p,
                       "analyse": analyse(cd, ce, nom_court(dom), nom_court(ext),
                                          passes[ligue]) if p else [],
                       "fd": forme(cd, tout) if cd else [],
                       "fe": forme(ce, tout) if ce else []})

    resultats = sorted((h for h in histo.values() if "score" in h),
                       key=lambda h: h["date"], reverse=True)[:80]
    matchs.sort(key=lambda m: m["date"])
    sortie = Path("donnees.json")
    ancien = json.loads(sortie.read_text()) if sortie.exists() else {}
    cotes_maj, cotes_info = ajouter_cotes(matchs, ancien, maintenant)
    fichier.write_text(json.dumps(histo, ensure_ascii=False, indent=1))
    Path("donnees.json").write_text(json.dumps(
        {"maj": maintenant.strftime("%Y-%m-%dT%H:%M:%SZ"), "matchs": matchs,
         "resultats": resultats, "cotes_maj": cotes_maj, "cotes_info": cotes_info},
        ensure_ascii=False))
    print(f"{len(matchs)} matchs, {len(resultats)} résultats")


main()
