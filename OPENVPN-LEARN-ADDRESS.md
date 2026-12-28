# OpenVPN — Quatre pistes pour réduire le coût de `learn-address`

**Français** · [English](OPENVPN-LEARN-ADDRESS.en.md)

Base commune [OPNsense Core `c53193c6a`](https://github.com/opnsense/core/commit/c53193c6a) · Mesures historiques sous FreeBSD et tests synthétiques sous WSL

## Mesures historiques sur OPNsense 25.1.5_5

**Sur la VM OpenVPN, 19 pings sur 640 ont atteint 100 ms avec le hook actif, contre 0 sur 640 après son retrait.** Le recalcul des tables de groupes était déjà neutralisé dans les deux séries. Les médianes ont varié de 0,02 ms au maximum.

Ces observations concernent OpenVPN 2.6.14 et Python 3.11 sur FreeBSD, avant l’intégration du regroupement de la [PR #9843](https://github.com/opnsense/core/pull/9843). Elles motivent les prototypes sans mesurer leurs performances sur la version actuelle.

### Comparaison sur la même instance

Aucun alias `authgroup` n’était configuré. Dans la première condition, OpenVPN lançait toujours `ovpn_event.py`, mais une modification temporaire du script empêchait déjà le recalcul des tables pour cette instance. Dans la seconde, la configuration omettait entièrement `learn-address`. Le script Python d’origine avait été restauré.

Chaque série comprenait 320 pings par cible, espacés de 250 ms, en parallèle sur les deux cibles. Les temps aller-retour sont exprimés en millisecondes.

| Mesure | Hook actif, recalcul neutralisé | Hook retiré |
|---|---:|---:|
| Médiane, cible 1 | 12,88 ms | 12,87 ms |
| Maximum, cible 1 | 371,81 ms | 62,12 ms |
| Médiane, cible 2 | 11,11 ms | 11,09 ms |
| Maximum, cible 2 | 371,37 ms | 65,15 ms |
| Pings ≥ 40 ms | 39 / 640 | 5 / 640 |
| Pings ≥ 100 ms | 19 / 640 | 0 / 640 |
| Créations de processus observées pour l’instance | 67 | 0 |

Les événements `NOTE_FORK` de FreeBSD ont été horodatés avec `kqueue` sur le processus OpenVPN. Avant le retrait du hook, chacun des 39 pings d’au moins 40 ms coïncidait avec au moins une création de processus. La fenêtre de recherche s’étendait de 80 ms avant l’émission estimée du ping jusqu’à la lecture de sa réponse. Plusieurs pings pouvaient correspondre à la même rafale.

Avant le retrait du hook, seuls 7 des 601 pings sous 40 ms coïncidaient avec une création de processus, contre 39 sur 39 à partir de 40 ms. Plus le trajet aller-retour dure longtemps, plus la fenêtre de recherche est large, ce qui augmente la probabilité de coïncidence.

Les trois plus fortes pointes sur chaque cible se sont produites aux mêmes instants. Le tableau indique le moment de lecture des réponses depuis le début de la capture et les temps aller-retour arrondis.

| Temps écoulé | Cible 1 | Cible 2 |
|---:|---:|---:|
| ≈ 6,93 s | 372 ms | 371 ms |
| ≈ 23,54 s | 199 ms | 185 ms |
| ≈ 77,94 s | 235 ms | 235 ms |

### Que mesurent les 73,5 ms ?

Lors d’une rafale, cinq créations de processus ont été observées à 6,551 s, 6,626 s, 6,699 s, 6,772 s et 6,845 s après le début de la capture. Les quatre intervalles de 75, 73, 73 et 73 ms donnent **73,5 ms en moyenne entre deux créations successives**. Les réponses des deux cibles ont été lues à 6,930 s, avec des temps aller-retour de 372 et 371 ms après arrondi.

Une capture distincte, avec identification des commandes, a relevé 59 appels à `ovpn_event.py` dont 18 `add`, 16 `update` et 25 `delete`. Sur une série de huit lancements, les intervalles allaient de 71 à 77 ms. Le pic de latence observé sur la première cible atteignait 492 ms.

**Limites.** La mesure ne sépare pas le démarrage de l’interpréteur, les imports, l’exécution du script et le temps passé dans OpenVPN entre deux appels. Les essais étaient courts, sans charge importante ni rejeu strictement identique du trafic. Un réglage de `keepalive` a également changé sur une autre instance pendant l’intervention. Les résultats montrent une corrélation temporelle et ne permettent pas d’attribuer tout le gain à Python. Les mesures WSL ci-dessous chronomètrent une autre opération et ne sont pas directement comparables.

## Quelle variante tester en premier ?

**Piste à tester en priorité pour OPNsense — D.** Cette variante supprime les appels par route et ne modifie que deux fichiers. Son adoption dépend d’un point précis. Il faut vérifier que la liste des clients reflète bien chaque arrivée et chaque départ au moment où les tables du pare-feu sont recalculées.

**Pour une installation sans alias de groupe, A est le choix le plus prudent.** L’administrateur peut désactiver le hook par serveur. Si les essais montrent que le suivi des sessions ne suffit pas, B et C permettent de conserver le déclenchement par route.

## Comparaison des changements

Chaque branche contient un seul commit indépendant. Les volumes correspondent à `git diff --shortstat` depuis la base commune. La note de maintenance estime le travail supplémentaire à long terme, de 1 (très faible) à 5 (élevé). Elle tient compte des composants, de leur cycle de vie, de la compilation et du diagnostic des pannes.

| Variante | Fichiers touchés | Lignes ajoutées / supprimées | Travail par route apprise | Nouveau service permanent | Maintenance |
|---|---:|---:|---|---|---:|
| Officielle | — | — | Python et un fork | Non | Référence |
| A · Option par serveur | 3 | +20 / −1 | Aucun si désactivé, identique à la base sinon | Non | 1/5 |
| B · Fichier marqueur | 5 | +54 / −1 | Un shell et une écriture | Oui, Python | 3/5 |
| C · Socket Unix | 6 | +85 / −1 | Un exécutable C et un datagramme | Oui, Python | 5/5 |
| D · Événements de session | 2 | +12 / −7 | Aucun | Non | 2/5 |

Les quatre changements de génération ciblent les instances OpenVPN MVC avec authentification utilisateur. Le générateur historique conserve son hook. La variante D modifie aussi le traitement Python partagé avec ce dernier pour attendre la libération du verrou de mise à jour.

## Pourquoi revoir le déclenchement

Dans la version officielle étudiée, chaque appel à `learn-address` lance `ovpn_event.py`, qui crée un processus enfant. Depuis la [PR #9843](https://github.com/opnsense/core/pull/9843), les enfants attendent deux secondes et seul le dernier événement doit déclencher le recalcul. Une succession continue d’événements peut donc le repousser. Le démarrage de Python et le fork restent à la charge de chaque appel.

Le calcul des alias `authgroup` croise les membres des groupes avec la liste des clients connectés. Il utilise le nom commun et les adresses virtuelles IPv4 et IPv6. Les routes apprises derrière un routeur VPN ne participent pas directement à ce calcul.

## Tickets et travaux amont sur `learn-address`

État vérifié le 28 décembre 2026 dans [les tickets et PR d’OPNsense Core](https://github.com/opnsense/core/issues?q=repo%3Aopnsense%2Fcore+%22learn-address%22+in%3Atitle%2Cbody%2Ccomments). La recherche couvre les titres, descriptions et commentaires, y compris les discussions sur `ovpn_event.py`, `authgroup` et `update_tables.py`. Les mentions incidentes dans des extraits de configuration ont été écartées.

### Travaux ouverts

**Aucune PR ouverte identifiée ne traite directement le coût du démarrage de Python à chaque apprentissage.** Deux discussions ouvertes méritent un suivi.

| Référence | Ce qui est en discussion | Conséquence pour les variantes |
|---|---|---|
| [Ticket #8922](https://github.com/opnsense/core/issues/8922) · ouvert | Le sujet initial est le blocage lié à `tls-verify`. Un [commentaire du 19 février 2026](https://github.com/opnsense/core/issues/8922#issuecomment-3926105890) rapporte une rafale possible de `learn-address` après une seule reconnexion et propose de rendre le recalcul des groupes facultatif. [La cause reste discutée](https://github.com/opnsense/core/issues/8922#issuecomment-3926175110). | Précédent direct pour A. Tester la reconnexion d’un seul client parmi plusieurs sessions établies et compter séparément les appels TLS et les apprentissages. |
| [PR #10229](https://github.com/opnsense/core/pull/10229) · ouverte | L’enregistrement DNS des clients [modifie les hooks](https://github.com/opnsense/core/pull/10229/files) `learn-address`, `client-connect` et `client-disconnect`. Le [ticket associé #10228](https://github.com/opnsense/core/issues/10228#issuecomment-4346025646) est clos sans suite. Un mainteneur y souligne la fragilité de `learn-address` et renvoie à la PR #9843. | Si la PR DNS est intégrée, vérifier que les quatre variantes préservent les notifications DNS, y compris quand les mises à jour d’alias sont désactivées. |

### Signalements clos et correctifs intégrés

| Références | État et apport | Conséquence pour les essais |
|---|---|---|
| [Ticket #6312](https://github.com/opnsense/core/issues/6312) et [PR #6367](https://github.com/opnsense/core/pull/6367) | Demande réalisée en mars 2023. Introduction des alias de groupes OpenVPN et de leur actualisation par événement. | Vérifier les adresses virtuelles par groupe sur plusieurs serveurs. |
| [Ticket #6976](https://github.com/opnsense/core/issues/6976) | Clos sans suite. Des pics CPU et pertes de paquets sont signalés en 2023. [Une option de désactivation](https://github.com/opnsense/core/issues/6976#issuecomment-1794936737) est déjà envisagée. | Ce signalement précède le regroupement des appels. Comparer les deux versions Python pour isoler son effet. |
| [Optimisation des alias ciblés](https://github.com/opnsense/core/commit/df17f3ce819c498bec819e1d8d9ed63e2cb84f60) et [PR #9843](https://github.com/opnsense/core/pull/9843) | Le premier changement réduit le travail d’un recalcul ciblé. La PR fusionnée le 24 février 2026 regroupe les demandes [dans le processus enfant](https://github.com/opnsense/core/pull/9843#issuecomment-3953889218). | Distinguer les démarrages de Python, les forks et les recalculs effectivement exécutés. B et C regroupent les événements avant le lancement du recalcul. |
| [Ticket #10950](https://github.com/opnsense/core/issues/10950) et [PR #11454](https://github.com/opnsense/core/pull/11454) | Correctif fusionné le 15 décembre 2026 et présent dans la base comparée. Une actualisation ciblée doit vider la table PF lorsque le dernier membre disparaît. | Vérifier la table réelle après le dernier départ, puis réattribuer l’adresse à un utilisateur hors groupe. |

### Autres usages à préserver

- [#4885, clos](https://github.com/opnsense/core/issues/4885#issuecomment-813587903) évoque dès 2021 le suivi des utilisateurs par `learn-address` pour alimenter des alias, dans une discussion consacrée au DNS.
- [#6293, réalisé](https://github.com/opnsense/core/issues/6293) concerne l’authentification différée. Pour D, vérifier que les profils et les codes de retour restent inchangés.
- [#7302, clos](https://github.com/opnsense/core/issues/7302#issuecomment-1981766224) relève la disparition de plusieurs directives lors d’un essai en mode TAP. Comparer la configuration générée en TUN et en TAP.
- [#10376, clos sans suite](https://github.com/opnsense/core/issues/10376#issuecomment-5757403040) décrit un usage personnalisé du hook pour le routage entre instances historiques. Les quatre variantes ciblent la génération MVC.

## A — Désactivation configurable par serveur

[Branche `openvpn-learn-address-opt-out`](https://github.com/patphobos/opnsense-core/tree/openvpn-learn-address-opt-out) · [Diff `bf91e74ae`](https://github.com/patphobos/opnsense-core/commit/bf91e74ae)

La case avancée **Disable group alias updates** permet d’omettre `learn-address` sur un serveur. Elle est décochée par défaut. Les recalculs périodiques continuent d’inclure tous les serveurs.

- **Avantages.** Le coût par route disparaît sur les serveurs concernés. Les autres installations conservent le comportement actuel. Aucun service ni paquet supplémentaire.
- **Limites.** Aucun gain tant que le hook reste actif. Avant d’utiliser des alias de groupe, l’administrateur doit réactiver les notifications. L’application de ce changement peut redémarrer l’instance.
- **Maintenance.** Trois fichiers existants à maintenir ensemble, le modèle XML, le formulaire et le générateur PHP. Le principal risque est l’oubli du réglage lorsqu’un premier alias est créé plus tard.

Une détection automatique limitée à la génération PHP serait insuffisante. L’application des alias recharge le filtre et ses modèles sans régénérer la configuration OpenVPN. Le premier alias ajouté à chaud pourrait donc rester sans notifications.

## B — Regroupement par fichier marqueur

[Branche `openvpn-learn-address-file-marker`](https://github.com/patphobos/opnsense-core/tree/openvpn-learn-address-file-marker) · [Diff `fd1fbce2e`](https://github.com/patphobos/opnsense-core/commit/fd1fbce2e)

Un court script shell crée un fichier fixe dans `/var/run`. Un processus Python commun aux serveurs vérifie sa présence chaque seconde. Il retire le marqueur, attend deux secondes, puis relit la configuration des alias. Un événement reçu pendant ce traitement crée un nouveau marqueur pour la passe suivante.

- **Avantages.** Le regroupement fonctionne même sous trafic continu. Il ne nécessite aucune compilation et détecte les changements d’alias à chaud. Si aucun groupe actif n’est trouvé, le processus évite de lancer le recalcul.
- **Limites.** Chaque événement lance encore un shell et écrit un fichier. Le processus permanent se réveille même au repos. Compter environ deux à trois secondes avant le début du recalcul au repos, hors verrou et temps de traitement.
- **Maintenance.** Deux nouveaux scripts, leur installation et la gestion du processus par la supervision existante d’OPNsense. Il faut diagnostiquer les permissions du marqueur et les arrêts du consommateur.

## C — Notification native par socket Unix

[Branche `openvpn-learn-address-native-unix-socket`](https://github.com/patphobos/opnsense-core/tree/openvpn-learn-address-native-unix-socket) · [Diff `a9857ce48`](https://github.com/patphobos/opnsense-core/commit/a9857ce48)

Un petit programme C envoie un datagramme non bloquant sur une socket Unix privée. Le consommateur Python attend une notification, regroupe les messages déjà en file dans une limite de 128 lectures supplémentaires, puis attend deux secondes avant le recalcul.

- **Avantages.** C’est la variante mesurée la plus rapide parmi celles qui conservent le hook. Aucun interpréteur dans le chemin synchrone, aucune scrutation périodique du système de fichiers. Les alias actifs sont détectés à chaud.
- **Limites.** Chaque route lance encore un programme. Une file pleine ou un consommateur absent peut faire perdre une notification. Le programme retourne volontairement un succès pour éviter qu’OpenVPN refuse la route.
- **Maintenance.** La plus élevée des quatre variantes. Il faut compiler et distribuer le binaire, maintenir le service Python, gérer les permissions de la socket et tester la reprise après panne sur FreeBSD.

B et C relancent un calcul au démarrage du consommateur si des groupes sont actifs. La tâche PF existante tente aussi une actualisation chaque minute. Ces mécanismes de rattrapage ne garantissent pas un délai maximal en cas de panne ou de verrou prolongé.

## D — Mise à jour à la connexion et à la déconnexion

[Branche `openvpn-group-aliases-on-connect-disconnect`](https://github.com/patphobos/opnsense-core/tree/openvpn-group-aliases-on-connect-disconnect) · [Diff `07b62d5c0`](https://github.com/patphobos/opnsense-core/commit/07b62d5c0)

Les instances concernées déclenchent le recalcul depuis `client-connect` et `client-disconnect`. Le script Python existant conserve le regroupement après deux secondes de silence. Les profils sans authentification utilisateur et la purge des états PF à la déconnexion conservent leurs traitements dédiés.

- **Avantages.** Aucun lancement par route apprise, aucun nouveau fichier, aucune option, aucun service permanent ni changement de construction du paquet.
- **Limites.** Le résultat dépend de la visibilité des sessions dans `status 3`. Une rafale continue de connexions peut repousser le recalcul. Un échec du nouveau `client-connect` peut aussi perturber l’admission d’un client.
- **Maintenance.** Deux fichiers existants. L’essentiel du travail concerne les tests de régression lors des évolutions d’OpenVPN, en particulier les profils, l’authentification différée, les déconnexions brutales et la réattribution rapide d’une adresse.

## Complément — Mesures synthétiques sous WSL

Une série de 60 appels successifs par implémentation mesurée, en alternant `add`, `update` et `delete`. Le chronomètre mesure la durée du processus synchrone. Le recalcul PF est simulé. Le programme C a été compilé pour Linux avec une socket de test isolée.

| Implémentation mesurée | Médiane | P95 | Maximum | Réduction de la médiane |
|---|---:|---:|---:|---:|
| Python officiel avec regroupement | 59,493 ms | 90,919 ms | 144,407 ms | Référence |
| B · Shell | 3,198 ms | 3,909 ms | 4,201 ms | 94,6 % |
| C · Programme C | 0,477 ms | 0,782 ms | 0,913 ms | 99,2 % |

**A désactivée et D ne génèrent aucun appel par route.** Il n’y a donc aucune durée de hook à mesurer dans ces deux cas. Ces résultats ne quantifient ni la latence des tunnels, ni la charge CPU globale, ni la rapidité de convergence des tables PF.

Les tests locaux ont couvert 48 combinaisons de génération PHP avec des champs simulés et le calcul des groupes sur deux serveurs avec IPv4, IPv6, nom commun répété, départ du dernier membre et réattribution d’adresse. Pour 36 événements espacés de 100 ms avec un groupe actif, B a lancé trois recalculs simulés et C en a lancé quatre. Les deux ont commencé à traiter les événements avant la fin du flux.

## Prochaine étape sur un laboratoire FreeBSD isolé

Comparer six configurations dans les mêmes conditions, avec plusieurs répétitions par scénario. Conserver deux références Python, avant et après la [PR #9843](https://github.com/opnsense/core/pull/9843), puis tester A, B, C et D. Pour A, conserver le hook lorsque les alias de groupe sont nécessaires.

| Scénario | Vérification prioritaire |
|---|---|
| Aucun alias, puis tous désactivés | Nombre de processus, CPU et mémoire au repos et en charge |
| Premier alias ajouté puis dernier désactivé à chaud | Prise en compte des sessions présentes et futures, sans reconnexion forcée |
| Trafic routé via `iroute` avec réapprentissages périodiques | Appels réels du hook, forks, débit, pertes et latences p50/p95/p99/max |
| Reconnexions groupées, trafic continu et verrou PF concurrent | Délai de convergence et traitement du dernier événement |
| Deux serveurs, sessions multiples, départ brutal et IP réattribuée | Correspondance IPv4/IPv6 entre `status 3` et `pfctl -t NOM_ALIAS -T show` |
| Profils, certificats seuls, authentification locale, LDAP et RADIUS | Admission, configuration du client et purge des états PF |
| Panne et redémarrage du consommateur B ou C | Continuité des tunnels et délai de rattrapage des tables |

**Critère de décision.** Retenir D uniquement si les essais confirment que les bonnes adresses entrent et sortent des tables sans autorisation résiduelle, y compris au départ du dernier membre. Si les notifications par route restent nécessaires, privilégier B avant d’accepter la complexité de compilation de C. A reste le choix le plus simple pour un site sans alias de groupe.

---

Document de travail indépendant du projet OPNsense. Les prototypes, les tests synthétiques et la rédaction de ce comparatif ont bénéficié de l’assistance de Codex (OpenAI GPT-6). Les prototypes restent à valider sous FreeBSD.
