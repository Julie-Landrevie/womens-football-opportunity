"""Comparer les joueuses à opportunités égales — application Streamlit (français / anglais, clair / sombre).

Lancer : streamlit run streamlit_app.py
Données : data/processed/player_season_versions_all_2324.csv et outputs/comparaison/tables/
(produits par les scripts de src/). Data: StatsBomb.
"""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from jl_ui import C, altair_style, footer, fr_num, header, kpi, setup, t

ROOT = Path(__file__).resolve().parent

setup("Comparer à opportunités égales", "Comparing on equal opportunities", icon="⚽")

INDICATORS = {"npxg": ("xG hors penalties", "Non-penalty xG"),
              "xa": ("xA (passes avant un tir)", "xA (passes leading to a shot)"),
              "prog": ("Actions progressives", "Progressive actions"),
              "pressures": ("Pressions", "Pressures"),
              "ball_wins": ("Ballons gagnés", "Ball wins")}
SHORT = {"npxg": ("xG hors penalties", "non-penalty xG"), "xa": ("xA", "xA"),
         "prog": ("actions progressives", "progressive actions"), "pressures": ("pressions", "pressures"),
         "ball_wins": ("ballons gagnés", "ball wins")}
DEFENSIVE = {"pressures", "ball_wins"}
VERSIONS = {"total": ("Total saison", "Season total"), "p90": ("Par 90 minutes", "Per 90 minutes"),
            "poss": ("Par possession", "Per possession"), "adj": ("Ajusté adversaire", "Opponent-adjusted")}
POSITIONS = {"CB": ("Défenseures centrales", "Centre-backs"), "FB": ("Latérales", "Full-backs"),
             "DM": ("Milieux défensives", "Defensive midfielders"), "CM": ("Milieux centrales", "Central midfielders"),
             "AM": ("Milieux offensives", "Attacking midfielders"), "W": ("Ailières", "Wingers"),
             "FW": ("Attaquantes", "Forwards")}
THRESHOLDS = {"eligible_5x60": ("Au moins 5 matchs de 60 min (seuil SkillCorner)", "At least 5 matches of 60 min (SkillCorner threshold)"),
              "eligible_900": ("Au moins 900 minutes", "At least 900 minutes")}
LEAGUE_ORDER = ["FA WSL", "Frauen-Bundesliga", "Liga F", "Serie A Women"]
ALL = "__all__"


def L(d: dict, k: str) -> str:
    return t(*d[k])


def version_help(k: str, v: str) -> str:
    if v == "poss":
        return (t("par 30 min de possession adverse", "per 30 min of opponent possession") if k in DEFENSIVE
                else t("par 30 min de possession de l’équipe", "per 30 min of team possession"))
    return {"total": t("sur la saison", "over the season"), "p90": t("par 90 minutes jouées", "per 90 minutes played"),
            "adj": t("par 90 minutes, ajusté au niveau des adversaires affrontés",
                     "per 90 minutes, adjusted for the opponents faced")}[v]


@st.cache_data
def load_players() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data/processed/player_season_versions_all_2324.csv")


@st.cache_data
def load_shares() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data/processed/player_defensive_share_all_2324.csv")


@st.cache_data
def load_table(name: str) -> pd.DataFrame:
    return pd.read_csv(ROOT / "outputs/comparaison/tables" / f"{name}.csv")


def percentiles(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        out[f"pct_{c}"] = out.groupby("position_group")[c].rank(pct=True) * 100
    return out


players = load_players()

with st.sidebar:
    st.markdown(f"### {t('Sélection', 'Selection')}")
    league = st.selectbox(t("Championnat (2023/24)", "League (2023/24)"), [ALL] + LEAGUE_ORDER,
                          format_func=lambda x: t("Les 4 championnats", "All 4 leagues") if x == ALL else x)
    pos = st.selectbox(t("Poste", "Position"), list(POSITIONS), format_func=lambda k: L(POSITIONS, k),
                       index=list(POSITIONS).index("CM"))
    ind = st.selectbox(t("Indicateur", "Indicator"), list(INDICATORS), format_func=lambda k: L(INDICATORS, k),
                       index=list(INDICATORS).index("pressures"))
    v_from = st.selectbox(t("Comparer…", "Compare…"), list(VERSIONS), format_func=lambda k: L(VERSIONS, k), index=1)
    others = [v for v in VERSIONS if v != v_from]
    v_to = st.selectbox(t("… avec", "… with"), others, format_func=lambda k: L(VERSIONS, k),
                        index=others.index("poss") if "poss" in others else 0)
    thr = st.radio(t("Joueuses retenues", "Players included"), list(THRESHOLDS), format_func=lambda k: L(THRESHOLDS, k))
    st.caption(t("Percentiles calculés au sein du poste, parmi les joueuses retenues",
                 "Percentiles computed within position, among the players included")
               + (t(" des quatre championnats réunis (sans correction du niveau de chaque championnat).",
                    " of all four leagues pooled (no adjustment for league strength).") if league == ALL
                  else t(f" de {league}.", f" of {league}.")))

header(t("Comparer à opportunités égales", "Comparing on equal opportunities"),
       t("Le classement d’une joueuse change-t-il quand on tient compte de ses opportunités : temps de jeu, possession "
         "de son équipe, adversaires ? Football féminin, quatre championnats 2023/24, données StatsBomb.",
         "Does a player’s ranking change once her opportunities are taken into account: playing time, team "
         "possession, opponents? Women’s football, four 2023/24 leagues, StatsBomb data."))

tab_rank, tab_player, tab_sub, tab_press, tab_method = st.tabs(
    [t("Classements", "Rankings"), t("Fiche joueuse", "Player card"), t("Entrer en jeu", "Coming off the bench"),
     t("Qui presse ?", "Who presses?"), t("Méthode et limites", "Method and limits")])

sel = players[(players.position_group != "GK") & players[thr]]
if league != ALL:
    sel = sel[sel.league_name == league]
col_a, col_b = f"{ind}_{v_from}", f"{ind}_{v_to}"
name_a, name_b = L(VERSIONS, v_from), L(VERSIONS, v_to)

# ------------------------------------------------------------------------- classements
with tab_rank:
    p = percentiles(sel, [col_a, col_b])
    g = p[p.position_group == pos].copy()
    g["delta"] = g[f"pct_{col_b}"] - g[f"pct_{col_a}"]
    moved_all = (p[f"pct_{col_b}"] - p[f"pct_{col_a}"]).abs() >= 20
    rho = p[col_a].rank().corr(p[col_b].rank())

    c1, c2, c3 = st.columns(3)
    kpi(c1, str(len(g)), t(f"{L(POSITIONS, pos).lower()} retenues", f"{L(POSITIONS, pos).lower()} included"))
    kpi(c2, fr_num(moved_all.mean() * 100, 0, pct=True),
        t("des joueuses (tous postes) bougent d’au moins 20 points de percentile",
          "of players (all positions) move by at least 20 percentile points"), accent=True)
    kpi(c3, fr_num(rho, 2), t(f"corrélation de rang entre « {name_a.lower()} » et « {name_b.lower()} »",
                              f"rank correlation between “{name_a.lower()}” and “{name_b.lower()}”"))

    st.markdown(f"### {L(INDICATORS, ind)}{t(' :', ':')} {name_a.lower()} {t('contre', 'vs')} {name_b.lower()}")
    st.caption(t(f"Chaque point est une joueuse. Sur la diagonale, son rang ne change pas ; au-dessus, elle gagne des "
                 f"places quand on passe de « {version_help(ind, v_from)} » à « {version_help(ind, v_to)} ». "
                 "Couleur : part de possession de son équipe pendant qu’elle était sur le terrain.",
                 f"Each dot is a player. On the diagonal her rank does not change; above it, she gains places when "
                 f"moving from “{version_help(ind, v_from)}” to “{version_help(ind, v_to)}”. "
                 "Colour: her team’s share of possession while she was on the pitch."))
    if len(g) < 5:
        st.info(t("Trop peu de joueuses pour ce poste avec cette sélection.", "Too few players for this position with this selection."))
    else:
        g["equipe_possession"] = (g.team_poss_share * 100).round(0)
        g["pa"] = g[f"pct_{col_a}"].round(0)
        g["pb"] = g[f"pct_{col_b}"].round(0)
        poss_t = t("Possession de l’équipe (%)", "Team possession (%)")
        diag = alt.Chart(pd.DataFrame({"x": [0, 100], "y": [0, 100]})).mark_line(
            color=C["compare"], strokeDash=[4, 4]).encode(x="x", y="y")
        pts = alt.Chart(g).mark_circle(size=110, opacity=0.9).encode(
            x=alt.X("pa:Q", title=t("Percentile — ", "Percentile — ") + name_a.lower(), scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("pb:Q", title=t("Percentile — ", "Percentile — ") + name_b.lower(), scale=alt.Scale(domain=[0, 100])),
            color=alt.Color("equipe_possession:Q", title=poss_t, scale=alt.Scale(range=[C["compare"], C["teal"]])),
            tooltip=[alt.Tooltip("player:N", title=t("Joueuse", "Player")), alt.Tooltip("team:N", title=t("Équipe", "Team")),
                     alt.Tooltip("league_name:N", title=t("Championnat", "League")),
                     alt.Tooltip("minutes:Q", title="Minutes", format=".0f"),
                     alt.Tooltip("equipe_possession:Q", title=poss_t),
                     alt.Tooltip("pa:Q", title=name_a), alt.Tooltip("pb:Q", title=name_b)])
        st.altair_chart(altair_style((diag + pts).properties(height=480)), width="stretch", theme="streamlit")

        show = ["player", "team", "league_name", "minutes", "team_poss_share", col_a, f"pct_{col_a}",
                col_b, f"pct_{col_b}", "delta"]
        pct1, pct2 = t("Percentile", "Percentile"), t("Percentile ", "Percentile ")
        names = {"player": t("Joueuse", "Player"), "team": t("Équipe", "Team"), "league_name": t("Championnat", "League"),
                 "minutes": "Minutes", "team_poss_share": t("Possession équipe", "Team possession"), col_a: name_a,
                 f"pct_{col_a}": pct1, col_b: name_b, f"pct_{col_b}": pct2, "delta": t("Écart (points)", "Change (points)")}
        fmt = {"Minutes": "{:.0f}", names["team_poss_share"]: "{:.0%}", name_a: "{:.2f}", pct1: "{:.0f}",
               name_b: "{:.2f}", pct2: "{:.0f}", names["delta"]: "{:+.0f}"}
        up, down = st.columns(2)
        with up:
            st.markdown(f"**{t('Gagnent le plus de places', 'Gain the most places')}**")
            st.dataframe(g.nlargest(8, "delta")[show].rename(columns=names).style.format(fmt),
                         hide_index=True, width="stretch")
        with down:
            st.markdown(f"**{t('Perdent le plus de places', 'Lose the most places')}**")
            st.dataframe(g.nsmallest(8, "delta")[show].rename(columns=names).style.format(fmt),
                         hide_index=True, width="stretch")
        with st.expander(t(f"Classement complet des {L(POSITIONS, pos).lower()} ({len(g)})",
                           f"Full ranking of {L(POSITIONS, pos).lower()} ({len(g)})")):
            st.dataframe(g.sort_values(col_b, ascending=False)[show].rename(columns=names).style.format(fmt),
                         hide_index=True, width="stretch")

# ------------------------------------------------------------------------ fiche joueuse
with tab_player:
    pool = percentiles(sel, [f"{k}_{v}" for k in INDICATORS for v in VERSIONS])
    cand = pool[pool.position_group == pos].sort_values("minutes", ascending=False)
    if cand.empty:
        st.info(t("Aucune joueuse pour cette sélection.", "No player for this selection."))
    else:
        labels = {i: f"{r.player} — {r.team} ({r.league_name})" for i, r in cand.iterrows()}
        who = st.selectbox(t(f"Joueuse ({L(POSITIONS, pos).lower()}, triées par minutes)",
                             f"Player ({L(POSITIONS, pos).lower()}, sorted by minutes)"), list(labels),
                           format_func=labels.get)
        r = cand.loc[who]
        c1, c2, c3, c4 = st.columns(4)
        kpi(c1, fr_num(r.minutes, 0), t("minutes jouées", "minutes played"))
        kpi(c2, f"{int(r.starts)} / {int(r.matches)}", t("titularisations / matchs", "starts / matches"))
        kpi(c3, fr_num(r.team_poss_share * 100, 0, pct=True), t("possession de son équipe quand elle joue",
                                                               "her team’s possession when she plays"))
        kpi(c4, fr_num(r[f"{ind}_{v_to}"], 2), f"{L(SHORT, ind)} — {name_b.lower()}")
        st.markdown(f"### {t('Percentiles parmi les', 'Percentiles among')} {L(POSITIONS, pos).lower()} : "
                    f"{name_a.lower()} {t('contre', 'vs')} {name_b.lower()}")
        rows = []
        for k in INDICATORS:
            for v in (v_from, v_to):
                rows.append({"ind": L(INDICATORS, k), "ver": L(VERSIONS, v), "pct": round(r[f"pct_{k}_{v}"], 0)})
        order = [L(INDICATORS, k) for k in INDICATORS]
        bars = alt.Chart(pd.DataFrame(rows)).mark_bar(height=14, cornerRadiusEnd=3).encode(
            y=alt.Y("ind:N", sort=order, title=None),
            yOffset=alt.YOffset("ver:N", sort=[name_a, name_b]),
            x=alt.X("pct:Q", scale=alt.Scale(domain=[0, 100]), title=t("Percentile au sein du poste", "Percentile within position")),
            color=alt.Color("ver:N", sort=[name_a, name_b], scale=alt.Scale(range=[C["compare"], C["teal"]]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=[alt.Tooltip("ind:N", title=t("Indicateur", "Indicator")), alt.Tooltip("ver:N", title="Version"),
                     alt.Tooltip("pct:Q", title="Percentile")])
        st.altair_chart(altair_style(bars.properties(height=330)), width="stretch", theme="streamlit")
        st.caption(t("Gris : première version choisie ; vert d’eau : seconde. Changer les versions dans le menu de gauche.",
                     "Grey: first version chosen; teal: second. Change the versions in the left menu."))

# ----------------------------------------------------------------------- entrer en jeu
with tab_sub:
    st.markdown(f"### {t('Une remplaçante produit plus par minute que la même joueuse titulaire', 'A substitute produces more per minute than the same player as a starter')}")
    st.markdown(t(
        "Le par 90 compare des minutes qui ne se valent pas. Pour le vérifier sans mélanger les joueuses ni les "
        "moments du match, on compare **chaque joueuse à elle-même** : ses matchs où elle entre à partir de la 65e "
        "minute, contre ses matchs complets **sur la même fenêtre** (65e minute → fin). 200 joueuses de champ des "
        "quatre championnats, au moins 3 matchs de chaque.",
        "Per-90 figures compare minutes that are not alike. To check it without mixing players or match phases, "
        "**each player is compared with herself**: matches where she comes on from the 65th minute, against her "
        "full matches **over the same window** (65th minute → end). 200 outfield players from the four leagues, "
        "at least 3 matches of each."))
    sw = load_table("meme_fenetre")
    pooled = sw[sw.perimetre == "4 ligues"].set_index("indicateur")
    cols = st.columns(len(INDICATORS))
    for c, k in zip(cols, INDICATORS):
        r = pooled.loc[k]
        kpi(c, "×" + fr_num(r.ratio, 2), f"{L(SHORT, k)}<br>{t('IC 95 %', '95% CI')} {fr_num(r.ic95_bas, 2)} "
            f"{t('à', 'to')} {fr_num(r.ic95_haut, 2)}", accent=(k == "pressures"))
    k_sel = st.selectbox(t("Indicateur à détailler par championnat", "Indicator to break down by league"),
                         list(INDICATORS), format_func=lambda k: L(INDICATORS, k),
                         index=list(INDICATORS).index("pressures"), key="k_sub")
    d = sw[sw.indicateur == k_sel].copy()
    pooled_name = t("4 championnats réunis", "All 4 leagues pooled")
    d["perim"] = d.perimetre.replace({"4 ligues": pooled_name})
    order = [pooled_name] + LEAGUE_ORDER
    base = alt.Chart(d).encode(y=alt.Y("perim:N", sort=order, title=None))
    rule = base.mark_rule(color=C["compare"], strokeWidth=3).encode(
        x=alt.X("ic95_bas:Q", title=t("Ratio entrée tardive / titulaire (même fenêtre)",
                                       "Late substitute / starter ratio (same window)"),
                scale=alt.Scale(zero=False, nice=False, domain=[min(0.8, d.ic95_bas.min() - 0.05), d.ic95_haut.max() + 0.05])),
        x2="ic95_haut:Q")
    dots = base.mark_circle(size=160).encode(
        x="ratio:Q",
        color=alt.condition(alt.datum.perim == pooled_name, alt.value(C["rust"]), alt.value(C["teal"])),
        tooltip=[alt.Tooltip("perim:N", title=t("Périmètre", "Scope")), alt.Tooltip("joueuses:Q", title=t("Joueuses", "Players")),
                 alt.Tooltip("ratio:Q", title="Ratio"), alt.Tooltip("ic95_bas:Q", title=t("IC bas", "CI low")),
                 alt.Tooltip("ic95_haut:Q", title=t("IC haut", "CI high"))])
    one = alt.Chart(pd.DataFrame({"x": [1]})).mark_rule(color=C["muted"], strokeDash=[4, 4]).encode(x="x:Q")
    st.altair_chart(altair_style((rule + dots + one).properties(height=260)), width="stretch", theme="streamlit")
    st.caption(t("Point : ratio global ; trait : intervalle de confiance à 95 % (bootstrap sur les joueuses). "
                 "À droite de la ligne pointillée, la joueuse produit plus en entrant qu’en jouant tout le match. "
                 "Les championnats seuls comptent 26 à 101 joueuses : intervalles plus larges.",
                 "Dot: overall ratio; line: 95% confidence interval (bootstrap over players). Right of the dashed "
                 "line, the player produces more when coming on than when playing the full match. Single leagues "
                 "have 26 to 101 players: wider intervals."))

    # --- état du score
    st.markdown(f"### {t('Et l’état du score ?', 'What about the game state?')}")
    shares = load_table("etat_du_score_temps").set_index("groupe")
    es = load_table("etat_du_score_entree")
    std = es[(es.indicateur == "pressures") & (es.comparaison == "standardisé sur l'état du score")].iloc[0]
    sub_sh, sta_sh = shares.loc["entree_tardive"], shares.loc["titulaire_fenetre"]
    st.markdown(t(
        f"Une remplaçante entre-t-elle surtout quand son équipe est menée, ce qui la pousserait à presser ? Non : "
        f"sur la fenêtre 65e → fin, les entrées tardives se jouent menées {fr_num(sub_sh.menee, 1)} % du temps, "
        f"contre {fr_num(sta_sh.menee, 1)} % pour les mêmes joueuses quand elles jouent tout le match "
        f"(à égalité {fr_num(sub_sh.egalite, 1)} % contre {fr_num(sta_sh.egalite, 1)} %, devant "
        f"{fr_num(sub_sh.devant, 1)} % contre {fr_num(sta_sh.devant, 1)} %). À état du score égal, l’écart en "
        f"pressions reste le même : ×{fr_num(std.ratio, 2)} (IC 95 % {fr_num(std.ic95_bas, 2)} à "
        f"{fr_num(std.ic95_haut, 2)}).",
        f"Does a substitute mostly come on when her team is trailing, which would push her to press? No: over the "
        f"65th minute → end window, late substitutes play {sub_sh.menee:.1f}% of the time trailing, against "
        f"{sta_sh.menee:.1f}% for the same players when they play the full match (level {sub_sh.egalite:.1f}% vs "
        f"{sta_sh.egalite:.1f}%, ahead {sub_sh.devant:.1f}% vs {sta_sh.devant:.1f}%). At equal game state, the "
        f"pressing gap stays the same: ×{std.ratio:.2f} (95% CI {std.ic95_bas:.2f} to {std.ic95_haut:.2f})."))
    k_es = st.selectbox(t("Indicateur", "Indicator"), list(INDICATORS), format_func=lambda k: L(INDICATORS, k),
                        index=list(INDICATORS).index("pressures"), key="k_score")
    state_names = {"équipe menée": t("Équipe menée", "Trailing"), "équipe à égalité": t("À égalité", "Level"),
                   "équipe devant": t("Équipe devant", "Ahead"),
                   "standardisé sur l'état du score": t("Tous états, standardisé", "All states, standardised")}
    d2 = es[(es.indicateur == k_es) & es.comparaison.isin(list(state_names))].copy()
    d2["etat"] = d2.comparaison.map(state_names)
    order2 = list(state_names.values())
    base2 = alt.Chart(d2).encode(y=alt.Y("etat:N", sort=order2, title=None))
    rule2 = base2.mark_rule(color=C["compare"], strokeWidth=3).encode(
        x=alt.X("ic95_bas:Q", title=t("Ratio entrée tardive / titulaire (même fenêtre, même état du score)",
                                       "Late substitute / starter ratio (same window, same game state)"),
                scale=alt.Scale(zero=False, nice=False, domain=[min(0.6, d2.ic95_bas.min() - 0.05), d2.ic95_haut.max() + 0.05])),
        x2="ic95_haut:Q")
    dots2 = base2.mark_circle(size=160).encode(
        x="ratio:Q",
        color=alt.condition(alt.datum.etat == order2[-1], alt.value(C["rust"]), alt.value(C["teal"])),
        tooltip=[alt.Tooltip("etat:N", title=t("État du score", "Game state")), alt.Tooltip("ratio:Q", title="Ratio"),
                 alt.Tooltip("ic95_bas:Q", title=t("IC bas", "CI low")), alt.Tooltip("ic95_haut:Q", title=t("IC haut", "CI high"))])
    st.altair_chart(altair_style((rule2 + dots2 + one).properties(height=210)), width="stretch", theme="streamlit")
    st.caption(t("État du score vu par l’équipe de la joueuse, recalculé à chaque but (buts contre son camp compris). "
                 "« Standardisé » : ce que la titulaire aurait produit avec la même répartition du temps entre les trois "
                 "états que la remplaçante.",
                 "Game state from the player’s team’s point of view, updated at every goal (own goals included). "
                 "“Standardised”: what the starter would have produced with the same split of time across the three "
                 "states as the substitute."))
    st.markdown(t(
        "**Ce que ça change** : le par 90 d’une remplaçante surestime ce qu’elle ferait sur un match entier, "
        "surtout pour le pressing. Pour comparer une remplaçante et une titulaire, regarder la même fenêtre de "
        "match, ou au moins le signaler. **Ce que ça ne dit pas** : pourquoi (fraîcheur, consigne du staff). Ni "
        "la part de possession de l’équipe ni l’état du score ne l’expliquent : ils sont les mêmes dans les deux cas.",
        "**What it changes**: a substitute’s per-90 figure overstates what she would do over a full match, "
        "especially for pressing. To compare a substitute with a starter, look at the same match window, or at "
        "least flag it. **What it does not say**: why (freshness, staff instructions). Neither the team’s share "
        "of possession nor the game state explains it: they are the same in both cases."))

# ------------------------------------------------------------------------- qui presse ?
with tab_press:
    prof = load_table("part_pressing_equipes")
    codes = dict(players[["league", "league_name"]].drop_duplicates().itertuples(index=False))
    prof["league_name"] = prof.league.map(codes)
    pv = prof if league == ALL else prof[prof.league_name == league]
    st.markdown(f"### {t('Le pressing haut n’est pas confié aux mêmes joueuses partout', 'High pressing is not given to the same players everywhere')}")
    lo_t, hi_t = pv.loc[pv.attaque.idxmin()], pv.loc[pv.attaque.idxmax()]
    st.markdown(t(
        f"Part des pressions dans le tiers offensif qui revient aux ailières et aux attaquantes : de "
        f"{fr_num(lo_t.attaque, 0)}\u00a0% ({lo_t.team}) à {fr_num(hi_t.attaque, 0)}\u00a0% ({hi_t.team}). Le système de jeu compte : "
        "sans ailières, ce sont les latérales et les milieux qui montent.",
        f"Share of final-third pressures made by wingers and forwards: from {lo_t.attaque:.0f}% ({lo_t.team}) to "
        f"{hi_t.attaque:.0f}% ({hi_t.team}). The formation matters: without wingers, full-backs and midfielders step up."))
    lines = {"attaque": t("Ailières et attaquantes", "Wingers and forwards"), "milieu": t("Milieux", "Midfielders"),
             "defense": t("Défense", "Defence")}
    long = pv.melt(id_vars=["team", "league_name"], value_vars=list(lines), var_name="k", value_name="part")
    long["ligne"], long["rang"] = long.k.map(lines), long.k.map({k: i for i, k in enumerate(lines)})
    stack = alt.Chart(long).mark_bar(height=13).encode(
        y=alt.Y("team:N", sort=list(pv.sort_values("attaque", ascending=False).team), title=None,
                axis=alt.Axis(labelLimit=220, labelOverlap=False)),
        x=alt.X("part:Q", stack="zero", scale=alt.Scale(domain=[0, 100], nice=False),
                title=t("Part des pressions hautes de l’équipe (%)", "Share of the team’s high pressures (%)")),
        color=alt.Color("ligne:N", sort=list(lines.values()),
                        scale=alt.Scale(domain=list(lines.values()), range=[C["teal"], C["compare"], C["muted"]]),
                        legend=alt.Legend(orient="top", title=None)),
        order="rang:Q",
        tooltip=[alt.Tooltip("team:N", title=t("Équipe", "Team")), alt.Tooltip("ligne:N", title=t("Ligne", "Line")),
                 alt.Tooltip("part:Q", title="%", format=".0f")])
    st.altair_chart(altair_style(stack.properties(height=20 * len(pv) + 60)), width="stretch", theme="streamlit")

    st.markdown(f"### {t('Quatre façons de compter la même action', 'Four ways to count the same action')}")
    st.markdown(t(
        "Une joueuse d’une équipe dominante a moins de ballons adverses à presser. Le **par 90** la pénalise. Le **par "
        "possession adverse** l’avantage. La **part de l’équipe** (ses pressions ÷ celles de son équipe pendant qu’elle joue) "
        "ne dépend plus de la domination, par construction : elle dit qui presse dans l’équipe, pas si l’équipe presse "
        "beaucoup. L’**occasion de zone** compare ses actions à celles d’une joueuse moyenne de son poste face aux mêmes "
        "ballons adverses, zone par zone : 1,20 = 20 % de plus.",
        "A player in a dominant team has fewer opponent actions to press. **Per 90** penalises her. **Per opponent "
        "possession** favours her. The **team share** (her pressures ÷ her team’s while she is on the pitch) no longer "
        "depends on dominance, by construction: it says who presses within the team, not whether the team presses a lot. "
        "The **zone opportunity** compares her actions with those of an average player in her position facing the same "
        "opponent actions, zone by zone: 1.20 = 20% more."))
    k_pr = st.radio(t("Indicateur", "Indicator"), ["pressures", "ball_wins"], format_func=lambda k: L(INDICATORS, k),
                    horizontal=True, key="k_press")
    dep = load_table("zone_dependance_possession")
    vnames = {"p90": t("Par 90", "Per 90"), "poss": t("Par possession adverse", "Per opponent possession"),
              "part": t("Part de l’équipe", "Team share"), "zone": t("Par occasion de zone", "Per zone opportunity")}
    d3 = dep[dep.indicateur == k_pr].copy()
    d3["ver"] = d3.version.map(vnames)
    base3 = alt.Chart(d3).encode(y=alt.Y("ver:N", sort=list(vnames.values()), title=None, axis=alt.Axis(labelLimit=220)))
    rule3 = base3.mark_rule(color=C["compare"], strokeWidth=3).encode(
        x=alt.X("ic95_bas:Q", scale=alt.Scale(domain=[-0.7, 0.7]),
                title=t("Corrélation avec la possession de l’équipe", "Correlation with team possession")), x2="ic95_haut:Q")
    dots3 = base3.mark_circle(size=160).encode(
        x="corr_possession:Q",
        color=alt.condition(alt.datum.version == "part", alt.value(C["rust"]), alt.value(C["teal"])),
        tooltip=[alt.Tooltip("ver:N", title="Version"), alt.Tooltip("corr_possession:Q", title=t("Corrélation", "Correlation")),
                 alt.Tooltip("ic95_bas:Q", title=t("IC bas", "CI low")), alt.Tooltip("ic95_haut:Q", title=t("IC haut", "CI high"))])
    zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=C["muted"], strokeDash=[4, 4]).encode(x="x:Q")
    st.altair_chart(altair_style((zero + rule3 + dots3).properties(height=210)), width="stretch", theme="streamlit")
    st.caption(t("Quatre championnats, joueuses à au moins 5 matchs de 60 min. À gauche de zéro, la version défavorise les "
                 "joueuses des équipes dominantes ; à droite, elle les favorise. Trait : intervalle de confiance à 95 %.",
                 "Four leagues, players with at least 5 matches of 60 min. Left of zero, the version works against players in "
                 "dominant teams; right of zero, in their favour. Line: 95% confidence interval."))

    ds = load_shares()
    ds = ds[ds[thr] & (ds.position_group != "GK")]
    if league != ALL:
        ds = ds[ds.league_name == league]
    ds = percentiles(ds, [f"{k_pr}_{v}" for v in vnames])
    ds = ds[ds.position_group == pos].sort_values(f"pct_{k_pr}_part", ascending=False)
    st.markdown(f"**{L(POSITIONS, pos)} ({len(ds)}){t(' : percentiles selon la façon de compter', ': percentiles by way of counting')}**")
    heads = {"p90": t("Par 90", "Per 90"), "poss": t("Possession", "Possession"), "part": t("Part équipe", "Team share"),
             "zone": "Zone"}
    cols_p = {"player": t("Joueuse", "Player"), "team": t("Équipe", "Team"),
              **{f"pct_{k_pr}_{v}": n for v, n in heads.items()}, "minutes": "Minutes",
              "league_name": t("Championnat", "League")}
    st.dataframe(ds[list(cols_p)].rename(columns=cols_p).style.format({n: "{:.0f}" for n in ["Minutes", *heads.values()]}),
                 hide_index=True, width="stretch")

# -------------------------------------------------------------------- méthode et limites
with tab_method:
    st.markdown(t("""
### Données
StatsBomb Open Data, quatre championnats féminins 2023/24 : FA WSL (132 matchs), Frauen-Bundesliga (132), Liga F (240),
Serie A Women (130). Joueuses de champ seulement ; gardiennes exclues.

### Opportunités mesurées
- **Temps de jeu** reconstruit à partir des événements (remplacements, expulsions), car les horaires des feuilles de match
  sont faux dans plusieurs matchs.
- **Possession pendant la présence** : du premier au dernier événement de jeu de chaque possession, événements
  administratifs exclus (environ 52 à 57 minutes par match selon le championnat).
- **Niveau des adversaires** : ce que les autres équipes produisent contre chaque adversaire, rapporté à la moyenne du
  championnat (l’équipe de la joueuse est exclue du calcul).

### Les quatre versions
- **Total saison** : somme brute ; mesure d’abord le temps de jeu.
- **Par 90 minutes** : la référence habituelle.
- **Par possession** : offensif par 30 minutes de possession de l’équipe, défensif par 30 minutes de possession adverse.
  Principe repris des indicateurs TIP / OTIP de **SkillCorner** (analyses de Victoria Friss de Kereki), adapté ici à des
  données d’événements.
- **Ajusté adversaire** : par 90, divisé par le niveau moyen des adversaires affrontés.

### Onglet « Qui presse ? »
- **Part de l’équipe** : actions de la joueuse ÷ actions de son équipe pendant qu’elle est sur le terrain.
- **Occasion de zone** : terrain découpé en 30 zones ; dans chacune, actions adverses jouées pendant sa présence × taux
  moyen de son poste dans cette zone (sans son équipe). On divise ce qu’elle a fait par ce total attendu. Version simplifiée
  de l’idée de *Defensive Responsibility* de **Hudl StatsBomb** (2026), sans leur modèle : le placement réel des joueuses
  n’est pas connu, seulement leur poste.

### Ce qu’on retient
- La normalisation par possession reclasse environ **un tiers des joueuses** en pressions, dans les quatre championnats,
  en fonction de la domination de leur équipe ; presque rien en offensif.
- L’ajustement à l’adversaire ne déplace presque personne, même en Serie A où le calendrier est déséquilibré (poules).
- Une remplaçante presse **un tiers de plus** par minute que la même joueuse titulaire, sur la même fenêtre de match,
  et l’état du score ne l’explique pas (×1,33 aussi à état du score égal).
- Aucune version n’est neutre : le par 90 défavorise les joueuses des équipes dominantes en pressions, le par possession et
  l’occasion de zone les favorisent. Tenir compte de la zone ne corrige pas ce biais.

### Limites
- Données d’événements : les courses sans ballon et l’intensité physique ne sont pas mesurées (SkillCorner, lui,
  travaille sur du tracking).
- Une saison par championnat ; percentiles « 4 championnats » sans correction du niveau de chaque championnat.
- Une version moins stable d’une moitié de saison à l’autre n’est pas une moins bonne mesure : le par 90 garde une part de
  style d’équipe qui ne change pas.
- Les ajustements sont des modèles : ils réduisent un biais, ils ne donnent pas une « vraie » valeur.

Idée de départ : Bozděch (2026, *PLOS ONE*, doi 10.1371/journal.pone.0359538), mesurer la performance selon les
opportunités de l’exprimer. Code : [github.com/Julie-Landrevie/womens-football-opportunity](https://github.com/Julie-Landrevie/womens-football-opportunity).
""", """
### Data
StatsBomb Open Data, four 2023/24 women’s leagues: FA WSL (132 matches), Frauen-Bundesliga (132), Liga F (240),
Serie A Women (130). Outfield players only; goalkeepers excluded.

### Opportunities measured
- **Playing time** rebuilt from events (substitutions, red cards), because line-up timings are wrong in several matches.
- **Possession while on the pitch**: from the first to the last on-ball event of each possession, administrative events
  excluded (about 52 to 57 minutes per match depending on the league).
- **Opponent strength**: what the other teams produce against each opponent, relative to the league average (the
  player’s own team is left out of the calculation).

### The four versions
- **Season total**: raw sum; mostly measures playing time.
- **Per 90 minutes**: the usual reference.
- **Per possession**: attacking actions per 30 minutes of team possession, defensive actions per 30 minutes of opponent
  possession. The idea comes from **SkillCorner**’s TIP / OTIP metrics (analyses by Victoria Friss de Kereki), adapted
  here to event data.
- **Opponent-adjusted**: per 90, divided by the average strength of the opponents faced.

### “Who presses?” tab
- **Team share**: the player’s actions ÷ her team’s actions while she is on the pitch.
- **Zone opportunity**: the pitch is split into 30 zones; in each, opponent actions played while she is on × the average
  rate of her position in that zone (her own team left out). What she did is divided by this expected total. A simplified
  take on **Hudl StatsBomb**’s *Defensive Responsibility* idea (2026), without their model: players’ actual positions are
  not known, only their role.

### Key takeaways
- Possession normalisation reranks about **one player in three** in pressures, in all four leagues, according to how
  dominant her team is; almost nothing in attack.
- Opponent adjustment barely moves anyone, even in Serie A with its unbalanced schedule (end-of-season pools).
- A substitute presses **a third more** per minute than the same player as a starter, over the same match window,
  and the game state does not explain it (×1.33 at equal game state too).
- No version is neutral: for pressures, per 90 works against players in dominant teams, per possession and zone opportunity
  work in their favour. Accounting for the zone does not remove this bias.

### Limits
- Event data: off-ball runs and physical intensity are not measured (SkillCorner works with tracking data).
- One season per league; “all 4 leagues” percentiles do not adjust for league strength.
- A version that is less stable from one half-season to the next is not a worse measure: per-90 figures keep part of a
  team style that does not change.
- Adjustments are models: they reduce a bias, they do not give a “true” value.

Starting idea: Bozděch (2026, *PLOS ONE*, doi 10.1371/journal.pone.0359538), measuring performance according to the
opportunities to express it. Code: [github.com/Julie-Landrevie/womens-football-opportunity](https://github.com/Julie-Landrevie/womens-football-opportunity).
"""))

footer("Data: StatsBomb (Open Data) · Normalisation par possession inspirée de SkillCorner",
       "Data: StatsBomb (Open Data) · Possession normalisation inspired by SkillCorner")
