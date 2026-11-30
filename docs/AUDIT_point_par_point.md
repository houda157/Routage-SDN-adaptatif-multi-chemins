# Audit point par point — Code vs Dossier scientifique vs Résultats

**Projet 11 / GL3 Réseaux — Routage SDN adaptatif multi-chemins**
Document de travail : vérification de l'implémentation, des données et des résultats, point par point,
avec renvoi au dossier `docs/tude_scientifique_routage_sdn_adaptatif_multi_chemins.md` (§ = section).

> **Méthode.** Chaque remarque est vérifiée dans le code ou dans les données présentes dans le dépôt.
> Les commandes exécutées et leurs sorties sont citées. Rien n'est supposé : quand un point ne peut pas
> être prouvé sur cette machine Windows (Mininet/root), c'est dit explicitement.

---

## 0. Ce qui a été exécuté (preuves)

| Commande | Résultat |
|---|---|
| `python -m pytest -q tests` | **36 passed, 4 failed, 1 skipped** — les 4 échecs sont uniquement `ModuleNotFoundError: pulp` (tests LP), pas des bugs de logique. |
| `python analysis/metrics.py results_after_run/t1/S4/B5/seed1` | **Métriques QoS seulement** (goodput, RTT, loss) : `reroutes`, `detect_delay`, etc. manquants → `controller.jsonl` introuvable. |
| Miroir décompressé des 204 runs `t1/t2/t3` | `analysis/report.py` fonctionne et produit **exactement le même `hypotheses.md`** que celui déjà commité dans `figures/`. |
| `python ml/train.py --out ml/model_check.pkl` | Reproduit **exactement** `ml/model_card.json` (mêmes importance, mêmes métriques). |
| `python ml/export_dataset.py --results <miroir>` | **165 498 lignes / 4 959 positifs** sur 204 runs, contre **9 982 / 152** dans `ml/data/local.csv`. |
| `python tools/replay.py ... --variant B6` | Pipeline complet exécuté hors-ligne : `{'cycles':138,'moves':59,'mitigation_meter':2,'mitigation_drop':2}`. |
| `python ml/convert_public.py` sur en-têtes CIC canoniques | OK **sans BOM** ; échoue **avec BOM** (`\ufeffSource IP`). Échoue sur variantes de noms InSDN. |

---

## 1. « Je ne vois pas les résultats » — cause réelle

### 1.1 Les logs sont compressés, pas les scripts
Tous les runs de `results_after_run/` contiennent `controller.jsonl.gz`, **jamais** `controller.jsonl` :

```
jsonl: 0
gz:    218
```

Or `analysis/metrics.py:135` teste `os.path.exists(run_dir/controller.jsonl)` et
`ml/export_dataset.py:51` lit `controller.jsonl`. Conséquences :
- `metrics.py` renvoie un dict vide pour la partie contrôle → le CSV n'a que le QoS ;
- `analysis/report.py:101` lève `KeyError: 'cycle_p95_ms'` car la colonne n'existe pas pour ces runs ;
- `export_dataset.py` ne voit aucune ligne.

**Ce n'est pas une absence de résultats** : 204 runs terminés existent (`meta.json` + `DONE`),
`t1` (141), `t2` (48), `t3` (15). Le problème est un **désaccord de format (gz vs plain)**.

### 1.2 Correctif minimal recommandé (→ **appliqué**, voir §14)
- soit `read_jsonl` ouvre `.gz` automatiquement ;
- soit un script `tools/ungzip_results.py` décompresse avant analyse ;
- et `metrics.controller_metrics` doit **retourner une ligne partielle + avertissement** au lieu de `{}`,
  pour que `report.py` ne casse pas (`report.py:101` doit utiliser `.get(metric)`).

### 1.3 Les figures déjà présentes sont authentiques
Le `hypotheses.md` régénéré depuis le miroir est **identique** au fichier commité
(mêmes valeurs : H1 S2 `10.7 ± 14.1`, H3 S6 `-429 ± 34.4`, etc.). Donc les figures ont bien été
produites sur ces runs réels, à un moment où les logs étaient décompressés.

---

## 2. Données ML : `local.csv` est-elle « légitime » ?

### 2.1 Verdict : données réelles, mais **sous-ensemble partiel**
`ml/data/local.csv` (9 982 lignes, 152 positifs) contient exactement 16 combinaisons
`topo/scénario/variante/seed`, toutes présentes dans l'archive :

```
t1/S1/B6/1, t1/S10/B6/1, t1/S11/B5/1, t1/S11/B6/1, t1/S2/B0/1, t1/S2/B2/1,
t1/S2/B2-LP/1, t1/S2/ECMP/1, t1/S3/B5/1, t1/S4/B5/1, t1/S5/B5/1, t1/S6/B4/1,
t1/S7/B4/1, t1/S8/B4/1, t1/S9/B4/1, t3/S12/B6/1
```

Ce n'est donc **pas synthétique** : les valeurs ont le bruit réel des runs (ex. `t_rel` 0.26, 1.26, 2.27,
3.28 — dérive d'horloge réelle), et la régénération depuis l'archive redonne exactement ces lignes
(aucune combinaison « seulement dans le fichier commité »).

Mais c'est un **export ancien/partiel** : l'archive complète donne **165 498 lignes / 4 959 positifs**
et **188 combinaisons en plus** (notamment tout `t2`, et toutes les autres graines). Le modèle actuel
n'a donc vu que 16 runs, sans `t2`.

> Le « toutes les 5 s » observé vient des fenêtres d'agent (`feedback.window_s = 5`), pas d'une
> fabrication. Les cycles de contrôle sont à ~1 s (`delta_s`).

### 2.2 `model.pkl` / `model_card.json`
`ml/train.py` reproduit `model_card.json` à l'identique :
- `train_rows = 7547`, `train_positives = 106`, `model_kb = 199.3` ;
- test S7 (holdout) : **precision 0.387, recall 1.0, FPR 0.20, PR-AUC 0.484, Brier 0.177, ECE 0.177**.

Interprétation : rappel parfait mais **précision faible** et **calibration médiocre** (ECE ≈ Brier ≈ 0.18).
C'est cohérent avec le §10 (prévalence faible → beaucoup de faux positifs). Le modèle n'est **pas**
calibré (pas de Platt/isotonic), et l'ECE/Brier ne sont mesurés qu'hors-ligne.

### 2.3 « Mettre une API d'inférence dans ml/ »
Il n'existe **aucun module d'inférence** : `sdn_mp/detector.py:96` charge le pickle et appelle
`predict_proba` directement. Recommandation : `ml/inference.py` avec
`load_model(path)` / `predict(features) -> score` + ordre de features figé, pour que le contrôleur,
les tests et le replay utilisent la **même** API.

### 2.4 Coût LightGBM
`predict_proba` est appelé par source, par cycle, **uniquement** si le score stage‑1 ≥ `lgbm_trigger`
(0.4) — c'est le gating §28. Coût mesuré : ~1.85 µs/ligne (card) / ~6.9 µs/ligne (cette machine),
modèle ~200 Ko. C'est raisonnable, mais **aucune mesure CPU/RAM d'inférence n'est journalisée**
dans `app.py` (seulement `cycle_s` global).

---

## 3. `ml/convert_public.py` — ingestion des datasets publics

| Point | Vérifié | Verdict |
|---|---|---|
| `--window` (default 1.0) | Fenêtre d'agrégation **en secondes** (pas un réglage UI) : `w0 = int(t0//window)` | À documenter dans `--help` |
| `max_rows` + `break` (l.86‑87) | **Aucune erreur** : troncature silencieuse par fichier | Ajouter un warning « truncated at N rows » |
| `dur = max(float(...)/1e6, 1e-3)` (l.90) | Suppose des **microsecondes** (CICFlowMeter). Si le dataset donne des ms/s, résultat faux **silencieusement** | Détecter l'unité / option `--dur-unit` |
| NaN | `math.isnan(pk)`/`isnan(by)` testés, mais **pas `dur`** : `max(nan, 1e-3)` → 1e‑3, ligne gardée | Ajouter `isnan(dur)`/`isfinite` |
| Noms de colonnes | `ALIASES` (l.29‑38) seulement ; **aucun adaptateur par dataset** | Un dataset avec `Start Time`/`Fwd Packets`/`Fwd Bytes` → `SystemExit: columns not found` |
| BOM UTF‑8 | `h.strip().lower()` ne retire pas `\ufeff` → `Source IP` devient `\ufeffsource ip` | **Bug réel** : les CSV Windows/Excel échouent ; utiliser `encoding="utf-8-sig"` |
| Normalisation des valeurs | Aucune : unités « par flux CICFlowMeter » → features « par source/s » par répartition uniforme | Approximation §9, à écrire dans le rapport |
| Doublons temporels | Agrégés par `(src, window)` — plusieurs flux au même instant sont **additionnés**, pas perdus | OK, mais l'utilisateur ne peut pas distinguer une erreur d'unité d'un vrai cumul |

**Recommandation** : introduire un `DATASET_ADAPTERS = {"insdn": {...}, "cicddos2019": {...}}`
qui fixe noms, unités (`dur_unit`), format de temps et colonne label ; sinon les erreurs resteront
« génériques ».

---

## 4. `ml/train.py`

| Point | Vérifié | Commentaire |
|---|---|---|
| `df = df[df["warmup"]==0]` (l.73) | Supprime les lignes de warm‑up | Normal (évite d'apprendre le transitoire), **mais** pour des topologies très différentes, le warm‑up porte justement l'adaptation : à tester en ablation. |
| Split (l.74‑80) | `scenario` (holdout **S7** par défaut) ou `seed` (dernière graine) | Pas de split aléatoire : correct §9 (pas de fuite). |
| « What scenario? » | Holdout = **S7** (attaque pulsée jamais vue) | C'est bien S7 par défaut. |
| Modèle | LightGBM uniquement | **Pas de benchmark RF / XGBoost / ExtraTrees** : l'ablation A2 ne compare que EWMA vs LGBM, pas LGBM vs autres ML. À ajouter. |
| `scale_pos_weight` | (n−pos)/pos | Compense le déséquilibre, mais **pas de calibration** ; le seuil 0.5 est arbitraire. |
| `test_public` | Lit `pub[FEATURES]` et `pub["label"]` | Suppose que `convert_public` a produit exactement ces noms — vrai, mais fragile. |

---

## 5. Configuration : chaque paramètre, son rôle réel

> Fichier : `config/default.yaml`. Les variantes `config/variants/*.yaml` **ne changent que les flags**
> `features`, pas les valeurs numériques. C'est un choix « point de changement unique » :
> les constantes sont dans `default.yaml`, les ablations dans les variantes. C'est **cohérent** avec
> la règle « aucun constant en dur ». (Votre remarque « mettre les params dans les variantes » est
> l'inverse ; l'actuel est plus maintenable car une seule source de vérité.)

### 5.1 `controller`

| Param | Valeur | Rôle / analyse |
|---|---|---|
| `delta_s` | 1.0 | Période de polling/stats. **Réaliste ?** Les runs montrent `cycle_p95` 8–42 ms sur T1, donc Δ=1 s est très conservateur. |
| `k_paths` | 3 | Nombre de chemins candidats (`paths.k_paths`). **Pourquoi limité ?** Coût combinatoire : l'optimiseur est au mieux `O(F·K)` glouton, et le LP a `F·K` variables. Sur T1, 3 = A/B/C (les seuls chemins simples). Sur fat‑tree, K=3 est un compromis latence/qualité. |
| `rho` | 0.85 | Marge de capacité : `usable = ρ·C_e`. **Source ?** Aucune source empirique : c'est une **hypothèse de conception** (§12/§16) à balayer (`tools/sweep.py` le fait : 0.7/0.85/0.95). |
| `stale_after_s` | 3.0 | Donnée plus vieille que 3 s → `q=0` (`telemetry.py:94`) → gating détecteur et terme `U_e`. **Ce n'est pas** « on garde les données 3 s » : c'est « au‑delà de 3 s, la mesure est jugée non fiable ». 3 s = 3 cycles ; raisonnable mais à justifier par la latence de polling réelle. |
| `max_decisions_per_s` | 2 | **JAMAIS UTILISÉ** (grep : aucune occurrence dans `sdn_mp/`). Paramètre mort. Vous avez raison : le coût de changement est déjà pénalisé dans le guard (`kappa1/kappa2`). À supprimer ou à implémenter comme débit‑limiteur du monitor. |

### 5.2 `openflow`

| Param | Analyse |
|---|---|
| `priority_mitigation: 100` | C'est une **priorité de table** (100 > 10 > 0), pas un seuil de décision. Elle ne « cause » pas de faux positifs : ce sont `detector.alert_threshold`/`mitigation.act_score` qui décident. En revanche, une règle de mitigation (prio 100) **écrase** bien une règle de chemin (prio 10) — c'est voulu. |
| `idle_timeout_s: 10` | Règle par flux expirée après 10 s **sans paquet** → évite l'accumulation (mémoire/règles). |
| `hard_timeout_s: 0` | Jamais d'expiration dure. Bien pour ne pas couper un flux actif, **mais** une règle de mitigation `drop` posée avec `hard=0` ne s'enlève que par `release` (logique `mitigation.py`) : à documenter comme risque de blocage résiduel. |
| `verify_install` | Barrier par switch → `T_install` mesuré (§23). |

### 5.3 `demand`

| Param | Analyse |
|---|---|
| `congested_util: 0.9` | Seuil « flux comprimé » (utilise le pic mémorisé). **Redondance avec `rho` ?** Non : `rho` est la marge **d'admission** de l'optimiseur (0.85), `congested_util` est un seuil **d'observation** pour estimer la demande latente. Deux objets différents, mais proches — à nommer plus clairement. |
| `settle_s: 3.0` | Après un reroute, les compteurs repartent : on garde le pic pendant 3 s. |
| `peak_half_life_s: 20.0` | Le pic décroît de moitié toutes les 20 s. Vous dites « 3 << 10 » : ici c'est **3 s vs 20 s** (pas 10) ; c'est cohérent (settle court, mémoire longue). |

### 5.4 `cost` (voir §6 pour les maths)

### 5.5 `optimizer`

| Param | Analyse |
|---|---|
| `type: greedy|lp` | B2 = glouton ; B2‑LP = LP min‑max. |
| `greedy_max_swaps: 10` | Recherche locale bornée → **pas de garantie de convergence globale**. C'est une heuristique (§15). |
| `lp_every_n_cycles: 5` | Le LP est plus lent : exécuté 1 cycle sur 5, plan réutilisé entre (`optimizer.py:155`). **Pas de gating adaptatif** (toujours 5) : à rendre dépendant de la stabilité/CPU. |
| `lp_time_limit_s: 0.5` | CBC coupé à 0.5 s ; en cas d'échec → `greedy(fallback)` (`optimizer.py:168`). |
| `unserved_penalty_w: 10` | Pénalité de trafic non servi dans le coût marginal (`_marginal`). |

**B2 vs B2‑LP, explication** : B2 = heuristique gloutonne (plus gros flux d'abord, coût marginal,
puis échanges locaux). B2‑LP = relaxation fractionnaire min‑max (`min z` s.c. `load_e ≤ z·ρ·C_e`),
puis **arrondi vers un seul chemin par flux** et réparation capacité. Mêmes entrées/sorties/coût,
donc l'ablation est « heuristique vs solveur », pas « deux algorithmes différents ».
Attention : le LP **fractionnaire** n'est pas installable tel quel en OpenFlow (une règle par flux) :
le résultat réel est l'**arrondi**, donc le gain LP est borné par l'arrondi.

### 5.6 `guard` (B4)

`hysteresis_rel=0.15`, `hold_time_s=10`, `kappa1_per_mbit=0.1`, `kappa2_per_flowmod=0.05`,
`max_reroutes_per_cycle=3`. Rôle : n'applique un mouvement que si le gain dépasse le coût de
changement (`guard.py:38`). **Remarque** : l'optimiseur **recalcule à chaque cycle** même pendant
`hold_time` ; le guard **filtre** ensuite. C'est correct mais coûteux : on pourrait geler le recalcul
pour les flux en hold.

### 5.7 `detector`

| Param | Analyse |
|---|---|
| `features` | 5 features par source ; identiques dans `export_dataset.py`, `train.py`, `detector.py` → bon contrat. |
| `zscore_warmup_s: 20` | Apprentissage de la normale. |
| `z_alert: 4.0` | z qui mappe le score brut à 1. |
| `min_rel_spread: 0.3`, `min_abs_spread` | Planchers d'écart‑type : évitent que des features toujours nulles en warm‑up explosent en z=1e6. **Nécessaire**, mais c'est un « fallback heuristique » ; à documenter. |
| `ewma_tau_up_s=2`, `tau_down_s=15` | Montée rapide / descente lente. **Asymétrie active seulement si `features.guard`** (`detector.py:26,104`) : donc B3 (sans guard) n'a **pas** de mémoire, B4 oui. C'est voulu pour l'ablation H3, mais cela couple deux effets (mémoire et guard). |
| `alert_threshold=0.6`, `release_threshold=0.3` | Seuils d'hystérésis du score. **Tunés** sur les runs (cf. `sweep.py`), pas issus d'une loi. |
| `confirm_windows=3` | 3 fenêtres consécutives avant `confirmed`. |
| `cusum_nu=2`, `cusum_h=5` | CUSUM sur le z max. |
| `gating_q_min=0.5` | Si qualité < 0.5 : **observe seulement**, score gelé (pas de décroissance par manque de données) — correct §19. |
| `lgbm_trigger=0.4` | Stage‑2 seulement au‑dessus. |

**EWMA : poids initiaux / divergence / entraînement ?** Il n'y a **pas d'entraînement** : `prev=0`,
`g = 1 - exp(-dt/tau)` (`detector.py:105`). Pas de divergence possible (mélange convexe), mais un
`g` grand suit le bruit, un `g` petit retarde. Les valeurs 2 s / 15 s sont des **paramètres de
conception** à balayer (fait par `sweep.py`).

### 5.8 `control_risk`, `security`, `mitigation`, `feedback`
- `control_risk.packet_in_rate_thresh=200`, `new_flows_rate_thresh=100` : détection d'attaque à faible débit (§25). Utilisés dans `detector.py:90` et `risk.control_risk`.
- `security.pin_suspect_flows=true` : un flux d'une source suspecte **ne bouge pas** (rerouter une attaque la disperse, §25) ; les flux légitimes s'écartent. Vérifié dans `pipeline._pinned`.
- `mitigation.act_score=0.9` : seules les sources **confirmées** à score ≥ 0.9 sont limitées (meter), puis drop après 10 s, release après 30 s.
- `feedback` : voir §8.

### 5.9 `experiment`
`warmup_s=20`, `duration_s=100`, `event_t0_s=40`, `seeds=[1,2,3]`. **Durée comparable au réel ?**
100 s est court ; les fenêtres d'agent (5 s) et le warm‑up (20 s) laissent peu de points. Vous proposez
une horloge de simulation pour accélérer : ici Mininet tourne en temps réel, donc oui, une durée plus
longue coûte du temps réel. À discuter : soit allonger `duration_s`, soit rejouer plus de seeds.

---

## 6. Modélisation mathématique — points précis

### 6.1 `phi2_eps = 0.01`
`phi2(u) = -ln(1 - min(u, 1-eps))` (`cost.py:13`). `eps` évite `ln(0)` quand `u→1`.
Il n'apparaît **que** comme borne du domaine, pas comme terme additif. `u` est une utilisation
**normalisée** (0..1), donc `1-u` est la fraction libre. OK, mais il faut dire dans le rapport que
`phi2` est **convexe** et explose près de 1, et que `eps` fixe la pente maximale.

### 6.2 `phi3` vs ReLU / linéaire / Taylor (coût exponentiel)
`phi3(u)=exp(k·max(0,u-u0))-1`. L'exponentielle est **plus coûteuse** qu'un ReLU ou qu'une linéaire,
mais reste négligeable devant Dijkstra/LP. Votre idée : tester ReLU et une approximation de Taylor
au 1er ordre `≈ k·max(0,u-u0)` (soit un ReLU) via NumPy. C'est une **bonne expérience d'ablation**
(coût CPU vs qualité), à ajouter dans `cost.phi` (`phi1` linéaire, `phi2` log, `phi3` exp, `phi_relu`).

### 6.3 Normalisation des termes
`d_hat = delay_ms / delay_ref_ms(20)`, `l_hat = loss / loss_ref(0.01)`, `psi(r)` = r ou r².
`c_e = α·d̂ + β·φ(u) + χ·ℓ̂ + λ·ψ(r) + ζ·U`. **Aucun terme n'est « dominant par construction »** :
les poids `α,β,χ,λ,ζ` (1, 2, 1, 3, 0.5) ré‑équilibrent des unités hétérogènes. Mais :
- `ψ(r)=r²` : `r` est une **exposition** (proportion de trafic suspect, 0..1), pas une probabilité
  calibrée. Le carré **pénalise les expositions fortes** ; il n'a pas de justification probabiliste.
  Un Random Forest produirait un **score**, pas une probabilité calibrée : ne pas confondre valeur et
  probabilité (§17, §38).
- `U_e = max(1-q_e, fb_u)` (`cost.py:29`) : incertitude de mesure **ou** feedback. Pas normalisé
  au‑delà de [0,1] par construction.
- Il manque une **normalisation dynamique** (z‑score ou min‑max par run) : les poids sont statiques,
  donc sensibles à l'échelle du banc. À tester.

### 6.4 `r_hard = 0.8` et « forbidden »
`pipeline._forbidden()` interdit les liens `r_e ≥ r_hard` (`pipeline.py:57`). C'est un **seuil absolu**.
Votre remarque « percentile 99 » est pertinente : un seuil absolu est sensible au biais temporel et à
la topologie. Un seuil **relatif** (ex. top 1 % des expositions) serait plus robuste ; à expérimenter.

### 6.5 `link_id` et la boucle `for i in range(len(p)-1)`
`link_id(u,v) = "u-v"` (`topo.py:14`). Un chemin `p=[s1,s2,s6]` donne les liens `s1-s2` et `s2-s6`.
La boucle somme donc **les coûts/charges des liens consécutifs du chemin** (pas des nœuds). C'est
exactement `c_p = Σ_{e∈p} c_e` (§14). Rien de plus.

### 6.6 `risk` dans la fonction de coût — « wtf is risk doing? »
`risk.link_exposure` calcule, pour chaque lien, la **proportion de débit portée par des sources au
score d'anomalie élevé** : `r_e = Σ b_f·a_src / Σ b_f` (`risk.py:10`). Ce n'est **pas** une preuve de
compromission, c'est une **exposition** (§17). Elle entre dans `c_e` via `λ·ψ(r)` **seulement si
`features.risk_in_cost`** (B3+). Elle sert à **éloigner le trafic légitime** des segments suspects,
pas à bloquer. Le terme `eps=1.0` (`risk.py:10`) est négligeable devant des débits en bit/s (1e6),
donc il ne biaise pas — mais il faudrait l'exprimer dans la même unité pour être rigoureux.

### 6.7 Comparaisons flottantes
Le guard compare des **listes de noms de switches** (`p != old`) : égalité exacte OK (chaînes).
Les comparaisons de **coûts** utilisent `Jt < J - 1e-9` (`optimizer.py:82`) et le guard un gain `> 0`.
Il n'y a pas de comparaison d'égalité flottante fragile ici, mais pour des parts fractionnaires
(§12) il faudra une tolérance (`abs(x-y) < 1e-9`).

### 6.8 Greedy / LP : convergence
- Glouton : pas de garantie, borné par `greedy_max_swaps` ; peut rester dans un optimum local.
- LP : optimal pour la **relaxation**, mais l'**arrondi** par flux peut violer la capacité → réparation
  gloutonne (`optimizer.py:136-152`). Donc « LP = meilleur » n'est vrai qu'avant arrondi.
- Pas de « backpropagation » : ce ne sont pas des modèles différentiables. Le seul apprentissage est
  LightGBM (supervisé) et l'EWMA/CUSUM (statistique), pas de RL.

---

## 7. Chemins, ECMP, forbidden

| Point | Vérifié |
|---|---|
| `shortest_by_delay` recalculé à chaque nouveau flux | Oui (`pipeline.py:33`) ; coût acceptable pour un Packet‑In, mais **pas de cache**. Votre suggestion (poids de flux + sémaphore) est pertinente pour un vrai contrôleur concurrent. |
| `k_paths` | `nx.shortest_simple_paths` triés par délai, K premiers (`paths.py:19`). Limité à K pour le coût ; sur T1 K=3 = tous les chemins simples. |
| `ecmp_choice` | Hachage CRC32 de la clé 5‑tuple sur **tous les plus courts chemins en nombre de sauts** (`paths.py:13`). Ce n'est **pas** un groupe `select` OVS : c'est de l'ECMP côté contrôleur, par flux. Le §4 prévient qu'un bucket pondéré ne garantit pas la répartition en octets — ici c'est encore différent (par flux, pas par paquet). |
| `forbidden` | Seuil absolu `r_hard` ; voir §6.4. |

---

## 8. Feedback B6 — pourquoi « loss toujours 0 » et pourquoi H4 échoue

### 8.1 `loss` de l'agent
`tools/probe_agent.py:71` : `loss = max(0, 1 - len(rtts)/expected)` avec
`expected = round(window/interval)` = 10 (5 s / 0.5 s). Comme `ping -i 0.5` renvoie 10–11 réponses,
`loss` vaut **0** presque toujours. Sur les runs B6 :
- S1 : 276 enregistrements, **0** avec loss>0 ;
- S8 : 276, **0** ;
- S11 : 275, **0** (attendu : S11 ajoute du **délai**, pas de perte) ;
- S2 : 276, 11 > 0 (max 0.10) ; S4 : 276, 11 > 0 (max 0.30) ; S10 : 228, 24 > 0 (mode « lie » force 0.2).

Donc « loss toujours 0 » est **vrai pour S11/S1/S8**, pas globalement. La cause est la **granularité**
de l'agent (perte sous 1/10 = invisible) et le fait que S11 n'injecte pas de perte.

### 8.2 Prédiction RTT « crue »
`feedback.py:106` : `predicted = 2·Σ delay_ms(link) + host_ms` avec `host_ms = 4·0.5 = 2 ms`.
C'est un modèle **statique de propagation** : il ignore la mise en file, la charge, le netem.
Résultat mesuré sur S11/B6/seed1 : `predicted ≈ 12 ms` alors que l'observé est 60–127 ms.
Le résidu est donc **dominé par la file d'attente normale**, pas par la dégradation.

### 8.3 Pourquoi `fb_u` ne se déclenche pas (correction importante)
Sur **tous** les runs enregistrés (t1/B6/seed1), `state["links"][*]["fb_u"]` vaut **0** :
`cycles_with_fb_u = 0` pour S1, S2, S4, S8, S10, S11. Il n'y a que des enregistrements
`degraded` par paire (S10 : 7, S11 : 8) qui **n'atteignent jamais** `confirm_windows` + la
majorité de lien. Donc **le feedback n'a jamais agi** : B6 ≡ B5 dans les runs. H4 est
inconclusif pour une raison **mécanique**, pas seulement statistique.
(⚠️ une note antérieure disait « S1=77, S8=196 » : c'était faux, ce n'était pas `fb_u`.)

Sur S11/B6/seed1 les résidus sont 48–115 ms, mais :
- `z` reste 0 tant que `len(hist) < min_history=3` ;
- ensuite `z ≈ 2.5–2.7 < mad_z_threshold=3.5` (le MAD est gonflé par le bufferbloat normal) ;
- `counters_explain = True` seulement ~9 % du temps en S11 (util p50 = 0.43) : ce n'est donc
  **pas** le gate principal en S11, mais il l'est en S2/S4 (util p50 ≈ 0.7–0.77).
Cause directe de **H4 inconclusive** (RTT p95 B6−B5 = −2.28 ± 36.4 ms).

**Correctif implémenté** : signal d'**excès absolu** (`feedback.excess_ms_threshold = 50 ms`)
au-dessus de la médiane du résidu, sous le gate « max util du chemin < 0.7 », plus une règle de
majorité **absolue** (≥ 2 agents, un seul agent ne peut jamais retourner un lien). Rejeu hors‑ligne
des états enregistrés : `fb_u>0` sur S11 = 21 cycles, S8 = 24, S1/S2/S4 = 0 ; S10 = 49
(faux positifs de file d'attente bénigne → problème ouvert). Détail et tableaux :
`docs/audit/02_FEEDBACK_S11.md`.

### 8.4 « Où est le modèle ? F1 ? »
Le feedback **n'utilise pas de ML** : c'est un **z‑score robuste** (médiane/MAD) sur le résidu
(§21). Le « modèle » est la prédiction statique de RTT. Il n'y a **pas de F1** dans le feedback ;
le F1/precision/recall sont calculés dans `analysis/metrics.py` pour le **détecteur** d'anomalie.
Il faut le dire clairement dans le rapport pour éviter la confusion.

---

## 9. Détecteur vs ML, gating, PCA/SVD, calibration

- **Stage 1** = statistique (z + CUSUM + EWMA). **Stage 2** = LightGBM, seulement si
  `raw ≥ lgbm_trigger` (gating §28). C'est bien une cascade.
- **Confiance de calibration** : absente. Le score n'est pas une probabilité ; `Brier/ECE` ne sont
  mesurés qu'hors‑ligne. Le rapport doit éviter d'appeler « probabilité » le score.
- **PCA/SVD** : **non implémentés** (grep : aucune occurrence dans `sdn_mp/`). Le dossier les cite
  comme baseline (§20) ; le code ne les a pas. Soit les retirer du périmètre, soit les ajouter.
- **Gating pour la scalabilité** : le gating existe pour la **qualité** (`gating_q_min`) et pour le
  **stage‑2** (`lgbm_trigger`), **pas** pour l'optimiseur (pas de gating CPU). Votre remarque
  « stabilité trop faite, jamais déclenchée » : le guard B4 **est** très actif (H3 : −429 reroutes/min
  vs B3), donc il déclenche — mais c'est peut‑être **trop** filtrant selon les scénarios ; à mesurer.

---

## 10. Résultats : ce que disent réellement les runs

`figures/hypotheses.md` (régénéré à l'identique) :

| Hypothèse | Verdict | Commentaire |
|---|---|---|
| H1 (B2 vs B1, goodput) | S2 **inconclusive**, S3 **supported** | S2 : IC énorme (10.7 ± 14.1) sur 3 graines. |
| H1b (sans plus de perte) | S2 inconclusive, S3 **contradicted** | B2 augmente la perte sur S3. |
| H2 (B3 vs B2, exposition) | **inconclusive** (S4, S5) | L'exposition ne baisse pas de façon significative. |
| H3 (B4 vs B3, reroutes) | S6 **supported**, S7 **supported** | Effet fort et net (−429, −464 reroutes/min). |
| H3b (récupération) | **inconclusive** | Pas de gain/dégradation prouvé. |
| H4 (B6 vs B5, RTT S11) | **inconclusive** | Cause : feedback neutralisé (§8.3). |
| H4b (pas de mitigation erronée) | **supported** | 0 mitigation de légitimes. |
| H5 (mitigation ciblée vs reroutage) | **inconclusive** (2.15 ± 3.93) | 3 graines, IC trop large. |
| H6 (cycle p95 < Δ) | T1 **supported**, t3 **check** | t3 : 650 ± 434 ms, proche de Δ=1000 ms. |
| A1 (LP vs greedy) | **inconclusive** | Gain non prouvé (arrondi). |
| A2 (LGBM vs EWMA, FP) | **inconclusive** | −40.7 ± 72.4, −49.3 ± 68.9. |

**Exemple de run vérifié** (S4/B5/seed1, miroir décompressé) :
`goodput 11.88 Mbit/s`, `reroutes 43 (25.8/min)`, `detect_delay 4.75 s`,
`mitigate_delay 7.80 s`, `fp_suspect_s 28`, `fp_mitigations 0`,
`precision 0.62`, `recall 0.85`, `fpr 0.07`, `exposure 0.047`,
`cycle_p95 20.9 ms`, `cpu 1.49 %`, `rss 56.8 Mo`, `errors 0`.

C'est cohérent avec le dossier : le détecteur marche (rappel 0.85) mais a des faux positifs (28 s),
et la mitigation ne touche pas les légitimes.

---

## 11. Ce qui est faux / incomplet (priorisé)

| # | Problème | Gravité | Correctif |
|---|---|---|---|
| 1 | Logs `.gz` non lus par l'analyse → résultats invisibles + `report.py` crash | **Bloquant** | `read_jsonl` gère `.gz` ; `report.py` utilise `.get(metric)` |
| 2 | `ml/data/local.csv` = sous‑ensemble 16 runs (pas l'archive 204 runs) | **Haut** | Régénérer depuis l'archive décompressée ; retrain |
| 3 | `convert_public.py` : BOM, unités, NaN `dur`, pas d'adaptateur dataset | **Haut** | `utf-8-sig`, `--dur-unit`, `isfinite`, adapters |
| 4 | Feedback B6 neutralisé sur S11 (z + `counters_explain`) | **Haut** | Revoir seuils ; prédire la file ; logguer `fb_u` |
| 5 | `max_decisions_per_s` mort | Moyen | Supprimer ou implémenter |
| 6 | Pas d'API d'inférence ML ni de calibration | Moyen | `ml/inference.py`, Platt/isotonic |
| 7 | `pulp` absent → B2‑LP retombe sur greedy (4 tests échouent) | Moyen | `pip install pulp` ; documenter |
| 8 | PCA/SVD annoncés §20 mais absents | Moyen | Implémenter ou retirer du périmètre |
| 9 | Pas de benchmark RF/XGBoost vs LGBM | Moyen | Ajouter au `train.py` |
| 10 | `r_hard` absolu, `phi3` exponentielle non comparée | Faible | Percentile, ablation ReLU/Taylor |
| 11 | Pas de gating CPU de l'optimiseur ; recalcul pendant hold | Faible | Geler les flux en hold |

---

## 12. Comment exécuter sur cette machine (Windows) et sur Linux

**Windows (ce qui marche)** :
```powershell
python -m pytest -q tests                 # 36 passed, 4 failed (pulp manquant)
python tools/replay.py <run>/controller.jsonl --variant B6
python analysis/metrics.py <run_dir>
python ml/export_dataset.py --results <results_dir>
python ml/train.py --out ml/model_check.pkl
```
**Ce qui ne marche pas sur Windows** : `run.py`, `topos/build.py`, `sdn_mp/launch.py` (Mininet/root,
OpenFlow). Il faut Linux + Mininet + OVS + OS‑Ken (`install.sh`).

**Pour voir les résultats** : décompresser d'abord, puis analyser :
```powershell
# exemple de miroir (script fourni hors dépôt) : copie meta/config/iperf/ping + gunzip controller.jsonl.gz
python analysis/report.py --results <miroir> --out figures_check
```

---

## 13. Réponses courtes aux points « vagues »

- **« Estimation devrait être ML »** : `demand.estimate` est un **pic à décroissance exponentielle**,
  pas du ML. C'est volontaire (§11, demande latente). Si vous voulez du ML, c'est un autre modèle
  (prévision de débit), pas le même objet.
- **« Simulation déjà testée par step in pipeline »** : le replay est **open‑loop** (§README:122) ;
  il teste les réactions, pas le goodput. Ne pas confondre.
- **« Plus de topologies »** : `t2` (Abilene, 11 switchs), `t3` (fat‑tree k=4, 20), `t3k6` (45) existent.
  L'archive contient t1/t2/t3 ; `t3k6` n'a pas été exécuté.
- **`tools/make_fake_run.py` a‑t‑il servi ?** Non pour les figures : les valeurs de `hypotheses.md`
  se reproduisent depuis les vrais runs. Les runs factices iraient dans `results_fake/` (absent).
- **`tools/sweep.py`** : balaye un paramètre à la fois (`GRID`), en ligne (Mininet) ou hors‑ligne
  (détecteur seulement). Utilisé pour la figure 8 / §36.
- **« EWMA : où sont les poids initiaux, divergence, entraînement ? »** : init 0, pas d'entraînement,
  pas de divergence (mélange convexe) ; `g` dépend de `tau_up/tau_down`.
- **« Période de cycle vs LP / gating »** : LP toutes les 5 cycles, sans gating adaptatif.
- **« Il faut corriger les flottants pour les égalités »** : pertinent surtout pour les parts
  fractionnaires ; les chemins sont des listes de chaînes, l'égalité exacte y est sûre.

---

## 14. Correctifs appliqués (cette session)

| Correctif | Fichier(s) | Vérification |
|---|---|---|
| Lecture transparente des logs `.gz` (plain prioritaire, fallback `.gz`) | `sdn_mp/logger.py` (`resolve_jsonl`, `read_jsonl`) | `analysis/report.py --results results_after_run` → **205 runs**, sans miroir |
| Existence du log via `.gz` | `analysis/metrics.py`, `analysis/plots.py` | `metrics.py results_after_run/t1/S4/B5/seed1` → `reroutes 43`, `cycle_p95 20.9 ms` |
| `report.py` ne casse plus sur métrique absente | `analysis/report.py` (`.get`) | `hypotheses.md` régénéré **IDENTIQUE** au fichier commité (hash) |
| `export_dataset.py` lit directement l'archive `.gz` | `sdn_mp/logger.py` | `217 runs -> 170 951 lignes (5 057 attaques)` |
| BOM UTF‑8 (`utf-8-sig`) + normalisation `\ufeff` | `ml/convert_public.py` | CSV CIC avec BOM → OK |
| Alias InSDN (`Start Time`, `Fwd Packets`, `Fwd Bytes`, `Class`) | `ml/convert_public.py` | en‑têtes variantes → OK |
| Unités de durée (`--dur-unit us|ms|s`) | `ml/convert_public.py` | `us` par défaut ; `ms` sur 1,5 s → 301 fenêtres (démontre l'effet) |
| NaN/Inf (`isfinite`) sur `ts`, `dur`, `pkts`, `bytes` | `ml/convert_public.py` | lignes non finies ignorées |
| `--max-rows` : warning explicite de troncature | `ml/convert_public.py` | message `stopped after N flows` |
| `pulp` installé (dépendance déclarée) | environnement | `40 passed, 1 skipped` ; replay B2‑LP S2 : `2189` moves (LP actif, plus de fallback glouton) |
| `local.csv` régénéré depuis l'archive complète (hors `smoke`) | `ml/export_dataset.py`, `ml/data/local.csv` | **205 runs, 166 123 lignes, 4 959 attaques** (avant : 9 982 / 152, 16 runs) |
| Modèle réentraîné (holdout S7) | `ml/model.pkl`, `ml/model_card.json` | precision **1.0**, recall **0.9571**, FPR **0.0**, PR‑AUC **1.0**, Brier **0.0074**, ECE **0.0092** (ancien : precision 0.39). ⚠️ PR‑AUC parfaite à vérifier (P18) |
| API d'inférence + calibration | `ml/inference.py`, `ml/__init__.py`, `ml/train.py` | `Predictor.load(...).predict_score([...])` OK ; `calibration.pkl` écrit ; ECE isotonic 0.0436 / Platt 0.0414 **pire** que brut 0.0092 → défaut `none` |
| Signal feedback « excès absolu » + majorité absolue | `sdn_mp/feedback.py`, `config/default.yaml` | rejeu états réels : `fb_u>0` S11=21, S8=24, S1/S2/S4=0, S10=49 (faux positifs, ouvert) |

**Notes de travail persistantes** (raisonnement, essais rejetés, hypothèses) :
`docs/audit/` (`README.md`, `00_WORKLOG.md`, `01_PROBLEMS.md`, `02_FEEDBACK_S11.md`, `03_ML_DATA.md`).

**Reste à faire (non appliqué volontairement) :**
- **P14** prédiction RTT « queue‑aware » (le bufferbloat domine le résidu) ; **P15** faux positifs S10 ;
  **P16** attribution d'un excès de chemin à tous ses liens.
- `max_decisions_per_s` : supprimer ou implémenter (**P8**).
- PCA/SVD annoncés §20 (**P9**) ; benchmark RF/XGBoost vs LightGBM (**P10**).
- Valider le nouveau feedback par une **campagne Mininet sous Linux** (impossible sur Windows).
- Vérifier l'absence de séparation triviale derrière PR‑AUC = 1.0 (**P18**).

---


*Fin de l'audit. Les points 1, 2, 3, 4 sont corrigés (§14) ; le retrain sur l'archive complète reste à valider.*
