DARK = """
* { font-family: 'Segoe UI', 'Inter', 'DejaVu Sans', sans-serif; font-size: 12px; }
QMainWindow, QDialog { background: #0c1220; color: #e4ecf7; }
QWidget { color: #d7e2f0; }
QWidget#sidebar { background: #101a2b; border-right: 1px solid #22314a; }
QFrame#card { background: #131e30; border: 1px solid #27364d; border-radius: 8px; }
QFrame#editor { background: #131e30; border: 1px solid #27364d; border-radius: 8px; }
QLabel { background: transparent; border: none; }
QLabel#brand { color: #f3f7fc; font-size: 18px; font-weight: 700; }
QLabel#eyebrow { color: #70dbc5; font-size: 10px; font-weight: 700; letter-spacing: 1px; }
QLabel#title { color: #f3f7fc; font-size: 20px; font-weight: 700; }
QLabel#subtitle { color: #93a6c2; }
QLabel#stat { color: #f3f7fc; font-size: 20px; font-weight: 700; }
QLabel#section { color: #edf4ff; font-size: 13px; font-weight: 600; }
QPushButton { background: #1c2a40; border: 1px solid #344660; border-radius: 7px; padding: 5px 9px; color: #dde7f4; font-weight: 600; }
QPushButton:hover { background: #293c56; border-color: #5d789e; }
QPushButton:pressed { background: #344c6c; }
QPushButton:disabled { color: #63748b; background: #152034; border-color: #26344a; }
QPushButton#primary { background: #64dbc0; color: #09241e; border-color: #64dbc0; }
QPushButton#primary:hover { background: #8ce9d3; }
QPushButton#primary:disabled { background: #294d49; color: #819995; border-color: #294d49; }
QPushButton#danger { color: #ffaaa9; border-color: #71444e; }
QPushButton#nav { text-align: left; background: transparent; border: none; color: #95a9c5; padding: 9px 8px; }
QPushButton#nav:checked { background: #1d393d; color: #7ce5cf; border-left: 3px solid #64dbc0; border-radius: 5px; }
QPushButton#nav:hover { background: #1b2b42; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background: #0d1728; color: #e3edfa; border: 1px solid #34445e; border-radius: 6px; padding: 4px; selection-background-color: #286d70; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: #64dbc0; }
QLineEdit:disabled, QComboBox:disabled { color: #718198; border-color: #253248; }
QComboBox::drop-down { border: none; width: 23px; }
QComboBox QAbstractItemView { background: #18253b; color: #e3edfa; selection-background-color: #286d70; }
QTableView { background: #101a2b; alternate-background-color: #142034; color: #ccdaee; border: 1px solid #27364d; border-radius: 8px; gridline-color: #233149; selection-background-color: #244b57; selection-color: #ecfff9; }
QTableView::item { padding: 3px; border-bottom: 1px solid #1d2b40; }
QTableView::item:selected { background: #244b57; }
QHeaderView::section { background: #1b293e; color: #9eb4cf; padding: 5px 6px; border: none; border-bottom: 1px solid #34445e; font-weight: 600; }
QTableCornerButton::section { background: #1b293e; border: none; }
QCheckBox { spacing: 8px; padding: 2px 0; }
QCheckBox::indicator, QTableView::indicator { width: 14px; height: 14px; border: 1px solid #68809d; border-radius: 4px; background: #101a2b; }
QCheckBox::indicator:checked, QTableView::indicator:checked { background: #64dbc0; border-color: #64dbc0; image: url(CHECK_ICON); }
QProgressBar { background: #18263a; border: none; border-radius: 3px; max-height: 5px; }
QProgressBar::chunk { background: #64dbc0; border-radius: 3px; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: #101a2b; width: 9px; margin: 0; }
QScrollBar:horizontal { background: #101a2b; height: 9px; margin: 0; }
QScrollBar::handle { background: #3a4d68; border-radius: 4px; min-height: 25px; min-width: 25px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QSplitter::handle { background: transparent; width: 12px; height: 12px; }
QToolTip { background: #23344c; color: #f2f7ff; border: 1px solid #527393; padding: 7px; }
QStatusBar { background: #101a2b; color: #94a9c5; border-top: 1px solid #24344e; }
QStatusBar::item { border: none; }
QMenuBar, QMenu { background: #142034; color: #d7e2f0; }
QMenu::item:selected { background: #286d70; }
"""

DARK += """
QTabWidget::pane { border: 1px solid #27364d; border-radius: 5px; }
QTabBar::tab { background: #18263b; color: #a4b7cf; padding: 5px 12px; border: 1px solid #27364d; }
QTabBar::tab:selected { background: #25434a; color: #7ce5cf; }
"""
