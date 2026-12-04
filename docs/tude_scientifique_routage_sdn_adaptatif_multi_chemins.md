# PROJET 11 / GL3 RÉSEAUX
## DOSSIER SCIENTIFIQUE — ÉTAT DE L'ART & PROPOSITION DE RECHERCHE

**Routage SDN adaptatif multi-chemins : congestion, sécurité, feedback et stabilité temporelle**

* **Sous-titre :** Projet 11 — GL3 Réseaux : Étude comparative, formulations et protocole expérimental
* **Version :** 1.1 — 4 décembre 2026
* **Nature :** Proposition de recherche appliquée, complétée par une note de validation expérimentale post-hoc (seeds 4-6). Les sections I–XIV restent propositionnelles ; les résultats live sont détaillés dans `docs/audit/09_FINAL_COMPARISON.md`.

> **Thèse du dossier.** Le bon routage n'est pas simplement le plus court, ni le moins suspect. C'est une politique de distribution des flux, fondée sur un état du réseau incomplet, qui préserve les capacités, protège le trafic légitime et ne dégrade pas le service par excès de réaction. Nous partirons des mécanismes existants et de leurs limites, puis seulement nous introduirons une solution mathématique testable.

```mermaid
graph LR
    S((S)) -->|route principale| A((A))
    A -->|route principale| C((C))
    C -->|route principale| T((T))
    S -->|route alternative| B((B))
    B -->|route alternative| D((D))
    D -->|route alternative| T((T))
    A -.->|lien croisé| D
    B -.->|lien croisé| C
```
*Figure 1 : Chemins alternatifs et contrôle de la charge*

---

## Résumé exécutif

Le routage fondé sur les métriques de performance existe depuis longtemps, y compris sous des formes très élaborées. OSPF calcule des routes et autorise l'ECMP ; Segment Routing et les mécanismes de Traffic Engineering permettent déjà de piloter explicitement des parcours. Des travaux tels que CONGA et HULA montrent qu'il est possible de distribuer dynamiquement la charge avec une information de congestion distribuée. Parallèlement, la littérature sur la détection DDoS en SDN propose des scores d'anomalie, des classifieurs, des stratégies de mitigation et même des architectures avancées fondées sur le *reinforcement learning* `[S1-S5, S8-S11]`.

Le problème n'est donc pas de juxtaposer « Dijkstra + Random Forest ». Le problème est celui de la **décision sous incertitude**, où plusieurs signaux n'ont ni le même sens ni le même rythme :
1. Utilisation des liens ;
2. Métriques des extrémités ;
3. Soupçon de malveillance ;
4. État du plan de contrôle.

Le système observe ces signaux, estime les conséquences de ses actions, répartit éventuellement les flux entre chemins, puis valide l'impact sur le service. Une attaque en cours ne doit ni contaminer aveuglément tous les chemins ni provoquer une oscillation permanente.

* **Architecture recommandée.** Un modèle en trois boucles : QoS et capacité (rapide), détection et mitigation (sur événement avec confiance), validation de bout en bout (feedback moins rapide). Le moteur décisionnel est un optimiseur à chemins candidats bornés et contraintes de capacité, complété par l'hystérésis, un coût de changement, et une mémoire du risque à montée/descente asymétriques. Le ML est une option de détection et de prévision ; il n'est pas une condition nécessaire pour réussir le prototype.
* **Hypothèse scientifique prioritaire.** Face à la congestion légitime, un partage multi-chemins sensible à la capacité améliorera le service par rapport à une route unique ; face à une attaque, la séparation du trafic suspect et la gestion temporelle éviteront que ce mécanisme ne déplace simplement la saturation et n'oscille en réponse à des alertes bruyantes. Cela doit être mesuré, non supposé.

---

## I. Reformuler le problème avant de choisir l'algorithme

### 1. Quel problème cherche-t-on réellement à résoudre ?

Une route peut être excellente en temps normal et mauvaise quelques secondes plus tard. Une liaison peut avoir une faible latence mais une capacité résiduelle insuffisante. Une autre peut sembler congestionnée parce que le trafic est légitime, alors qu'un détecteur entraîné sur un jeu synthétique déclenche une alerte. Enfin, la meilleure route pour un seul flux peut devenir catastrophique si tous les flux la choisissent simultanément.

Il faut distinguer quatre objets souvent confondus :
1. **Performance des chemins** (délai, perte, goodput) ;
2. **Congestion** (ressource proche de sa capacité) ;
3. **Exposition à du trafic suspect** (comportement de certains flux) ;
4. **Compromission** d'un équipement ou du contrôleur.

Une valeur de « risque » déduite de flux suspects ne peut pas, à elle seule, prouver une compromission. Cette distinction est indispensable pour que les actions soient justifiées.

La fonction globale recherchée est donc : **préserver le trafic légitime, sous contraintes de capacité et de sécurité, en minimisant le coût de performance, de reconfiguration et de surveillance.** C'est un problème dynamique et multicritère plutôt qu'une simple détection.

### 2. Trois situations, trois politiques

| Situation | Diagnostic prudent | Action de référence | Erreur à éviter |
| :--- | :--- | :--- | :--- |
| **Congestion légitime** | Charge élevée, structure de flux compatible avec usage normal | Répartition contrôlée des flux entre chemins | Qualifier la congestion de DDoS |
| **Attaque plausible** | Anomalies persistantes, signaux convergents, confiance suffisante | Préserver trafic utile ; surveillance renforcée et mitigation proportionnée | Déplacer ensemble attaque + trafic sain |
| **Panne / perte de route** | Lien indisponible, sans preuve d'attaque | Reroutage de continuité vers chemin valide | Attendre le détecteur ML pour réparer le service |

La question qui relie ces cas est : *quel signal doit conduire à quel type d'action, à quelle vitesse, et avec quel coût ?*

---

## II. Ce que font déjà les protocoles et systèmes existants

### 3. Routage classique, Traffic Engineering et SDN

* **OSPF** entretient une base d'état de liens et calcule des arbres de plus court chemin ; le protocole ne fournit pas nativement un classifieur de DDoS. Ce constat ne doit pas effacer l'existence de l'ECMP, ni des politiques d'ingénierie de trafic sur des infrastructures modernes `[S1]`.
* **Segment Routing** et ses politiques permettent de guider un flux sur des parcours explicitement définis. La mise en place d'une nouvelle politique de chemins dans notre projet sera expérimentée avec OpenFlow 1.3, mais ce n'est pas la seule forme de SDN et ce n'est pas une prétention à remplacer SR `[S2, S3]`.
* **OpenFlow 1.3** fournit notamment tables de règles, compteurs, groupes et meters. En laboratoire, Open vSwitch permet d'installer des groupes `select` avec pondération. Toutefois, une part de poids de $60\%$ n'implique pas exactement $60\%$ des octets : la sélection par hachage affecte les flux aux *buckets*, et l'écart dépend du nombre de flux et de leur taille `[S4, S6]`.

### 4. ECMP, CONGA, HULA et flowlets : comment distribuer réellement la charge ?

| Approche | Idée clé | Intérêt pour ce projet | Limite et prudence |
| :--- | :--- | :--- | :--- |
| **Chemin minimum (Dijkstra)** | Une route à coût minimal | Baseline et repli | Concentration des flux |
| **ECMP** | Répartition par hachage entre routes de coût égal | Simple à reproduire | Ignore l'inégalité de charge et le risque |
| **ECMP pondéré / groupes `select`** | *Buckets* pondérés | MVP compatible Open vSwitch | Répartition réelle non garantie en octets |
| **CONGA (2014)** | Feedback de congestion depuis des équipements distants ; *flowlets* | Justifie le retour de congestion et l'anti-réordonnancement | Architecture datacenter spécialisée, pas directement un module Mininet à copier |
| **HULA (2016)** | Probes et tables locales du meilleur prochain saut selon congestion | Inspiration pour distribuer la connaissance plutôt que les flux complets | Suppose un *data plane* programmable et une topologie spécifique |
| **Optimisation multi-commodités** | Affectation globale des demandes sous capacités | Répartition explicite et comparable | Plus coûteuse, demande des prévisions de trafic |

CONGA s'appuie sur les *flowlets*, des séquences de paquets séparées par des intervalles d'inactivité suffisants pour limiter la désorganisation. HULA transmet des estimations de qualité de chemins par probes et garde un état local limité. Ils démontrent que la congestion peut être abordée autrement que par un coût statique. Ils ne résolvent pas, par eux-mêmes, l'attribution d'une attaque ou la mitigation d'un DDoS `[S7, S8]`.

> **Choix motivé pour huit semaines.** Commencer par une répartition par classe/flux et des groupes OpenFlow ou des règles par flux. Réserver les *flowlets* et P4 au chapitre perspectives : leur bon fonctionnement implique de maîtriser les propriétés de réordonnancement, les capacités des commutateurs et la granularité de mesure.

### 5. Les travaux les plus proches du projet

* **Saidane et al. (2023)**, *Towards DDoS-aware Routing in SDN using Cross-layer Knowledge Transfer*, associent la classification de flux à un facteur de suspicion exploitable dans le routage. Cela démontre que l'idée générale « classifier puis pénaliser la route » existe déjà. Notre recherche doit donc demander : *comment calibrer, temporiser, combiner à la charge et valider une telle pénalité sans déplacer l'attaque ?* `[S9]`
* **Wang et al. (2024)**, *Detection and mitigation of DDoS attacks based on multi-dimensional characteristics in SDN*, proposent deux niveaux de détection, le premier fondé sur des statistiques de ports, puis un traitement plus fin des zones suspectes. Cela inspire un **gating computationnel** : appliquer d'abord un détecteur peu coûteux, puis un modèle complexe seulement là où l'observation le justifie `[S10]`.
* **Revue systématique 2026 :** les travaux ML en SDN emploient souvent des datasets et des métriques peu représentatifs de l'exploitation réelle. De hautes *accuracies* peuvent coexister avec des faux positifs coûteux, un délai d'inférence excessif ou une mauvaise généralisation à une nouvelle topologie. Les évaluations doivent inclure la latence de détection et le coût complet de réaction `[S11, S12]`.
* **RouteNet-Fermi (2023)** explore la prédiction de délai, pertes et jitter via GNN ; **He et al. (2024)** étudient du RL enrichi par GNN et information causale pour le routage SDN. Ce sont de véritables pistes de modélisation des interactions entre liens et routes, mais elles exigent des données multi-topologies, une validation du changement de distribution et des ressources non négligeables `[S13, S14]`.

#### Tableau de positionnement des approches

| Famille | Nature du modèle | Données minimales | Avantage | Limite scientifique |
| :--- | :--- | :--- | :--- | :--- |
| **Seuils + EWMA** | Déterministe | Compteurs/ports | Peu coûteux, explicable | Bruit, seuils à calibrer |
| **CUSUM / change-point** | Statistique séquentielle | Historique d'indicateurs | Détection de rupture | Ne classe pas une rupture comme malveillante |
| **PCA / SVD** | Non supervisé, sous-espace | Matrice temporelle de features | Capte déviations corrélées | Normale non stationnaire, interprétation délicate |
| **Isolation Forest** | Non supervisé | Features tabulaires | Peu d'étiquettes nécessaires | Score n'est pas une probabilité d'attaque |
| **Random Forest / LightGBM** | Supervisé tabulaire | Flux étiquetés | Bon point de départ rapide | Fuite de données, domaine nouveau |
| **CNN / LSTM / Transformer** | Profond temporel | Séquences nombreuses | Représentations complexes | Coût, entraînement, données |
| **GNN** | Apprentissage sur graphe | Topologie + états de liens | Corrélations spatiales | Généralisation topologique à prouver |
| **RL / MORL** | Politique séquentielle | Simulateur, objectif, contraintes | Anticipation éventuelle | Exploration risquée, reproductibilité |

> **Conclusion de l'état de l'art.** Il serait imprudent d'imposer un réseau neuronal au contrôleur sans montrer que les mesures disponibles permettent de l'alimenter et que son bénéfice compense sa latence. Le dossier propose une escalade de complexité mesurée.

---

## III. Observabilité : mesurer le réseau sans prendre le thermomètre pour la maladie

### 6. Variables et télémétrie de base

On représente le réseau par un graphe orienté $G=(V,E)$ ; $t$ désigne une fenêtre d'observation, $C_{e}$ la capacité nominale de $e$, $B_{e}(t)$ un compteur cumulatif d'octets. Sur une fenêtre $\Delta$ :

$$\hat{b}_{e}(t) = \frac{8[B_{e}(t) - B_{e}(t-\Delta)]}{\Delta}, \quad u_{e}(t) = \frac{\hat{b}_{e}(t)}{C_{e}}, \quad C_{e}^{res}(t) = \max\{0, \rho C_{e} - \hat{b}_{e}(t)\}$$

$\rho \in (0,1)$ réserve de la capacité pour les incertitudes et les rafales. Si un compteur redémarre ou un échantillon arrive en retard, les deltas ne sont plus directement interprétables ; la qualité de l'observation doit en rendre compte. **Un taux d'utilisation élevé n'est pas une probabilité d'attaque.**

On complète les compteurs par les paquets/s, les nouveaux flux/s, les *drops*, la diversité des sources et destinations, les signaux de plan de contrôle et le nombre de règles installées. Les caractéristiques TCP fines (flags, séquences, retransmissions) ne sont pas systématiquement fournies par OpenFlow ; les besoins correspondants impliquent une extraction de flux dédiée ou un capteur supplémentaire `[S4]`.

### 7. Pourquoi ajouter un retour source-destination ?

Les compteurs de ports montrent ce que le réseau a transmis, pas toujours ce que l'application a réellement reçu. Un chemin peut paraître peu chargé et pourtant donner un mauvais service si une file d'attente, un hôte saturé, une route retour différente ou un problème local dégrade le débit utile.

On peut donc mesurer, pour une classe $f$ et un chemin $p$ si l'identification est possible :

$$Y_{f,p}(t) = (\text{RTT}_{p95}, \text{loss}, \text{goodput}, \text{jitter}, q_{obs})$$

Attention au RTT :

$$\text{RTT} \approx D_{s \to d} + D_{d \to s} + D_{\text{terminaux}}$$

Il n'est pas égal au délai aller. TWAMP fournit un cadre normalisé de mesure du délai aller-retour ; la mesure unidirectionnelle exige des horloges suffisamment synchronisées ou d'autres hypothèses `[S5]`.

* **Double feedback proposé :**
  1. Un état réseau central ($u_{e}$, files, pertes et nouvelles connexions) qui guide la décision ;
  2. Des sondes de bout en bout qui servent à valider et parfois corriger le modèle de performance.
  
Les agents ne doivent pas avoir pouvoir d'ordonner une mitigation : leurs données peuvent être bruitées, compromises ou simplement non attribuables à un lien.

### 8. Mesures actives, passives et INT

| Canal | Avantage | Biais / coût | Place dans le prototype |
| :--- | :--- | :--- | :--- |
| **Ports/flows OpenFlow** | Cohérent avec le contrôleur | Polling et granularité | Obligatoire |
| **Ping / iperf3** | Service vu par les extrémités | Perturbation de la mesure, route retour | Option recommandée |
| **TWAMP ou sondes équivalentes** | Mesure RTT définie | Agents et trafic de sonde | Référence conceptuelle |
| **sFlow / NetFlow** | Vue statistique du trafic | Échantillonnage et export | Option si nécessaire |
| **INT / P4** | Données par saut disponibles dans les paquets | Matériel/logiciel spécialisé, surcharge d'en-têtes | Perspectives uniquement |

La spécification INT de P4.org vise à collecter et rapporter l'état du réseau depuis le plan de données. C'est une solution crédible pour des réseaux programmables, mais la présence d'Open vSwitch ne garantit pas une télémétrie INT identique sans implémentation spécifique `[S15]`.

---

## IV. Les données : vrais jeux, faux confort statistique

### 9. Quels datasets permettent de tester quoi ?

| Dataset | Provenance | Réalisme / contenu | Usage pertinent | Limitation majeure |
| :--- | :--- | :--- | :--- | :--- |
| **CIC-DDoS2019** | UNB / Canadian Institute for Cybersecurity | Trafic bénin et scénarios DDoS enregistrés en banc, PCAP + caractéristiques de flux | Préentraînement et comparaison de classifieurs | Pas natif OpenFlow, écart avec votre réseau |
| **InSDN (2020)** | UCD ASEADOS / recherche SDN | Attaques et trafic bénin en environnement SDN | Expériences de caractéristiques SDN | Conditions de labo, topologies restreintes |
| **CAIDA DDoS Attack 2007** | CAIDA / UC San Diego | Trace d'une attaque réelle anonymisée | Tester comportement/anomalies sur trafic réel | Trafic bénin largement retiré, ancien, conditions d'accès |
| **MAWI** | WIDE Project | Traces réelles de backbone anonymisées | Tester variabilité du trafic normal et anomalies non supervisées | Pas de labels DDoS systématiques ni métriques OpenFlow |
| **Données Mininet propres** | Protocole expérimental de l'équipe | Paquets + métriques SDN + vérité terrain des événements | Validation de l'architecture en boucle fermée | Réalisme dépend du générateur et du scénario |

Sources officielles et conditions : CIC-DDOS2019 (UNB) `[S16]` ; InSDN (UCD) `[S17]` ; CAIDA `[S18]` ; MAWI `[S19]`.

« Réel » ne signifie donc pas « capturé dans une infrastructure SDN identique à la nôtre » : la différence entre trace de trafic réel et test de fonctionnement réel du contrôleur doit rester visible.

#### Stratégie de données proposée
* **Étape A — Benchmark hors ligne :** Entraîner un détecteur léger avec des caractéristiques communes aux datasets et au banc final. Mesurer précision, rappel, FPR, PR-AUC, calibration, temps d'inférence et taille mémoire.
* **Étape B — Test hors domaine :** Tester sur une journée, une famille d'attaque ou une topologie qui n'a servi ni à entraîner ni à choisir les hyperparamètres.
* **Étape C — Validation en boucle fermée :** Injecter du trafic étiqueté dans Mininet, produire les mesures du système final et vérifier les conséquences des décisions sur le goodput légitime, les routes et le CPU.

> **Garde-fou méthodologique :** Ne pas mélanger au hasard des lignes issues d'un même scénario d'attaque entre apprentissage et test : des paquets ou flux voisins peuvent partager IP, temps et signatures, entraînant une fuite de données. Si une variable du CSV ne peut pas être observée en exploitation, elle doit être retirée ou reconstituée avec un capteur réellement prévu.

### 10. Fausses alertes et distributions changeantes

Les distributions des features varient avec la saison, la charge du réseau, la nature des applications et les attaques. Un détecteur entraîné sur une distribution $P_{\text{train}}(X,Y)$ est appliqué sur $P_{\text{test}}(X,Y)$, parfois différente. Cette dérive peut augmenter fortement les faux positifs même lorsque l'accuracy d'origine est excellente.

Pour une alerte à faible prévalence, la précision dépend fortement du taux de base. En notant $\pi = P(Y = \text{attaque})$, $\text{TPR}$ le rappel et $\text{FPR}$ le taux de faux positifs :

$$\text{Precision} = \frac{\pi \cdot \text{TPR}}{\pi \cdot \text{TPR} + \text{FPR}(1 - \pi)}$$

* **Exemple théorique :** Si $\pi = 0.001$, $\text{TPR} = 0.95$ et $\text{FPR} = 0.01$, la précision n'est que d'environ $8.7\%$. Ce n'est pas un résultat mesuré pour le projet : c'est une raison mathématique de ne pas piloter un filtrage agressif par un simple score hors ligne.

---

## V. Modélisation mathématique : du graphe à la répartition multi-flux

### 11. Notation et hypothèses

| Symbole | Signification | Unité |
| :--- | :--- | :--- |
| $G = (V,E)$ | Graphe orienté du réseau | — |
| $\mathcal{F}$ | Classes ou flux légitimes considérés | — |
| $\mathcal{P}_{f}$ | Chemins candidats sans boucle pour $f$ | — |
| $C_{e}$ | Capacité nominale du lien $e$ | $\text{bit/s}$ |
| $b_{f}(t)$ | Demande à servir de $f$ | $\text{bit/s}$ |
| $x_{f,p}(t)$ | Fraction du flux/classe $f$ sur $p$ | $[0,1]$ |
| $a_{e,p}$ | $1$ si le chemin $p$ utilise $e$, $0$ sinon | binaire |
| $u_{e}(t)$ | Utilisation mesurée ou anticipée | $[0, +\infty)$ |
| $d_{e}(t)$ | Estimation de délai d'une liaison | $\text{s}$ |
| $l_{e}(t)$ | Taux de pertes estimé | $[0,1]$ |
| $r_{e}(t)$ | Exposition au trafic suspect (non compromission) | $[0,1]$ |
| $q_{e}(t)$ | Confiance/qualité des mesures | $[0,1]$ |
| $\rho$ | Facteur de marge de capacité | $[0,1]$ |
| $T_{\text{hold}}$ | Durée minimale d'une affectation de route | $\text{s}$ |

L'état est mis à jour à des pas $t = 0, \Delta, 2\Delta, \dots$. La demande $b_{f}$ n'est pas nécessairement le débit observé : un flux peut vouloir émettre plus qu'un lien déjà saturé n'a pu transporter. Une estimation purement fondée sur le débit observé peut donc sous-évaluer la demande latente.

### 12. Formulation de base : un chemin par flux ou partage d'une classe

* **Version indivisible :** $x_{f,p} \in \{0,1\}$ et $\sum_{p \in \mathcal{P}_{f}} x_{f,p} = 1$. Chaque flux conserve un chemin, ce qui limite le réordonnancement.
* **Version fractionnaire :** $0 \le x_{f,p} \le 1$. Elle sert de cible pour répartir une classe contenant plusieurs flux, ou pour des mécanismes de transport qui supportent véritablement plusieurs sous-flux. Elle ne prouve pas qu'un commutateur OpenFlow répartira exactement ces octets.

La contrainte centrale de capacité est :

$$\forall e \in E : \quad \sum_{f \in \mathcal{F}} \sum_{p \in \mathcal{P}_{f}} a_{e,p} b_{f}(t) x_{f,p}(t) \le \rho C_{e}$$

Une solution sans chemin admissible ne doit pas être forcée. On peut introduire un débit admis $0 \le \tilde{b}_{f} \le b_{f}$, protéger certaines priorités, et pénaliser le trafic non servi ; sans cette variable, un solveur peut retourner « infaisable » et aucun réseau ne résoudra magiquement une saturation globale.

> **Exemple pédagogique.** Deux chemins offrent respectivement $12\text{ Mbit/s}$ et $16\text{ Mbit/s}$, avec $\rho = 0.85$ soit $10.2$ et $13.6\text{ Mbit/s}$ utilisables. Une demande légitime totale de $16\text{ Mbit/s}$ peut être répartie $8 + 8\text{ Mbit/s}$ ; la concentrer entièrement sur l'un ou l'autre chemin ne respecte pas la marge fixée. Cet exemple suppose des chemins qui ne partagent pas de lien limitant, et n'est pas une mesure réelle.

### 13. Fonction dynamique de congestion

Un lien proche de sa capacité doit être pénalisé plus que proportionnellement ; une combinaison linéaire directe de la charge peut sous-estimer l'augmentation du délai due aux files d'attente.

Trois formes candidates sont :

$$\phi_{1}(u) = u$$

$$\phi_{2}(u) = -\ln(1 - \min\{u, 1 - \epsilon\})$$

$$\phi_{3}(u) = \exp\{k \max(0, u - u_{0})\} - 1$$

* $\phi_{1}$ est simple mais peu expressive près de $100\%$.
* $\phi_{2}$ est convexe pour $u < 1$ et croît rapidement à l'approche de la saturation.
* $\phi_{3}$ permet de choisir un seuil $u_{0}$ et une pente $k$.

La singularité de $\phi_{2}$ exige un domaine et une convention numériques ; aucune de ces fonctions ne doit être présentée comme une loi universelle de délai.

Une approximation issue de la théorie des files peut fournir une intuition : dans une file $M/M/1$ stationnaire avec taux d'arrivée $\lambda$ et service $\mu$, le temps moyen dans le système est $\frac{1}{\mu - \lambda}$. Les réseaux réels ont des tailles de paquet, buffers, ordonnancements et trafics souvent non Poissoniens ; cette formule est une intuition, pas un estimateur fiable sans calibration.

### 14. Un coût de chemin interprétable

Une formulation exploratoire du coût normalisé de liaison est :

$$c_{e}(t) = \alpha \hat{d}_{e}(t) + \beta \phi(u_{e}(t)) + \chi \hat{l}_{e}(t) + \lambda \psi(r_{e}(t)) + \zeta U_{e}(t)$$

Ici $\hat{d}_{e}$ et $\hat{l}_{e}$ sont normalisés selon des références explicites, $U_{e}$ est une pénalité d'incertitude, et $\psi(r)$ peut être $r$, $r^{2}$ ou une fonction convexe marquant les expositions critiques. Les coefficients sont à calibrer et le sens des unités doit rester cohérent. La somme sur un chemin donne :

$$c_{p} = \sum_{e \in p} c_{e}$$

permettant de rechercher quelques chemins avec un algorithme de plus court chemin lorsque $c_{e} \ge 0$.

> **Limite :** Une somme pondérée ne doit pas autoriser une très bonne latence à « acheter » le passage par un lien jugé interdit. Il faut donc une contrainte de risque, par exemple $\max_{e \in p} r_{e} \le r_{\text{hard}}$ pour les classes critiques, si la confiance dans ce score est suffisante. Si cette contrainte rend l'ensemble vide, le contrôleur doit passer à un mode de repli documenté, pas créer une boucle.

### 15. Pourquoi minimiser chaque coût de chemin ne suffit pas

Si toutes les classes évaluent un chemin avant d'y être déplacées, elles calculent leurs coûts avec une charge ancienne. En migrant simultanément, elles changent les conditions qui rendaient ce chemin attractif. C'est un mécanisme d'oscillation et de congestion auto-induite.

Il faut donc optimiser l'affectation globale :

$$\min_{x} J(x,t) = \sum_{f,p} b_{f}(t) x_{f,p} c_{p}^{\text{QoS+risque}}(t) + \eta \sum_{e \in E} \Phi\left(\frac{L_{e}(x,t)}{C_{e}}\right) + \kappa \sum_{f,p} w_{f} \left|x_{f,p} - x_{f,p}^{\text{old}}\right| + \omega \cdot \text{Unserved}(x,t)$$

sous les contraintes d'affectation, de capacité, d'admissibilité des chemins et de mitigation. Le terme $\Phi$ reflète la congestion après affectation ; le terme de variation limite le *churn* ; le dernier terme pénalise le débit refusé. Certains composants sont convexes dans les variables fractionnaires si $\Phi$ et le domaine le sont ; l'imposition de chemins indivisibles mène plutôt à un problème combinatoire.

Cette formulation conduit naturellement à deux implémentations :
1. **Heuristique temps réel :** générer $K$ chemins, affecter progressivement les plus gros flux selon leur coût marginal et leur capacité résiduelle, puis procéder à des échanges locaux.
2. **Optimiseur plus élaboré :** résoudre une relaxation fractionnaire (LP ou programme convexe selon $\Phi$), transformer ses parts en règles par flux, puis vérifier les capacités après arrondi.

Le choix final dépend du budget CPU et du gain mesuré, pas du prestige du solveur.

### 16. Faut-il équilibrer les routes ou les rendre toutes aussi chargées ?

Une alternative connue consiste à minimiser la saturation maximale (*min-max utilization*) :

$$\min_{x,z} z \quad \text{s.c.} \quad L_{e}(x) \le z C_{e}, \ \forall e, \quad x \in \mathcal{X}$$

Ce *min-max utilization* favorise la protection du goulot d'étranglement. Il ne minimise pas nécessairement la somme des RTT ni le nombre de reconfigurations : un chemin long peut être utilisé pour réduire la charge maximale. Une version multicritère peut d'abord imposer $z \le z_{\max}$, puis optimiser la latence pondérée, ou explorer la frontière de Pareto. Pour la démonstration du TP, on comparera au moins coût dynamique local, min-max et fonction globale avec coût de changement.

---

## VI. Modéliser correctement le risque et la mémoire

### 17. Score d'anomalie, score de sécurité, exposition : trois objets

Le détecteur retourne un score $a_{f}(t)$ et, si possible, une confiance de calibration. Un agrégat simple d'exposition sur le lien est :

$$A_{e}^{\text{traffic}}(t) = \frac{\sum_{f \in F_{e}} b_{f}(t) a_{f}(t)}{\sum_{f \in F_{e}} b_{f}(t) + \epsilon}$$

Il indique la proportion pondérée de trafic à comportement suspect. Il ne dit pas si le commutateur est compromis. Il peut sous-pondérer une attaque à faible débit visant la table de flux ; pour cela, un second indicateur doit prendre en compte nouveaux flux/s, `Packet-In`, règles ou autres signaux de contrôle.

On peut représenter le risque par le vecteur :

$$r_{e} = \left(r_{e}^{\text{traffic}}, r_{e}^{\text{control}}, r_{e}^{\text{trust}}\right)$$

Le modèle et les tests ne doivent pas additionner ces composantes sans préciser leur sens. Dans le MVP, $r_{e}^{\text{traffic}}$ reste la dimension prioritaire ; une simulation de surcharge de contrôle permet d'évaluer la nécessité de $r_{e}^{\text{control}}$.

### 18. Fenêtre glissante, EWMA et momentum

Lissage exponentiel (EWMA) :

$$g = 1 - e^{-\Delta / \tau}, \qquad \overline{a}_{e}(t) = (1 - g_{e})\overline{a}_{e}(t - \Delta) + g_{e} a_{e}(t), \qquad 0 < g_{e} \le 1$$

où $\tau$ représente une constante temporelle. Le paramètre $g$ n'est pas le moment de l'optimiseur Adam : c'est le poids donné à une observation nouvelle. Un $g$ grand réagit rapidement mais suit le bruit ; un $g$ petit stabilise mais retarde les alertes. Pour un DDoS, mieux vaut souvent une **montée rapide et une descente plus lente** :

$$g_{e}(t) = \begin{cases} 1 - e^{-\Delta / \tau_{\text{up}}} & \text{si } a_{e}(t) > \overline{a}_{e}(t - \Delta) \\ 1 - e^{-\Delta / \tau_{\text{down}}} & \text{sinon} \end{cases}, \qquad \tau_{\text{up}} < \tau_{\text{down}}$$

L'asymétrie est une hypothèse de conception à évaluer : elle retarde la réhabilitation, mais peut prolonger une fausse alerte. On ajoute donc une hystérésis et une durée minimale, et on mesure ces compromis. Un modèle temporel plus intelligent ne vaut rien s'il retarde la protection du service.

*(Note relative à la Figure 2 : Sur un signal brut présentant un pic soutenu entre $t=35$ et $t=70$ puis un pic bref entre $t=105$ et $t=118$, une courbe de « réaction rapide » monte et redescend quasi-instantanément, tandis qu'un « filtre lent » amortit les fluctuations courtes et décroît progressivement après la fin de l'événement.)*

### 19. Gating par la confiance, l'innovation et le coût

Le mot *gating* désigne ici une fonction qui ajuste le degré de mise à jour ou déclenche une analyse plus profonde. Une formulation explicite et testable est :

$$g_{e}(t) = \text{clip}\Big(g_{0} q_{e}(t) [1 + \alpha_{g} I_{e}(t)], \, g_{\min}, \, g_{\max}\Big)$$

avec $q_{e} \in [0,1]$ la confiance, et $I_{e}$ une innovation normalisée (écart entre observation et prévision), calculée par exemple comme :

$$I_{e} = \min\left(I_{\max}, \frac{|a_{e} - \hat{a}_{e}|}{\sigma_{e} + \epsilon}\right)$$

Cette formule est une proposition de conception, pas une équation standard d'un papier existant. Il faudra garantir qu'un capteur qui devient silencieux n'efface pas artificiellement le risque et qu'une mesure douteuse ne déclenche pas de filtrage.

Une autre politique discrète est souvent plus facile à auditer :
* **Confiance basse :** observer sans mitigation ;
* **Confiance moyenne :** activer un classifieur de second niveau ;
* **Confiance élevée + persistance :** évaluer le reroutage ou la mitigation.

Le *gating* est alors une économie de calcul autant qu'une mémoire temporelle.

> **Adam et momentum : rôle réel.** Adam, RMSProp et SGD avec momentum sont des optimiseurs de paramètres d'apprentissage, pas des remèdes automatiques au *route flapping*. On peut employer Adam pour entraîner hors ligne un modèle de prévision ou apprendre des paramètres de *gating*, mais cela ajoute des données et un risque de surapprentissage. Pour la commande réseau, les mécanismes directs — EWMA, hystérésis, coût de changement, fenêtre de confirmation et contraintes — sont plus interprétables et plus simples à valider. Un régulateur de type filtre de Kalman peut être testé pour estimer un état bruité, sans jamais être interprété comme une preuve d'attaque.

### 20. Variance, ruptures et signaux collectifs : CUSUM / PCA / SVD

* **Variance glissante.** Une hausse de variance peut révéler une instabilité, mais une charge régulière élevée peut être critique sans variance élevée. Il faut conserver niveau, tendance et dispersion, pas substituer la variance au taux d'utilisation.
* **CUSUM.** Pour une variable normalisée $z_{t}$, on peut suivre :

$$S_{t}^{+} = \max(0, S_{t-1}^{+} + z_{t} - \nu), \qquad \text{alerte si } S_{t}^{+} > h$$

$\nu$ et $h$ sont calibrés sur le trafic normal. Cette méthode détecte un changement de distribution ; elle ne connaît pas son intention malveillante.
* **PCA / SVD.** On construit une matrice $X \in \mathbb{R}^{T \times m}$ de mesures temporelles normalisées. La décomposition $X \approx U_{k} \Sigma_{k} V_{k}^{\top}$ représente le régime principal ; la norme du résidu $\|X - U_{k} \Sigma_{k} V_{k}^{\top}\|$ peut signaler une déviation globale. Cette stratégie nécessite un historique normal représentatif et une mise à jour contrôlée du modèle ; sinon le modèle absorbe progressivement l'attaque ou considère les changements d'usage comme des anomalies.

Ces outils sont pertinents comme baselines, non comme éléments à empiler tous dans le MVP. Le protocole expérimental devra décider si l'un d'eux apporte une information complémentaire aux indicateurs simples.

---

## VII. Réconcilier feedback réseau, feedback d'extrémité et détection

### 21. Fusion sous incertitude, sans conclure trop vite à une attaque

Supposons que le collecteur anticipe un RTT $\hat{D}_{f,p}$ et que le client rapporte $D_{f,p}^{\text{obs}}$. Le résidu :

$$\epsilon_{f,p}(t) = D_{f,p}^{\text{obs}}(t) - \hat{D}_{f,p}(t)$$

signale une erreur de prédiction, pas une attaque. On peut utiliser un score robuste :

$$z_{f,p} = \frac{|\epsilon - \text{médiane}(\epsilon)|}{1.4826 \cdot \text{MAD} + \epsilon_{0}}$$

pour sélectionner des chemins nécessitant plus de mesures. Pour agir, il faut vérifier la concordance avec les compteurs, la fiabilité de l'agent, la répétition du signal et la possibilité d'une cause terminale.

Pour le calcul de chemins, le retour d'extrémité peut corriger un terme de performance ou l'incertitude $U_{e}$. Il ne devrait pas être automatiquement additionné au risque cyber. Des relations de cause à effet peuvent être investiguées dans le laboratoire, mais elles demandent des scénarios où l'on sait exactement quand et où une attaque a été déclenchée.

### 22. Contrôle multi-échelle et temporalités

| Boucle | Horizon conceptuel | Événement | Action |
| :--- | :--- | :--- | :--- |
| **Lien / ports** | Court, échantillonné selon charge CPU | Congestion, panne | Recalcul capacité et routes candidates |
| **Sécurité** | Fenêtres et événements persistants | Changement de structure des flux | Diagnostic, confiance, éventuelle mitigation |
| **Bout-en-bout** | Plus lent, selon sondes et agrégation | Dégradation du goodput / RTT | Valider effet, corriger estimation |
| **Planification** | Plusieurs cycles | Tendance et topologie | Recalibrage et adaptation des paramètres |

Ces horizons ne doivent pas être fixés arbitrairement à « 1 seconde » ou « 10 secondes » : on mesurera le délai introduit par les fenêtres et on établira une courbe fraîcheur des données / charge CPU / stabilité. Une fréquence excessive peut saturer le contrôleur et fausser les mesures de sécurité.

---

## VIII. Temps de réaction et impact sur l'ensemble du circuit

### 23. Qu'est-ce que le « temps de réaction DDoS » ?

Il n'existe pas une seule valeur de temps valable pour tous les DDoS. L'instant de début $t_{0}$ et la phase de propagation dépendent de la topologie, des files d'attente, des limitations et de la charge. On doit mesurer plusieurs délais :

$$T_{\text{detect}} = t_{\text{alert}} - t_{0}$$

$$T_{\text{decide}} = t_{\text{decision}} - t_{\text{alert}}$$

$$T_{\text{install}} = t_{\text{rules\_ok}} - t_{\text{decision}}$$

$$T_{\text{effect}} = t_{\text{qos\_ok}} - t_{\text{rules\_ok}}$$

$$T_{\text{protect}} = T_{\text{detect}} + T_{\text{decide}} + T_{\text{install}} + T_{\text{effect}}$$

Le délai de fenêtre peut dominer si la détection repose sur de longues fenêtres ; le délai de contrôle peut dominer sous une rafale de `Packet-In`. Le dernier délai, $T_{\text{effect}}$, rappelle qu'installer une règle n'implique pas instantanément que la QoS s'est améliorée. On horodatera l'attaque, la première mesure anormale, la décision, les réponses de l'équipement et les métriques d'extrémité.

Un laboratoire doit fournir des distributions et quantiles de ces délais, pas seulement leur moyenne. Le temps à partir duquel l'attaque affecte chaque lien peut également être observé, à condition de disposer de compteurs synchronisés et de reconnaître les limites de résolution.

```
|---- fenêtre de mesure ----|-- classification --|---- optimisation ----|-- installation --|---- effet confirmé ----|
0                          33                   48                     68                 82                       100
                                       (temps relatif — illustratif, pas une mesure)
```
*Figure 3 : Décomposition illustrative du cycle de réaction*

### 24. Coût et risques des changements de route

Une modification de route peut induire perte temporaire, délai supplémentaire, ou réordonnancement. La procédure recommandée est :
1. Génération d'un plan ;
2. Vérification des chemins et ports ;
3. Installation des nouvelles règles ;
4. Confirmation ;
5. Bascule contrôlée ;
6. Retrait de l'ancien état ;
7. Évaluation.

La synchronisation à l'échelle de plusieurs commutateurs n'est pas atomique par défaut ; il faut documenter les fenêtres transitoires et gérer l'échec partiel.

Le coût de changement dans l'optimiseur doit refléter la quantité de trafic déplacée, le nombre de règles et/ou la gêne empirique mesurée, plutôt qu'une pénalité constante arbitraire. Une définition expérimentale possible est :

$$C_{\text{switch}} = \kappa_{1} \sum_{f,p} b_{f} \left|x_{f,p} - x_{f,p}^{\text{old}}\right| + \kappa_{2} N_{\text{FlowMod}}$$

Les unités et poids doivent être homogénéisés.

---

## IX. Sécurité : reroutage, filtering et danger des faux positifs

### 25. Pourquoi une politique de reroutage peut échouer contre un DDoS

Si les attaquants et les utilisateurs légitimes convergent vers la même destination dont le lien d'accès est saturé, redistribuer les routes ne supprime pas l'excès de charge à l'entrée du service. Même lorsqu'il existe plusieurs chemins intermédiaires, les affecter au trafic d'attaque ne protège pas nécessairement le serveur.

La politique doit donc distinguer :
1. **Répartir les flux légitimes** lorsque des chemins alternatifs ont de la capacité ;
2. **Limiter ou filtrer les sources classées à haute confiance**, idéalement au plus près de l'entrée ;
3. **Ne pas supprimer des flux légitimes** sur la seule base d'un RTT élevé.

Cette séparation suit les principes de mitigation sélective discutés par Wang et al. `[S10]`.

Un cas critique est l'attaque à faible débit sur le plan de contrôle : une mesure de débit faible peut masquer une multiplication des nouveaux flux et `Packet-In`. Les données nécessaires ne sont pas les mêmes que pour un *flood* volumétrique.

### 26. Robustesse à l'injection et à la manipulation des retours

Les observations peuvent être erronées même sans attaquant adaptatif. Un hôte peut déclarer une perte forte parce qu'il est *CPU-bound* ; un agent peut échantillonner une route retour différente ; un lien peut être mal identifié ; une horloge peut dériver. Le système doit appliquer des contrôles de plausibilité, comparer plusieurs sources et contrôler la fraîcheur des mesures. **Une donnée d'extrémité non authentifiée n'est jamais utilisée seule pour bloquer une source.**

Une politique de moindre dommage en cas d'incertitude peut donner la priorité au trafic critique, conserver une route sûre et activer une surveillance ciblée plutôt qu'une mitigation irréversible. Le mécanisme de rétablissement doit retirer progressivement les blocages temporaires lorsque les preuves disparaissent.

---

## X. Coût CPU, mémoire, télémétrie et passage à l'échelle

### 27. Évaluer plutôt que supposer le coût du système

On décompose le coût total de décision :

$$T_{\text{cycle}} = T_{\text{poll}} + T_{\text{features}} + T_{\text{infer}} + T_{\text{paths}} + T_{\text{optim}} + T_{\text{guard}} + T_{\text{deploy}}$$

Et l'usage mémoire (ordre de grandeur, hors *overhead* Python) :

$$M_{\text{samples}} \approx 8 |E| m \left\lceil \frac{W}{\Delta} \right\rceil \text{ octets}$$

* **Exemple purement illustratif :** $100$ liens, $12$ variables, $60$ observations par lien donnent $100 \times 12 \times 60 \times 8 = 576\,000\text{ octets}$, soit environ $0.58\text{ Mo}$ de valeurs `float64` brutes. Les structures Python, objets, index, fenêtres multiples et files de traitement peuvent porter l'utilisation réelle bien plus haut. Un état par flux peut devenir dominant lorsque le nombre de flux dépasse largement celui des liens.

Pour le polling des ports, le volume de requêtes est approximativement proportionnel à $|E|/\Delta$ si la granularité est fixée. Le coût de Dijkstra dépend approximativement de $O((|V|+|E|)\log|V|)$ avec une implémentation adaptée, et doit être multiplié par le nombre de classes et de chemins testés. Un optimiseur multi-flux peut alors devenir plus coûteux que le détecteur lui-même.

### 28. Économie de calcul : déclenchement sélectif

Une cascade peut réduire la dépense :
* **Étage 1 :** compteurs et EWMA sur toutes les liaisons ;
* **Étage 2 :** calcul de caractéristiques plus riches uniquement sur zones anormales ;
* **Étage 3 :** modèle ML et optimisation complète lorsque l'impact ou la confiance est élevé.

Une file d'événements bornée et la limitation du nombre de recalculs par seconde protègent le contrôleur.

L'objectif scientifique est de tracer la frontière : $T_{\text{detect}}$ versus CPU, précision versus RAM, bon débit versus nombre de changements, nombre de liens versus temps de décision. Les seuils de surcharge seront construits à partir des profils effectivement observés sur le banc d'essai, et non copiés de chiffres appartenant à d'autres machines.

### 29. Profilage et expérience de montée en charge

Pour chaque taille $|V|, |E|$, nombre de classes $|\mathcal{F}|$, nombre de routes candidates $K$ et fréquence $1/\Delta$, enregistrer :
* Moyenne et p95 du temps CPU ;
* RSS max ;
* Nombre de règles ;
* `Packet-In`/s, `Flow-Mod`/s ;
* Volume de télémétrie et goodput légitime.

Augmenter une seule variable à la fois, puis tester quelques interactions ($\text{nombre de flux} \times \text{fréquence}$ ; $\text{taille du graphe} \times K$). Le point de rupture est celui où les délais dépassent la période de collecte ou où la QoS régresse nettement.

---

## XI. Algorithme proposé : de la baseline au modèle avancé

### 30. Version de référence recommandée

* **Étape 0 — Topologie et demande :** Construire le graphe à partir de la configuration et des découvertes ; estimer $b_{f}$ pour les classes expérimentales et les capacités $C_{e}$.
* **Étape 1 — Observations :** Collecter métriques ports et feedback optionnel, contrôler horodatage et qualité.
* **Étape 2 — Diagnostic :** Distinguer congestion, panne, suspicion et incertitude.
* **Étape 3 — Routes candidates :** Générer $K$ chemins valides par classe, en excluant les liens indisponibles.
* **Étape 4 — Optimisation :** Affecter les classes sous capacités et coûts dynamiques.
* **Étape 5 — Garde-fous :** Comparer au plan précédent, vérifier hystérésis et effet attendu.
* **Étape 6 — Installation :** Déployer, vérifier et journaliser.
* **Étape 7 — Mesure d'impact :** Mesurer goodput et délais, puis réviser les décisions au prochain cycle.

```text
INPUT: topologie G, état mesuré M_t, affectation X_{t-1}

M_t <- validate_and_align(collect_sdn(), optional_endpoint_feedback())
if stale(M_t) or unavailable_controller():
    return safe_existing_policy()

A_t <- lightweight_detector(features(M_t))
if trigger(A_t, quality=M_t.quality):
    A_t <- optional_specialized_detector(A_t, features(M_t))

R_t <- temporal_risk_update(R_{t-1}, A_t, confidence, dt)
C_t <- estimate_residual_capacity(M_t)
P_t <- bounded_candidate_paths(G, K, constraints)

X_proposed <- minimize_global_cost(P_t, demands, C_t, R_t, X_{t-1})
X_safe <- policy_guard(X_proposed, X_{t-1}, risk_thresholds, capacity, hold_time, topology_version)

result <- apply_verify_or_rollback(X_safe)
log(M_t, A_t, R_t, X_proposed, X_safe, result, cpu, memory)
return result
```

Cette proposition est une conception à expérimenter, non un algorithme publié avec garanties universelles. Sa force est la séparation des mécanismes, qui permet d'identifier celui responsable d'un gain ou d'une régression.

### 31. Améliorations possibles, dans un ordre rationnel

* **Niveau A — Heuristique :** Dijkstra pondéré, $K$ chemins candidats, pénalité de congestion convexe, affectation par flux et coût de changement.
* **Niveau B — Estimation :** EWMA asymétrique, qualité et âge des observations, CUSUM, feedback d'extrémité et recalibrage.
* **Niveau C — Détection :** LightGBM/Random Forest calibré, détection de dérive, analyse ciblée des liens et flux suspects.
* **Niveau D — Optimisation avancée :** Relaxation convexe, MPC à horizon court ou algorithme de bandit contextuel dans un simulateur contrôlé.
* **Niveau E — Apprentissage sur graphes :** GNN de prédiction de performance et éventuellement politique RL avec contraintes de sûreté, seulement si la validation inter-topologies et le budget de calcul justifient ce saut.

Le MPC (*Model Predictive Control*) pourrait minimiser la performance attendue sur $H$ étapes :

$$\min_{x_{t:t+H}} \sum_{h=0}^{H} \gamma^{h} J(x_{t+h}, \hat{s}_{t+h})$$

en appliquant seulement le premier contrôle et en réoptimisant. Il faut alors un modèle prédictif crédible ; une mauvaise prévision peut être pire qu'une simple heuristique réactive. Bandits et RL explorent des actions ; l'exploration dangereuse doit rester confinée au simulateur ou être protégée par un garde-fou dur.

---

## XII. Protocole expérimental défendable

### 32. Hypothèses de recherche falsifiables

* **H1 — Répartition :** `B2` améliore le goodput légitime ou la congestion maximale par rapport à `B1` lors de charges déséquilibrées, sans augmentation incontrôlée des pertes.
* **H2 — Risque :** `B3` réduit l'exposition du trafic légitime aux segments suspects par rapport à `B2` dans les scénarios où une voie alternative saine existe.
* **H3 — Stabilité :** `B4` réduit les changements inutiles et préserve la récupération après une alerte brève par rapport à `B3`.
* **H4 — Feedback :** L'apport du retour d'extrémité se manifeste par une meilleure détection des dégradations de QoS non capturées par les seuls compteurs, sans confondre ces dégradations avec un DDoS.
* **H5 — Mitigation :** Une politique ciblée protège mieux le service qu'un reroutage indiscriminé lorsque le goulot d'étranglement final reste commun.
* **H6 — Coût :** Une cascade légère maintient le p95 du temps de contrôle et la mémoire à des niveaux compatibles avec la fréquence d'action ; tout gain doit être rapporté avec son coût.

### 33. Baselines d'ablation

| Code | Changement introduit | Explication recherchée |
| :--- | :--- | :--- |
| **B0** | Route fixe, coût nominal | Référence minimale (ne constitue pas OSPF réel si non exécuté) |
| **B1** | Coût dynamique délai + congestion, route unique | Effet de la QoS adaptative |
| **B2** | `B1` + distribution multi-chemins des flux | Effet de l'équilibrage de charge |
| **B3** | `B2` + risque d'anomalie | Contribution de la sécurité |
| **B4** | `B3` + mémoire, *gating* et hystérésis | Contribution de la stabilisation |
| **B5** | `B4` + mitigation ciblée | Capacité à ne pas déplacer un DDoS |
| **B6** | `B5` + feedback bout-en-bout | Valeur informationnelle des extrémités |

Deux ablations indépendantes : détecteur simple vs LightGBM, puis heuristique vs solveur en imposant les mêmes contraintes. Cette séparation évite de multiplier simultanément les nouveautés et de rendre les gains impossibles à attribuer.

### 34. Matrice de scénarios et signaux à surveiller

| Scénario | Cause réelle connue dans l'expérience | Mesure discriminante | Critère important |
| :--- | :--- | :--- | :--- |
| **Nominal** | Aucun incident | RTT, charge, routes | Aucun reroutage inutile |
| **Congestion légitime** | Plusieurs flux utiles | Utilisation, perte, goodput | `B2` vs `B1` |
| **Flash crowd** | Hausse légitime de demandes | Diversité des connexions, bonne foi | FPR du détecteur |
| **Flooding contrôlé** | Trafic d'attaque identifié | Score, nouveaux flux, goodput sain | `B5` vs `B3` |
| **Attaque à faible débit** | Surcroît de nouveaux flux / `Packet-In` | Contrôle, pas seulement bps | Couverture des features |
| **Faux positif injecté** | Aucune attaque réelle | Coût de mauvais changement | `B4` vs `B3` |
| **Alerte courte** | Signal éphémère | Décroissance, *flapping* | Durée de récupération |
| **Lien rompu** | Panne physique/logique | Découverte de topologie | Continuité de service |
| **Chemins saturés** | Capacités globales insuffisantes | Débit non servi | Comportement sûr |
| **Feedback défaillant** | Agent absent ou trompeur | Qualité/âge du signal | Absence de mitigation erronée |
| **Échelle augmentée** | Augmentation $V, E, F, K$ | p95 calcul, CPU, RSS | Seuil de dégradation |

Les expériences malveillantes sont confinées à un environnement de laboratoire isolé et autorisé. On mesure leur comportement et leur mitigation, sans relayer du trafic vers des ressources externes.

### 35. Mesures et protocole statistique

* **QoS :** goodput légitime, perte, RTT p50/p95, jitter, temps de complétion des flux.
* **Sécurité :** précision, rappel, FPR, PR-AUC, calibration Brier/ECE, exposition de flux légitimes à des segments suspects.
* **Contrôle :** temps de détection, d'optimisation, d'installation, d'effet, `Flow-Mod`/s, `Packet-In`/s.
* **Stabilité :** nombres de changements, amplitude des parts déplacées, durée d'une route.
* **Ressources :** CPU, RSS et messages de supervision.
* **Fiabilité :** erreurs d'installation, états sans route, déclenchements sous données manquantes.

Pour chaque variante et scénario : répéter sous plusieurs *seeds* et profils de trafic, comparer les paires d'essais équivalents et fournir intervalles de confiance ou dispersion. Ne pas affirmer une « amélioration de $30\%$ » avant d'avoir défini précisément le numérateur, le dénominateur, les scénarios et l'incertitude de mesure.

### 36. Analyse de sensibilité

Tester la robustesse des paramètres $\alpha, \beta, \chi, \lambda$, des constantes de temps $\tau_{\text{up}}, \tau_{\text{down}}$, des seuils d'hystérésis, de $K$, de $\rho$, de la fréquence de collecte et du seuil de lancement du modèle expert.

Les figures à produire sont :
* Courbe de compromis goodput-risque ;
* CPU-fraîcheur ;
* FPR-délai de protection ;
* Nombre de routes modifiées-goodput ;
* Taille du graphe-temps de décision.

Une solution qui gagne une fraction de RTT mais multiplie les reroutages ou surcharge le contrôleur n'a pas nécessairement de valeur. Inversement, un mécanisme qui préserve la QoS tout en réduisant les faux changements peut constituer une contribution convaincante.

---

## XIII. Ce que l'on peut défendre scientifiquement et ce qu'on ne peut pas

### 37. Contribution réaliste du TP

La contribution crédible n'est ni un nouveau protocole Internet ni une « détection parfaite ». C'est une architecture expérimentale et une politique de décision explicable qui :
1. Sépare congestion et malveillance ;
2. Répartit les flux sous contraintes ;
3. Associe un score de sécurité temporel à l'optimisation ;
4. Mesure la QoS jusqu'aux extrémités et le coût complet du contrôle ;
5. Permet d'isoler le gain de chaque composant.

Le point potentiellement original à l'échelle du projet est **l'évaluation croisée du feedback source-destination, de la mémoire/gating et de l'équilibrage de charge sous détection imparfaite**, pas leur simple juxtaposition. Il restera à vérifier systématiquement le degré de nouveauté par rapport à des travaux spécifiques si une publication est envisagée.

### 38. Hypothèses à ne jamais transformer en résultats

* Un score ML supérieur n'implique pas un meilleur goodput.
* Un lien fortement utilisé n'est pas nécessairement attaqué.
* Un RTT élevé ne prouve pas une attaque ni même une lenteur du chemin aller.
* Une baisse de risque n'est pas une preuve de nettoyage du trafic hostile.
* Un groupe `select` pondéré ne garantit pas une répartition par octets exactement égale aux poids.
* Un algorithme RL/GNN ne garantit ni une réaction plus rapide ni une meilleure robustesse qu'une heuristique.
* Une trace d'attaque réelle CAIDA ne remplace pas la validation de la boucle fermée sous Mininet.
* Une formule de complexité ne remplace pas des mesures de CPU et de mémoire.

---

## XIV. Chemin de travail recommandé

* **Phase 1 — Fondations :** Construire `B0` puis `B1`, établir télémétrie et mesures end-to-end de référence.
* **Phase 2 — Gestion de charge :** Introduire `B2` et vérifier la capacité réelle des groupes et la répartition par flux.
* **Phase 3 — Sécurité :** Construire un détecteur statistique, un dataset local et `B3` ; contrôler séparément faux positifs et vrai DDoS.
* **Phase 4 — Dynamique :** Introduire mémoire temporelle, garde-fous et `B4` ; analyser les oscillations.
* **Phase 5 — Mitigation et feedback :** Intégrer `B5` puis `B6`, profiler CPU/mémoire et produire les ablations.
* **Phase 6 — Recherche avancée :** Tester uniquement les extensions qui ont un problème identifié et un budget de validation : CUSUM, LightGBM, PCA, MPC, puis éventuellement GNN/RL.

> **Question de clôture.** Après chaque amélioration, demander non pas « est-ce que le modèle est plus avancé ? », mais *« quelle erreur identifiée dans la baseline corrige-t-il, à quel coût, et par quel test reproductible peut-on le démontrer ? »*

---

## XV. Note de validation expérimentale (post-hoc)

Cette section a été ajoutée après la campagne de mesures ; elle ne change pas le
caractère propositionnel des sections I–XIV. Le détail des tableaux, figures et
verdicts est dans `docs/audit/09_FINAL_COMPARISON.md` ; les données de référence
sont `results_clean/` et `figures_clean/`.

### 39. Périmètre

- **204 runs valides**, seeds 4-6, topologies t1/t2/t3, sans fichier iperf
  vide. Le modèle a été entraîné uniquement sur les seeds 1-3
  (`--split runs`) : les seeds 4-6 sont donc hors échantillon.
- Trois seeds seulement : les IC 95 % appariés restent larges ; un verdict
  « non concluant » signifie « effet non démontré », pas « effet nul prouvé ».
- Comparaisons secondaires : ancien modèle `aa381ce` (204 runs, seeds 1-3) et
  nouveau modèle in-sample partiel `nogit` (118 runs, archive incomplète).

### 40. Résultats saillants

| Résultat | Verdict clean | Chiffre clé |
|---|---|---|
| H1 S2 — multipath | **soutenu** | B2 26.7 vs B1 14.8 Mbit/s (+11.9 ± 11.7) |
| H1b S2 — perte ping | **soutenu** | −0.0337 ± 0.019 |
| H3 S6/S7 — stabilité B4 vs B3 | **soutenu** | −523 ± 233 / −622 ± 212 reroutes/min |
| H4b S10/S11 — sûreté du feedback | **soutenu** | 0 mitigation d'hôte légitime |
| H6 S1/S2/S4 — contrôle | **soutenu** | 70/105/72 ms p95 (S1 n=2) |
| A2 S6 — faux positifs LightGBM | **soutenu** | B5-LGBM 0 vs B5 50.7 source-s |
| H2 S4 — exposition | non concluant | −0.058 ± 0.111 |
| H4 S11 — efficacité RTT | **non soutenu** | +24.7 ± 131 ms ; check flux 2/3 échec |
| H5 S4 — mitigation ciblée | **non confirmé** | 0.512 ± 2.17 (ancien 4.06 ± 1.96) |
| H6 S12 — passage à l'échelle | **échec** | 1066.6 ± 226.9 ms p95 |
| H1 S3 / H1b S3 / H3b / A1 / A2 S4 | non concluants ou contredits | — |

Points à retenir :

- **Multipath :** le gain S2 est le résultat le plus solide ; en S3, le gain de
  goodput n'est pas démontré et B2 augmente la perte ping (H1b S3 contredit).
- **Stabilité :** B4 réduit massivement les reroutes inutiles en S6/S7, avec
  0-24 source-secondes de faux positifs et un goodput maintenu (~12 Mbit/s).
- **Feedback d'extrémité :** sûr (aucune mitigation légitime) mais pas efficace
  pour le RTT p95 ; le check de déplacement des flux S11 B6 échoue sur 2 seeds.
- **Modèle :** sur les 4 runs S4 réellement hors échantillon, le nouveau modèle
  détecte plus vite (2.18 vs 3.59 s) et mitige plus vite (4.80 vs 6.83 s), mais
  avec plus de faux positifs (43.25 vs 18.50 source-s), concentrés sur B3/B4.
- **Faux positifs live :** B3 a 126 source-s et une précision de 0.44 en S4
  clean ; B4/B5/B5-LGBM/B6 sont à 0/0/0/4. En S3, B4/B5 sont à 195/193 et
  B5-LGBM à 0 : le modèle appris corrige un faux positif préexistant du
  détecteur analytique.
- **Low-rate (S5) :** détection très instable (B5 sans détection mesurable,
  B3 51.9 ± 195 s, B5-LGBM 4.17 ± 10.35 s) et cycle p95 ~7 s ; aucune
  revendication forte.

### 41. Conséquences pour la rédaction

- Utiliser les seeds 4-6 comme base principale ; placer `aa381ce` et `nogit` en
  comparaison secondaire, jamais comme preuve de généralisation.
- Revendiquer : H1 S2, H3 S6/S7, H4b, H6 sur petites topologies, A2 S6.
- Ne pas revendiquer : H2, H4 (efficacité), H5, H6 à l'échelle S12 ; présenter
  H1 S3/H1b S3/H3b/A1/A2 S4 comme non tranchés ou contredits.
- Pour le modèle, expliciter le compromis rapidité/faux positifs et ne pas
  présenter `precision=0.9613` ou `fpr=0.00158` comme des métriques live.
- Pour le feedback d'extrémité, conclure « sûr mais non efficace pour le RTT »
  et documenter le check S11 (2/3 seeds).

---

## Bibliographie commentée et ressources de données

### Normes et mécanismes de routage
* **`[S1]`** J. Moy, *OSPF Version 2*, RFC 2328, 1998. https://www.rfc-editor.org/rfc/rfc2328.html — référence pour le routage à état de liens et ECMP.
* **`[S2]`** IETF, *Segment Routing Architecture*, RFC 8402, 2018. https://www.rfc-editor.org/rfc/rfc8402.html — architecture des chemins explicites.
* **`[S3]`** IETF, *Segment Routing Policy Architecture*, RFC 9256, 2022. https://www.rfc-editor.org/rfc/rfc9256.html — politiques et steering.
* **`[S4]`** Open Networking Foundation, *OpenFlow Switch Specification v1.3.4*. https://opennetworking.org/wp-content/uploads/2014/10/openflow-switch-v1.3.4.pdf — tables, groupes, compteurs, meters.
* **`[S5]`** IETF, *Two-Way Active Measurement Protocol*, RFC 5357, 2008. https://www.rfc-editor.org/rfc/rfc5357.html — métriques RTT bidirectionnelles.
* **`[S6]`** Open vSwitch, *ovs-ofctl manual*. https://www.openvswitch.org/support/dist-docs/ovs-ofctl.8.html — fonctionnement des groupes `select` et limites de pondération.
* **`[S7]`** M. Alizadeh et al., *CONGA: Distributed Congestion-Aware Load Balancing for Datacenters*, SIGCOMM 2014. https://doi.org/10.1145/2619239.2626316 — flowlets et feedback de congestion.
* **`[S8]`** N. Katta et al., *HULA: Scalable Load Balancing Using Programmable Data Planes*, SOSR 2016. https://doi.org/10.1145/2890955.2890968 — probes et état local limité.

### Sécurité, détection et apprentissage
* **`[S9]`** Saidane et al., *Towards DDoS-aware Routing in SDN using Cross-layer Knowledge Transfer*, INISTA 2023. https://doi.org/10.1109/INISTA59065.2023.10310627 — transfert de suspicion vers le routage.
* **`[S10]`** K. Wang et al., *Detection and mitigation of DDoS attacks based on multi-dimensional characteristics in SDN*, Scientific Reports 14, 16421, 2024. https://doi.org/10.1038/s41598-024-66907-z — détection en deux niveaux et mitigation.
* **`[S11]`** E. A. AL Mandhari et al., *A systematic literature review on the accuracy of machine learning based DDoS detection techniques in SDN*, 2026. https://link.springer.com/article/10.1007/s10791-026-10050-y — limites des comparaisons centrées sur l'accuracy.
* **`[S12]`** *A Systematic Review of Machine-Learning-Based Detection of DDoS Attacks in Software-Defined Networks*, Future Internet 18(2), 109, 2026. https://doi.org/10.3390/fi18020109 — datasets et reproductibilité.
* **`[S13]`** *RouteNet-Fermi: Network Modeling With Graph Neural Networks*, IEEE/ACM Transactions on Networking, 2023. https://doi.org/10.1109/TNET.2023.3269983 — modèles GNN de performance réseau.
* **`[S14]`** Y. He et al., *Reinforcement learning-based SDN routing scheme empowered by causality detection and GNN*, Frontiers in Computational Neuroscience, 2024. https://doi.org/10.3389/fncom.2024.1393025 — RL et représentation du graphe.
* **`[S15]`** P4 Language Consortium, *Specifications: In-Band Network Telemetry*. https://p4.org/specifications/ — architecture INT et data plane programmable.

### Datasets officiels
* **`[S16]`** UNB / CIC, *DDoS Evaluation Dataset CIC-DDoS2019*. https://www.unb.ca/cic/datasets/ddos-2019.html — PCAP et CSV capturés sur banc expérimental.
* **`[S17]`** UCD ASEADOS, *InSDN Datasets Published (2020)*. https://aseados.ucd-cs.ie/insdn-datasets-published/ — données d'attaques en réseau SDN.
* **`[S18]`** CAIDA, *The CAIDA DDoS Attack 2007 Dataset*. https://www.caida.org/catalog/datasets/ddos-20070804_dataset/ — trace d'attaque réelle, conditions d'accès à respecter.
* **`[S19]`** WIDE Project, *MAWI Working Group Traffic Archive*. https://mawi.nezu.wide.ad.jp/mawi/ — traces de backbone réelles et étiquetage partiel.
* **`[S20]`** Ryu documentation, *Ryu not currently maintained; OS-Ken alternative*. https://ryu.readthedocs.io/en/latest/getting_started.html — choix de framework à vérifier.

> **Document associé.** *Livrable 1 — Analyse des besoins et conception.* Les exigences RF/RNF, l'UML, les interfaces et les tests d'acceptation du premier dossier forment le cahier des charges de mise en œuvre de la recherche présentée ici.

---

## Annexe A — Modélisation UML

Cette annexe traduit la proposition des parties I à XI en modèles UML, afin de servir de guide direct à l'implémentation. Les diagrammes ne décrivent pas un logiciel déjà réalisé : ils formalisent l'architecture recommandée en trois boucles (résumé exécutif, §22), l'algorithme de référence (§30) et la politique de décision (§2, §19, §25). Les noms de classes et de méthodes reprennent ceux du pseudo-code du §30 ; les symboles suivent la notation du §11.

### A.1 Diagramme de cas d'utilisation

Acteurs externes et fonctions attendues du contrôleur. Les relations `«include»` traduisent les étapes obligatoires de chaque cycle ; les relations `«extend»` correspondent aux mécanismes conditionnels : analyse approfondie lorsque la confiance est moyenne (§19), mitigation ciblée lorsque le goulot reste commun (§25), validation par les extrémités lorsque le feedback est activé (§7).

```mermaid
flowchart TB
    Admin(["Évaluateur / administrateur"])
    Switch(["Commutateur OpenFlow (OVS)"])
    Endpoint(["Agent d'extrémité (optionnel)"])
    Traffic(["Générateur de trafic (légitime / attaque labo)"])

    subgraph Controller["Contrôleur SDN adaptatif (prototype Mininet / OVS)"]
        UC_Mitigate(["Mitiger le trafic suspect (ciblé)"])
        UC_Validate(["Valider l'effet bout-en-bout"])
        UC_Run(["Exécuter scénarios et ablations B0-B6"])
        UC_Monitor(["Superviser QoS, risque, CPU et mémoire"])
        UC_Distribute(["Répartir les flux sous contraintes de capacité"])
        UC_Risk(["Mettre à jour le risque temporel (EWMA asymétrique)"])
        UC_Paths(["Générer K chemins candidats"])
        UC_Guard(["Contrôler la décision (hystérésis, T_hold, r_hard)"])
        UC_Diag(["Diagnostiquer la situation (congestion / attaque / panne)"])
        UC_Deep(["Analyse approfondie (détecteur spécialisé)"])
        UC_Install(["Installer, vérifier ou annuler les règles"])
        UC_Fresh(["Valider qualité et fraîcheur des mesures"])
        UC_Telemetry(["Collecter la télémétrie (ports, flux, Packet-In)"])
        UC_Detect(["Détecter une anomalie (détecteur léger)"])
    end

    Admin --> UC_Run
    Admin --> UC_Monitor
    UC_Run --> Traffic
    UC_Validate --> Endpoint
    UC_Telemetry --> Switch
    UC_Install --> Switch

    UC_Mitigate -.->|«extend» risque élevé persistant, goulot commun| UC_Distribute
    UC_Validate -.->|«extend» feedback activé| UC_Distribute

    UC_Distribute -.->|«include»| UC_Risk
    UC_Distribute -.->|«include»| UC_Paths
    UC_Distribute -.->|«include»| UC_Guard

    UC_Risk -.->|«include»| UC_Diag
    UC_Guard -.->|«include»| UC_Install

    UC_Diag -.->|«include»| UC_Fresh
    UC_Diag -.->|«include»| UC_Telemetry
    UC_Diag -.->|«include»| UC_Detect

    UC_Deep -.->|«extend» confiance moyenne| UC_Detect
```
*Figure A.1 : Diagramme de cas d'utilisation du contrôleur adaptatif*

---

### A.2 Diagramme de composants — architecture en trois boucles

Découpage du système en plans (données, contrôle, analyse, expérimental) et répartition des modules entre les trois boucles du §22 : QoS et capacité (rapide), sécurité (sur événement), validation de bout en bout (lente). Seul l'`Actuator` modifie les règles OpenFlow ; les agents d'extrémité alimentent l'incertitude $U_{e}$ mais ne déclenchent jamais seuls une mitigation (§7, §26).

```mermaid
flowchart TB
    subgraph DataPlane["Plan de données (Mininet)"]
        OVS["Open vSwitch\nOpenFlow 1.3"]
        Hosts["Hôtes légitimes /\nattaque labo"]
        Agents["Agents d'extrémité\n(ping, iperf3)"]
        Hosts --> OVS
    end

    subgraph ControlPlane["Plan de contrôle"]
        OSKen["Contrôleur OS-Ken"]
    end

    subgraph AnalysisPlane["Plan d'analyse et de décision"]
        subgraph Loop2["Boucle 2 — Sécurité (sur événement)"]
            FE["FeatureExtractor"]
            LD["Détecteur léger"]
            SD["Détecteur spécialisé"]
            TRU["TemporalRiskUpdater"]
            FE --> LD
            LD -->|gating| SD
            LD --> TRU
            SD --> TRU
        end

        subgraph Loop1["Boucle 1 — QoS et capacité (rapide)"]
            TC["TelemetryCollector"]
            PG["PathGenerator"]
            CE["CapacityEstimator"]
            TC --> PG
            TC --> CE
        end

        subgraph Loop3["Boucle 3 — Validation (lente)"]
            EF["EndpointFeedback"]
            RA["ResidualAnalyzer"]
            EF --> RA
        end

        subgraph Decision["Décision"]
            Actuator["Actuator"]
            GO["GlobalOptimizer"]
            PolGuard["PolicyGuard"]
            GO -->|X_proposed| PolGuard
            PolGuard -->|X_safe| Actuator
        end

        TC --> FE
        TRU -->|R_t| GO
        PG -->|chemins K| GO
        CE -->|C_res| GO
        RA -->|U_e| GO
    end

    subgraph ExpPlane["Plan expérimental"]
        ER["ExperimentRunner\n(scénarios S0-S12)"]
        DL["DecisionLogger"]
        Prom["Prometheus / Grafana"]
        ER -->|traces| DL
        DL --> Prom
    end

    OVS -->|OpenFlow| OSKen
    OSKen -->|stats ports / flux| TC
    Agents -->|RTT, pertes, goodput| EF
    Actuator -->|Flow-Mod / rollback| OSKen
    Actuator --> DL
```
*Figure A.2 : Composants et flux d'information entre les trois boucles*

---

### A.3 Diagramme de classes — services de décision

Classes responsables du cycle de décision et leurs signatures. `Detector` est une interface : le détecteur léger (seuils, EWMA, CUSUM) et le détecteur spécialisé (RF / LightGBM) sont interchangeables, ce qui rend possible l'ablation « détecteur simple vs LightGBM » (§33). Les paramètres portés par chaque classe sont ceux des §14, §15, §18 et §19.

```mermaid
classDiagram
    note for TelemetryCollector "ControlLoop.step() (période Delta) orchestre\nces services dans l'ordre du pseudo-code §30\n(voir diagramme d'activité A.6)."

    class TelemetryCollector {
        -rho : float
        +collect_sdn() RawStats
        +optional_endpoint_feedback() List~EndpointFeedback~
        +validate_and_align(...) Measurement
    }

    class FeatureExtractor {
        +features(M : Measurement) FeatureBatch
    }

    class Detector {
        <<interface>>
        +score(x : FeatureBatch) AnomalyScore
    }

    class LightweightDetector {
        <<seuils, EWMA, CUSUM>>
    }

    class SpecializedDetector {
        <<RF / LightGBM>>
    }

    class TemporalRiskUpdater {
        -tau_up, tau_down : float
        -g0, g_min, g_max : float
        +update(R_prev, A, q, dt) RiskState
        +gate(q, I) float
    }

    class NetworkGraph {
        -version : int
        +k_shortest_paths(f, K) List~Path~
        +is_loop_free(p : Path) bool
    }

    class CostModel {
        -alpha, beta, chi, lambda, zeta : float
        +phi(u) float
        +psi(r) float
        +link_cost(s, r) float
    }

    class GlobalOptimizer {
        -eta, kappa, omega : float
        +minimize_global_cost(P, b, C_res, R, X_prev) Allocation
    }

    class PolicyGuard {
        -r_hard : float
        -hold_time : float
        -hysteresis : float
        +policy_guard(X_prop, X_prev) Allocation
        +safe_existing_policy() Allocation
    }

    class Actuator {
        +apply_verify_or_rollback(X) ApplyResult
    }

    class DecisionLogger {
        +log(M, A, R, X_prop, X_safe, result, cpu, mem)
    }

    TelemetryCollector ..> FeatureExtractor : Measurement
    FeatureExtractor ..> Detector : FeatureBatch
    Detector <|.. LightweightDetector
    Detector <|.. SpecializedDetector
    LightweightDetector ..> SpecializedDetector : gating (confiance moyenne)
    Detector ..> TemporalRiskUpdater : AnomalyScore
    TemporalRiskUpdater ..> GlobalOptimizer : RiskState
    NetworkGraph ..> GlobalOptimizer : chemins candidats
    GlobalOptimizer --> CostModel
    GlobalOptimizer ..> PolicyGuard : X_proposed
    PolicyGuard ..> Actuator : X_safe
    PolicyGuard --> DecisionLogger
    Actuator --> DecisionLogger
```
*Figure A.3 : Classes de service et dépendances de la boucle de décision*

---

### A.4 Diagramme de classes — modèle de données

Entités manipulées à chaque cycle. `RiskState` sépare les composantes `r_traffic`, `r_control` et `r_trust` du vecteur de risque (§17) et reste distinct de la congestion ; `LinkState` porte la qualité `q_e` et l'âge de la mesure (§6) ; `Allocation` représente les fractions $x_{f,p}$ du §12.

```mermaid
classDiagram
    class AnomalyScore {
        -a : float
        -confidence : float
        -reason : str
    }

    class RiskState {
        -r_traffic : float
        -r_control : float
        -r_trust : float
        -last_update : int
    }

    class Measurement {
        -snapshot_id : int
        -ts : int
        +is_stale() bool
    }

    class LinkState {
        -u_e, d_e, l_e : float
        -C_res : float
        -quality q_e : float
        -age : float
    }

    class EndpointFeedback {
        -flow_id : str
        -rtt_p95, loss : float
        -goodput, jitter : float
        -trusted : bool
        -quality : float
    }

    class NetworkGraph {
        -version : int
    }

    class Link {
        -id : str
        -src_dpid, dst_dpid : int
        -capacity C_e : float
        -status : str
    }

    class Path {
        -id : str
        +cost(c) float
    }

    class FlowClass {
        -id : str
        -src, dst : str
        -priority : int
        -demand b_f : float
    }

    class Allocation {
        -x[f,p] : float
        -snapshot_id : int
        +load_on(e : Link) float
    }

    AnomalyScore ..> RiskState : alimente
    RiskState "*" --> "1" Link
    Measurement "1" *-- "*" LinkState
    Measurement "1" o-- "*" EndpointFeedback
    LinkState "*" --> "1" Link
    EndpointFeedback "*" --> "1" FlowClass
    NetworkGraph "1" *-- "*" Link
    Path "*" o-- "1..*" Link
    Allocation "*" --> "1..*" Path
    Allocation "*" --> "1" FlowClass
```
*Figure A.4 : Modèle de données de la boucle de décision*

---

### A.5 Diagramme de séquence — un cycle de décision

Interactions d'un cycle complet, de l'apparition de l'anomalie à la validation de bout en bout. Les notes `t0`, `t_alert`, `t_decision`, `t_rules_ok` et `t_qos_ok` sont les instants qui définissent $T_{\text{detect}}, T_{\text{decide}}, T_{\text{install}}$ et $T_{\text{effect}}$ (§23). Les fragments `alt` couvrent le repli sur mesures périmées, le refus par `PolicyGuard` et le rollback (§24).

```mermaid
sequenceDiagram
    participant Trafic as Trafic<br/>(légitime / attaque)
    participant OVS as OVS
    participant TC as Telemetry<br/>Collector
    participant LD as Détecteur<br/>léger
    participant SD as Détecteur<br/>spécialisé
    participant TRU as Temporal<br/>RiskUpdater
    participant GO as Global<br/>Optimizer
    participant PG as Policy<br/>Guard
    participant Act as Actuator
    participant Agent as Agent<br/>d'extrémité
    participant Log as Decision<br/>Logger

    Trafic->>OVS: 1. début de l'anomalie
    Note over Trafic: t0

    TC->>OVS: 2. PortStats / FlowStats request
    OVS-->>TC: 3. compteurs
    TC->>TC: 4. validate_and_align()

    alt mesures périmées ou contrôleur indisponible
        TC->>PG: 5. safe_existing_policy()
    else mesures valides
        TC->>LD: 6. features(M_t)
        LD-->>TRU: 7. A_t (score, confiance)
        Note over LD: t_alert

        opt trigger(A_t, qualité) — confiance moyenne
            LD->>SD: 8. analyse ciblée
            SD-->>TRU: 9. A_t raffiné
        end

        TRU->>TRU: 10. update(R_t-1, A_t, q, Delta)<br/>tau_up < tau_down
        TRU->>GO: 11. R_t
        TC->>GO: 12. C_res, chemins candidats P_t
        GO->>GO: 13. minimize_global_cost()
        GO->>PG: 14. X_proposed
        Note over PG: t_decision

        alt gain > hystérésis et T_hold écoulé et contraintes OK
            PG->>Act: 15. X_safe
            Act->>OVS: 16. Flow-Mod / groupes (nouvelles règles)
            OVS-->>Act: 17. barrier reply

            alt installation confirmée
                Note over Act: t_rules_ok
                Act->>OVS: 18. retrait de l'ancien état
            else échec partiel
                Act->>OVS: 19. rollback
            end
        else proposition refusée
            PG->>PG: 20. conserver X_t-1
        end
    end

    Agent->>GO: 21. RTT p95, pertes, goodput (validation)
    Note over Agent: t_qos_ok
    TC->>Log: 22. log(M_t, A_t, R_t, X, résultat, CPU, mémoire)
```
*Figure A.5 : Séquence d'un cycle de décision et instants de mesure du temps de réaction*

---

### A.6 Diagramme d'activité — algorithme de référence

Traduction directe du pseudo-code du §30. L'estimation de la capacité résiduelle et la génération des $K$ chemins candidats sont indépendantes et peuvent s'exécuter en parallèle ; chaque branche d'échec aboutit à un état sûr et journalisé.

```mermaid
flowchart TD
    Start((Début)) --> Read["Lire topologie G, état M_t et affectation X_t-1"]
    Read --> Validate["M_t <- validate_and_align(collect_sdn(), optional_endpoint_feedback())"]
    Validate --> CheckStale{"Mesures périmées ou\ncontrôleur indisponible ?"}

    CheckStale -->|oui| SafePol["safe_existing_policy()"]
    SafePol --> LogFallback["Journaliser le repli"]
    LogFallback --> EndFallback((Fin))

    CheckStale -->|non| LightDet["A_t <- lightweight_detector(features(M_t))"]
    LightDet --> CheckTrig{"trigger(A_t, qualité) ?"}
    CheckTrig -->|oui| SpecDet["A_t <- optional_specialized_detector(A_t)"]
    CheckTrig -->|non| RiskUpd
    SpecDet --> RiskUpd["R_t <- temporal_risk_update(R_t-1, A_t, confiance, Delta)"]

    RiskUpd --> Fork(( ))
    Fork --> CapEst["C_t <- estimate_residual_capacity(M_t)"]
    Fork --> PathGen["P_t <- bounded_candidate_paths(G, K, contraintes)"]
    CapEst --> Join(( ))
    PathGen --> Join

    Join --> Opt["X_proposed <- minimize_global_cost(P_t, demandes, C_t, R_t, X_t-1)"]
    Opt --> Guard["X_safe <- policy_guard(X_proposed, X_t-1, r_hard, capacité, T_hold, version topologie)"]
    Guard --> CheckDiff{"X_safe != X_t-1 ?"}

    CheckDiff -->|non| KeepPol["Conserver la politique actuelle"]
    KeepPol --> MergeLog

    CheckDiff -->|oui| InstallRules["Installer les nouvelles règles"]
    InstallRules --> CheckInst{"Installation confirmée ?"}
    CheckInst -->|oui| Switch["Bascule contrôlée puis\nretrait de l'ancien état"]
    CheckInst -->|non| Rollback["Rollback vers X_t-1"]
    Switch --> MergeInst(( ))
    Rollback --> MergeInst
    MergeInst --> MergeLog(( ))

    MergeLog --> LogCycle["log(M_t, A_t, R_t, X_proposed, X_safe, résultat, CPU, mémoire)"]
    LogCycle --> Impact["Mesurer l'impact (goodput, RTT)\nau cycle suivant"]
    Impact --> EndCycle((Fin))
```
*Figure A.6 : Activité du cycle de décision exécuté toutes les $\Delta$ secondes*

---

### A.7 Diagramme d'états — politique de décision

La politique de décision vue comme une machine à états. Elle sépare les trois situations du §2 (congestion légitime : `RÉPARTITION` ; attaque plausible : `PRÉSERVATION` puis `MITIGATION CIBLÉE` ; panne : `CONTINUITÉ`) et reprend la politique discrète de *gating* du §19. L'asymétrie $\tau_{\text{up}} < \tau_{\text{down}}$ (§18) apparaît dans les transitions entre `RÉHABILITATION` et `PRÉSERVATION`.

```mermaid
stateDiagram-v2
    [*] --> NORMAL

    state "NORMAL\nQoS acceptable,\npas d'alerte persistante" as NORMAL
    state "RÉPARTITION\ncongestion légitime :\nflux répartis entre chemins" as REPARTITION
    state "SURVEILLANCE\nsignal incertain,\nconfiance basse :\nobserver sans mitigation" as SURVEILLANCE
    state "CONTINUITÉ\npanne de lien :\nreroutage de continuité" as CONTINUITE
    state "MODE REPLI\nmesures périmées :\npolitique sûre existante" as REPLI
    state "ANALYSE APPROFONDIE\nconfiance moyenne :\ndétecteur de second niveau" as ANALYSE
    state "PRÉSERVATION\nattaque plausible :\ntrafic légitime détourné\nvers chemins sains" as PRESERVATION
    state "MITIGATION CIBLÉE\ngoulot commun :\nlimitation des sources\nà haute confiance" as MITIGATION
    state "RÉHABILITATION\nrisque décroissant (tau_down),\nretour graduel des routes" as REHABILITATION

    NORMAL --> REPARTITION : u_e > seuil,\nstructure de flux normale
    REPARTITION --> NORMAL : charge revenue\nsous le seuil

    NORMAL --> SURVEILLANCE : premier dépassement
    SURVEILLANCE --> NORMAL : signal disparu

    NORMAL --> CONTINUITE : lien indisponible
    CONTINUITE --> NORMAL : chemin valide rétabli

    NORMAL --> REPLI : données périmées /\ncontrôleur indisponible
    REPLI --> NORMAL : mesures valides

    SURVEILLANCE --> ANALYSE : confiance moyenne
    ANALYSE --> SURVEILLANCE : non confirmé

    ANALYSE --> PRESERVATION : confiance élevée\n+ persistance

    PRESERVATION --> MITIGATION : reroutage insuffisant\n(goulot commun)
    PRESERVATION --> REHABILITATION : anomalie disparue

    MITIGATION --> REHABILITATION : preuves disparues,\nretrait progressif

    REHABILITATION --> PRESERVATION : nouvelle alerte\n(montée rapide tau_up)
    REHABILITATION --> NORMAL : R < epsilon et T_hold écoulé
```
*Figure A.7 : Machine à états de la politique de décision*