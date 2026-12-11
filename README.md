# MIB Studio · Zabbix Template Generator

Application de bureau Python pour explorer des MIB ou un SNMP walk, tester un équipement en SNMP et générer un modèle Zabbix YAML. Interface Qt en français et en anglais, traitement local, Windows et Linux.

![Bibliothèque MIB](doc/studio-objects.png)

## Affichage compact

L’interface utilise des textes de 12 px, des lignes de tableau de 28 px et des barres d’actions compactes. Le tableau occupe toute la largeur par défaut ; la page principale tient sur un écran de portable sans défilement de la page.

- **Détails** ou un double-clic sur une mesure ouvre l’éditeur latéral. L’onglet **Mesure** contient les champs courants ; **Avancé** regroupe les traitements, tags, historique, tendances et description.
- **Colonnes** permet d’afficher ou masquer le type et les autres métadonnées. Les colonnes s’ajustent à la largeur disponible ; les infobulles donnent les textes et OID complets.
- **Sélection** regroupe les actions pour cocher ou décocher les lignes visibles. Le bouton **Cocher les mesures qui répondent** reste accessible directement.
- Les MIB chargées et leurs boutons **Retirer** restent visibles dans une liste compacte. La fenêtre est ajustée à l’espace disponible au démarrage.

Le défilement vertical du tableau sert à parcourir les grandes MIB. L’affichage a été vérifié en 1366 × 768 et 1280 × 720, avec au moins une dizaine de lignes et les commandes principales visibles.

## Construire un modèle sans MIB

Deux parcours sont disponibles :

1. **Depuis un fichier ou un copier-coller** : dans **Choisir les mesures**, dans la barre d’actions, choisir **Importer un walk…** (`.walk`, `.snmpwalk`, `.txt` ou CSV exporté par le diagnostic) ou **Coller un résultat de scan…**. Les objets sont ajoutés sans être cochés ; sélectionner ceux à inclure.
2. **Depuis l’équipement** : dans **Scanner un équipement**, renseigner l’hôte et les identifiants, choisir une racine (par exemple `1.3.6.1`), puis lancer **Scanner l’équipement**. Après la fin ou l’arrêt du walk, **Ajouter au modèle** ajoute et coche les lignes sélectionnées ; sans sélection, il ajoute tous les résultats valides.

Exemple de fichier exploitable, avec des OID numériques :

```bash
snmpwalk -v2c -c public -On 192.168.1.10 1.3.6.1 > equipement.walk
python main.py --walk equipement.walk
```

L’option `-On` demande des OID numériques ([documentation Net-SNMP](https://www.net-snmp.org/docs/man/snmpcmd.html)). Le format attendu est `OID = TYPE: valeur`. Les préfixes numériques usuels tels que `iso.3.6…` sont également acceptés. Les noms symboliques sans résolution, lignes invalides, valeurs absentes et doublons sont signalés dans le journal d’import.

Chaque résultat devient une **instance fixe**, avec son OID complet **inchangé**, y compris `.0`, index de table ou index composé. Le nom initial est `OID <numéro>`, la clé est déterministe et le type Zabbix est déduit du type SNMP. Renommer les items, vérifier les types et choisir les unités dans le panneau de détail avant export. Sans type reconnu, TEXT est utilisé. Les descriptions, échelles et règles de découverte ne sont pas inventées à partir des valeurs : une table sans MIB reste un ensemble d’instances fixes.

Les ajouts répétés ne dupliquent pas un OID fixe déjà présent et conservent ses personnalisations. Une MIB peut être importée ensuite ; elle ne supprime pas les items issus du walk. Les projets conservent ces items, mais pas les valeurs observées ni le dump brut.

![Modèle construit sans MIB](doc/studio-walk.png)

## Voir les réponses dans la MIB pendant le scan

Après avoir chargé une MIB, lancer **Scanner l’équipement**, puis revenir dans **Choisir les mesures** (ou utiliser **Voir les mesures en direct**). Dès la première réponse, le tableau affiche la **valeur reçue**, l’**état SNMP** et l’**heure de mise à jour**, sans ajout manuel des résultats.

Les réponses sont associées aux OID exacts des scalaires et aux index fixes. Pour une colonne de table en découverte, le tableau affiche le **nombre d’instances qui répondent** et un aperçu de leurs valeurs ; le détail et l’infobulle montrent les OID indexés. Le filtre **Mesures qui répondent** permet de se concentrer sur les valeurs effectivement reçues. Le scan peut être arrêté depuis cette page.

**Absent** correspond à une réponse SNMP explicite indiquant une instance manquante. **Non observé** signifie qu’aucune valeur correspondante n’a été reçue dans la branche scannée ; cela reste possible pour une table vide ou un scan arrêté/limité. Les mesures situées hors de la branche demandée restent **Non testé**. L’hôte et le port sont affichés au-dessus du tableau ; un nouveau scan efface les observations précédentes.

Les valeurs affichées sont brutes, avant les traitements configurés dans Zabbix.

Après la fin ou l’arrêt du scan, **Cocher les mesures qui répondent** prépare la sélection à exporter : toutes les mesures lisibles ayant renvoyé une valeur sont cochées, les autres sont décochées, même si elles sont masquées par une recherche ou un filtre. Pour les tables, les colonnes ayant au moins une instance disponible sont retenues dans leur mode actuel (découverte ou index fixe). Le bouton reste désactivé pendant le scan et lorsqu’aucune mesure exportable n’a répondu ; une sélection existante est alors conservée. Ouvrir ensuite **Exporter vers Zabbix** pour vérifier et enregistrer le YAML.

La réception des valeurs ne change pas les cases cochées, noms, types, unités ou réglages d’export, et ne crée pas automatiquement d’items fixes pour les tables. Les observations restent en mémoire, hors du fichier de projet et du modèle YAML. Une MIB chargée après le scan peut aussi être rapprochée des réponses déjà reçues.

![Valeurs SNMP associées aux mesures de la MIB](doc/studio-live.png)

## Gérer les MIB chargées

Dans **Choisir les mesures**, deux entrées sont proposées : **Scanner un équipement** (IP et identifiants SNMP) ou **Importer un fichier** (MIB, fichier de scan ou copier-coller).

La liste **Fichiers MIB chargés** présente chaque fichier avec son bouton **Retirer**. Cette action enlève la MIB et ses mesures du projet ; le fichier d’origine sur disque est conservé. Les autres MIB et les mesures issues des scans restent disponibles. Les OID des MIB restantes sont recalculés : si une dépendance manque désormais, elle est signalée et l’export des OID non résolus est bloqué.

La barre latérale suit les trois étapes : **Choisir les mesures**, **Scanner un équipement**, **Exporter vers Zabbix**. Les modifications de sources sont enregistrées avec le projet.

## Fonctionnalités

- Import simultané de MIB et de leurs dépendances (`.mib`, `.txt`, `.my`). Résolution des OID, y compris les annotations numériques des MIB Barco ; journal des symboles manquants et résolution manuelle explicite.
- Recherche par nom, OID, syntaxe, description ou fichier ; tri, sélection par cases et sélection des résultats filtrés.
- Édition de chaque item : nom, clé, OID, intervalle, type, unités, historique, tendances, tags, multiplicateur et variation par seconde.
- Distinction entre scalaires (`.0`), colonnes de tables (découverte automatique ou index fixe) et traps. Les objets non lisibles ne sont pas exportables en polling.
- Export de règles de découverte et de prototypes d’items pour les tables ; tables de valeurs pour les énumérations ; prise en compte des conventions textuelles et des facteurs décimaux `DISPLAY-HINT`.
- SNMP GET et WALK intégrés en v1, v2c et v3 : IPv4/IPv6/DNS, port, communauté, délai et réessais. En v3 : noAuthNoPriv, authNoPriv, authPriv, SHA256/SHA/MD5, AES128/DES et contexte.
- Requêtes en arrière-plan, arrêt, limite de résultats et durée maximale de 120 s. Export CSV des observations et ajout d’un index découvert comme item fixe.
- Aperçu du YAML réellement exporté, validation, copie, UUID stables et sauvegarde des projets avec leurs sources MIB embarquées.
- Les identifiants SNMP restent en mémoire et ne sont enregistrés ni dans le projet ni dans le modèle. Aucun outil `snmpwalk` externe n’est nécessaire.

## Installation depuis les sources

Python **3.11+** avec environnement graphique (3.12 utilisé dans GitHub Actions).

```bash
python -m venv .venv
# Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Il est aussi possible d’ouvrir directement des fichiers :

```bash
python main.py equipement.mib dependance.mib
python main.py mon-modele.mibstudio.json
```

Sous Linux, Qt nécessite les bibliothèques graphiques du système. Sur Ubuntu 24.04 :

```bash
sudo apt install libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0
```

## Parcours conseillé

1. **Choisir les mesures** : importer la MIB de l’équipement et les MIB dont elle dépend. Examiner le journal si des OID ne sont pas résolus. Le bouton « Résoudre un symbole » accepte `nomDuParent=1.3.6.1.4.1.1234` ; aucune racine n’est inventée.
2. Rechercher et cocher les objets souhaités. Double-cliquer sur une ligne, ou ouvrir **Détails**, pour régler son export ; les changements sont appliqués avec **Appliquer**, au changement de ligne ou au passage à l’export. L’OID d’édition est celui de la **définition**, sans `.0` ni index.
3. **Scanner un équipement** : renseigner l’IP/DNS et les identifiants, puis « Tester la connexion ». GET attend un OID complet avec instance, WALK une racine. « Tester la sélection » lit les scalaires et explore les colonnes sélectionnées.
4. Pour une table, conserver **Découverte automatique**, ou utiliser un index fixe. Après un WALK, sélectionner une ligne puis « Utiliser l’instance » crée un item fixe coché. La colonne en découverte reste disponible ; décocher celle-ci si seul l’index fixe est souhaité.
5. **Exporter vers Zabbix** : renseigner le nom, le groupe, la version et l’intervalle. Examiner le YAML, puis exporter.
6. Dans Zabbix : **Collecte de données → Modèles → Importer**. Associer le modèle à un hôte avec une interface SNMP configurée. Les traps nécessitent un récepteur configuré côté serveur/proxy ; leur filtrage suppose des OID numériques dans les événements reçus.
7. Enregistrer un projet `.mibstudio.json` pour reprendre la sélection et les personnalisations. Les fichiers MIB d’origine peuvent ensuite être déplacés.

Raccourcis : `Ctrl+W` importer un walk, `Ctrl+O` importer des MIB, `Ctrl+Maj+O` ouvrir un projet, `Ctrl+S` enregistrer, `Ctrl+F` rechercher, `Ctrl+E` ouvrir l’export.

### Types et limites

- Versions d’export : 6.0, 6.4, 7.0, 7.2, 7.4 et 8.0. Les exports **6.0 et 7.0 ont été importés et réimportés dans Zabbix 7.0** avec les MIB de développement. Les autres versions utilisent le même sous-ensemble de schéma ; elles n’ont pas fait l’objet d’un test serveur dédié.
- `INTEGER` utilise FLOAT pour autoriser les valeurs négatives ; Counter/Gauge/Unsigned/TimeTicks utilisent UNSIGNED. Les textes utilisent TEXT sans tendances. Les types et unités sont éditables.
- Un compteur n’est pas automatiquement un débit : activer « Variation par seconde » si nécessaire. Pour conserver des décimales après multiplication, choisir FLOAT. Les TimeTicks restent en centièmes de seconde tant qu’un multiplicateur `0.01` et l’unité `s` ne sont pas définis.
- Le lecteur couvre les constructions SMI courantes, les conventions textuelles, INDEX et AUGMENTS. Ce n’est pas un compilateur ASN.1 complet. Vérifier les OID, échelles et valeurs sur l’équipement ; charger les dépendances manquantes. Les noms de symboles doivent être uniques entre les MIB chargées ; les doublons sont signalés.
- SNMPv1 ne transporte pas Counter64. Un timeout peut indiquer une communauté incorrecte, un filtrage UDP, une mauvaise version ou un hôte indisponible.

## Binaires Windows et Linux

Les exécutables et les archives avec documentation sont disponibles dans les [Releases GitHub](https://github.com/pokertour/MibToZabbixTemplateGenerator/releases). Chaque release fournit aussi un fichier `SHA256SUMS.txt`.

Le workflow [build.yml](.github/workflows/build.yml) teste et compile sur **Windows Server 2022 x64** et **Ubuntu 24.04 x64**, à chaque push, pull request ou lancement manuel. Il exécute aussi un autotest réseau et graphique **dans le binaire empaqueté**. Un tag `vX.Y.Z` correspondant à la version de l’application publie la release après le succès des builds Windows et Linux.

Dans GitHub, ouvrir **Actions → Test, build and release desktop application → exécution → Artifacts** :

- `MIB-Studio-windows-x64` : archive ZIP contenant `MibToZabbixTemplateGenerator.exe`.
- `MIB-Studio-linux-x64` : archive `.tar.gz` contenant `MibToZabbixTemplateGenerator` (binaire ELF Linux, sans extension `.exe`).

Extraire l’archive, puis lancer le binaire. Sous Linux :

```bash
chmod +x MibToZabbixTemplateGenerator
./MibToZabbixTemplateGenerator
```

Ces builds ne nécessitent pas Python installé. Les versions Linux ciblent un bureau Linux x64 récent avec glibc et les bibliothèques Qt ci-dessus (base CI : Ubuntu 24.04). Le build Windows est destiné à Windows 10/11 x64. Les binaires ne sont pas signés. Les archives incluent la documentation et une empreinte SHA-256 ; elles sont conservées 30 jours dans Actions.

Build local sur **le système cible** :

```bash
python -m pip install -r requirements-dev.txt
python build_exe.py
```

Sortie : `dist/MibToZabbixTemplateGenerator.exe` sur Windows, `dist/MibToZabbixTemplateGenerator` sur Linux. PyInstaller ne réalise pas de compilation croisée.

## Vérification

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
# Linux sans écran : export QT_QPA_PLATFORM=offscreen
python -m pytest -q
python main.py --self-test artifacts/self-test-source.json
# Même test sur le binaire compilé :
./dist/MibToZabbixTemplateGenerator --self-test artifacts/self-test-linux.json
```

Les tests couvrent aussi l’import sans MIB (texte, copier-coller, CSV et résultats en direct), la conservation des OID complets, la déduplication et la reprise de projet.

Les tests réseau utilisent uniquement un agent UDP local temporaire : GET/WALK, bornes de sous-arbre, Counter64, absences, v3 avec chiffrement, timeout, annulation et durée limite. Les tests Qt couvrent les filtres, l’édition, les sélections, l’import en arrière-plan, la matérialisation d’index, l’export et la reprise de projet.

Pour un test d’import réel dans une **instance Zabbix 7.0 jetable** avec les identifiants initiaux :

```bash
python scripts/verify_zabbix.py http://127.0.0.1:PORT/api_jsonrpc.php
```

Ce script crée et réimporte deux modèles de test ; il n’accepte qu’une adresse loopback et ne doit pas viser une installation de production.

## Licence

[MIT](LICENSE). Voir [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) pour les composants inclus, notamment Qt/PySide6.
