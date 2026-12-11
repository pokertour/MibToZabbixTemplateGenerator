"""Small live French/English UI catalogue. User content is never translated."""

from PySide6.QtWidgets import QCheckBox as QtCheckBox
from PySide6.QtWidgets import QComboBox as QtComboBox
from PySide6.QtWidgets import QLabel as QtLabel
from PySide6.QtWidgets import QLineEdit as QtLineEdit
from PySide6.QtWidgets import QPushButton as QtButton

LANGUAGE = "FR"
CATALOGUE = {
    "Non lisible": "Not readable",
    "Tags": "Tags",
    "Type": "Type",
    "Index": "Index",
    "Clé": "Key",
    "Nom": "Name",
    "Tester": "Test",
    "Appliquer": "Apply",
    "Avancé": "Advanced",
    "Mesure": "Measurement",
    "Sélection": "Selection",
    "Colonnes": "Columns",
    "Détails": "Details",
    "Cocher les mesures qui répondent": "Check responding measurements",
    "Après le scan, remplace toute la sélection, y compris les mesures masquées par les filtres. Seules les mesures lisibles ayant répondu restent cochées.": "After the scan, replaces the entire selection, including filtered-out measurements. Only readable measurements that responded remain checked.",
    "Terminez ou arrêtez le scan avant de sélectionner ses réponses.": "Finish or stop the scan before selecting its responses.",
    "Aucune mesure lisible n’a répondu au dernier scan. La sélection est conservée.": "No readable measurement responded to the last scan. The selection is unchanged.",
    "mesures chargées": "loaded measurements",
    "Valeur reçue": "Received value",
    "État SNMP": "SNMP status",
    "Mis à jour": "Updated",
    "Disponible": "Available",
    "Absent": "Missing",
    "Non observé": "Not observed",
    "En attente": "Pending",
    "Non testé": "Not tested",
    "Non interrogeable": "Cannot be polled",
    "OID à résoudre": "Unresolved OID",
    "Les valeurs du scan apparaîtront ici en direct.": "Scan values will appear here live.",
    "Mesures qui répondent": "Responding measurements",
    "Afficher uniquement les mesures ayant renvoyé une valeur pendant ce scan.": "Only show measurements that returned a value during this scan.",
    "Arrêter le scan": "Stop scan",
    "Voir les mesures en direct  →": "View live measurements  →",
    "Choisissez vos mesures.": "Choose your measurements.",
    "Tester la sélection": "Test selection",
    "Choisir les mesures": "Choose measurements",
    "Scanner un équipement": "Scan a device",
    "Exporter vers Zabbix": "Export to Zabbix",
    "GÉNÉRATEUR DE MODÈLES ZABBIX": "ZABBIX TEMPLATE BUILDER",
    "CONSTRUCTION D’UN MODÈLE ZABBIX": "BUILD A ZABBIX TEMPLATE",
    "Enregistrer le projet": "Save project",
    "Choisissez les mesures à superviser.": "Choose measurements to monitor.",
    "Scannez un équipement ou importez un fichier, puis cochez les mesures à inclure dans votre modèle.": "Scan a device or import a file, then check the measurements to include in your template.",
    "mesures disponibles": "available measurements",
    "à exporter": "to export",
    "tables détectées": "detected tables",
    "Renseignez l’IP et la communauté SNMP pour récupérer les mesures en direct.": "Enter the IP and SNMP community to retrieve measurements directly.",
    "Saisir l’IP et scanner  →": "Enter IP and scan  →",
    "Importer un fichier": "Import a file",
    "Ajoutez des définitions MIB ou un résultat de scan SNMP déjà enregistré.": "Add MIB definitions or a previously saved SNMP scan.",
    "Coller un résultat de scan…": "Paste scan results…",
    "Fichiers du projet": "Project files",
    "Pour les OID manquants : définir un parent absent de la MIB.": "For missing OIDs: define a parent missing from the MIB.",
    "Retirer": "Remove",
    "Retirer cette MIB et ses mesures du projet": "Remove this MIB and its measurements from the project",
    "Retirer enlève la MIB et ses mesures de ce projet.": "Remove deletes the MIB and its measurements from this project.",
    "Mesures issues d’un scan": "Measurements from a scan",
    "Saisissez son IP et ses identifiants SNMP, lancez le scan, puis ajoutez les mesures au modèle.": "Enter the IP and SNMP credentials, run the scan, then add measurements to the template.",
    "OID / branche à scanner": "OID / subtree to scan",
    "Scanner l’équipement": "Scan device",
    "Tester les mesures cochées": "Test checked measurements",
    "De vos OID au modèle.": "From your OIDs to a template.",
    "Importez une MIB ou un SNMP walk, choisissez vos métriques et construisez votre modèle Zabbix.": "Import a MIB or an SNMP walk, choose your metrics and build your Zabbix template.",
    "Votre bibliothèque est vide": "Your library is empty",
    "SANS MIB": "WITHOUT MIB",
    "Importer un walk…": "Import a walk…",
    "Coller un walk…": "Paste a walk…",
    "Explorer un hôte  →": "Explore a host  →",
    "MIB et dépendances, fichier snmpwalk numérique ou résultats SNMP en direct": "MIBs and dependencies, numeric snmpwalk files or live SNMP results",
    "Journal d’import": "Import log",
    "OID de définition ; pour un walk : OID complet": "Definition OID; for a walk: complete OID",
    "OID (walk : conserver .0 / index)": "OID (walk: keep .0 / index)",
    "OID complet exact de l’instance, avec .0 ou index. Aucun suffixe ne sera ajouté.": "Exact complete instance OID, including .0 or index. No suffix will be added.",
    "OID de définition, sans .0 ni index.": "Definition OID, without .0 or index.",
    "Ajouter au modèle": "Add to template",
    "Ajoute les lignes sélectionnées ; sans sélection, tous les résultats valides.": "Adds selected rows; with no selection, adds all valid results.",
    "Importer un SNMP walk sans MIB": "Import an SNMP walk without MIB",
    "Coller un SNMP walk sans MIB": "Paste an SNMP walk without MIB",
    "Coller la sortie de snmpwalk -On. Les OID doivent être numériques.": "Paste snmpwalk -On output. OIDs must be numeric.",
    "ESPACE DE TRAVAIL": "WORKSPACE",
    "01   Objets MIB": "01   MIB objects",
    "01   Objets": "01   Objects",
    "Objet": "Object",
    "Instance": "Instance",
    "Instances du walk": "Walk instances",
    "02   Tests SNMP": "02   SNMP tests",
    "03   Export Zabbix": "03   Zabbix export",
    "PROJET": "PROJECT",
    "Ouvrir un projet": "Open project",
    "Enregistrer": "Save project",
    "Nouveau projet": "New project",
    "Traitement local\nAucun service cloud": "Local processing\nNo cloud service",
    "Projet sans titre": "Untitled project",
    "De la MIB au modèle.": "From MIB to template.",
    "Importez vos définitions, choisissez vos métriques et construisez un modèle prêt pour Zabbix.": "Import definitions, choose your metrics and build a template ready for Zabbix.",
    "OBJETS DÉTECTÉS": "DETECTED OBJECTS",
    "SÉLECTIONNÉS": "SELECTED",
    "TABLES / DÉCOUVERTE": "TABLES / DISCOVERY",
    "Votre bibliothèque MIB est vide": "Your MIB library is empty",
    "Résoudre un symbole": "Resolve a symbol",
    "+  Importer des MIB": "+  Import MIB files",
    "Fichiers .mib, .txt ou .my • Plusieurs MIB et dépendances possibles": ".mib, .txt or .my files • Multiple MIB files and dependencies supported",
    "Rechercher un nom, un OID, une description…  Ctrl+F": "Search names, OIDs, descriptions…  Ctrl+F",
    "Tous les objets": "All objects",
    "Scalaires": "Scalars",
    "Colonnes de tables": "Table columns",
    "Sélection uniquement": "Selected only",
    "Cocher les visibles": "Check visible",
    "Décocher les visibles": "Uncheck visible",
    "Journal MIB": "MIB log",
    "Configurer && exporter  →": "Configure && export  →",
    "Les objets non lisibles sont signalés en orange.": "Objects that cannot be polled are shown in orange.",
    "DÉTAIL DE L’OBJET": "OBJECT DETAILS",
    "Choisir un objet": "Choose an object",
    "Cliquez sur une ligne pour consulter et personnaliser son export.": "Click a row to inspect and customize its export.",
    "Nom de l’item": "Item name",
    "Clé de base Zabbix": "Zabbix base key",
    "OID de définition (sans instance)": "Definition OID (without instance)",
    "OID sans .0 et sans index": "OID without .0 or index",
    "Mode de table": "Table mode",
    "Découverte automatique": "Automatic discovery",
    "Index fixe": "Fixed index",
    "Index SNMP": "SNMP index",
    "Type de valeur": "Value type",
    "Intervalle": "Update interval",
    "Unités": "Units",
    "Multiplicateur": "Multiplier",
    "Compteur": "Counter",
    "Variation par seconde": "Change per second",
    "Hériter du modèle": "Inherit from template",
    "Historique": "History",
    "Tendances": "Trends",
    "Tags (nom:valeur)": "Tags (name:value)",
    "Appliquer les modifications": "Apply changes",
    "Tester cet objet  →": "Test this object  →",
    "Interrogez votre équipement.": "Query your device.",
    "Testez la connexion, lisez une valeur ou explorez une branche SNMP. Les requêtes s’exécutent en arrière-plan.": "Test the connection, read a value or explore an SNMP subtree. Requests run in the background.",
    "CONNEXION À L’HÔTE": "HOST CONNECTION",
    "Identifiants conservés en mémoire uniquement": "Credentials kept in memory only",
    "IP / DNS (IPv4 ou IPv6)": "IP / DNS (IPv4 or IPv6)",
    "Port UDP": "UDP port",
    "Communauté": "Community",
    "Délai": "Timeout",
    "Réessais": "Retries",
    "192.168.1.10 ou nom DNS": "192.168.1.10 or hostname",
    "Utilisateur / sécurité": "Username / security",
    "Authentification": "Authentication",
    "Chiffrement": "Privacy",
    "Contexte": "Context",
    "Tester la connexion": "Test connection",
    "GET · Lire": "GET · Read",
    "WALK · Explorer": "WALK · Explore",
    "Tester la sélection MIB": "Test MIB selection",
    "Arrêter": "Stop",
    "Arrêt en cours…": "Stopping…",
    "Prêt · Les résultats apparaîtront ici.": "Ready · Results will appear here.",
    "Exporter CSV": "Export CSV",
    "Utiliser l’instance": "Use instance",
    "WALK reste dans la branche demandée • Annulable • Limité à 120 s • Aucun envoi de trap": "WALK stays in the requested subtree • Cancellable • Limited to 120 s • No traps sent",
    "Renseigner l’hôte, puis lancer GET ou WALK pour cet objet.": "Enter the host, then run GET or WALK for this object.",
    "Votre prochain modèle Zabbix.": "Your next Zabbix template.",
    "Vérifiez les paramètres et le YAML exact avant l’export. Les colonnes de tables deviennent des prototypes de découverte.": "Review settings and the exact YAML before exporting. Table columns become discovery prototypes.",
    "PARAMÈTRES DU MODÈLE": "TEMPLATE SETTINGS",
    "Nom du modèle": "Template name",
    "Groupe": "Group",
    "Version Zabbix": "Zabbix version",
    "Intervalle par défaut": "Default interval",
    "Les réglages par objet sont disponibles dans le panneau de détail de la bibliothèque MIB.": "Per-object settings are available in the MIB library detail panel.",
    "APRÈS L’IMPORT": "AFTER IMPORT",
    "APERÇU YAML": "YAML PREVIEW",
    "Actualiser": "Refresh",
    "Copier": "Copy",
    "Exporter le modèle .yaml": "Export template .yaml",
    "Validation requise": "Validation required",
    "Paramètres modifiés · Actualiser l’aperçu pour valider.": "Settings changed · Refresh the preview to validate.",
    "Dans Zabbix : Collecte de données → Modèles → Importer. Associer le modèle à un hôte avec une interface SNMP et ses identifiants.\n\nLes traps nécessitent un récepteur SNMP trap configuré sur le serveur ou proxy Zabbix.": "In Zabbix: Data collection → Templates → Import. Link the template to a host with an SNMP interface and credentials.\n\nTraps require an SNMP trap receiver configured on the Zabbix server or proxy.",
    "Scalaire": "Scalar",
    "Table": "Table",
    "Objet MIB": "MIB object",
    "Nature": "Kind",
    "OID / instance": "OID / instance",
    "Syntaxe": "Syntax",
    "Dernière valeur": "Last value",
    "Valeur": "Value",
    "Temps (ms)": "Time (ms)",
    "État": "Status",
    "Type SNMP": "SNMP type",
}


def tr(text):
    if LANGUAGE == "FR":
        return text
    if text in CATALOGUE:
        return CATALOGUE[text]
    # Only called for interface labels, never device values or item metadata.
    for old, new in (
        ("fichier(s) MIB chargé(s)", "MIB file(s) loaded"),
        ("Sélection remplacée", "Selection replaced"),
        ("mesure(s) ayant répondu au scan, prête(s) à exporter.", "responding measurement(s), ready to export."),
        ("Scan en cours", "Scan in progress"),
        ("Dernières observations", "Latest observations"),
        ("mesure(s) disponible(s)", "available measurement(s)"),
        ("instance(s) disponible(s)", "available instance(s)"),
        ("Fichier de scan", "Scan file"),
        ("Fichiers MIB chargés", "Loaded MIB files"),
        ("mesure(s) importée(s) depuis un scan SNMP.", "measurement(s) imported from an SNMP scan."),
        ("objets", "objects"),
        ("Journal MIB", "MIB log"),
        ("Non résolu", "Unresolved"),
        ("avertissement(s) de lecture. Consulter le journal.", "parsing warning(s). See the log."),
        ("Modèle validé", "Template validated"),
        ("objet(s) sélectionné(s)", "object(s) selected"),
        ("En cours", "Running"),
        ("résultat(s) reçu(s)", "result(s) received"),
        ("Terminé", "Completed"),
        ("résultat(s)", "result(s)"),
        ("Annulé", "Cancelled"),
        ("Échec", "Failed"),
        ("Exporté", "Exported"),
    ):
        text = text.replace(old, new)
    return text


class QLabel(QtLabel):
    def __init__(self, text="", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setText(text)

    def setText(self, text):
        self.source_text = text
        super().setText(tr(text))

    def retranslate(self):
        super().setText(tr(self.source_text))


class QPushButton(QtButton):
    def __init__(self, text="", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setText(text)

    def setText(self, text):
        self.source_text = text
        super().setText(tr(text))

    def retranslate(self):
        super().setText(tr(self.source_text))


class QCheckBox(QtCheckBox):
    def __init__(self, text="", *args, **kwargs):
        self.source_text = text
        super().__init__(tr(text), *args, **kwargs)

    def retranslate(self):
        self.setText(tr(self.source_text))


class QLineEdit(QtLineEdit):
    def setPlaceholderText(self, text):
        self.source_placeholder = text
        super().setPlaceholderText(tr(text))

    def retranslate(self):
        super().setPlaceholderText(tr(getattr(self, "source_placeholder", "")))


class QComboBox(QtComboBox):
    def addItems(self, texts):
        self.source_items = list(texts)
        super().addItems([tr(text) for text in texts])

    def retranslate(self):
        blocked = self.blockSignals(True)
        for index, text in enumerate(getattr(self, "source_items", [])):
            self.setItemText(index, tr(text))
        self.blockSignals(blocked)
