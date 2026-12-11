MIB Studio 2.4.1 modernise le générateur de modèles Zabbix avec une interface compacte en français et en anglais, des diagnostics SNMP intégrés et la construction de modèles sans MIB.

## Nouveautés

- Interface Qt compacte : tableau sur toute la largeur, colonnes ajustées, détails à la demande et réglages avancés séparés.
- Espacement du panneau SNMPv3 ajusté pour conserver au moins cinq lignes de résultats à 1280 × 720, y compris sous Windows.
- Import de MIB et de leurs dépendances, résolution des OID et retrait des MIB depuis le projet.
- Scan SNMP v1/v2c/v3 à partir de l’IP et des identifiants, avec GET/WALK, IPv4/IPv6, délais, arrêt et export CSV.
- Valeurs, états SNMP et instances de tables actualisés en direct face aux objets de la MIB.
- Bouton pour sélectionner uniquement les mesures ayant répondu au scan.
- Import ou copier-coller d’un snmpwalk numérique pour construire un modèle sans MIB.
- Export YAML Zabbix : scalaires, règles de découverte, prototypes d’items, index fixes, traps et tables de valeurs.
- Projets portables conservant les MIB et les personnalisations, sans enregistrer les identifiants SNMP.

## Téléchargements

- **Windows x64** : `MibToZabbixTemplateGenerator.exe` ou l’archive `MIB-Studio-windows-x64.zip` avec documentation.
- **Linux x64** : `MibToZabbixTemplateGenerator` ou l’archive `MIB-Studio-linux-x64.tar.gz` avec documentation.
- **SHA256SUMS.txt** : empreintes des exécutables et des archives.

Aucune installation de Python ni de snmpwalk n’est nécessaire. Sous Linux, rendre le binaire exécutable avec `chmod +x MibToZabbixTemplateGenerator`. Base de compilation Linux : Ubuntu 24.04 ; les bibliothèques graphiques Qt doivent être présentes (voir README). Les exécutables ne sont pas signés.

## Vérification

Tests automatisés de l’interface, du lecteur MIB, des imports de walks, de la sélection, de l’export et d’échanges UDP SNMP avec un agent local. Les deux binaires sont également testés après compilation, y compris SNMPv3 avec authentification/chiffrement et démarrage graphique.

Les exports 6.0 et 7.0 ont été importés et réimportés dans une instance Zabbix 7.0 isolée pendant le développement. Vérifier les types, unités et échelles sur l’équipement avant utilisation. Les traps nécessitent un récepteur configuré côté Zabbix.

Auteur : **pokertour**.
