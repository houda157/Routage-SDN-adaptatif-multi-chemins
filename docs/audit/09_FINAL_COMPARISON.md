# 09 — Comparaison finale et conclusions pour le dossier scientifique

Campagne propre : **seeds 4-6**, modèle entraîné sur les seeds 1-3 uniquement.
Date de clôture : 2026-12-04. Toutes les valeurs sont des moyennes sur 3 seeds
(IC 95 % appariés par seed) sauf mention contraire. Les tableaux sont générés
depuis `figures_clean/`, `figures_aa/` et `figures_nogit/`.

> Le bilan consolidé, l'A/B feedback et la discussion sont dans
> `10_ALL_RESULTS_AND_FEEDBACK_AB.md`.

## 1. État des données et ensembles de comparaison

| Ensemble | Contenu | Statut pour la validation |
|---|---|---|
| `results_clean/` | 204 runs, seeds 4-6, t1/t2/t3 | **Référence** : seeds jamais vus par le modèle |
| `results_rerun_full/aa381ce/` | 204 runs, seeds 1-3, ancien modèle | Comparaison descriptive ; seeds 1-3 |
| `results_rerun_full/nogit/` | 118 runs, seeds 1-3, nouveau modèle | In-sample partiel ; **ne pas utiliser seul** |
| `results_after_run/` | 217 runs, campagne source | Archive ; ne pas mélanger avec `results_clean` |

Points de contrôle :

- 204/204 runs clean valides ; plus aucun `iperf_*.json` < 2 Ko.
- Trois runs avaient échoué ou étaient partiels après des mises en veille de
  l'hôte ; ils ont été refaits : `t1 S11 B5 seed5`, `t2 S2 B0 seed6`,
  `t1 S6 B5-LGBM seed6`.
- `figures_clean/` contient 204 runs (`runs.csv`, `table.csv`,
  `hypotheses.md`, figures).
- Les checks `tools/check_constants.py` ont été relancés pour `seed4`, `seed5`,
  `seed6` (le script était câblé sur `seed1`) : voir `results_clean/checks.txt`.
- Limite : `nogit` est incomplet (S6/S7/S10/S11 absents, 18/26 runs de test
  présents) ; il ne sert qu'à la comparaison in-sample. L'ancien `aa381ce`
  couvre 26/26 runs de test.

### 1.1 Fuite d'évaluation rappelée

- Modèle entraîné sur 178 runs (seeds 1-3), test sur 26 runs (`--split runs`).
- Dans le rerun seeds 1-3, **131/150** runs réutilisent des identifiants
  d'entraînement : seuls 19/150 sont réellement hors échantillon.
- Les seeds 4-6 sont **tous** hors échantillon. C'est la seule base propre pour
  les conclusions de généralisation.
- Les métriques offline du modèle (`precision=0.9613`, `recall=1.0`,
  `fpr=0.00158`, `brier=0.0015`, `pr_auc≈0.9897`) sont des métriques de split
  d'entraînement, pas des métriques live. Les sections 5 et 6 montrent l'écart.

## 2. Tableau principal — campagne clean, par scénario

Moyennes sur tous les variants et les 3 seeds. `detect`/`mitig` = délais en s ;
`fp_sus` = source-secondes légitimes suspectées ; `cycle p95` en ms.

| Topo/Sc | n | goodput | reroutes/min | detect | mitig | fp_sus | RTT p95 | cycle p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| t1 S1 | 15 | 8.05 | 82.56 | – | – | 0.00 | 117.95 | 23.15 |
| t1 S2 | 21 | 21.36 | 130.89 | – | – | 2.05 | 187.74 | 58.85 |
| t1 S3 | 15 | 10.53 | 123.00 | – | – | 77.67 | 118.82 | 244.29 |
| t1 S4 | 18 | 11.91 | 197.77 | 4.26 | 7.10 | 21.72 | 131.67 | 58.74 |
| t1 S5 | 12 | 11.96 | 522.95 | 23.27 | 9.27 | 2.33 | 131.20 | 7028.79 |
| t1 S6 | 12 | 12.03 | 147.00 | – | 0.25 | 36.58 | 114.80 | 45.20 |
| t1 S7 | 9 | 11.97 | 228.53 | 7.74 | 21.58 | 20.33 | 100.94 | 59.35 |
| t1 S8 | 15 | 8.05 | 73.24 | – | – | 0.00 | 114.55 | 21.59 |
| t1 S9 | 12 | 25.11 | 295.50 | – | – | 1.83 | 223.79 | 94.63 |
| t1 S10 | 6 | 8.06 | 9.30 | – | – | 0.00 | 113.58 | 37.72 |
| t1 S11 | 6 | 8.05 | 7.90 | – | – | 0.00 | 130.71 | 35.33 |
| t2 S1 | 12 | 9.01 | 9.05 | – | – | 12.33 | 114.78 | 22.47 |
| t2 S2 | 12 | 20.10 | 8.15 | – | – | 9.33 | 300.42 | 83.92 |
| t2 S4 | 12 | 10.04 | 8.05 | 3.62 | 6.79 | 14.42 | 186.40 | 30.66 |
| t2 S8 | 12 | 12.02 | 13.10 | – | – | 0.00 | 190.60 | 27.76 |
| t3 S12 | 15 | 29.98 | 333.04 | – | – | 0.00 | 138.62 | 687.14 |

Lectures immédiates :

- **S2** : le multipath maintient 21.4 Mbit/s (B2 : 26.7) contre 14.8 pour B1 ;
  H1 est le résultat le plus solide.
- **S4** : 11.9 Mbit/s après attaque ; les variants B4/B5/B5-LGBM/B6 stabilisent
  les reroutes (11-23/min) alors que B2/B3 dépassent 500/min.
- **S5** : le cycle p95 explose (7.0 s) et la détection est très instable
  (voir §5) ; le low-rate n'est pas un point fort.
- **S9** : B2/B4 montent à 34.5 Mbit/s (ECMP 21.3) ; le gain multipath est net.
- **S12** : bon goodput (30.0) mais cycle p95 > 1 s pour B2/B4/B6 ; H6 est mis en
  défaut à l'échelle (voir §4).
- **S3** : 77.7 source-secondes de faux positifs en moyenne, portés par B4/B5
  (195/193) ; B5-LGBM est à 0. C'est le principal problème de faux positifs live.

## 3. Cœur sécurité — S4 par variant

`clean` = seeds 4-6 ; `new` = nouveau modèle, seeds 1-3 (in-sample) ;
`old` = ancien modèle `aa381ce`, seeds 1-3. n=3 par cellule clean.

| Variant | detect clean/new/old | mitig clean/new/old | fp_sus clean/new/old | goodput clean/new/old | reroutes clean/new/old |
|---|---|---|---|---|---|
| B2 | –/–/– | –/–/– | 0/0/0 | 12.02/11.89/11.86 | 538/541/544 |
| B3 | 5.12/5.37/5.23 | –/–/– | **126.33**/60.33/82.00 | 11.66/11.49/9.06 | 576/512/385 |
| B4 | 4.33/1.58/3.74 | –/–/– | 0/9.67/0 | 11.69/11.64/11.50 | 11/9.6/9.8 |
| B5 | 3.50/2.66/3.70 | 6.61/6.19/6.77 | 0/31.33/12.67 | 12.02/11.86/11.89 | 19.4/16.4/15.8 |
| B5-LGBM | 4.02/2.12/3.77 | 7.16/5.23/6.84 | 0/0/0 | 12.03/11.90/11.87 | 23/17/18.8 |
| B6 | 4.33/2.84/4.06 | 7.52/5.99/7.14 | 4/4/5 | 12.04/11.91/11.89 | 19/18.4/18 |

Points clés :

- **B3** est le mauvais élève en faux positifs : 126 source-secondes clean,
  précision 0.44, rappel 0.76 (table `figures_clean/table.csv`). Il réduit
  l'exposition mais au prix de nombreuses alertes légitimes.
- **B4** divise les reroutes par ~50 vs B3 (11 vs 576) avec 0 faux positif ;
  c'est le résultat H3.
- **B5** et **B5-LGBM** ont 0 faux positif sur ces 3 seeds ; B5 détecte un peu
  plus vite (3.50 vs 4.02) et mitige un peu plus vite (6.61 vs 7.16) que le
  modèle appris. Le modèle appris n'est donc **pas** uniformément meilleur en
  détection ; son intérêt est la réduction des faux positifs (S3/S6).
- **B6** (feedback d'extrémité) a 4 source-secondes de faux positifs et des
  délais légèrement plus longs que B5 ; voir §4 pour H4.
- L'ancien modèle sur B3 avait 82 faux positifs ; le nouveau en a 126 sur les
  seeds propres. Le nouveau n'est pas meilleur sur B3.

## 4. Modèle, feedback et faux positifs

### 4.1 Comparaison hors échantillon new vs old (4 runs S4 du test)

Runs réellement tenus à l'écart : `S4 B3 s2`, `S4 B4 s1`, `S4 B5-LGBM s2`,
`S4 B6 s1`.

| Run | detect new/old | mitig new/old | fp_sus new/old | goodput new/old |
|---|---|---|---|---|
| B3 s2 | 2.84/3.14 | –/– | 158/74 | 11.57/8.44 |
| B4 s1 | 2.55/3.70 | –/– | 15/0 | 11.33/11.97 |
| B5-LGBM s2 | 1.59/3.89 | 4.72/6.94 | 0/0 | 11.88/11.88 |
| B6 s1 | 1.75/3.65 | 4.88/6.72 | 0/0 | 11.91/11.91 |
| **Moyenne** | **2.18/3.59** | **4.80/6.83** | **43.25/18.50** | 11.67/11.05 |

Le nouveau modèle est **plus rapide** (détection −1.4 s, mitigation −2.0 s) mais
**plus faux positif** sur ces runs (43.25 vs 18.50 source-secondes), concentré
sur B3 et B4. Il ne faut donc pas annoncer le `fpr=0.00158` offline comme un
résultat live.

### 4.2 Faux positifs live à retenir

- **S3** (pas d'attaque) : B4 195, B5 193 source-secondes ; B5-LGBM 0 ;
  l'ancien S3 B5 était à 199. Le problème est préexistant pour le détecteur
  analytique, mais le modèle appris le supprime sur ces seeds.
- **S4 B3** : 126 (clean) ; B4/B5/B5-LGBM/B6 à 0/0/0/4.
- **S6** : B3 72, B5 50.67, B4 23.67, B5-LGBM 0. A2 est soutenu par S6
  (B5-LGBM −50.7 ± 20.7 source-secondes vs B5).
- **S5** : détection instable (B3 51.9 ± 195, B5-LGBM 4.17 ± 10.35, B5 et B2
  sans détection mesurable). Aucune conclusion forte sur le low-rate.

### 4.3 Feedback d'extrémité (S10/S11, H4/H4b)

- **H4b est soutenu** : aucune mitigation d'hôte légitime dans S10/S11, pour B5
  comme pour B6 (0 ± 0). C'est un résultat de sûreté important.
- **H4 n'est pas soutenu** : B6 vs B5 sur S11 donne un RTT p95 de
  **+24.7 ± 131 ms** (pas une baisse), et le check de déplacement des flux
  `S11 B6` échoue sur 2 seeds/3 :
  - seed4 : part s2-s6 0.66 → 0.53 (réduction 20 %, < 25 %) ;
  - seed5 : 0.65 → 0.47 mais B5 descend à 0.35 (B6 ne fait pas mieux que B5) ;
  - seed6 : 0.74 → 0.45 (seul seed qui passe).
  Le feedback d'extrémité ne déplace donc pas de façon robuste les flux hors du
  lien dégradé. Il est sûr, mais pas efficace pour le RTT p95.
- **S10** : B5 et B6 à 8.06 Mbit/s, 0 faux positif ; pas de différence notable.

## 5. Verdicts des hypothèses — clean vs ancien

| Hypothèse | Clean seeds 4-6 | Ancien `aa381ce` | Commentaire |
|---|---|---|---|
| H1 S2 | soutenu (11.9 ± 11.7) | soutenu (12.1 ± 8.26) | direction stable, IC large |
| H1 S3 | non concluant (0.095 ± 0.198) | non concluant | pas de gain S3 |
| H1b S2 | soutenu (−0.0337 ± 0.019) | contredit (+0.008 ± 0.005) | direction dépend du modèle/seed |
| H1b S3 | contredit (+0.0101 ± 0.0087) | contredit | B2 perd plus de ping en S3 |
| H2 S4 | non concluant (−0.058 ± 0.111) | non concluant | in-sample new était soutenu (−0.131) ; disparaît en clean |
| H2 S5 | non concluant (0 ± 0) | non concluant | – |
| H3 S6 | **soutenu** (−523 ± 233) | non concluant | B4 vs B3, reroutes |
| H3 S7 | **soutenu** (−622 ± 212) | soutenu (−526 ± 450) | robuste |
| H3b S6/S7 | non concluant | non concluant | pas de gain de goodput post |
| H4 S11 | non concluant (+24.7 ± 131) ; check 2/3 échec | non concluant | feedback non efficace |
| H4b S10/S11 | **soutenu** (0 ± 0) | soutenu | aucune mitigation légitime |
| H5 S4 | **non concluant** (0.512 ± 2.17) | **soutenu** (4.06 ± 1.96) | H5 non confirmé ; l'ancien résultat ne se reproduit pas |
| H6 S1/S2/S4 | soutenu (70/105/72 ms << 1000) | soutenu | petites topologies |
| H6 S12 | **échec** (1066.6 ± 226.9 ms) | check (933.6 ± 85.5) | > 1 s à l'échelle |
| A1 S2 | non concluant (−0.843 ± 1.68) | non concluant | LP vs greedy |
| A2 S4 | non concluant (0 ± 0) | non concluant | B5-LGBM et B5 à 0 |
| A2 S6 | **soutenu** (−50.7 ± 20.7) | soutenu (−47 ± 0) | LightGBM réduit les faux positifs |

Les verdicts clean sont dans `figures_clean/hypotheses.md` ; les verdicts
anciens dans `figures_aa/hypotheses.md`. `figures_nogit/hypotheses.md` est
incomplet (S6/S7/S11 absents) et ne doit pas servir de base finale.

## 6. Conclusions pour le dossier scientifique

### 6.1 Ce que les résultats clean permettent d'affirmer

1. **Multipath (H1 S2)** : B2 porte le goodput légitime à 26.7 Mbit/s contre
   14.8 pour B1 et 20.1 pour ECMP, sans pénalité de perte ping en S2 (H1b S2).
   L'IC est large (3 seeds), mais la direction est stable sur les trois modèles.
2. **Stabilité sous alertes courtes/fausses (H3)** : B4 réduit massivement les
   reroutes inutiles vs B3 en S6 (−523/min) et S7 (−622/min), avec 0-24
   source-secondes de faux positifs et un goodput maintenu (~12 Mbit/s).
3. **Sûreté du feedback d'extrémité (H4b)** : B6 ne mitige jamais un hôte
   légitime en S10/S11 (0 ± 0), comme B5. C'est un résultat négatif utile :
   le feedback ne crée pas de faux blocage.
4. **Contrôle < 1 s sur petites topologies (H6)** : S1/S2/S4 restent à
   70/105/72 ms p95 ; le contrôle est compatible avec Δ = 1 s à petite échelle.
5. **Le modèle appris réduit certains faux positifs (A2 S6)** : B5-LGBM à 0 vs
   B5 à 50.7 source-secondes en S6 ; en S3, B5-LGBM est à 0 vs 193 pour B5.
   C'est un apport ciblé, pas une supériorité générale.
6. **Nouveau modèle vs ancien (S4 hors échantillon)** : détection 2.18 s vs
   3.59 s et mitigation 4.80 s vs 6.83 s, au prix de plus de faux positifs
   (43.25 vs 18.50 source-secondes). Le compromis doit être explicite.
7. **B5/B5-LGBM/B6 en S4 clean** : 0/0/4 faux positifs, détection 3.5-4.3 s,
   mitigation 6.6-7.5 s, goodput ~12 Mbit/s. B3 est à éviter (126 faux
   positifs, précision 0.44).

### 6.2 Ce qu'il faut corriger ou ne pas affirmer

1. **H5 n'est pas confirmé** : l'ancien modèle soutenait « mitigation ciblée >
   reroutage » (4.06 ± 1.96), mais le clean donne 0.512 ± 2.17 (non concluant)
   et le nouveau in-sample donne 0.581 ± 0.996 (non concluant). Ne pas écrire
   que H5 est validée ; la présenter comme non tranchée.
2. **H2 n'est pas confirmée** : l'in-sample new soutenait une baisse
   d'exposition en S4, le clean ne la retrouve pas (−0.058 ± 0.111) ; B3
   conserve néanmoins 126 faux positifs.
3. **H4 n'est pas soutenue** : le feedback d'extrémité ne baisse pas le RTT p95
   et ne déplace pas robustement les flux (2/3 seeds échouent au check S11).
   Seul H4b (sûreté) est soutenu.
4. **H6 échoue à l'échelle** : S12 B6 est à 1066.6 ± 226.9 ms p95, au-dessus de
   Δ = 1 s ; B2/B4 sont aussi > 1 s. La revendication « cycle < 1 s » doit être
   limitée aux petites topologies.
5. **H3b, H1 S3, H1b S3, A1, A2 S4** : non concluants ou contredits ; ne pas
   les présenter comme validés.
6. **Le low-rate (S5) n'est pas maîtrisé** : détection très variable
   (B5 sans détection, B3 51.9 ± 195 s, B5-LGBM 4.17 ± 10.35 s), cycle p95
   ~7 s. Aucune revendication forte.
7. **Les métriques offline ne sont pas les métriques live** :
   `precision=0.9613`, `fpr=0.00158` sont des chiffres de split. En live, B3
   S4 a une précision de 0.44 et 126 faux positifs ; S3 B5/B4 en ont 193/195.
   Il faut reporter les faux positifs par scénario/variant et le compromis du
   nouveau modèle.

### 6.3 Recommandations de rédaction

- Utiliser **`results_clean/` (seeds 4-6)** comme base principale des tableaux
  et figures du dossier ; mettre `aa381ce` et `nogit` en comparaison/secondaire.
- Toujours donner le **n=3 seeds** et l'IC 95 % ; préciser que les IC sont
  larges et que les verdicts « non concluant » ne sont pas des échecs mais des
  effets non démontrés.
- Séparer explicitement :
  - H1 S2, H3 S6/S7, H4b, H6 S1/S2/S4, A2 S6 : **soutenus** ;
  - H2, H3b, H4, H5, H6 S12, H1 S3, H1b S3, A1, A2 S4 : **non concluants ou
    contredits**.
- Pour le modèle : présenter le **compromis** (plus rapide, plus de faux
  positifs sur S4 B3/B4) et recommander B5-LGBM/B5/B6 plutôt que B3 pour le
  déploiement ; ne pas annoncer le FPR offline comme FPR live.
- Pour le feedback d'extrémité : conclure « sûr mais non efficace pour le RTT »
  (H4b oui, H4 non) ; expliquer le check S11 (2/3 seeds).
- Pour la scalabilité : montrer S12 > 1 s et proposer soit un budget de cycle
  plus grand, soit une optimisation avant de revendiquer H6 à l'échelle.

## 7. Limites et reproductibilité

- 3 seeds seulement ; IC 95 % larges ; les effets inférieurs à ~0.5 Mbit/s ou
  ~1 s ne sont pas distinguables.
- Un seul hôte WSL/Mininet ; des mises en veille ont provoqué 2 échecs et 1 run
  partiel, refaits. Le run `S11 B5 seed5` avait échoué sur
  `switches did not connect to the controller` après une mise en veille.
- `nogit` est incomplet (118 runs) ; les comparaisons in-sample sont partielles.
- Les runs clean sont hors échantillon du modèle (seeds 4-6) mais ne font pas
  partie des `test_run_ids` ; ils constituent un test externe, pas le split de
  test officiel.
- `check_constants.py` a été corrigé pour accepter `SEED` et porté dans l'arbre
  principal ; les checks clean sont dans `results_clean/checks.txt`. Le check
  `S11 B6` échoue 2/3 ; le check `S1 B6 few reroutes` est limite pour seed5
  (10.8/min).
- Les figures sont dans `figures_clean/` (`fig1_goodput_*`, `fig3_rtt_p95_*`,
  `fig4_stability`, `fig5_detection`, `fig6_risk_tradeoff`, `fig7_scale`,
  `fig8_sensitivity`).

## 8. Résumé en une phrase

La campagne propre confirme le gain multipath en S2, la réduction des reroutes
par B4 sous alertes courtes/fausses, la sûreté du feedback d'extrémité (aucune
mitigation légitime) et le contrôle < 1 s sur petites topologies ; elle ne
confirme ni H2, ni H4 (efficacité RTT), ni H5 (mitigation ciblée vs reroutage),
et elle invalide H6 à l'échelle S12 ; le nouveau modèle est plus rapide mais plus
faux positif que l'ancien sur les runs S4 hors échantillon, et les métriques
offline ne doivent pas être présentées comme des métriques live.
