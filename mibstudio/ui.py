from __future__ import annotations

import asyncio
import csv
import sys
import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QModelIndex,
    QSettings,
    QSortFilterProxyModel,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyledItemDelegate,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, i18n
from .i18n import QCheckBox, QComboBox, QLabel, QLineEdit, QPushButton, tr
from .live import LiveScan
from .mib import normalize_oid, parse_sources, read_sources
from .snmp import SnmpConfig, SnmpValue, query
from .template import (
    SUPPORTED_VERSIONS,
    VALUE_TYPES,
    Item,
    TemplateConfig,
    atomic_write,
    export_yaml,
    load_project,
    save_project,
)
from .theme import DARK
from .walk import WalkResult, items_from_walk, parse_walk, read_walk

ASSETS = Path(__file__).parent / "assets"
KINDS = {"scalar": "Scalaire", "column": "Table", "trap": "Trap", "instance": "Instance"}
BLOCKED_ACCESS = ("not-accessible", "accessible-for-notify", "write-only")


def readable(item):
    return item.obj.kind == "trap" or item.obj.access not in BLOCKED_ACCESS


def table_view(model):
    table = QTableView()
    table.setModel(model)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(28)
    table.horizontalHeader().setStretchLastSection(True)
    return table


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(10, 8, 10, 8)
    layout.setSpacing(6)
    return frame, layout


def line(text="", placeholder=""):
    widget = QLineEdit(text)
    widget.setPlaceholderText(placeholder)
    widget.setClearButtonEnabled(True)
    return widget


def combo(values):
    widget = QComboBox()
    widget.addItems(values)
    return widget


class ItemModel(QAbstractTableModel):
    changed = Signal()
    observed = Signal()
    HEADERS = (
        "",
        "Objet",
        "Nature",
        "OID / instance",
        "Syntaxe",
        "Valeur reçue",
        "État SNMP",
        "Instances",
        "Mis à jour",
    )

    def __init__(self):
        super().__init__()
        self.items = []
        self.live = LiveScan()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return tr(self.HEADERS[section])

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self.items[index.row()]
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            return Qt.CheckState.Checked if item.selected else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.ToolTipRole:
            if index.column() >= 5:
                return self.live.details(index.row())
            if index.column() == 4:
                return item.obj.syntax
            return f"{item.obj.source}\n{item.obj.access} · {item.obj.status}\n{item.obj.description}\n" + (
                f"Parent non résolu : {item.obj.unresolved}" if not item.oid else item.oid
            )
        if role == Qt.ItemDataRole.ForegroundRole:
            if index.column() == 6:
                state = self.live.state(index.row())
                return QColor(
                    "#71d8c3"
                    if state == "Disponible"
                    else "#ffba7d"
                    if state in ("Absent", "Non observé")
                    else "#93a6c2"
                )
            if not item.oid or not readable(item):
                return QColor("#e5b478")
            if index.column() == 2:
                return QColor("#71d8c3")
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if index.column() == 3:
            suffix = (
                ".0"
                if item.obj.kind == "scalar"
                else (".{#SNMPINDEX}" if item.discovery else "." + item.index)
                if item.obj.kind == "column"
                else ""
            )
            return item.oid + suffix if item.oid else f"Non résolu : {item.obj.unresolved}"
        values = (
            "",
            item.name,
            tr(KINDS[item.obj.kind]),
            "",
            item.obj.syntax,
            self.live.value_text(index.row()),
            tr(
                "Non lisible"
                if self.live.state(index.row()) == "Non interrogeable"
                else self.live.state(index.row())
            ),
            str(self.live.rows[index.row()].available) if item.obj.kind == "column" else "—",
            self.live.rows[index.row()].updated_at or "—",
        )
        return values[index.column()]

    def flags(self, index):
        flags = super().flags(index)
        if index.column() == 0 and readable(self.items[index.row()]):
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if (
            role == Qt.ItemDataRole.CheckStateRole
            and index.column() == 0
            and readable(self.items[index.row()])
        ):
            self.items[index.row()].selected = value == Qt.CheckState.Checked.value
            self.dataChanged.emit(index, index, [role])
            self.changed.emit()
            return True
        return False

    def reset(self, items, keep_observations=False):
        self.beginResetModel()
        self.items = items
        if not keep_observations:
            self.live = LiveScan()
        self.live.bind(items)
        self.endResetModel()
        self.observed.emit()

    def refresh(self):
        self.live.bind(self.items)
        if self.items:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.items) - 1, len(self.HEADERS) - 1))
        self.observed.emit()

    def begin_observations(self, plan, context, active=True):
        self.live.begin(plan, context, active)
        self.refresh_observations()

    def observe(self, value):
        rows = self.live.observe(value)
        for row in rows:
            self.dataChanged.emit(self.index(row, 5), self.index(row, len(self.HEADERS) - 1))
        self.observed.emit()
        return rows

    def refresh_observations(self):
        if self.items:
            self.dataChanged.emit(self.index(0, 5), self.index(len(self.items) - 1, len(self.HEADERS) - 1))
        self.observed.emit()


class ItemFilter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.query = ""
        self.kind = ""
        self.only_selected = False
        self.only_responding = False

    def filterAcceptsRow(self, row, parent):
        item = self.sourceModel().items[row]
        haystack = f"{item.name} {item.obj.name} {item.oid} {item.description} {item.obj.syntax} {item.obj.source}".casefold()
        return (
            (not self.kind or item.obj.kind == self.kind)
            and (not self.only_selected or item.selected)
            and (not self.only_responding or self.sourceModel().live.rows[row].available > 0)
            and all(term in haystack for term in self.query.casefold().split())
        )


class SelectionDelegate(QStyledItemDelegate):
    """The full selection cell is clickable, with keyboard support."""

    def editorEvent(self, event, model, option, index):
        if index.column() != 0:
            return super().editorEvent(event, model, option, index)
        if not index.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            return False
        toggle = (
            event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton
        )
        toggle = toggle or (
            event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Select)
        )
        if toggle:
            state = index.data(Qt.ItemDataRole.CheckStateRole)
            value = Qt.CheckState.Unchecked if state == Qt.CheckState.Checked else Qt.CheckState.Checked
            return model.setData(index, value.value, Qt.ItemDataRole.CheckStateRole)
        return event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)


class Job(QThread):
    result = Signal(object)
    error = Signal(str)
    value = Signal(object)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function
        self.cancel = threading.Event()

    def run(self):
        try:
            self.result.emit(self.function(self))
        except Exception as error:
            self.error.emit(str(error))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"MIB Studio · Zabbix Template Generator {__version__} [*]")
        self.setWindowIcon(QIcon(str(ASSETS / "icon.svg")))
        self.resize(1280, 800)
        self.setMinimumSize(980, 600)
        self.settings = QSettings("MibToZabbix", "MIB Studio")
        i18n.LANGUAGE = self.settings.value("language", "FR")
        self.sources, self.overrides = {}, {}
        self.project_path = ""
        self.dirty = False
        self.current_item = None
        self._loading = False
        self.jobs = set()
        self.snmp_job = None
        self.parsing = False
        self.pending_close = False
        self.snmp_results = []
        self.walk_warnings = []
        self._source_signature = None
        self.remove_mib_buttons = {}
        self.preview_text = ""
        self.model = ItemModel()
        self.proxy = ItemFilter()
        self.proxy.setSourceModel(self.model)
        self.proxy.setDynamicSortFilter(True)
        self.model.changed.connect(self.selection_changed)
        self.live_summary_timer = QTimer(self)
        self.live_summary_timer.setSingleShot(True)
        self.live_summary_timer.setInterval(75)
        self.live_summary_timer.timeout.connect(self.refresh_live_view)
        self.model.observed.connect(self.schedule_live_view)
        self.build_ui()
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry().adjusted(20, 24, -20, -24)
            self.resize(
                max(self.minimumWidth(), min(self.width(), available.width())),
                max(self.minimumHeight(), min(self.height(), available.height())),
            )
        self.update_counts()

    def label(self, text, kind="", wrap=False):
        widget = QLabel(text)
        if kind:
            widget.setObjectName(kind)
        widget.setWordWrap(wrap)
        return widget

    def button(self, text, callback, primary=False, danger=False):
        widget = QPushButton(text)
        widget.setMinimumHeight(28)
        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        widget.clicked.connect(callback)
        if primary or danger:
            widget.setObjectName("primary" if primary else "danger")
        return widget

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(218)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(12, 16, 12, 12)
        nav.setSpacing(5)
        logo = QLabel()
        logo.setPixmap(QIcon(str(ASSETS / "icon.svg")).pixmap(32, 32))
        nav.addWidget(logo)
        nav.addWidget(self.label("MIB Studio", "brand"))
        nav.addWidget(self.label("GÉNÉRATEUR DE MODÈLES ZABBIX", "eyebrow", True))
        nav.addSpacing(14)
        nav.addWidget(self.label("ESPACE DE TRAVAIL", "subtitle"))
        self.nav_group = QButtonGroup(self)
        for i, text in enumerate(("Choisir les mesures", "Scanner un équipement", "Exporter vers Zabbix")):
            button = self.button(text, lambda checked=False, index=i: self.navigate(index))
            button.setObjectName("nav")
            button.setCheckable(True)
            self.nav_group.addButton(button, i)
            nav.addWidget(button)
        self.nav_group.button(0).setChecked(True)
        nav.addStretch()
        nav.addWidget(self.label("PROJET", "eyebrow"))
        nav.addWidget(self.button("Ouvrir un projet", self.open_project))
        nav.addWidget(self.button("Enregistrer le projet", self.save_project_dialog))
        nav.addWidget(self.button("Nouveau projet", self.new_project))
        nav.addSpacing(10)
        nav.addWidget(self.label("Traitement local\nAucun service cloud", "subtitle"))
        nav.addWidget(self.label(f"VERSION {__version__}", "subtitle"))
        outer.addWidget(sidebar)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 10, 12, 8)
        layout.setSpacing(8)
        topline = QHBoxLayout()
        topline.addWidget(self.label("CONSTRUCTION D’UN MODÈLE ZABBIX", "eyebrow"))
        topline.addStretch()
        self.language = combo(["FR", "EN"])
        self.language.setFixedWidth(72)
        self.language.setCurrentText(i18n.LANGUAGE)
        self.language.currentTextChanged.connect(self.change_language)
        topline.addWidget(self.language)
        self.project_label = self.label("Projet sans titre", "subtitle")
        topline.addWidget(self.project_label)
        layout.addLayout(topline)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.objects_page())
        self.pages.addWidget(self.snmp_page())
        self.pages.addWidget(self.export_page())
        layout.addWidget(self.pages, 1)
        outer.addWidget(content, 1)
        self.status("Prêt · Importer une MIB, un walk ou explorer un hôte pour commencer.")
        self.progress = QProgressBar()
        self.progress.setFixedWidth(160)
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().addPermanentWidget(self.label("●  LOCAL", "eyebrow"))
        for shortcut, callback in (
            ("Ctrl+O", self.import_mibs),
            ("Ctrl+W", self.import_walk_dialog),
            ("Ctrl+Shift+O", self.open_project),
            ("Ctrl+S", self.save_project_dialog),
            ("Ctrl+E", lambda: self.navigate(2)),
            ("Ctrl+F", lambda: (self.navigate(0), self.search.setFocus())),
        ):
            action = QAction(self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            self.addAction(action)

    def heading(self, layout, title, subtitle):
        layout.addWidget(self.label(title, "title"))
        layout.addWidget(self.label(subtitle, "subtitle", True))

    def objects_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        heading = QHBoxLayout()
        heading.addWidget(self.label("Choisir les mesures", "title"))
        heading.addStretch()
        self.stats = []
        for title in ("mesures chargées", "à exporter", "tables détectées"):
            count = self.label("0", "section")
            self.stats.append(count)
            heading.addWidget(count)
            heading.addWidget(self.label(title, "subtitle"))
            heading.addSpacing(8)
        layout.addLayout(heading)
        actions = QHBoxLayout()
        self.scan_host_button = self.button("Scanner un équipement", self.open_scan, True)
        actions.addWidget(self.scan_host_button)
        self.import_button = self.button("+  Importer des MIB", self.import_mibs)
        actions.addWidget(self.import_button)
        actions.addWidget(self.button("Importer un walk…", self.import_walk_dialog))
        actions.addWidget(self.button("Coller un résultat de scan…", self.paste_walk_dialog))
        actions.addStretch()
        layout.addLayout(actions)
        self.sources_card, box = card()
        box.setContentsMargins(8, 4, 8, 4)
        box.setSpacing(3)
        tools = QHBoxLayout()
        self.files_label = self.label("Fichiers du projet", "subtitle")
        tools.addWidget(self.files_label, 1)
        self.symbols_button = self.button("Résoudre un symbole", self.resolve_symbol)
        tools.addWidget(self.symbols_button)
        box.addLayout(tools)
        self.mib_sources_scroll = QScrollArea()
        self.mib_sources_scroll.setWidgetResizable(True)
        self.mib_sources_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mib_sources_body = QWidget()
        self.mib_sources_layout = QGridLayout(self.mib_sources_body)
        self.mib_sources_layout.setContentsMargins(0, 0, 0, 0)
        self.mib_sources_layout.setHorizontalSpacing(12)
        self.mib_sources_scroll.setWidget(self.mib_sources_body)
        box.addWidget(self.mib_sources_scroll)
        self.source_label = self.label("", "subtitle", True)
        self.source_label.hide()
        box.addWidget(self.source_label)
        layout.addWidget(self.sources_card)
        filters = QHBoxLayout()
        self.search = line(placeholder="Rechercher un nom, un OID, une description…  Ctrl+F")
        self.search.textChanged.connect(self.filter_items)
        filters.addWidget(self.search, 1)
        self.kind_filter = combo(
            ["Tous les objets", "Scalaires", "Colonnes de tables", "Traps", "Instances du walk"]
        )
        self.kind_filter.currentIndexChanged.connect(self.filter_items)
        filters.addWidget(self.kind_filter)
        self.selected_filter = QCheckBox("Sélection uniquement")
        self.selected_filter.toggled.connect(self.filter_items)
        filters.addWidget(self.selected_filter)
        layout.addLayout(filters)
        live_status = QHBoxLayout()
        self.live_label = self.label("Les valeurs du scan apparaîtront ici en direct.", "subtitle")
        self.live_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        live_status.addWidget(self.live_label, 1)
        self.live_stop_button = self.button("Arrêter le scan", self.stop_snmp, danger=True)
        self.live_stop_button.setEnabled(False)
        self.live_stop_button.hide()
        live_status.addWidget(self.live_stop_button)
        layout.addLayout(live_status)
        live_tools = QHBoxLayout()
        self.responding_filter = QCheckBox("Mesures qui répondent")
        self.responding_filter.toggled.connect(self.filter_items)
        live_tools.addWidget(self.responding_filter)
        self.select_responding_button = self.button(
            "Cocher les mesures qui répondent", self.select_responding, True
        )
        self.select_responding_button.setEnabled(False)
        self.select_responding_button.setToolTip(
            tr(
                "Après le scan, remplace toute la sélection, y compris les mesures masquées par les filtres. Seules les mesures lisibles ayant répondu restent cochées."
            )
        )
        live_tools.addWidget(self.select_responding_button)
        selection_button = self.button("Sélection", lambda: None)
        selection_menu = QMenu(selection_button)
        self.selection_actions = []
        for title, checked in [("Cocher les visibles", True), ("Décocher les visibles", False)]:
            action = selection_menu.addAction(tr(title))
            action.triggered.connect(lambda unused=False, state=checked: self.check_visible(state))
            self.selection_actions.append((action, title))
        selection_button.setMenu(selection_menu)
        live_tools.addWidget(selection_button)
        live_tools.addStretch()
        self.details_toggle = self.button("Détails", lambda: None)
        self.details_toggle.setCheckable(True)
        live_tools.addWidget(self.details_toggle)
        self.columns_button = self.button("Colonnes", lambda: None)
        live_tools.addWidget(self.columns_button)
        layout.addLayout(live_tools)
        self.measure_splitter = QSplitter()
        self.table = table_view(self.proxy)
        self.table.setItemDelegateForColumn(0, SelectionDelegate(self.table))
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(22)
        for col, width in enumerate((28, 180, 68, 240, 100, 190, 104, 72, 80)):
            self.table.setColumnWidth(col, width)
            header.setSectionResizeMode(
                col, QHeaderView.ResizeMode.Stretch if col in (1, 3, 5) else QHeaderView.ResizeMode.Fixed
            )
        header.moveSection(header.visualIndex(6), 2)
        header.moveSection(header.visualIndex(5), 3)
        self.table.setColumnHidden(2, True)
        self.table.setColumnHidden(4, True)
        columns_menu = QMenu(self.columns_button)
        self.column_actions = {}
        for col, title in enumerate(self.model.HEADERS):
            if not col:
                continue
            action = columns_menu.addAction(tr(title))
            action.setCheckable(True)
            action.setChecked(not self.table.isColumnHidden(col))
            action.toggled.connect(
                lambda checked, column=col: self.table.setColumnHidden(column, not checked)
            )
            self.column_actions[col] = action
        self.columns_button.setMenu(columns_menu)
        self.table.selectionModel().currentRowChanged.connect(self.show_item)
        self.table.doubleClicked.connect(self.open_item_details)
        self.measure_splitter.addWidget(self.table)
        self.editor_frame = self.editor_panel()
        self.measure_splitter.addWidget(self.editor_frame)
        self.measure_splitter.setStretchFactor(0, 3)
        self.measure_splitter.setStretchFactor(1, 1)
        self.details_toggle.toggled.connect(self.set_details_visible)
        self.details_toggle.setChecked(self.settings.value("show_details", False, type=bool))
        self.editor_frame.setVisible(self.details_toggle.isChecked())
        layout.addWidget(self.measure_splitter, 1)
        foot = QHBoxLayout()
        self.visible_label = self.label("0 objet", "subtitle")
        foot.addWidget(self.visible_label)
        self.warning_label = self.label("", "subtitle")
        self.warning_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        foot.addWidget(self.warning_label, 1)
        foot.addStretch()
        self.warnings_button = self.button("Journal d’import", self.show_warnings)
        foot.addWidget(self.warnings_button)
        self.export_button = self.button("Exporter vers Zabbix  →", lambda: self.navigate(2), True)
        foot.addWidget(self.export_button)
        layout.addLayout(foot)
        self.mib_warnings = []
        return page

    def editor_panel(self):
        frame, layout = card()
        frame.setObjectName("editor")
        frame.setMinimumWidth(290)
        self.editor_title = self.label("Choisir un objet", "section", True)
        self.editor_title.setMaximumHeight(32)
        layout.addWidget(self.editor_title)
        self.editor_info = self.label(
            "Double-cliquez sur une mesure pour modifier son export.", "subtitle", True
        )
        self.editor_info.setMaximumHeight(30)
        layout.addWidget(self.editor_info)
        self.live_detail_label = self.label("", "subtitle", True)
        self.live_detail_label.setTextFormat(Qt.TextFormat.PlainText)
        self.live_detail_label.setMaximumHeight(30)
        layout.addWidget(self.live_detail_label)
        self.editor_tabs = QTabWidget()
        self.editor_name = line()
        self.editor_key = line()
        self.editor_oid = line(placeholder="OID de définition ; pour un walk : OID complet")
        self.editor_mode = combo(["Découverte automatique", "Index fixe"])
        self.editor_index = line(placeholder="Ex. 1 ou 10.0.0.1")
        self.editor_type = combo(VALUE_TYPES)
        self.editor_delay = line(placeholder="Hériter du modèle")
        self.editor_units = line(placeholder="Ex. °C, %, B, bps")
        self.editor_scale = line(placeholder="Ex. 0.1")
        self.editor_rate = QCheckBox("Variation par seconde")
        self.editor_tags = line()
        self.editor_history = line("7d")
        self.editor_trends = line("90d")
        self.editor_desc = QPlainTextEdit()
        self.editor_desc.setMinimumHeight(60)
        self.editor_desc.setMaximumHeight(120)
        basic = QWidget()
        self.editor_basic_form = QFormLayout(basic)
        self.editor_basic_form.setContentsMargins(8, 8, 8, 8)
        self.editor_basic_form.setSpacing(5)
        self.editor_basic_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for title, field in [
            ("Nom", self.editor_name),
            ("Clé", self.editor_key),
            ("OID", self.editor_oid),
            ("Table", self.editor_mode),
            ("Index", self.editor_index),
            ("Type", self.editor_type),
            ("Intervalle", self.editor_delay),
            ("Unités", self.editor_units),
        ]:
            self.editor_basic_form.addRow(self.label(title), field)
        advanced = QWidget()
        form = QFormLayout(advanced)
        form.setContentsMargins(8, 8, 8, 8)
        form.setSpacing(5)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for title, field in [
            ("Multiplicateur", self.editor_scale),
            ("Compteur", self.editor_rate),
            ("Tags", self.editor_tags),
            ("Historique", self.editor_history),
            ("Tendances", self.editor_trends),
            ("Description", self.editor_desc),
        ]:
            form.addRow(self.label(title), field)
        self.editor_tabs.addTab(basic, tr("Mesure"))
        self.editor_tabs.addTab(advanced, tr("Avancé"))
        layout.addWidget(self.editor_tabs, 1)
        self.editor_mode.currentIndexChanged.connect(
            lambda: self.editor_index.setEnabled(
                self.current_item is not None
                and self.current_item.obj.kind == "column"
                and self.editor_mode.currentIndex() == 1
            )
        )
        buttons = QHBoxLayout()
        self.editor_apply = self.button("Appliquer", self.apply_item, True)
        self.editor_test = self.button("Tester", self.test_current_item)
        buttons.addWidget(self.editor_apply)
        buttons.addWidget(self.editor_test)
        layout.addLayout(buttons)
        self.editor_fields = [
            self.editor_name,
            self.editor_key,
            self.editor_oid,
            self.editor_mode,
            self.editor_index,
            self.editor_type,
            self.editor_delay,
            self.editor_units,
            self.editor_scale,
            self.editor_rate,
            self.editor_tags,
            self.editor_history,
            self.editor_trends,
            self.editor_desc,
        ]
        for widget in self.editor_fields:
            if isinstance(widget, QLineEdit):
                widget.textEdited.connect(self.editor_changed)
            elif isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self.editor_changed)
            elif isinstance(widget, QCheckBox):
                widget.toggled.connect(self.editor_changed)
            else:
                widget.textChanged.connect(self.editor_changed)
        self.editor_dirty = False
        self.set_editor_enabled(False)
        return frame

    def set_details_visible(self, visible):
        self.editor_frame.setVisible(visible)
        self.settings.setValue("show_details", visible)
        if visible:
            self.measure_splitter.setSizes([max(400, self.width() - 540), 310])

    def open_item_details(self, index=None):
        if self.current_item is not None:
            self.details_toggle.setChecked(True)
            self.editor_tabs.setCurrentIndex(0)
            self.editor_name.setFocus()

    def set_editor_enabled(self, enabled):
        for field in self.editor_fields:
            field.setEnabled(enabled)
        self.editor_apply.setEnabled(enabled)
        self.editor_test.setEnabled(enabled)

    def editor_changed(self, *args):
        if self.current_item and not self._loading:
            self.editor_dirty = True
            self.mark_dirty()

    def show_item(self, index, previous=QModelIndex()):
        if not self.commit_editor():
            # Keep the highlighted row consistent with the invalid form.
            if self.current_item in self.model.items:
                selection = self.table.selectionModel()
                blocked = selection.blockSignals(True)
                row = self.model.items.index(self.current_item)
                self.table.setCurrentIndex(self.proxy.mapFromSource(self.model.index(row, 1)))
                selection.blockSignals(blocked)
            return
        self.current_item = self.model.items[self.proxy.mapToSource(index).row()] if index.isValid() else None
        self.fill_editor()

    def fill_editor(self):
        item = self.current_item
        self._loading = True
        self.set_editor_enabled(item is not None)
        if item:
            self.editor_title.setText(item.obj.name)
            self.editor_title.setToolTip(item.obj.name)
            self.editor_info.setText(
                f"{tr(KINDS[item.obj.kind])} · {item.obj.syntax.split()[0] if item.obj.syntax else item.obj.access}"
            )
            for field, value in (
                (self.editor_name, item.name),
                (self.editor_key, item.key),
                (self.editor_oid, item.oid),
                (self.editor_index, item.index),
                (self.editor_delay, item.delay),
                (self.editor_units, item.units),
                (self.editor_scale, item.scale),
                (self.editor_tags, item.tags),
                (self.editor_history, item.history),
                (self.editor_trends, item.trends),
            ):
                field.setText(value)
            self.editor_type.setCurrentText(item.value_type)
            self.editor_mode.setCurrentIndex(0 if item.discovery else 1)
            self.editor_rate.setChecked(item.rate)
            self.editor_desc.setPlainText(item.description)
            self.editor_basic_form.setRowVisible(self.editor_mode, item.obj.kind == "column")
            self.editor_basic_form.setRowVisible(self.editor_index, item.obj.kind == "column")
            self.editor_info.setToolTip(
                f"{item.obj.source}\n{item.obj.access}\n{item.obj.syntax}\n{item.obj.description}"
            )
            self.editor_mode.setEnabled(item.obj.kind == "column")
            self.editor_index.setEnabled(item.obj.kind == "column" and not item.discovery)
            self.editor_test.setEnabled(item.obj.kind != "trap" and readable(item))
            self.editor_oid.setToolTip(
                tr("OID complet exact de l’instance, avec .0 ou index. Aucun suffixe ne sera ajouté.")
                if item.obj.kind == "instance"
                else tr("OID de définition, sans .0 ni index.")
            )
        else:
            self.editor_title.setText("Choisir un objet")
            self.editor_info.setText("Cliquez sur une ligne pour consulter et personnaliser son export.")
        self.editor_dirty = False
        self._loading = False
        self.refresh_live_detail()

    def commit_editor(self):
        if not self.editor_dirty or self.current_item is None:
            return True
        item = self.current_item
        if not self.editor_name.text().strip():
            self.error("Le nom de l’item est obligatoire.")
            return False
        oid = self.editor_oid.text().strip()
        try:
            if oid:
                oid = normalize_oid(oid)
        except ValueError as error:
            self.error(str(error))
            return False
        for attr, field in (
            ("name", self.editor_name),
            ("key", self.editor_key),
            ("index", self.editor_index),
            ("delay", self.editor_delay),
            ("units", self.editor_units),
            ("scale", self.editor_scale),
            ("tags", self.editor_tags),
            ("history", self.editor_history),
            ("trends", self.editor_trends),
        ):
            setattr(item, attr, field.text().strip())
        item.oid = oid
        item.value_type = self.editor_type.currentText()
        item.discovery = self.editor_mode.currentIndex() == 0
        item.rate = self.editor_rate.isChecked()
        item.description = self.editor_desc.toPlainText().strip()
        self.editor_dirty = False
        self.model.refresh()
        self.update_counts()
        return True

    def apply_item(self):
        if self.commit_editor():
            self.status("Modifications appliquées à l’objet.", 5000)

    def snmp_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.heading(
            layout,
            "Scanner un équipement",
            "Saisissez son IP et ses identifiants SNMP, lancez le scan, puis ajoutez les mesures au modèle.",
        )
        connection, box = card()
        self.connection_panel = connection
        row = QHBoxLayout()
        row.addWidget(self.label("CONNEXION À L’HÔTE", "eyebrow"))
        row.addStretch()
        row.addWidget(self.label("Identifiants conservés en mémoire uniquement", "subtitle"))
        box.addLayout(row)
        row = QHBoxLayout()
        self.host = line(placeholder="192.168.1.10 ou nom DNS")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(161)
        self.snmp_version = combo(["2c", "1", "3"])
        self.community = line("public")
        self.community.setEchoMode(QLineEdit.EchoMode.Password)
        self.timeout = QDoubleSpinBox()
        self.timeout.setRange(0.1, 30)
        self.timeout.setValue(2)
        self.timeout.setSuffix(" s")
        self.retries = QSpinBox()
        self.retries.setRange(0, 5)
        self.retries.setValue(1)
        for title, widget, stretch in (
            ("IP / DNS (IPv4 ou IPv6)", self.host, 3),
            ("Port UDP", self.port, 1),
            ("Version", self.snmp_version, 1),
            ("Communauté", self.community, 2),
            ("Délai", self.timeout, 1),
            ("Réessais", self.retries, 1),
        ):
            field = QVBoxLayout()
            field.addWidget(self.label(title, "subtitle"))
            field.addWidget(widget)
            row.addLayout(field, stretch)
        box.addLayout(row)
        self.v3_panel = QWidget()
        v3 = QFormLayout(self.v3_panel)
        v3.setContentsMargins(0, 8, 0, 0)
        v3.setVerticalSpacing(4)
        self.username = line()
        self.security = combo(["noAuthNoPriv", "authNoPriv", "authPriv"])
        self.auth_protocol = combo(["SHA256", "SHA", "MD5"])
        self.auth_password = line()
        self.auth_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.priv_protocol = combo(["AES128", "DES"])
        self.priv_password = line()
        self.priv_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.context = line()
        for title, fields in (
            ("Utilisateur / sécurité", [self.username, self.security]),
            ("Authentification", [self.auth_protocol, self.auth_password]),
            ("Chiffrement", [self.priv_protocol, self.priv_password]),
            ("Contexte", [self.context]),
        ):
            fields_layout = QHBoxLayout()
            for field in fields:
                fields_layout.addWidget(field)
            v3.addRow(self.label(title), fields_layout)
        box.addWidget(self.v3_panel)
        self.snmp_version.currentTextChanged.connect(self.update_security_fields)
        self.security.currentTextChanged.connect(self.update_security_fields)
        self.update_security_fields()
        layout.addWidget(connection)
        command, box = card()
        row = QHBoxLayout()
        self.query_oid = line("1.3.6.1", "OID numérique")
        self.query_oid.setToolTip(
            "Pour GET : OID complet avec .0 ou index. Pour WALK : racine de la branche."
        )
        row.addWidget(self.label("OID / branche à scanner"))
        row.addWidget(self.query_oid, 1)
        self.max_rows = QSpinBox()
        self.max_rows.setRange(1, 10000)
        self.max_rows.setValue(1000)
        self.max_rows.setSuffix(" lignes max.")
        row.addWidget(self.max_rows)
        box.addLayout(row)
        row = QHBoxLayout()
        self.connect_button = self.button(
            "Tester la connexion",
            lambda: self.start_snmp("get", ["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.3.0", "1.3.6.1.2.1.1.5.0"]),
        )
        self.get_button = self.button("GET · Lire", lambda: self.start_snmp("get", [self.query_oid.text()]))
        self.walk_button = self.button(
            "Scanner l’équipement", lambda: self.start_snmp("walk", [self.query_oid.text()]), True
        )
        self.selected_test_button = self.button("Tester la sélection", self.test_selection)
        self.stop_button = self.button("Arrêter", self.stop_snmp, danger=True)
        self.stop_button.setEnabled(False)
        for button in (
            self.connect_button,
            self.get_button,
            self.walk_button,
            self.selected_test_button,
            self.stop_button,
        ):
            row.addWidget(button)
        box.addLayout(row)
        self.snmp_actions = [
            self.connect_button,
            self.get_button,
            self.walk_button,
            self.selected_test_button,
        ]
        layout.addWidget(command)
        row = QHBoxLayout()
        self.snmp_status = self.label("Prêt · Les résultats apparaîtront ici.", "subtitle", True)
        row.addWidget(self.snmp_status, 1)
        row.addWidget(self.button("Exporter CSV", self.export_csv))
        row.addWidget(self.button("Utiliser l’instance", self.use_instance))
        row.addWidget(self.button("Voir les mesures en direct  →", lambda: self.navigate(0)))
        self.add_walk_button = self.button("Ajouter au modèle", self.add_walk_results, True)
        self.add_walk_button.setToolTip(
            tr("Ajoute les lignes sélectionnées ; sans sélection, tous les résultats valides.")
        )
        row.addWidget(self.add_walk_button)
        layout.addLayout(row)
        from PySide6.QtGui import QStandardItemModel

        self.results_model = QStandardItemModel(0, 5)
        self.results_model.setHorizontalHeaderLabels(
            [tr(s) for s in ["OID", "Type SNMP", "Valeur", "Temps (ms)", "État"]]
        )
        self.results_table = table_view(self.results_model)
        result_header = self.results_table.horizontalHeader()
        result_header.setStretchLastSection(False)
        for col, width in enumerate((220, 100, 260, 74, 58)):
            self.results_table.setColumnWidth(col, width)
            result_header.setSectionResizeMode(
                col, QHeaderView.ResizeMode.Stretch if col in (0, 2) else QHeaderView.ResizeMode.Fixed
            )
        self.results_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.results_table, 1)
        layout.addWidget(
            self.label(
                "WALK reste dans la branche demandée • Annulable • Limité à 120 s • Aucun envoi de trap",
                "subtitle",
                True,
            )
        )
        return page

    def update_security_fields(self):
        is_v3 = self.snmp_version.currentText() == "3"
        self.v3_panel.setVisible(is_v3)
        self.community.setEnabled(not is_v3)
        authenticated = self.security.currentText() != "noAuthNoPriv"
        private = self.security.currentText() == "authPriv"
        self.auth_protocol.setEnabled(authenticated)
        self.auth_password.setEnabled(authenticated)
        self.priv_protocol.setEnabled(private)
        self.priv_password.setEnabled(private)

    def connection_config(self):
        config = SnmpConfig(
            host=self.host.text().strip(),
            port=self.port.value(),
            version=self.snmp_version.currentText(),
            community=self.community.text(),
            timeout=self.timeout.value(),
            retries=self.retries.value(),
            username=self.username.text().strip(),
            security=self.security.currentText(),
            auth_protocol=self.auth_protocol.currentText(),
            auth_password=self.auth_password.text(),
            priv_protocol=self.priv_protocol.currentText(),
            priv_password=self.priv_password.text(),
            context=self.context.text(),
        )
        config.validate()
        return config

    def start_snmp(self, operation, oids):
        self.start_snmp_plan([(operation, oids)])

    def start_snmp_plan(self, plan):
        if self.snmp_job:
            return
        try:
            config = self.connection_config()
            plan = [(operation, [normalize_oid(oid) for oid in oids]) for operation, oids in plan]
        except ValueError as error:
            self.error(str(error))
            return
        self.navigate(1)
        self.results_model.removeRows(0, self.results_model.rowCount())
        self.snmp_results.clear()
        self.model.begin_observations(plan, f"SNMP v{config.version} · {config.host}:{config.port}")
        self.snmp_status.setText(f"En cours · SNMP v{config.version} · {config.host}:{config.port}")
        self.connection_panel.setEnabled(False)
        self.add_walk_button.setEnabled(False)
        for button in self.snmp_actions:
            button.setEnabled(False)
        self.stop_button.setEnabled(True)
        limit = self.max_rows.value()

        async def run(job):
            import time

            started = time.monotonic()
            remaining = limit
            count = 0
            messages = []

            def emit(value):
                nonlocal remaining, count
                remaining -= 1
                count += 1
                job.value.emit(value)

            for operation, oids in plan:
                if job.cancel.is_set() or remaining <= 0:
                    break
                duration = 120 - (time.monotonic() - started)
                if duration <= 0:
                    return "Durée maximale atteinte · résultats partiels"
                messages.append(await query(config, oids, operation, emit, job.cancel, remaining, duration))
            if job.cancel.is_set():
                return f"Annulé · {count} résultat(s)"
            return (
                " · ".join(messages)
                if len(messages) == 1
                else f"Terminé · {count} résultat(s) · {time.monotonic() - started:.1f} s"
                + (" · limite atteinte" if remaining <= 0 else "")
            )

        job = Job(lambda worker: asyncio.run(run(worker)), self)
        self.snmp_job = job
        job.value.connect(self.receive_value)
        job.result.connect(lambda result: self.snmp_report(str(result)))
        job.error.connect(lambda error: self.snmp_report("Échec · " + error))
        job.finished.connect(self.snmp_finished)
        self.launch_job(job)

    def stop_snmp(self):
        if self.snmp_job:
            self.snmp_job.cancel.set()
            self.stop_button.setEnabled(False)
            self.snmp_status.setText("Arrêt en cours…")

    def snmp_finished(self):
        self.snmp_job = None
        self.connection_panel.setEnabled(True)
        self.add_walk_button.setEnabled(True)
        for button in self.snmp_actions:
            button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.model.live.finish()
        self.model.refresh_observations()

    def snmp_report(self, message):
        self.snmp_status.setText(message)
        self.model.live.finish(message)
        self.model.refresh_observations()

    def receive_value(self, value: SnmpValue):
        from PySide6.QtGui import QStandardItem

        self.snmp_results.append(value)
        row = [
            QStandardItem(text)
            for text in (
                value.oid,
                value.syntax,
                value.value,
                f"{value.elapsed_ms:.1f}",
                "OK" if value.ok else "Absent",
            )
        ]
        for cell in row:
            cell.setToolTip(cell.text())
        row[-1].setForeground(QColor("#64dbc0" if value.ok else "#ffba7d"))
        self.results_model.appendRow(row)
        self.model.observe(value)
        self.snmp_status.setText(f"En cours · {len(self.snmp_results)} résultat(s) reçu(s)")

    def test_current_item(self):
        if not self.commit_editor() or not self.current_item:
            return
        item = self.current_item
        self.navigate(1)
        self.query_oid.setText(
            item.oid if item.obj.kind == "column" and item.discovery else self.safe_polling_oid(item)
        )
        # Opening diagnostics first lets the user supply connection details.
        if self.host.text().strip():
            self.start_snmp(
                "walk" if item.obj.kind == "column" and item.discovery else "get", [self.query_oid.text()]
            )
        else:
            self.host.setFocus()
            self.snmp_status.setText("Renseigner l’hôte, puis lancer GET ou WALK pour cet objet.")

    def safe_polling_oid(self, item):
        try:
            return item.polling_oid()
        except ValueError as error:
            self.error(str(error))
            return ""

    def test_selection(self):
        if not self.commit_editor():
            return
        selected = [item for item in self.model.items if item.selected and item.obj.kind != "trap"]
        if not selected:
            self.error(
                "Sélectionner des objets lisibles dans l’onglet MIB. Les traps ne sont pas interrogeables."
            )
            return
        gets, walks = [], []
        try:
            for item in selected:
                if not readable(item):
                    raise ValueError(f"{item.name} : objet non lisible.")
                if item.obj.kind == "column" and item.discovery:
                    walks.append(normalize_oid(item.oid))
                else:
                    gets.append(item.polling_oid())
        except ValueError as error:
            self.error(str(error))
            return
        plan = ([("get", gets)] if gets else []) + ([("walk", walks)] if walks else [])
        self.start_snmp_plan(plan)

    def use_instance(self):
        indexes = self.results_table.selectionModel().selectedRows()
        if not indexes:
            self.error("Sélectionner une valeur du résultat WALK.")
            return
        value = self.snmp_results[indexes[0].row()]
        if not value.ok:
            self.error("Cet OID n’a pas renvoyé de valeur.")
            return
        if not self.commit_editor():
            return
        matches = [
            item
            for item in self.model.items
            if item.obj.kind == "column" and item.oid and value.oid.startswith(item.oid + ".")
        ]
        if not matches:
            self.error("Aucune colonne correspondante. Importer la MIB de cet équipement.")
            return
        original = max(matches, key=lambda item: len(item.oid))
        index = value.oid[len(original.oid) + 1 :]
        if any(
            i.obj.name == original.obj.name and not i.discovery and i.index == index for i in self.model.items
        ):
            self.error("Cette instance existe déjà dans la liste des objets.")
            return
        item = replace(
            original, selected=True, discovery=False, index=index, name=f"{original.obj.name} [{index}]"
        )
        self.model.beginInsertRows(QModelIndex(), len(self.model.items), len(self.model.items))
        self.model.items.append(item)
        self.model.live.bind(self.model.items)
        self.model.endInsertRows()
        self.mark_dirty()
        self.update_counts()
        self.navigate(0)
        self.status(
            f"Instance {item.name} ajoutée et cochée. La colonne en découverte reste disponible.", 10000
        )

    def add_walk_results(self, checked=False):
        if self.snmp_job:
            self.error("Attendre la fin du walk ou l’arrêter avant d’ajouter ses résultats.")
            return
        rows = self.results_table.selectionModel().selectedRows()
        values = (
            [self.snmp_results[index.row()] for index in sorted(rows, key=lambda index: index.row())]
            if rows
            else list(self.snmp_results)
        )
        self.merge_walk(WalkResult(values), "SNMP en direct", selected=True, from_live=True)

    def import_walk_dialog(self):
        if self.parsing:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Importer un SNMP walk sans MIB"),
            "",
            "SNMP walk (*.walk *.snmpwalk *.txt *.csv);;Tous les fichiers (*)",
        )
        if path:
            self.import_walk_path(path)

    def import_walk_path(self, path):
        if self.parsing or not self.commit_editor():
            return
        self.parsing = True
        self.import_button.setEnabled(False)
        self.symbols_button.setEnabled(False)
        self.refresh_source_list()
        self.status("Lecture du SNMP walk…")
        job = Job(lambda worker: read_walk(path), self)
        job.result.connect(lambda result: self.merge_walk(result, Path(path).name))
        job.error.connect(self.error)
        job.finished.connect(self.parse_finished)
        self.launch_job(job)

    def paste_walk_dialog(self):
        if self.parsing or not self.commit_editor():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Coller un SNMP walk sans MIB"))
        dialog.resize(850, 560)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            self.label("Coller la sortie de snmpwalk -On. Les OID doivent être numériques.", "subtitle", True)
        )
        content = QPlainTextEdit()
        content.setPlaceholderText('.1.3.6.1.2.1.1.5.0 = STRING: "Mon équipement"')
        layout.addWidget(content, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.merge_walk(parse_walk(content.toPlainText()), "Walk collé")

    def merge_walk(self, result: WalkResult, source: str, selected=False, from_live=False):
        if not self.commit_editor():
            return
        self.walk_warnings.extend(result.warnings)
        try:
            incoming = items_from_walk(result.values, source)
        except ValueError as error:
            self.error(str(error))
            return
        if not incoming:
            self.update_counts()
            self.error(
                "Aucune valeur SNMP exploitable. Utiliser un walk numérique (snmpwalk -On) ou un CSV du diagnostic. Consulter le journal d’import."
            )
            return
        existing = {}
        for item in self.model.items:
            try:
                existing.setdefault(item.polling_oid(), item)
            except ValueError:
                continue
        added = []
        changed_selection = False
        for item in incoming:
            if item.oid in existing:
                known = existing[item.oid]
                if selected and not known.selected:
                    known.selected = True
                    changed_selection = True
                continue
            item.selected = selected
            added.append(item)
            existing[item.oid] = item
        if added:
            start = len(self.model.items)
            self.model.beginInsertRows(QModelIndex(), start, start + len(added) - 1)
            self.model.items.extend(added)
            self.model.live.bind(self.model.items)
            self.model.endInsertRows()
        # A saved dump has its own observation context; never mix it with a running host scan.
        if not from_live and self.snmp_job is None:
            self.model.begin_observations([], f"Fichier de scan : {source}", active=False)
            for value in result.values:
                self.model.observe(value)
        if added or changed_selection:
            self.mark_dirty()
        self.model.refresh()
        self.update_counts()
        self.navigate(0)
        self.status(
            f"Walk importé · {len(added)} instance(s) ajoutée(s) · {len(incoming) - len(added)} OID déjà présent(s). Choisir les objets puis exporter.",
            15000,
        )

    def export_csv(self):
        if not self.snmp_results:
            self.error("Aucun résultat SNMP à exporter.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter les résultats SNMP", "snmp-results.csv", "CSV (*.csv)"
        )
        if path:
            import io

            stream = io.StringIO(newline="")
            writer = csv.writer(stream)
            writer.writerow(["oid", "type", "value", "elapsed_ms", "ok"])
            for value in self.snmp_results:
                writer.writerow([value.oid, value.syntax, value.value, round(value.elapsed_ms, 2), value.ok])
            self.safe_write(path, stream.getvalue())

    def export_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.heading(
            layout,
            "Exporter vers Zabbix",
            "Vérifiez les paramètres et le YAML exact avant l’export. Les colonnes de tables deviennent des prototypes de découverte.",
        )
        splitter = QSplitter()
        settings, box = card()
        settings.setMinimumWidth(300)
        box.addWidget(self.label("PARAMÈTRES DU MODÈLE", "eyebrow"))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setSpacing(12)
        self.template_name = line("Mon équipement SNMP")
        self.template_group = line("Templates/Network devices")
        self.zabbix_version = combo(SUPPORTED_VERSIONS)
        self.zabbix_version.setCurrentText("7.0")
        self.template_delay = line("1m")
        self.template_desc = QPlainTextEdit()
        self.template_desc.setPlaceholderText("Description du modèle (facultative)")
        self.template_desc.setMaximumHeight(120)
        for title, widget in (
            ("Nom du modèle", self.template_name),
            ("Groupe", self.template_group),
            ("Version Zabbix", self.zabbix_version),
            ("Intervalle par défaut", self.template_delay),
            ("Description", self.template_desc),
        ):
            form.addRow(self.label(title), widget)
            if isinstance(widget, QLineEdit):
                widget.textEdited.connect(self.config_changed)
            elif isinstance(widget, QComboBox):
                widget.currentTextChanged.connect(self.config_changed)
            else:
                widget.textChanged.connect(self.config_changed)
        box.addLayout(form)
        box.addWidget(
            self.label(
                "Les réglages par objet sont disponibles dans le panneau de détail de la bibliothèque MIB.",
                "subtitle",
                True,
            )
        )
        box.addStretch()
        box.addWidget(self.label("APRÈS L’IMPORT", "eyebrow"))
        box.addWidget(
            self.label(
                "Dans Zabbix : Collecte de données → Modèles → Importer. Associer le modèle à un hôte avec une interface SNMP et ses identifiants.\n\nLes traps nécessitent un récepteur SNMP trap configuré sur le serveur ou proxy Zabbix.",
                "subtitle",
                True,
            )
        )
        splitter.addWidget(settings)
        frame, box = card()
        row = QHBoxLayout()
        row.addWidget(self.label("APERÇU YAML", "eyebrow"))
        row.addStretch()
        row.addWidget(self.button("Actualiser", self.refresh_preview))
        self.copy_button = self.button("Copier", self.copy_yaml)
        row.addWidget(self.copy_button)
        box.addLayout(row)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.preview.setFont(QFont("DejaVu Sans Mono", 11))
        self.preview.setStyleSheet("font-family: 'DejaVu Sans Mono', 'Consolas', monospace; font-size: 11px;")
        box.addWidget(self.preview, 1)
        self.export_status = self.label("", "subtitle", True)
        box.addWidget(self.export_status)
        box.addWidget(self.button("Exporter le modèle .yaml", self.export_template, True))
        splitter.addWidget(frame)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([310, 840])
        layout.addWidget(splitter, 1)
        return page

    def config(self):
        return TemplateConfig(
            self.template_name.text().strip(),
            self.template_group.text().strip(),
            self.zabbix_version.currentText(),
            self.template_delay.text().strip(),
            self.template_desc.toPlainText().strip(),
        )

    def set_config(self, config):
        self._loading = True
        self.template_name.setText(config.name)
        self.template_group.setText(config.group)
        self.zabbix_version.setCurrentText(config.version)
        self.template_delay.setText(config.delay)
        self.template_desc.setPlainText(config.description)
        self._loading = False

    def config_changed(self):
        if not self._loading:
            self.mark_dirty()
            self.preview_text = ""
            self.preview.clear()
            self.export_status.setText("Paramètres modifiés · Actualiser l’aperçu pour valider.")

    def refresh_preview(self):
        if not self.commit_editor():
            return False
        try:
            self.preview_text = export_yaml(self.model.items, self.config())
        except ValueError as error:
            self.preview_text = ""
            self.preview.setPlainText("L’export a besoin de votre attention.\n\n" + str(error))
            self.export_status.setText("Validation requise")
            self.copy_button.setEnabled(False)
            return False
        self.preview.setPlainText(self.preview_text)
        self.copy_button.setEnabled(True)
        count = sum(item.selected for item in self.model.items)
        self.export_status.setText(
            f"✓  Modèle validé · {count} objet(s) sélectionné(s) · Zabbix {self.config().version}"
        )
        return True

    def copy_yaml(self):
        if self.refresh_preview():
            QApplication.clipboard().setText(self.preview_text)
            self.status("YAML copié.", 5000)

    def export_template(self):
        if not self.refresh_preview():
            return
        import re

        filename = re.sub(r"[^\w-]", "_", self.config().name) + ".yaml"
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter le modèle Zabbix", filename, "YAML (*.yaml *.yml)"
        )
        if path and self.safe_write(path, self.preview_text):
            self.export_status.setText(f"Exporté : {path}")

    def safe_write(self, path, text):
        try:
            atomic_write(path, text)
            self.status(f"Enregistré : {path}", 10000)
            return True
        except OSError as error:
            self.error(f"Impossible d’enregistrer le fichier : {error}")
            return False

    def navigate(self, page):
        if not self.commit_editor():
            return
        self.pages.setCurrentIndex(page)
        self.nav_group.button(page).setChecked(True)
        if page == 2:
            self.refresh_preview()

    def open_scan(self):
        self.navigate(1)
        if self.pages.currentIndex() == 1:
            self.host.setFocus()
            self.status("Renseignez l’IP et les identifiants SNMP, puis cliquez sur Scanner l’équipement.")

    def schedule_live_view(self):
        if not self.live_summary_timer.isActive():
            self.live_summary_timer.start()

    def refresh_live_view(self):
        scan = self.model.live
        available = sum(observation.available > 0 for observation in scan.rows)
        if scan.context:
            phase = "Scan en cours" if scan.active else "Dernières observations"
            self.live_label.setText(f"{phase} · {scan.context} · {available} mesure(s) disponible(s)")
            self.live_label.setToolTip(f"{scan.context}\n{scan.outcome}")
        else:
            self.live_label.setText("Les valeurs du scan apparaîtront ici en direct.")
            self.live_label.setToolTip("")
        self.live_stop_button.setEnabled(self.snmp_job is not None and not self.snmp_job.cancel.is_set())
        self.live_stop_button.setVisible(self.snmp_job is not None)
        self.select_responding_button.setEnabled(
            not scan.active
            and self.snmp_job is None
            and any(
                observation.available > 0 and readable(item) and item.obj.kind != "trap"
                for item, observation in zip(self.model.items, scan.rows)
            )
        )
        if self.proxy.only_responding:
            self.proxy.beginFilterChange()
            self.proxy.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        self.visible_label.setText(f"{self.proxy.rowCount()} / {len(self.model.items)} objets")
        self.refresh_live_detail()

    def refresh_live_detail(self):
        row = next((index for index, item in enumerate(self.model.items) if item is self.current_item), None)
        if row is None:
            self.live_detail_label.setText("")
            self.live_detail_label.setToolTip("")
            return
        scan = self.model.live
        info = tr(scan.state(row))
        observation = scan.rows[row]
        if observation.updated_at:
            info += f" · {observation.updated_at}"
        if self.current_item.obj.kind == "column" and self.current_item.discovery:
            info += f"\n{observation.available} instance(s) disponible(s)"
        if observation.values:
            info += "\n" + scan.value_text(row)
        self.live_detail_label.setText(info)
        self.live_detail_label.setToolTip(scan.details(row))

    def filter_items(self, *args):
        if not self.commit_editor():
            return
        self.proxy.query = self.search.text()
        self.proxy.kind = ("", "scalar", "column", "trap", "instance")[self.kind_filter.currentIndex()]
        self.proxy.only_selected = self.selected_filter.isChecked()
        self.proxy.only_responding = self.responding_filter.isChecked()
        self.proxy.beginFilterChange()
        self.proxy.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        self.update_counts()

    def check_visible(self, checked):
        # Collect objects before invalidating the selected-only filter.
        items = [
            self.model.items[self.proxy.mapToSource(self.proxy.index(row, 0)).row()]
            for row in range(self.proxy.rowCount())
        ]
        for item in items:
            if readable(item):
                item.selected = checked
        self.model.refresh()
        self.selection_changed()

    def select_responding(self):
        if self.snmp_job is not None or self.model.live.active:
            self.status("Terminez ou arrêtez le scan avant de sélectionner ses réponses.", 6000)
            return
        if not self.commit_editor():
            return
        targets = [
            observation.available > 0 and readable(item) and item.obj.kind != "trap"
            for item, observation in zip(self.model.items, self.model.live.rows)
        ]
        if not any(targets):
            self.status(
                "Aucune mesure lisible n’a répondu au dernier scan. La sélection est conservée.", 6000
            )
            return
        changed = any(item.selected != target for item, target in zip(self.model.items, targets))
        for item, target in zip(self.model.items, targets):
            item.selected = target
        if changed:
            self.model.refresh()
            self.selection_changed()
        self.status(
            f"Sélection remplacée : {sum(targets)} mesure(s) ayant répondu au scan, prête(s) à exporter.",
            10000,
        )

    def selection_changed(self):
        self.mark_dirty()
        self.proxy.beginFilterChange()
        self.proxy.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        self.update_counts()

    def update_counts(self):
        items = self.model.items
        self.stats[0].setText(str(len(items)))
        self.stats[1].setText(str(sum(item.selected for item in items)))
        self.stats[2].setText(str(len({item.obj.parent for item in items if item.obj.kind == "column"})))
        self.visible_label.setText(f"{self.proxy.rowCount()} / {len(items)} objets")
        instances = [item for item in items if item.obj.kind == "instance"]
        self.sources_card.setVisible(bool(self.sources or instances))
        self.files_label.setText(
            f"Fichiers MIB chargés ({len(self.sources)})" if self.sources else "Mesures issues d’un scan"
        )
        details = []
        if self.sources:
            details.append("Retirer enlève la MIB et ses mesures de ce projet.")
        if instances:
            details.append(f"{len(instances)} mesure(s) importée(s) depuis un scan SNMP.")
        self.source_label.setText(" ".join(details))
        self.sources_card.setToolTip(" ".join(details))
        self.source_label.setToolTip("\n".join(dict.fromkeys(item.obj.source for item in instances)))
        self.refresh_source_list()
        warning_count = len(self.mib_warnings) + len(self.walk_warnings)
        self.warnings_button.setText(f"Journal d’import ({warning_count})")
        self.warning_label.setText(
            f"{warning_count} avertissement(s) de lecture. Consulter le journal."
            if warning_count
            else "Les objets non lisibles sont signalés en orange."
        )
        self.warning_label.setVisible(bool(warning_count))

    def refresh_source_list(self):
        paths = tuple(self.sources)
        if paths != self._source_signature:
            self._source_signature = paths
            while self.mib_sources_layout.count():
                entry = self.mib_sources_layout.takeAt(0)
                if entry.widget():
                    entry.widget().deleteLater()
            self.remove_mib_buttons = {}
            for index, path in enumerate(paths):
                row = QWidget()
                box = QHBoxLayout(row)
                box.setContentsMargins(0, 0, 0, 0)
                name = self.label(Path(path).name, wrap=True)
                name.setToolTip(path)
                name.setMinimumWidth(0)
                box.addWidget(name, 1)
                button = self.button(
                    "Retirer", lambda checked=False, source=path: self.remove_mib(source), danger=True
                )
                button.setToolTip(tr("Retirer cette MIB et ses mesures du projet"))
                box.addWidget(button)
                self.remove_mib_buttons[path] = button
                self.mib_sources_layout.addWidget(row, index // 2, index % 2)
            self.mib_sources_scroll.setFixedHeight(min(66, ((len(paths) + 1) // 2) * 30))
        self.mib_sources_scroll.setVisible(bool(paths))
        self.symbols_button.setEnabled(bool(paths) and not self.parsing)
        for button in self.remove_mib_buttons.values():
            button.setEnabled(not self.parsing)

    def mark_dirty(self):
        self.dirty = True
        self.setWindowModified(True)

    def clean(self):
        self.dirty = False
        self.editor_dirty = False
        self.setWindowModified(False)
        self.project_label.setText(Path(self.project_path).name if self.project_path else "Projet sans titre")

    def change_language(self, language):
        i18n.LANGUAGE = language
        self.settings.setValue("language", language)
        for widget in self.findChildren(QWidget):
            if hasattr(widget, "retranslate"):
                widget.retranslate()
        self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.model.columnCount() - 1)
        self.results_model.setHorizontalHeaderLabels(
            [tr(s) for s in ["OID", "Type SNMP", "Valeur", "Temps (ms)", "État"]]
        )
        self.editor_tabs.setTabText(0, tr("Mesure"))
        self.editor_tabs.setTabText(1, tr("Avancé"))
        for col, action in self.column_actions.items():
            action.setText(tr(self.model.HEADERS[col]))
        for action, source in self.selection_actions:
            action.setText(tr(source))
        self.model.refresh()
        self.max_rows.setSuffix(" lignes max." if language == "FR" else " rows max.")
        self.status(getattr(self, "status_text", ""))

    def status(self, text, timeout=0):
        self.status_text = text
        self.statusBar().showMessage(tr(text), timeout)

    def error(self, text):
        QMessageBox.warning(self, "MIB Studio", tr(text))

    def launch_job(self, job):
        self.jobs.add(job)
        self.progress.show()
        job.finished.connect(lambda: self.job_finished(job))
        job.start()

    def job_finished(self, job):
        self.jobs.discard(job)
        job.deleteLater()
        if not self.jobs:
            self.progress.hide()
            if self.pending_close:
                self.pending_close = False
                QTimer.singleShot(0, self.close)

    def import_mibs(self):
        if self.parsing or not self.commit_editor():
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Importer des MIB et leurs dépendances",
            "",
            "MIB (*.mib *.MIB *.txt *.my);;Tous les fichiers (*)",
        )
        if paths:
            self.import_paths(paths)

    def import_paths(self, paths):
        if self.parsing:
            return
        self.reparse_library(dict(self.sources), paths)

    def remove_mib(self, path):
        if self.parsing or path not in self.sources:
            return
        if (
            self.current_item is not None
            and self.current_item.obj.kind != "instance"
            and self.current_item.obj.source == Path(path).name
        ):
            self.editor_dirty = False  # Edits to an explicitly removed measurement are discarded.
        elif not self.commit_editor():
            return
        sources = {key: value for key, value in self.sources.items() if key != path}
        self.reparse_library(sources)

    def reparse_library(self, sources, paths=()):
        if self.parsing:
            return
        overrides = dict(self.overrides)
        self.parsing = True
        self.import_button.setEnabled(False)
        self.symbols_button.setEnabled(False)
        self.refresh_source_list()
        self.status("Lecture et résolution des MIB…")

        def parse(job):
            sources.update(read_sources(paths))
            parsed = parse_sources(sources, overrides)
            if not sources:
                parsed.warnings.clear()
            return sources, parsed

        job = Job(parse, self)
        job.result.connect(self.parsed)
        job.error.connect(self.error)
        job.finished.connect(self.parse_finished)
        self.launch_job(job)

    def parse_finished(self):
        self.parsing = False
        self.import_button.setEnabled(True)
        self.refresh_source_list()

    def parsed(self, result):
        if not self.commit_editor():
            return
        sources, parsed = result
        old = {}
        fixed = []
        for item in self.model.items:
            if item.obj.kind == "instance":
                continue
            elif item.obj.kind == "column" and not item.discovery:
                fixed.append(item)
            else:
                old[(item.obj.source, item.obj.name)] = item
        items = []
        for obj in parsed.objects:
            item = old.get((obj.source, obj.name))
            if item:
                if item.oid == item.obj.oid or not item.oid:
                    item.oid = obj.oid
                item.obj = obj
            else:
                item = Item(obj)
            items.append(item)
        by_name = {(obj.source, obj.name): obj for obj in parsed.objects}
        for item in fixed:
            obj = by_name.get((item.obj.source, item.obj.name))
            if obj:
                if item.oid == item.obj.oid or not item.oid:
                    item.oid = obj.oid
                item.obj = obj
                items.append(item)
        # A later MIB import must never discard items built without a MIB.
        items.extend(item for item in self.model.items if item.obj.kind == "instance")
        self.current_item = None
        self.model.reset(items, keep_observations=True)
        self.fill_editor()
        self.sources = sources
        self.mib_warnings = parsed.warnings
        self.mark_dirty()
        self.update_counts()
        self.status(f"{len(items)} objets chargés · {len(parsed.warnings)} avertissement(s)", 15000)

    def resolve_symbol(self):
        if self.parsing or not self.commit_editor():
            return
        text, ok = QInputDialog.getText(
            self,
            "Résoudre un symbole importé",
            "Définir un parent absent, par exemple dcRoot=1.3.6.1.4.1.12612.220\nLes OID déjà résolus sont conservés.",
            text="",
        )
        if not ok:
            return
        name, sep, oid = text.partition("=")
        import re

        if not sep or not re.fullmatch(r"[A-Za-z][\w-]*", name.strip()):
            self.error("Format attendu : nomDuSymbole=1.3.6.1.4.1.1234")
            return
        try:
            self.overrides[name.strip()] = normalize_oid(oid)
        except ValueError as error:
            self.error(str(error))
            return
        self.import_paths([])

    def show_warnings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Journal d’import"))
        dialog.resize(780, 500)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(
            "\n\n".join(self.mib_warnings + self.walk_warnings)
            or "Aucun avertissement de résolution.\n\nCe lecteur couvre les définitions SMI courantes. Vérifier les valeurs sur l’équipement avant mise en production."
        )
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def save_project_dialog(self):
        if not self.commit_editor():
            return False
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le projet (sans identifiants SNMP)",
            self.project_path or "mon-modele.mibstudio.json",
            "Projet MIB Studio (*.mibstudio.json)",
        )
        if not path:
            return False
        try:
            save_project(path, self.model.items, self.config(), self.sources, self.overrides)
        except (OSError, ValueError, TypeError) as error:
            self.error(str(error))
            return False
        self.project_path = path
        self.clean()
        self.status(f"Projet enregistré : {path}", 10000)
        return True

    def may_discard(self):
        if self.parsing:
            self.error("Attendre la fin de la lecture des MIB.")
            return False
        if not self.dirty:
            return True
        choice = QMessageBox.question(
            self,
            "Modifications non enregistrées",
            "Enregistrer le projet avant de continuer ?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if choice == QMessageBox.StandardButton.Cancel:
            return False
        return self.save_project_dialog() if choice == QMessageBox.StandardButton.Save else True

    def open_project(self):
        if not self.may_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Ouvrir un projet MIB Studio", "", "Projet MIB Studio (*.mibstudio.json *.json)"
        )
        if path:
            self.open_project_path(path)

    def open_project_path(self, path):
        try:
            items, config, sources, overrides = load_project(path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.error(f"Projet invalide : {error}")
            return
        self.current_item = None
        self.editor_dirty = False
        self.model.reset(items)
        self.fill_editor()
        self.set_config(config)
        self.sources, self.overrides = sources, overrides
        self.project_path = path
        self.mib_warnings = parse_sources(sources, overrides).warnings if sources else []
        self.walk_warnings = []
        self.clean()
        self.update_counts()
        self.navigate(0)
        self.status(f"Projet ouvert : {path}", 10000)

    def new_project(self):
        if not self.may_discard():
            return
        self.current_item = None
        self.editor_dirty = False
        self.model.reset([])
        self.fill_editor()
        self.sources, self.overrides, self.mib_warnings = {}, {}, []
        self.walk_warnings = []
        self.project_path = ""
        self.set_config(TemplateConfig())
        self.search.clear()
        self.kind_filter.setCurrentIndex(0)
        self.selected_filter.setChecked(False)
        self.responding_filter.setChecked(False)
        self.clean()
        self.update_counts()
        self.navigate(0)

    def closeEvent(self, event):
        if self.pending_close:
            event.ignore()
            return
        if not self.may_discard():
            event.ignore()
            return
        if self.jobs:
            for job in self.jobs:
                job.cancel.set()
            self.pending_close = True
            self.dirty = False
            self.editor_dirty = False
            self.status("Arrêt des requêtes en cours…")
            event.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MIB Studio")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK.replace("CHECK_ICON", (ASSETS / "check.svg").as_posix()))
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        paths = sys.argv[1:]
        if paths[0] == "--walk":
            if len(paths) != 2:
                window.error("Usage : main.py --walk chemin/du/fichier.walk")
            else:
                window.import_walk_path(paths[1])
        elif len(paths) == 1 and paths[0].endswith(".json"):
            window.open_project_path(paths[0])
        else:
            window.import_paths(paths)
    return app.exec()
