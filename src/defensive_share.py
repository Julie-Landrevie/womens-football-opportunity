"""Pistes facultatives — Pressing : part de l'équipe par poste, et occasions de défendre par zone.

Le par 90 et le par possession adverse traitent toutes les minutes (ou toute la possession
adverse) comme une occasion égale de défendre. Deux corrections de plus :

A. Part de l'équipe
   Pressions de la joueuse ÷ pressions de son équipe pendant qu'elle est sur le terrain.
   Neutralise la possession et l'intensité du pressing collectif : reste la place de la joueuse
   dans le pressing de son équipe. Même calcul pour les pressions hautes (x ≥ 80 : tiers
   offensif de l'équipe qui presse). Par équipe : part des pressions hautes de chaque poste.

B. Occasions par zone (version simplifiée de l'idée de « Defensive Responsibility », Hudl
   StatsBomb, 2026 ; ce n'est pas leur modèle)
   Occasion = action adverse (passe, conduite, dribble, tir ; hors coups de pied arrêtés) jouée
   pendant que la joueuse est sur le terrain, dans une des 30 zones du terrain (6 × 5).
   Attendu = Σ actions adverses de la zone × taux du poste dans cette zone, le taux étant ce que
   les joueuses de ce poste font en moyenne (actions défensives dans la zone ÷ actions adverses
   dans la zone), quatre ligues réunies, SANS l'équipe de la joueuse. Postes de gauche et de
   droite réunis par symétrie ; taux rapproché de celui du groupe de postes quand il repose sur
   peu d'actions. Résultat : observé ÷ attendu (1 = comme une joueuse moyenne du poste, face aux
   mêmes ballons).

Comparaison des versions : corrélation entre le percentile au sein du poste et la part de
possession de l'équipe, déplacements d'au moins 20 points de percentile, stabilité entre deux
moitiés de matchs. La part de l'équipe est relative à l'équipe par construction : elle ne dit pas
si l'équipe presse beaucoup, seulement qui le fait.
C. Milieux : dans les équipes où ailières et attaquantes font l'essentiel du pressing haut, les
milieux sont-elles moins bien classées en pressions hautes par 90 ?

Entrées : data_raw/<slug>/events, data/processed/player_season_versions_all_2324.csv.
Sorties : data/processed/player_defensive_share_all_2324.csv, outputs/comparaison/tables/
part_pressing_equipes.csv et zone_*.csv, outputs/comparaison/pressing_role_zone.md.
Usage : python src/defensive_share.py [dossier_processed] [dossier_outputs] [dossier_raw]
Données : StatsBomb Open Data. Crédit : « Data: StatsBomb ».
"""
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from analyze_rankings import MOVE, N_BOOT, pct_in_position, spearman
from build_indicators import SET_PIECES, WON
from build_player_match import POSITION_GROUP
from leagues import LEAGUES

HIGH_X = 80.0
NX, NY = 6, 5
N_ZONES = NX * NY
SHRINK = 500          # actions adverses « équivalentes » du groupe de postes ajoutées à chaque taux
OPP_ACTIONS = {"Pass", "Carry", "Dribble", "Shot"}
DEF = ["pressures", "ball_wins"]
FIELD = ["CB", "FB", "DM", "CM", "AM", "W", "FW"]
SEED = 11
VERSIONS = ("p90", "poss", "part", "zone")
V_LABEL = {"p90": "par 90", "poss": "par possession adverse", "part": "part de l'équipe", "zone": "par occasion de zone"}


def zone(x: float, y: float) -> int:
    return min(int(x / 120 * NX), NX - 1) * NY + min(int(y / 80 * NY), NY - 1)


def mirror_zone(z: int) -> int:
    return (z // NY) * NY + (NY - 1 - z % NY)


def fold(position: str, z: int) -> tuple[str, int]:
    """Réunit gauche et droite : un poste de gauche devient son symétrique de droite."""
    if position.startswith("Left "):
        return "Right " + position[5:], mirror_zone(z)
    return position, z


def defensive_kind(e: dict):
    """« pressures », « ball_wins » ou None — mêmes règles que build_indicators.match_counts."""
    t = e["type"]["name"]
    if t == "Pressure":
        return "pressures"
    if t == "Duel":
        d = e["duel"]
        ok = d.get("type", {}).get("name") == "Tackle" and d.get("outcome", {}).get("name") in WON
    elif t == "Interception":
        ok = e["interception"]["outcome"]["name"] in WON
    elif t == "Ball Recovery":
        ok = not (e.get("ball_recovery") or {}).get("recovery_failure")
    else:
        return None
    return "ball_wins" if ok else None


def is_red(e: dict) -> bool:
    card = (e.get("foul_committed") or e.get("bad_behaviour") or {}).get("card", {}).get("name")
    return card in ("Red Card", "Second Yellow")


def scan_match(events: list) -> tuple[Counter, Counter, Counter]:
    """Un passage dans l'ordre du match, en suivant qui est sur le terrain et à quel poste.

    actions[(équipe, joueuse, poste, zone, type)]  actions défensives de la joueuse
    expo[(équipe, joueuse, poste, zone)]           actions adverses jouées devant elle
    team_on[(équipe, joueuse, type)]               actions de l'équipe pendant sa présence
    """
    on, off = {}, {}
    actions, expo, team_on = Counter(), Counter(), Counter()
    for e in events:
        if e.get("period", 0) > 4:
            continue
        t, team = e["type"]["name"], e["team"]["id"]
        if t in ("Starting XI", "Tactical Shift"):
            line = {x["player"]["id"]: x["position"]["name"] for x in e["tactics"]["lineup"]}
            if t == "Starting XI":
                on[team] = line
            else:   # changement de poste, sans faire entrer ni sortir personne
                for pid in on[team]:
                    on[team][pid] = line.get(pid, on[team][pid])
            continue
        pid = e.get("player", {}).get("id")
        mine = on.get(team, {})
        if t == "Substitution":
            pos = mine.pop(pid, None) or off.pop(pid, None) or e.get("position", {}).get("name")
            mine[e["substitution"]["replacement"]["id"]] = pos
            continue
        if t == "Player Off":
            if pid in mine:
                off[pid] = mine.pop(pid)
            continue
        if t == "Player On":
            if pid in off:
                mine[pid] = off.pop(pid)
            continue
        kind = defensive_kind(e)
        if kind and pid in mine and "location" in e:
            keys = [kind]
            if kind == "pressures" and e["location"][0] >= HIGH_X:
                keys.append("high")
            z = zone(*e["location"][:2])
            for k in keys:
                actions[(team, pid, mine[pid], z, k)] += 1
                for p in mine:
                    team_on[(team, p, k)] += 1
        elif t in OPP_ACTIONS and "location" in e:
            if t == "Pass" and e["pass"].get("type", {}).get("name") in SET_PIECES:
                continue
            x, y = e["location"][:2]
            z = zone(120 - x, 80 - y)      # vu par l'équipe qui défend
            for opp, line in on.items():
                if opp != team:
                    for p, pos in line.items():
                        expo[(opp, p, pos, z)] += 1
        if is_red(e):
            mine.pop(pid, None)
    return actions, expo, team_on


def _scan_file(args):
    key, path = args
    a, x, t = scan_match(json.loads(Path(path).read_text(encoding="utf-8")))
    half = int(Path(path).stem) % 2
    return ([(key, half, *k, n) for k, n in a.items()], [(key, half, *k, n) for k, n in x.items()],
            [(key, half, *k, n) for k, n in t.items()])


def scan_all(raw_root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    files = [(k, str(p)) for k, lg in LEAGUES.items()
             for p in sorted((raw_root / lg["slug"] / "events").glob("*.json"))]
    with Pool() as pool:
        parts = pool.map(_scan_file, files, chunksize=8)
    base = ["league", "moitie", "team_id", "player_id"]
    cols = [base + ["position", "zone", "kind", "n"], base + ["position", "zone", "n"], base + ["kind", "n"]]
    out = []
    for i, c in enumerate(cols):
        df = pd.DataFrame([r for p in parts for r in p[i]], columns=c)
        out.append(df.groupby(c[:-1], as_index=False).n.sum())
    return tuple(out)


# ------------------------------------------------------------------ B. attendu par zone
def expected(actions: pd.DataFrame, expo: pd.DataFrame, by=("league", "team_id", "player_id")) -> pd.DataFrame:
    """Actions défensives attendues par joueuse (taux du poste par zone, sans son équipe)."""
    def folded(df):
        f = [fold(p, z) for p, z in zip(df.position, df.zone)]
        return df.assign(fpos=[a for a, _ in f], fzone=[b for _, b in f],
                         group=df.position.map(POSITION_GROUP))
    a, x = folded(actions[actions.kind.isin(DEF)]), folded(expo)
    out = x[list(by)].drop_duplicates().reset_index(drop=True)
    for k in DEF:
        ak = a[a.kind == k]

        def rate_parts(level):
            """Numérateur et dénominateur du taux, équipe de la joueuse retirée."""
            keys = [level, "fzone"]
            num, den = ak.groupby(keys).n.sum(), x.groupby(keys).n.sum()
            tn, td = ak.groupby(["team_id"] + keys).n.sum(), x.groupby(["team_id"] + keys).n.sum()
            idx = td.index
            flat = idx.droplevel("team_id")
            return pd.DataFrame({"num": num.reindex(flat).fillna(0).to_numpy() - tn.reindex(idx).fillna(0).to_numpy(),
                                 "den": den.reindex(flat).to_numpy() - td.to_numpy()}, index=idx)
        p, g = rate_parts("fpos"), rate_parts("group")
        g_rate = (g.num / g.den.where(g.den > 0)).fillna(0)
        m = x.merge(p.reset_index(), on=["team_id", "fpos", "fzone"], how="left")
        m["g_rate"] = g_rate.reindex(pd.MultiIndex.from_frame(m[["team_id", "group", "fzone"]])).fillna(0).to_numpy()
        m["exp"] = m.n * (m.num + SHRINK * m.g_rate) / (m.den + SHRINK)
        out = out.merge(m.groupby(list(by), as_index=False).exp.sum().rename(columns={"exp": f"{k}_exp"}), on=list(by))
        obs = ak.groupby(list(by), as_index=False).n.sum().rename(columns={"n": f"{k}_obs"})
        out = out.merge(obs, on=list(by), how="left").fillna({f"{k}_obs": 0})
        out[f"{k}_zone"] = out[f"{k}_obs"] / out[f"{k}_exp"]
    return out


# ---------------------------------------------------------------- A. part de l'équipe
def shares(actions: pd.DataFrame, team_on: pd.DataFrame, by=("league", "team_id", "player_id")) -> pd.DataFrame:
    by = list(by)
    out = team_on[by].drop_duplicates().reset_index(drop=True)
    for k, name in (("pressures", "pressures"), ("high", "high"), ("ball_wins", "ball_wins")):
        own = actions[actions.kind == k].groupby(by).n.sum()
        tm = team_on[team_on.kind == k].groupby(by).n.sum()
        idx = pd.MultiIndex.from_frame(out[by])
        out[f"{name}_n"] = own.reindex(idx).fillna(0).to_numpy()
        out[f"{name}_part"] = out[f"{name}_n"] / tm.reindex(idx).to_numpy()
    return out


def team_profile(actions: pd.DataFrame, names: pd.Series) -> pd.DataFrame:
    """Part des pressions hautes de chaque équipe qui revient à chaque groupe de postes."""
    h = actions[actions.kind == "high"].assign(group=lambda d: d.position.map(POSITION_GROUP))
    t = h.groupby(["league", "team_id", "group"]).n.sum().unstack(fill_value=0).reindex(columns=["GK"] + FIELD, fill_value=0)
    out = (t.div(t.sum(axis=1), axis=0) * 100)
    out["attaque"] = out[["W", "FW"]].sum(axis=1)
    out["milieu"] = out[["DM", "CM", "AM"]].sum(axis=1)
    out["defense"] = out[["GK", "CB", "FB"]].sum(axis=1)
    out["pressions_hautes"] = t.sum(axis=1)
    out = out.round(1).reset_index()
    out.insert(2, "team", out.team_id.map(names))
    return out.sort_values("attaque", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------- comparaison des versions
def corr_ci(a, b, rng) -> tuple[float, float, float]:
    a, b = np.asarray(a, float), np.asarray(b, float)
    i = rng.integers(0, len(a), (N_BOOT, len(a)))
    v = [np.corrcoef(a[j], b[j])[0, 1] for j in i]
    lo, hi = np.percentile(v, [2.5, 97.5])
    return round(np.corrcoef(a, b)[0, 1], 2), round(lo, 2), round(hi, 2)


def compare(e: pd.DataFrame, rng) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Dépendance à la domination de l'équipe, et déplacements depuis le par possession."""
    dep, moves = [], []
    for k in DEF:
        pct = {v: pct_in_position(e, f"{k}_{v}") for v in VERSIONS}
        for v, p in pct.items():
            r, lo, hi = corr_ci(p, e.team_poss_share, rng)
            dep.append({"indicateur": k, "version": v, "n": len(e), "corr_possession": r, "ic95_bas": lo, "ic95_haut": hi})
        for a, b in (("p90", "poss"), ("p90", "part"), ("p90", "zone"), ("poss", "part"), ("poss", "zone"), ("part", "zone")):
            d = (pct[b] - pct[a]).abs()
            moves.append({"indicateur": k, "de": a, "vers": b, "n": len(e),
                          "spearman": round(spearman(pct[a], pct[b]), 2),
                          "part_bougent_20pts": round(float((d >= MOVE).mean()), 3)})
    return pd.DataFrame(dep), pd.DataFrame(moves)


def build_players(proc: Path, scans) -> pd.DataFrame:
    actions, expo, team_on = scans
    sv = pd.read_csv(proc / "player_season_versions_all_2324.csv")
    ids = pd.concat([pd.read_csv(proc / f"player_match_{lg['slug']}.csv",
                                 usecols=["league", "team_id", "team"]).drop_duplicates() for lg in LEAGUES.values()])
    sv = sv.merge(ids, on=["league", "team"], how="left", validate="many_to_one")
    d = expected(actions, expo).merge(shares(actions, team_on), on=["league", "team_id", "player_id"])
    pl = sv.merge(d, on=["league", "team_id", "player_id"], how="left", validate="one_to_one")
    pl["high_p90"] = pl.high_n / pl.minutes * 90
    for k in DEF:     # contrôle : mêmes comptes que l'étape 2
        assert (pl[f"{k}_obs"].fillna(0) == pl[f"{k}_total"]).all(), k
    return pl


def midfield_test(e: pd.DataFrame, prof: pd.DataFrame, rng) -> dict:
    """Par équipe : part du pressing haut faite par l'attaque, contre rang moyen de ses milieux."""
    pct = pct_in_position(e, "high_p90")
    m = e.assign(pct=pct)[e.position_group.isin(["DM", "CM", "AM"])]
    t = m.groupby("team_id").pct.mean().to_frame().join(prof.set_index("team_id").attaque)
    r, lo, hi = corr_ci(t.attaque, t.pct, rng)
    d = (pct_in_position(e, "high_part") - pct)[m.index]
    return {"equipes": len(t), "milieux": len(m), "r": r, "bas": lo, "haut": hi,
            "bougent": round(float((d.abs() >= MOVE).mean()), 3)}


def halves(scans, e: pd.DataFrame, proc: Path) -> pd.DataFrame:
    """Stabilité : deux moitiés de matchs (identifiant pair / impair), corrélation de rang au sein du poste."""
    actions, expo, team_on = scans
    by = ("league", "team_id", "player_id", "moitie")
    d = expected(actions, expo, by).merge(shares(actions, team_on, by), on=list(by))
    pm = pd.concat([pd.read_csv(proc / f"player_match_indicators_{lg['slug']}.csv") for lg in LEAGUES.values()])
    g = pm.assign(moitie=pm.match_id % 2).groupby(list(by))[["minutes_played", "opp_possession_s_on"]].sum().reset_index()
    d = d.merge(g, on=list(by))
    for k in DEF:
        d[f"{k}_p90"] = d[f"{k}_obs"] / d.minutes_played
        d[f"{k}_poss"] = d[f"{k}_obs"] / d.opp_possession_s_on
    d = d.merge(e[["league", "team_id", "player_id", "position_group"]], on=["league", "team_id", "player_id"])
    rows = []
    for k in DEF:
        for v in VERSIONS:
            w = d.pivot_table(index=["league", "team_id", "player_id", "position_group"], columns="moitie",
                              values=f"{k}_{v}").dropna().reset_index()
            rows.append({"indicateur": k, "version": v, "n": len(w),
                         "rho": round(spearman(pct_in_position(w, 0), pct_in_position(w, 1)), 2)})
    return pd.DataFrame(rows)


def fr(x: float, dec: int = 2, sign: bool = False) -> str:
    return f"{x:{'+' if sign else ''}.{dec}f}".replace(".", ",").replace("-", "−")


def summary(e, prof, dep, moves, stab, mid) -> str:
    name = {"pressures": "pressions", "ball_wins": "ballons gagnés"}
    lines = ["# Pressing : part de l'équipe par poste et occasions de défendre par zone", "",
             f"Quatre ligues 2023/24, {len(e)} joueuses de champ (au moins 5 matchs de 60 min). Data: StatsBomb.", "",
             "## Qui fait le pressing haut ?", "",
             "Part des pressions dans le tiers offensif qui revient aux ailières et attaquantes : "
             f"de {fr(prof.attaque.min(), 0)} % à {fr(prof.attaque.max(), 0)} % selon l'équipe "
             f"(médiane {fr(prof.attaque.median(), 0)} %). Dépend aussi du système de jeu (un 3-5-2 n'a pas d'ailières).", "",
             "| Équipe | défense | milieu | attaque |", "|---|---|---|---|"]
    show = pd.concat([prof.head(5), prof.tail(5)])
    lines += [f"| {r.team} | {fr(r.defense, 0)} % | {fr(r.milieu, 0)} % | {fr(r.attaque, 0)} % |" for r in show.itertuples()]
    lines += ["", "(cinq équipes où l'attaque pèse le plus, puis cinq où elle pèse le moins ; toutes dans tables/part_pressing_equipes.csv)", "",
              f"Milieux : corrélation entre la part de l'attaque et le rang moyen des milieux en pressions hautes par 90 = "
              f"{fr(mid['r'])} [{fr(mid['bas'])} ; {fr(mid['haut'])}] sur {mid['equipes']} équipes. "
              f"{fr(mid['bougent'] * 100, 0)} % des {mid['milieux']} milieux bougent d'au moins 20 points de percentile "
              "entre pressions hautes par 90 et part de l'équipe.", "",
              "## Les quatre façons de compter", "",
              "| Indicateur | Version | lien avec la possession de l'équipe [IC 95 %] | stabilité (deux moitiés de matchs) |", "|---|---|---|---|"]
    st = stab.set_index(["indicateur", "version"]).rho
    lines += [f"| {name[r.indicateur]} | {V_LABEL[r.version]} | {fr(r.corr_possession, 2, True)} "
              f"[{fr(r.ic95_bas, 2, True)} ; {fr(r.ic95_haut, 2, True)}] | {fr(st[(r.indicateur, r.version)])} |" for r in dep.itertuples()]
    lines += ["", "| Indicateur | De | Vers | corrélation de rang | bougent d'au moins 20 points |", "|---|---|---|---|---|"]
    lines += [f"| {name[r.indicateur]} | {V_LABEL[r.de]} | {V_LABEL[r.vers]} | {fr(r.spearman)} | {fr(r.part_bougent_20pts * 100, 0)} % |"
              for r in moves.itertuples()]
    return "\n".join(lines) + "\n"


def main(proc_dir="data/processed", out_root="outputs", raw_root="data_raw") -> None:
    proc, out = Path(proc_dir), Path(out_root) / "comparaison"
    rng = np.random.default_rng(SEED)
    scans = scan_all(Path(raw_root))
    pl = build_players(proc, scans)
    e = pl[pl.eligible_5x60 & (pl.position_group != "GK")].copy()
    prof = team_profile(scans[0], pl.drop_duplicates("team_id").set_index("team_id").team)
    dep, moves = compare(e, rng)
    stab = halves(scans, e, proc)
    mid = midfield_test(e, prof, rng)
    keep = ["league", "league_name", "player_id", "player", "team", "position_group", "minutes", "team_poss_share",
            "eligible_900", "eligible_5x60"]
    for k in DEF:
        keep += [f"{k}_{c}" for c in ("p90", "poss", "part", "obs", "exp", "zone")]
    keep += ["high_n", "high_p90", "high_part"]
    (out / "tables").mkdir(parents=True, exist_ok=True)
    pl[keep].round(4).to_csv(proc / "player_defensive_share_all_2324.csv", index=False)
    prof.to_csv(out / "tables" / "part_pressing_equipes.csv", index=False)
    dep.to_csv(out / "tables" / "zone_dependance_possession.csv", index=False)
    moves.to_csv(out / "tables" / "zone_deplacements.csv", index=False)
    stab.to_csv(out / "tables" / "zone_stabilite.csv", index=False)
    (out / "pressing_role_zone.md").write_text(summary(e, prof, dep, moves, stab, mid), encoding="utf-8")
    print("écrit :", out / "pressing_role_zone.md")


if __name__ == "__main__":
    main(*sys.argv[1:])
