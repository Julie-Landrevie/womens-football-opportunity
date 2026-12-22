# Pressing : part de l'équipe par poste et occasions de défendre par zone

Quatre ligues 2023/24, 768 joueuses de champ (au moins 5 matchs de 60 min). Data: StatsBomb.

## Qui fait le pressing haut ?

Part des pressions dans le tiers offensif qui revient aux ailières et attaquantes : de 41 % à 69 % selon l'équipe (médiane 56 %). Dépend aussi du système de jeu (un 3-5-2 n'a pas d'ailières).

| Équipe | défense | milieu | attaque |
|---|---|---|---|
| Real Betis Balompié | 11 % | 20 % | 69 % |
| Duisburg WFC | 10 % | 23 % | 66 % |
| RB Leipzig W | 13 % | 21 % | 66 % |
| Tottenham Hotspur Women | 12 % | 24 % | 65 % |
| SC Freiburg | 13 % | 22 % | 65 % |
| Chelsea FCW | 21 % | 30 % | 50 % |
| Madrid CFF | 19 % | 33 % | 48 % |
| Sassuolo W | 12 % | 40 % | 48 % |
| Eintracht Frankfurt W | 14 % | 41 % | 45 % |
| Levante UD Femenino | 25 % | 35 % | 41 % |

(cinq équipes où l'attaque pèse le plus, puis cinq où elle pèse le moins ; toutes dans tables/part_pressing_equipes.csv)

Milieux : corrélation entre la part de l'attaque et le rang moyen des milieux en pressions hautes par 90 = −0,23 [−0,50 ; 0,04] sur 50 équipes. 17 % des 211 milieux bougent d'au moins 20 points de percentile entre pressions hautes par 90 et part de l'équipe.

## Les quatre façons de compter

| Indicateur | Version | lien avec la possession de l'équipe [IC 95 %] | stabilité (deux moitiés de matchs) |
|---|---|---|---|
| pressions | par 90 | −0,33 [−0,40 ; −0,27] | 0,72 |
| pressions | par possession adverse | +0,30 [+0,23 ; +0,37] | 0,68 |
| pressions | part de l'équipe | −0,03 [−0,11 ; +0,04] | 0,73 |
| pressions | par occasion de zone | +0,37 [+0,31 ; +0,43] | 0,67 |
| ballons gagnés | par 90 | +0,09 [+0,02 ; +0,16] | 0,59 |
| ballons gagnés | par possession adverse | +0,59 [+0,54 ; +0,64] | 0,64 |
| ballons gagnés | part de l'équipe | −0,01 [−0,08 ; +0,06] | 0,58 |
| ballons gagnés | par occasion de zone | +0,60 [+0,55 ; +0,64] | 0,65 |

| Indicateur | De | Vers | corrélation de rang | bougent d'au moins 20 points |
|---|---|---|---|---|
| pressions | par 90 | par possession adverse | 0,74 | 34 % |
| pressions | par 90 | part de l'équipe | 0,87 | 17 % |
| pressions | par 90 | par occasion de zone | 0,60 | 41 % |
| pressions | par possession adverse | part de l'équipe | 0,87 | 17 % |
| pressions | par possession adverse | par occasion de zone | 0,90 | 12 % |
| pressions | part de l'équipe | par occasion de zone | 0,74 | 28 % |
| ballons gagnés | par 90 | par possession adverse | 0,81 | 26 % |
| ballons gagnés | par 90 | part de l'équipe | 0,94 | 6 % |
| ballons gagnés | par 90 | par occasion de zone | 0,74 | 32 % |
| ballons gagnés | par possession adverse | part de l'équipe | 0,70 | 36 % |
| ballons gagnés | par possession adverse | par occasion de zone | 0,95 | 4 % |
| ballons gagnés | part de l'équipe | par occasion de zone | 0,63 | 41 % |
