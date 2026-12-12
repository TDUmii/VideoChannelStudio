"""Native Windows workspace for local video preparation."""
import json
import math
from pathlib import Path
from string import Formatter

from PySide6.QtCore import Qt, QUrl, QSize, QItemSelectionModel
from PySide6.QtGui import QAction, QFont, QKeySequence, QColor, QPixmap
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout,
    QLabel, QPushButton, QListWidget, QStackedWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QSplitter, QFrame,
    QFileDialog, QComboBox, QCheckBox, QLineEdit, QDoubleSpinBox, QSpinBox,
    QGroupBox, QScrollArea, QPlainTextEdit, QTreeWidget, QTreeWidgetItem,
    QProgressBar, QDialog, QDialogButtonBox, QSlider, QSizePolicy,
    QTabWidget, QMessageBox, QMenu, QWidgetAction, QLayout,
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from icons import icon, app_icon
from review_ui import PlanDialog, ReviewDialog, goal_control
from review_flow import GOALS, FILTERS


STYLE = """
QMainWindow, QWidget { background: #f3f5f8; color: #213344; font-family: 'Segoe UI'; font-size: 13px; }
QWidget#sidebar { background: #172a3b; }
QLabel#brand { color: #f4f8fc; font-size: 21px; font-weight: 650; background: transparent; }
QLabel#sidebarHint { color: #b7c9da; font-size: 12px; background: transparent; }
QListWidget#navList { background: transparent; border: none; color: #d5e0ea; outline: none; font-size: 14px; }
QListWidget#navList::item { padding: 13px 14px; margin: 3px 0; border-radius: 6px; }
QListWidget#navList::item:hover { background: #243f55; }
QListWidget#navList::item:selected { background: #326486; color: white; }
QLabel#pageTitle { font-size: 26px; font-weight: 650; color: #172d41; }
QLabel#pageDescription { color: #536b7e; font-size: 13px; }
QLabel#subheading { font-size: 15px; font-weight: 650; }
QLabel#muted { color: #536b7e; }
QLabel#notice { border: 1px solid #cad7e3; background: #e9f0f6; color: #204561; border-radius: 5px; padding: 8px 12px; }
QLabel#previewEmpty { background: #12202c; color: #b6c7d6; border-radius: 5px; padding: 20px; }
QPushButton { background: white; border: 1px solid #c0ccd8; padding: 8px 13px; border-radius: 5px; color: #213344; min-height: 17px; }
QPushButton:hover { background: #eaf1f8; border-color: #8da8bc; }
QPushButton:pressed { background: #d7e7f3; }
QPushButton:disabled { background: #edf0f4; border-color: #d5dde4; color: #7d8e9b; }
QPushButton[primary='true'] { background: #215d87; color: white; border-color: #215d87; font-weight: 600; }
QPushButton[primary='true']:hover { background: #184d73; }
QPushButton[primary='true']:disabled { background: #91adc1; border-color: #91adc1; color: #f3f7fa; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid #4083b0; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background: white; border: 1px solid #c7d2dd; border-radius: 4px; padding: 7px; selection-background-color: #c8e2f5; selection-color: #163c59; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox::down-arrow { image: url("@ASSETS@/down.png"); width: 12px; height: 8px; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 22px; background: #edf2f7; border-left: 1px solid #c7d2dd; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 22px; background: #edf2f7; border-left: 1px solid #c7d2dd; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url("@ASSETS@/up.png"); width: 10px; height: 7px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url("@ASSETS@/down.png"); width: 10px; height: 7px; }
QComboBox QAbstractItemView { background: white; selection-background-color: #d4e7f5; color: #213344; }
QTableWidget, QTreeWidget { background: white; alternate-background-color: #f7f9fc; border: 1px solid #d3dce5; gridline-color: #e6ebf0; selection-background-color: #d4e7f5; selection-color: #173d59; }
QTableWidget::item, QTreeWidget::item { padding: 5px 7px; }
QHeaderView::section { background: #e9eef4; color: #334d62; border: 0; border-bottom: 1px solid #ced9e2; padding: 9px 8px; font-weight: 600; }
QTableCornerButton::section { background: #e9eef4; border: 0; }
QGroupBox { background: #f9fbfd; border: 1px solid #d3dce5; border-radius: 6px; margin-top: 13px; padding: 14px 12px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 11px; padding: 0 4px; }
QGroupBox QWidget { background: transparent; }
QGroupBox QLineEdit, QGroupBox QComboBox, QGroupBox QDoubleSpinBox, QGroupBox QSpinBox, QGroupBox QPlainTextEdit { background: white; }
QCheckBox { spacing: 7px; padding: 3px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #8599ab; border-radius: 3px; background: white; }
QCheckBox::indicator:checked { background: #215d87; border-color: #215d87; image: url("@ASSETS@/check.png"); }
QCheckBox::indicator:disabled { background: #e6ebf0; border-color: #bcc8d2; }
QProgressBar { background: #e5ebf1; border: none; border-radius: 4px; color: #203c51; text-align: center; min-height: 18px; }
QProgressBar::chunk { background: #6ea6c9; border-radius: 4px; }
QTabWidget::pane { border: 1px solid #d2dce5; background: white; }
QTabBar::tab { background: #e6ecf2; padding: 9px 15px; border: 1px solid #d2dce5; }
QTabBar::tab:selected { background: white; color: #194e75; }
QScrollArea { border: none; }
QStatusBar { background: #e8edf3; color: #4e6579; font-size: 12px; }
QSplitter::handle { background: #e4eaf0; }
QToolTip { background: #18374f; color: white; border: none; padding: 5px; }
"""

VIDEO_FILTER = 'Video (*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.ts);;Tất cả tệp (*)'
KINDS = {'import': 'Nhập thư viện', 'analysis': 'Phân tích', 'clean': 'Làm sạch', 'render': 'Dựng phiên bản', 'comparison': 'Đối chiếu', 'transcription': 'Chép lời', 'transcribe': 'Chép lời', 'voice': 'Tạo giọng AI', 'auto_preview': 'Tự động dựng xem trước', 'auto_export': 'Xuất bản đã duyệt'}
STATUSES = {'queued': 'Đang chờ', 'running': 'Đang chạy', 'completed': 'Hoàn tất', 'failed': 'Lỗi', 'cancelled': 'Đã hủy', 'exported': 'Đã xuất', 'checked': 'Đã kiểm tra', 'posted': 'Đã đăng', 'restricted': 'Bị hạn chế'}


def duration_text(value):
    try:
        value = max(0, float(value or 0))
        return f'{int(value // 60):02d}:{value % 60:05.2f}'
    except (ValueError, TypeError):
        return '-'


def size_text(value):
    try:
        return f'{float(value) / 1024 / 1024:,.2f} MB'
    except (TypeError, ValueError):
        return '-'


def button(text, callback=None, primary=False, name=None):
    w = QPushButton(text)
    if primary:
        w.setProperty('primary', True)
    if callback:
        w.clicked.connect(callback)
    if name:
        w.setObjectName(name)
    mapping=[('Chỉnh sửa','edit'),('Sửa video','edit'),('Thêm video','add'),('Thêm thư mục','folder'),('Phân tích','search'),('Đối chiếu','compare'),('Làm sạch','clean'),('Xuất','export'),('Chọn','folder'),('Phát','play'),('Nghe','play'),('Tạo giọng','voice'),('Chép lời','text'),('Lưu','save'),('Thử lại','retry'),('Hủy','close'),('Cài đặt','settings'),('Mở','folder')]
    match=next((key for prefix,key in mapping if text.startswith(prefix)),None)
    if match:
        w.setIcon(icon(match,'#ffffff' if primary else '#215d87'))
        w.setIconSize(QSize(18,18))
    return w


def label(text, name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def table(headers, name=None, editable=False):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.setAlternatingRowColors(True)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setSelectionMode(QAbstractItemView.ExtendedSelection)
    if not editable:
        w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.verticalHeader().setVisible(False)
    w.verticalHeader().setDefaultSectionSize(38)
    w.horizontalHeader().setStretchLastSection(True)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    if name:
        w.setObjectName(name)
    return w


class MainWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.library = []
        self.channels = []
        self.jobs = {}
        self.history = []
        self.settings = {}
        self.analysis_result = None
        self.comparison_result = None
        self.speech_status = {}
        self.drafts = []
        self._auto_edits = {}
        self.product_defaults = {}
        self._auto_reviews = {}
        self._auto_current_id = None
        self._auto_loaded_token = None
        self._active_rework_dialog = None
        self.setWindowIcon(app_icon())
        self.setWindowTitle('VideoChannel Studio 1.0')
        self.resize(1280, 840)
        self.setMinimumSize(1050, 700)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE.replace('@ASSETS@', (Path(__file__).resolve().parent / 'assets').as_posix()))
        root = QWidget()
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(207)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(17, 25, 17, 18)
        side.addWidget(label('VideoChannel\nStudio', 'brand'))
        side.addSpacing(8)
        side.addWidget(label('Bàn làm việc video cục bộ', 'sidebarHint', True))
        side.addSpacing(25)
        self.nav = QListWidget()
        self.nav.setObjectName('navList')
        self.nav.addItems(['Thư viện', 'Phân tích', 'Đối chiếu', 'Dựng phiên bản', 'Hàng đợi', 'Lịch sử & kênh', 'Dựng tự động'])
        for row,name in enumerate(['library','search','compare','edit','queue','history','video']):
            self.nav.item(row).setIcon(icon(name,'#d5e0ea'))
        self.nav.setIconSize(QSize(21,21))
        self.nav.currentRowChanged.connect(self._navigate)
        side.addWidget(self.nav)
        side.addWidget(label('Tệp gốc được giữ nguyên.\nKết quả xử lý lưu riêng.', 'sidebarHint', True))
        side.addSpacing(12)
        settings_button = button('Cài đặt', self._settings_dialog)
        side.addWidget(settings_button)
        shell.addWidget(sidebar)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(26, 24, 26, 14)
        layout.setSpacing(13)
        self.notice = label('', 'notice', True)
        self.notice.hide()
        layout.addWidget(self.notice)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        shell.addWidget(body, 1)
        self._library_page()
        self._analysis_page()
        self._compare_page()
        self._render_page()
        self._queue_page()
        self._history_page()
        self._auto_page()
        self.tool_label = label('Đang kiểm tra công cụ...')
        self.statusBar().addPermanentWidget(self.tool_label)
        self.statusBar().showMessage('Sẵn sàng')
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.65)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self._position_changed)
        self.player.durationChanged.connect(lambda value: self.seek.setRange(0, int(value)))
        self.player.playbackStateChanged.connect(lambda state: self.play_button.setText('Tạm dừng' if state == QMediaPlayer.PlayingState else 'Phát'))
        self.player.errorOccurred.connect(lambda *_: self._preview_error())
        controller.library_changed.connect(self._library_changed)
        controller.channels_changed.connect(self._channels_changed)
        controller.job_changed.connect(self._job_changed)
        controller.history_changed.connect(self._history_changed)
        controller.analysis_ready.connect(self._analysis_ready)
        controller.comparison_ready.connect(self._comparison_ready)
        controller.notice.connect(self._show_notice)
        controller.settings_changed.connect(self._settings_changed)
        if hasattr(controller,'transcription_ready'):
            controller.transcription_ready.connect(self._transcription_ready)
        if hasattr(controller,'voice_ready'):
            controller.voice_ready.connect(self._voice_ready)
        if hasattr(getattr(controller,'translation_ready',None),'connect'):
            controller.translation_ready.connect(self._translation_ready)
        if hasattr(getattr(controller, 'drafts_changed', None), 'connect'):
            controller.drafts_changed.connect(self._drafts_changed)
        state = controller.get_state()
        self.speech_status = state.get('speech_status',{})
        self.setWindowTitle('VideoChannel Studio ' + str(state.get('version') or '1.1'))
        self._settings_changed(state.get('settings', {}))
        self._channels_changed(state.get('channels', []))
        self._library_changed(state.get('library', []))
        self._channel_recipe_changed()
        self._history_changed(state.get('history', []))
        self._drafts_changed(state.get('drafts', []))
        for job in state.get('jobs', []):
            self._job_changed(job)
        status = state.get('tool_status', {})
        tools_ok = all(bool(status.get(k, {}).get('available')) for k in ('ffmpeg', 'ffprobe'))
        self.tool_label.setText('FFmpeg sẵn sàng • PH dùng văn bản online' if tools_ok else 'Chưa tìm thấy FFmpeg / FFprobe')
        self.nav.setCurrentRow(0)
        add_action = QAction('Thêm video', self)
        add_action.setShortcut(QKeySequence.Open)
        add_action.triggered.connect(self._add_files)
        self.addAction(add_action)

    def _page(self, title, description):
        page = QWidget()
        lo = QVBoxLayout(page)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.setSpacing(12)
        lo.addWidget(label(title, 'pageTitle'))
        lo.addWidget(label(description, 'pageDescription', True))
        self.pages.addWidget(page)
        return page, lo

    def _navigate(self, row):
        if row >= 0:
            self.pages.setCurrentIndex(row)
        if row != 0 and hasattr(self, 'player'):
            self.player.pause()
        if row != 6 and hasattr(self, 'auto_player'):
            self.auto_player.pause()

    def _library_page(self):
        _, lo = self._page('Thư viện video', 'Thêm tệp hoặc thả video vào cửa sổ. Chọn một hoặc nhiều video để kiểm tra, làm sạch và dựng bản xuất.')
        toolbar = QHBoxLayout()
        toolbar.addWidget(button('Thêm video', self._add_files, False, 'addFilesButton'))
        toolbar.addWidget(button('Thêm thư mục', self._add_folder))
        toolbar.addWidget(button('Bỏ khỏi thư viện', self._remove_files))
        self.product_settings_button = button('Sản phẩm', lambda: self._product_plan(False), name='productSettings')
        self.product_settings_button.setIcon(icon('edit'))
        self.product_settings_button.setToolTip('Nhập tên và ghi chú cho lượt dựng tiếp theo. Khi để trống, app đọc JSON riêng từng video.')
        toolbar.addWidget(self.product_settings_button)
        toolbar.addStretch()
        self.library_count = label('Chưa có video', 'muted')
        toolbar.addWidget(self.library_count)
        lo.addLayout(toolbar)
        market_row = QHBoxLayout()
        market_row.addWidget(label('Thị trường'))
        self.library_market = self._market_control('library')
        market_row.addWidget(self.library_market)
        market_row.addWidget(label('Độ dài'))
        self.library_duration_policy = self._duration_control('library')
        market_row.addWidget(self.library_duration_policy, 1)
        self.library_online_note = label('Google nhận văn bản để dịch/tạo giọng; video xử lý trên máy.', 'muted', True)
        lo.addLayout(market_row)
        lo.addWidget(self.library_online_note)
        recognition = QHBoxLayout()
        recognition.addWidget(label('Nhận lời tự động'))
        self.library_asr_profile, self.library_preprocess, self.library_language = self._recognition_controls('library')
        recognition.addWidget(self.library_asr_profile)
        recognition.addWidget(self.library_preprocess)
        recognition.addWidget(self.library_language)
        self.library_goal = goal_control()
        self.library_goal.setObjectName('libraryGoal')
        recognition.addWidget(self.library_goal, 1)
        lo.addLayout(recognition)
        split = QSplitter(Qt.Horizontal)
        self.library_table = table(['Video', 'Thời lượng', 'Kích thước', 'FPS', 'Dung lượng'], 'libraryTable')
        self.library_table.setColumnWidth(0, 260)
        self.library_table.setColumnWidth(1, 95)
        self.library_table.setColumnWidth(2, 100)
        self.library_table.setColumnWidth(3, 65)
        self.library_table.itemSelectionChanged.connect(self._selection_changed)
        self.library_table.itemDoubleClicked.connect(lambda *_: self._play_pause())
        split.addWidget(self.library_table)
        preview = QWidget()
        pv = QVBoxLayout(preview)
        pv.setContentsMargins(12, 0, 0, 0)
        pv.setSpacing(10)
        self.preview_title = label('Xem trước', 'subheading')
        pv.addWidget(self.preview_title)
        self.preview_stack = QStackedWidget()
        self.preview_empty = label('Chọn một video trong thư viện\nđể xem trước và đọc thông số.', 'previewEmpty', True)
        self.preview_empty.setAlignment(Qt.AlignCenter)
        self.preview_stack.addWidget(self.preview_empty)
        self.video_widget = QVideoWidget()
        self.video_widget.setAspectRatioMode(Qt.KeepAspectRatio)
        self.preview_stack.addWidget(self.video_widget)
        self.preview_stack.setMinimumHeight(230)
        pv.addWidget(self.preview_stack, 1)
        transport = QHBoxLayout()
        self.play_button = button('Phát', self._play_pause)
        self.play_button.setEnabled(False)
        transport.addWidget(self.play_button)
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(lambda n: self.player.setPosition(n))
        transport.addWidget(self.seek, 1)
        self.play_time = label('00:00', 'muted')
        transport.addWidget(self.play_time)
        pv.addLayout(transport)
        self.preview_info = label('Không có video được chọn.', 'muted', True)
        self.preview_info.setTextFormat(Qt.PlainText)
        self.preview_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.preview_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        pv.addWidget(self.preview_info)
        pv.addWidget(button('Mở bằng trình phát trên máy', self._open_selected_video))
        split.addWidget(preview)
        split.setSizes([620, 330])
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lo.addWidget(split, 1)
        actions = QHBoxLayout()
        self.auto_prepare_button = button('Tự động dựng', self._prepare_auto, True, 'autoPrepareButton')
        self.auto_prepare_button.setIcon(icon('video', '#ffffff'))
        self.auto_prepare_button.setToolTip('Tạo bố cục, giọng đọc và âm thanh riêng cho từng video; xem lại trước khi xuất.')
        actions.addWidget(self.auto_prepare_button)
        self.pair_button = button('Dựng 2 kênh', lambda: self._product_plan(True), name='pairPrepare')
        self.pair_button.setIcon(icon('compare'))
        actions.addWidget(self.pair_button)
        self.rework_button = button('Chỉnh sửa video', self._rework_downloads, False, 'reworkButton')
        self.rework_button.setAccessibleName('Chỉnh sửa và xuất video đã tải về')
        actions.addWidget(self.rework_button)
        self.analyze_button = button('Phân tích video đã chọn', self._analyze_selected, False, 'analyzeButton')
        self.batch_export_button = button('Xuất theo hồ sơ kênh', self._batch_export, False, 'batchExportButton')
        self.batch_export_button.setAccessibleName('Xuất các video đã chọn theo hồ sơ kênh')
        more = button('Công cụ khác')
        more.setIcon(icon('more'))
        more.setObjectName('libraryToolsButton')
        menu=QMenu(more)
        toolbox=QWidget()
        tools=QVBoxLayout(toolbox)
        tools.setContentsMargins(12,12,12,12)
        tools.addWidget(self.analyze_button)
        tools.addWidget(button('Đưa vào bản dựng', self._add_selected_segments))
        tools.addWidget(self.batch_export_button)
        more.setMenu(menu)
        actions.addWidget(more)
        actions.addStretch()
        lo.addLayout(actions)
        group = QGroupBox('Làm sạch thông tin tệp')
        clean = QHBoxLayout(group)
        self.remove_sei = QCheckBox('Bỏ SEI nhãn encoder khi an toàn')
        self.remove_sei.setChecked(True)
        self.remove_sei.setToolTip('Bộ xử lý sẽ giữ lại SEI quan trọng nếu phát hiện HDR, phụ đề hoặc dữ liệu khác cần bảo toàn.')
        self.verify_clean = QCheckBox('Xác minh hình / tiếng sau xử lý')
        self.verify_clean.setChecked(True)
        clean.addWidget(self.remove_sei)
        clean.addWidget(self.verify_clean)
        clean.addStretch()
        self.clean_button = button('Làm sạch bản sao', self._clean_selected, True, 'cleanButton')
        clean.addWidget(self.clean_button)
        tools.addWidget(group)
        tool_action=QWidgetAction(menu)
        tool_action.setDefaultWidget(toolbox)
        menu.addAction(tool_action)

    def _auto_page(self):
        _, lo = self._page('Tự động & xem trước', 'Dựng, kiểm tra lời và xuất nhiều video. Mỗi nguồn được xử lý riêng.')
        lo.setSpacing(8)
        production = QHBoxLayout()
        self.auto_search = QLineEdit()
        self.auto_search.setObjectName('autoSearch')
        self.auto_search.setPlaceholderText('Tìm video, sản phẩm, kênh hoặc lời…')
        self.auto_search.setClearButtonEnabled(True)
        self.auto_search.textChanged.connect(self._apply_auto_filters)
        production.addWidget(self.auto_search, 1)
        self.auto_status_filter = QComboBox()
        self.auto_status_filter.setObjectName('autoStatusFilter')
        for text, value in [('Tất cả trạng thái', 'all'), ('Cần kiểm tra lời', 'review'), ('Sẵn sàng chưa xuất', 'ready'), ('Đang chờ / xử lý', 'active'), ('Lỗi / đã hủy', 'failed'), ('Đã xuất', 'exported'), ('Giữ tiếng nguồn', 'original')]:
            self.auto_status_filter.addItem(text, value)
        for key, name in FILTERS.items():
            self.auto_status_filter.addItem(name, key)
        self.auto_status_filter.addItem('Đã duyệt, chưa xuất', 'approved')
        self.auto_status_filter.currentIndexChanged.connect(self._apply_auto_filters)
        production.addWidget(self.auto_status_filter)
        self.auto_settings_button = button('Nhận lời: Chính xác hơn', name='autoRecognitionSettings')
        self.auto_settings_button.setIcon(icon('settings'))
        settings_menu = QMenu(self.auto_settings_button)
        settings_body = QWidget()
        settings_form = QFormLayout(settings_body)
        settings_form.setContentsMargins(12, 12, 12, 12)
        self.auto_asr_profile, self.auto_preprocess, self.auto_language = self._recognition_controls('auto')
        self.auto_market = self._market_control('auto')
        self.auto_duration_policy = self._duration_control('auto')
        settings_form.addRow('Thị trường', self.auto_market)
        settings_form.addRow('Độ dài video', self.auto_duration_policy)
        settings_form.addRow('Mô hình', self.auto_asr_profile)
        settings_form.addRow(self.auto_preprocess)
        settings_form.addRow('Ngôn ngữ nguồn', self.auto_language)
        self.auto_online_note = label('Google nhận văn bản để dịch/tạo giọng; video xử lý trên máy.', 'muted', True)
        settings_form.addRow(self.auto_online_note)
        settings_form.addRow(label('Áp dụng khi dựng mới hoặc Dựng lại theo thiết lập. Lời đã sửa của từng video được giữ lại.', 'muted', True))
        settings_action = QWidgetAction(settings_menu)
        settings_action.setDefaultWidget(settings_body)
        settings_menu.addAction(settings_action)
        self.auto_settings_button.setMenu(settings_menu)
        production.addWidget(self.auto_settings_button)
        for source, target in [(self.library_asr_profile, self.auto_asr_profile), (self.library_language, self.auto_language), (self.library_duration_policy, self.auto_duration_policy)]:
            source.currentIndexChanged.connect(lambda _, source=source, target=target: target.setCurrentIndex(target.findData(source.currentData())))
            target.currentIndexChanged.connect(lambda _, source=source, target=target: source.setCurrentIndex(source.findData(target.currentData())))
        self.library_preprocess.toggled.connect(self.auto_preprocess.setChecked)
        self.auto_preprocess.toggled.connect(self.library_preprocess.setChecked)
        self.auto_asr_profile.currentIndexChanged.connect(self._asr_settings_changed)
        self.auto_preprocess.toggled.connect(self._asr_settings_changed)
        self.auto_language.currentIndexChanged.connect(self._asr_settings_changed)
        self.auto_duration_policy.currentIndexChanged.connect(self._asr_settings_changed)
        self.library_market.currentIndexChanged.connect(lambda: self._market_changed(self.library_market, self.auto_market))
        self.auto_market.currentIndexChanged.connect(lambda: self._market_changed(self.auto_market, self.library_market))
        self.auto_bulk_button = button('Tác vụ hàng loạt', name='autoBulkTools')
        self.auto_bulk_button.setIcon(icon('more'))
        bulk_menu = QMenu(self.auto_bulk_button)
        bulk_body = QWidget()
        bulk_lo = QVBoxLayout(bulk_body)
        bulk_lo.setContentsMargins(10, 10, 10, 10)
        self.auto_select_unexported_button = button('Chọn bản chưa xuất đang hiện', self._auto_select_unexported, name='autoSelectUnexported')
        self.auto_reprocess_button = button('Dựng lại theo thiết lập', self._reprocess_auto, name='autoReprocessButton')
        self.auto_reprocess_button.setIcon(icon('retry'))
        self.auto_reprocess_button.setToolTip('Dùng thiết lập nhận lời hiện tại. Giữ kịch bản đã sửa riêng của từng video.')
        self.auto_retry_button = button('Thử lại bản lỗi', self._retry_auto, name='autoRetryButton')
        self.auto_cancel_button = button('Dừng các bản chờ / đang chạy', self._cancel_auto, name='autoCancelButton')
        self.auto_cancel_button.setIcon(icon('close'))
        self.auto_discard_button = button('Bỏ khỏi danh sách', self._discard_auto, name='autoDiscardButton')
        self.auto_discard_button.setIcon(icon('close'))
        self.auto_discard_button.setToolTip('Bỏ các dòng đã chọn khỏi danh sách. Tệp nguồn và tệp xem trước vẫn được giữ trên máy.')
        for control in [self.auto_select_unexported_button, self.auto_reprocess_button, self.auto_retry_button, self.auto_cancel_button, self.auto_discard_button]:
            bulk_lo.addWidget(control)
        bulk_lo.addWidget(label('Dùng dòng đã chọn; nếu chưa chọn thì dùng các bản phù hợp đang hiện. Không tác động bản bị ẩn bởi bộ lọc.', 'muted', True))
        bulk_action = QWidgetAction(bulk_menu)
        bulk_action.setDefaultWidget(bulk_body)
        bulk_menu.addAction(bulk_action)
        self.auto_bulk_button.setMenu(bulk_menu)
        production.addWidget(self.auto_bulk_button)
        lo.addLayout(production)
        self.auto_summary = label('Chưa có bản dựng tự động. Tệp nguồn được giữ nguyên.', 'muted', True)
        lo.addWidget(self.auto_summary)
        split = QSplitter(Qt.Vertical)
        self.auto_table = table(['Video / Kênh', 'Trạng thái', 'Âm thanh', 'Nội dung', 'Cần chú ý'], 'autoDraftTable')
        self.auto_table.setColumnWidth(0, 195)
        self.auto_table.setColumnWidth(1, 120)
        self.auto_table.setColumnWidth(2, 120)
        self.auto_table.setColumnWidth(3, 118)
        self.auto_table.currentCellChanged.connect(lambda *_: self._select_auto_draft())
        self.auto_table.itemSelectionChanged.connect(self._auto_action_state)
        self.auto_table.itemDoubleClicked.connect(lambda *_: self._review_product())
        self.auto_table.setMinimumHeight(95)
        split.addWidget(self.auto_table)
        detail = QSplitter(Qt.Horizontal)
        preview = QWidget()
        pv = QVBoxLayout(preview)
        pv.setContentsMargins(0, 0, 8, 0)
        self.auto_preview_title = label('Bản xem trước', 'subheading')
        pv.addWidget(self.auto_preview_title)
        self.auto_preview_stack = QStackedWidget()
        self.auto_preview_empty = label('Chọn một bản dựng hoàn tất\nđể xem hình và nghe âm thanh.', 'previewEmpty', True)
        self.auto_preview_empty.setAlignment(Qt.AlignCenter)
        self.auto_preview_stack.addWidget(self.auto_preview_empty)
        self.auto_video_widget = QVideoWidget()
        self.auto_video_widget.setAspectRatioMode(Qt.KeepAspectRatio)
        self.auto_preview_stack.addWidget(self.auto_video_widget)
        self.auto_poster = label('', 'previewEmpty')
        self.auto_poster.setAlignment(Qt.AlignCenter)
        self.auto_preview_stack.addWidget(self.auto_poster)
        self._auto_last_frame = None
        self.auto_preview_stack.setMinimumSize(210, 150)
        pv.addWidget(self.auto_preview_stack, 1)
        transport = QHBoxLayout()
        self.auto_play_button = button('Phát', self._auto_play_pause, name='autoPlayButton')
        transport.addWidget(self.auto_play_button)
        self.auto_seek = QSlider(Qt.Horizontal)
        self.auto_seek.setObjectName('autoSeek')
        self.auto_seek.setRange(0, 0)
        transport.addWidget(self.auto_seek, 1)
        self.auto_time = label('00:00', 'muted')
        transport.addWidget(self.auto_time)
        pv.addLayout(transport)
        alternate = QHBoxLayout()
        self.auto_original_button = button('Xem nguồn', lambda: self._auto_preview_source(True), name='autoOriginalButton')
        self.auto_result_button = button('Xem bản dựng', lambda: self._auto_preview_source(False), name='autoResultButton')
        alternate.addWidget(self.auto_original_button)
        alternate.addWidget(self.auto_result_button)
        self.auto_enlarge_button = button('Mở trình phát', self._auto_open_large, name='autoOpenLargeButton')
        self.auto_enlarge_button.setToolTip('Mở video đang xem bằng trình phát trên máy để phóng to và kiểm tra chi tiết.')
        alternate.addWidget(self.auto_enlarge_button)
        pv.addLayout(alternate)
        detail.addWidget(preview)
        script_area = QWidget()
        sc = QVBoxLayout(script_area)
        sc.setContentsMargins(8, 0, 0, 0)
        sc.setSizeConstraint(QLayout.SetMinimumSize)
        review_nav = QHBoxLayout()
        self.auto_script_title = label('Lời đọc của video', 'subheading')
        review_nav.addWidget(self.auto_script_title, 1)
        self.auto_previous_button = button('Trước', lambda: self._auto_move_review(-1), name='autoPreviousButton')
        self.auto_previous_button.setIcon(icon('back'))
        self.auto_next_button = button('Tiếp', lambda: self._auto_move_review(1), name='autoNextButton')
        self.auto_next_button.setIcon(icon('next'))
        review_nav.addWidget(self.auto_previous_button)
        review_nav.addWidget(self.auto_next_button)
        sc.addLayout(review_nav)
        self.auto_warning = label('Kết quả nhận lời có thể sai. Xem hình, nghe âm thanh và kiểm tra nội dung trước khi xuất.', 'muted', True)
        self.auto_warning.setTextFormat(Qt.PlainText)
        self.auto_product_button = button('Kiểm tra sản phẩm và cảnh', self._review_product, name='autoReviewProduct')
        self.auto_product_button.setIcon(icon('search'))
        self.auto_product_button.setToolTip('Xem bảng ảnh, đối chiếu sản phẩm, sửa kịch bản, giữ một đoạn và kiểm tra lịch sử.')
        sc.addWidget(self.auto_product_button)
        sc.addWidget(self.auto_warning)
        asr_row = QHBoxLayout()
        self.auto_asr_info = label('', 'muted', True)
        self.auto_asr_info.setObjectName('autoRecognitionInfo')
        asr_row.addWidget(self.auto_asr_info, 1)
        self.auto_processed_button = button('Nghe tiếng đã xử lý', self._auto_listen_processed, name='autoProcessedAudio')
        self.auto_processed_button.setIcon(icon('play'))
        asr_row.addWidget(self.auto_processed_button)
        sc.addLayout(asr_row)
        self.auto_source_toggle = QCheckBox('Xem bản chép nguồn để đối chiếu bản dịch')
        self.auto_source_toggle.setObjectName('autoSourceTranscriptToggle')
        sc.addWidget(self.auto_source_toggle)
        self.auto_source_transcript = QPlainTextEdit()
        self.auto_source_transcript.setObjectName('autoSourceTranscript')
        self.auto_source_transcript.setReadOnly(True)
        self.auto_source_transcript.setMinimumHeight(64)
        self.auto_source_transcript.setMaximumHeight(82)
        self.auto_source_transcript.setPlaceholderText('Bản chép từ nguồn, chưa phải bản dịch.')
        self.auto_source_transcript.hide()
        self.auto_source_toggle.toggled.connect(self.auto_source_transcript.setVisible)
        sc.addWidget(self.auto_source_transcript)
        self.auto_transcript = QPlainTextEdit()
        self.auto_transcript.setObjectName('autoTranscript')
        self.auto_transcript.setPlaceholderText('Bản nhận lời của riêng video này. Có thể sửa rồi tạo lại bản xem trước.')
        self.auto_transcript.setMinimumHeight(70)
        self.auto_transcript.textChanged.connect(self._auto_text_changed)
        sc.addWidget(self.auto_transcript, 1)
        self.auto_regenerate_button = button('Tạo lại bản xem trước', self._regenerate_auto, name='autoRegenerateButton')
        self.auto_regenerate_button.setIcon(icon('retry'))
        sc.addWidget(self.auto_regenerate_button)
        self.auto_review = QCheckBox('Đã kiểm tra lời đọc và nội dung')
        self.auto_review.setToolTip('Đã đối chiếu sản phẩm và phân loại với cảnh quay, lời đọc và quyền dùng âm thanh.')
        self.auto_review.setObjectName('autoReviewed')
        self.auto_review.toggled.connect(self._auto_review_changed)
        self.auto_edit_note = label('', 'muted', True)
        sc.addWidget(self.auto_edit_note)
        self.auto_script_scroll = QScrollArea()
        self.auto_script_scroll.setObjectName('autoScriptScroll')
        self.auto_script_scroll.setWidgetResizable(True)
        self.auto_script_scroll.setFrameShape(QFrame.NoFrame)
        self.auto_script_scroll.setWidget(script_area)
        review_pane = QWidget()
        review_layout = QVBoxLayout(review_pane)
        review_layout.setContentsMargins(0,0,0,0)
        review_layout.setSpacing(4)
        review_layout.addWidget(self.auto_script_scroll, 1)
        review_layout.addWidget(self.auto_review)
        detail.addWidget(review_pane)
        detail.setSizes([400, 420])
        detail.setStretchFactor(0, 1)
        detail.setStretchFactor(1, 1)
        split.addWidget(detail)
        split.setSizes([160, 390])
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 2)
        lo.addWidget(split, 1)
        footer = QHBoxLayout()
        footer.addWidget(label('Kênh mặc định'))
        self.auto_channel = QComboBox()
        self.auto_channel.setObjectName('autoChannel')
        self.auto_channel.setMinimumWidth(120)
        self.auto_channel.currentIndexChanged.connect(self._auto_action_state)
        footer.addWidget(self.auto_channel)
        footer.addStretch()
        self.auto_export_button = button('Xuất bản đã chọn', lambda: self._export_auto(False), True, 'autoExportButton')
        self.auto_export_all_button = button('Xuất bản sẵn sàng đang hiện', lambda: self._export_auto(True), name='autoExportAllButton')
        for control in (self.auto_export_button, self.auto_export_all_button):
            control.setToolTip('Mỗi lượt xuất tối đa 100 bản đầu trong phạm vi đã chọn/đang hiện. Mọi bản AI trong lượt phải được kiểm tra; phần còn lại được báo rõ.')
        footer.addWidget(self.auto_export_button)
        footer.addWidget(self.auto_export_all_button)
        lo.addLayout(footer)
        self.auto_export_note = label('Bản xuất là đúng tệp bạn đã xem trước. Sửa lời đọc sẽ yêu cầu dựng và duyệt lại.', 'muted', True)
        lo.addWidget(self.auto_export_note)
        self.auto_player = QMediaPlayer(self)
        self.auto_audio = QAudioOutput(self)
        self.auto_audio.setVolume(.65)
        self.auto_player.setAudioOutput(self.auto_audio)
        self.auto_player.setVideoOutput(self.auto_video_widget)
        self.auto_player.positionChanged.connect(self._auto_position_changed)
        self.auto_player.durationChanged.connect(lambda value: self.auto_seek.setRange(0, int(value)))
        self.auto_seek.sliderMoved.connect(self.auto_player.setPosition)
        self.auto_player.playbackStateChanged.connect(self._auto_playback_changed)
        self.auto_video_widget.videoSink().videoFrameChanged.connect(self._auto_frame)
        self.auto_player.errorOccurred.connect(self._auto_preview_error)
        for title, shortcut, step in [('Bản trước', 'Alt+Left', -1), ('Bản tiếp', 'Alt+Right', 1)]:
            action = QAction(title, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(lambda checked=False, step=step: self._auto_move_review(step) if self.nav.currentRow() == 6 else None)
            self.addAction(action)
        self._asr_settings_changed()

    def _recognition_controls(self, prefix):
        profile = QComboBox()
        profile.setObjectName(prefix + 'AsrProfile')
        profile.addItem('Chính xác hơn', 'accurate')
        profile.addItem('Nhanh', 'fast')
        profile.setToolTip('Chính xác hơn dùng mô hình lớn hơn và cần thêm thời gian. Mọi bản chép lời vẫn cần kiểm tra.')
        preprocess = QCheckBox('Tự cân âm / lọc nhiễu')
        preprocess.setObjectName(prefix + 'Preprocess')
        preprocess.setChecked(True)
        preprocess.setToolTip('Xử lý một bản âm thanh riêng để nhận lời; giữ nguyên tệp nguồn.')
        language = QComboBox()
        language.setObjectName(prefix + 'Language')
        language.addItem('Nguồn: Tự nhận ngôn ngữ', 'auto')
        language.addItem('Nguồn: Tiếng Việt', 'vi')
        language.addItem('Nguồn: Filipino / Tagalog', 'tl')
        language.addItem('Nguồn: Tiếng Anh', 'en')
        return profile, preprocess, language

    def _market_control(self, prefix):
        market = QComboBox()
        market.setObjectName(prefix + 'Market')
        market.addItem('Philippines - Google Filipino', 'ph')
        market.addItem('Việt Nam - giọng Việt offline', 'vn')
        market.setToolTip('Philippines dịch văn bản sang Filipino/Tagalog và tạo giọng Google online. Việt Nam giữ quy trình tiếng Việt offline.')
        return market

    def _duration_control(self, prefix):
        control = QComboBox()
        control.setObjectName(prefix + 'DurationPolicy')
        control.addItem('Giữ thời lượng, không lặp hình', 'keep')
        control.addItem('Thêm thẻ chữ nếu lời dài', 'cards')
        control.addItem('Nối khung cuối nếu cần (cũ)', 'extend')
        control.setToolTip('Mặc định giữ thời lượng. Gợi ý của app có thể được rút gọn theo câu. Lời tự viết quá dài được giữ để sửa. Thẻ chữ có thể thêm tối đa 30 giây.')
        return control

    def _market_changed(self, source, target):
        value = source.currentData()
        target.blockSignals(True)
        target.setCurrentIndex(target.findData(value))
        target.blockSignals(False)
        language = 'auto' if value == 'ph' else 'vi'
        for control in (self.library_language, self.auto_language):
            control.blockSignals(True)
            control.setCurrentIndex(control.findData(language))
            control.blockSignals(False)
        for control in (self.library_duration_policy, self.auto_duration_policy):
            control.blockSignals(True)
            control.setCurrentIndex(control.findData('keep'))
            control.blockSignals(False)
        self._asr_settings_changed()

    def _auto_run_options(self):
        return {'asr_profile': self.auto_asr_profile.currentData(), 'preprocess': self.auto_preprocess.isChecked(), 'language': self.auto_language.currentData(), 'market': self.auto_market.currentData(), 'duration_policy': self.auto_duration_policy.currentData()}

    def _asr_settings_changed(self, *_):
        self.auto_settings_button.setText(('PH: ' if self.auto_market.currentData() == 'ph' else 'VN: ') + self.auto_asr_profile.currentText())
        self.auto_settings_button.setToolTip(self.auto_language.currentText() + ' | ' + ('Tự cân âm / lọc nhiễu' if self.auto_preprocess.isChecked() else 'Không xử lý âm trước nhận lời') + '. Áp dụng cho lượt dựng mới hoặc Dựng lại theo thiết lập.')
        online = self.auto_market.currentData() == 'ph'
        self.library_online_note.setText('Google nhận văn bản dịch và đọc. Hình, tiếng nguồn và nhận diện vật thể xử lý trên máy.' if online else 'Nhận lời và giọng Việt chạy offline trên máy.')
        self.auto_online_note.setText(self.library_online_note.text())

    def _clear_product(self):
        self.product_defaults = {}
        self.product_settings_button.setText('Sản phẩm')

    def _product_plan(self, pair):
        ids = self._selected_library_ids()
        if pair and not 1 <= len(ids) <= 50:
            self._show_notice('warning', 'Chọn 1–50 video để tạo hai bản xem trước cho mỗi nguồn.')
            return
        dialog = PlanDialog(self, len(ids), pair)
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.fields.values()
        if not pair:
            self.product_defaults = values if values['product_name'] else {}
            self.product_settings_button.setText('Sản phẩm ✓' if self.product_defaults else 'Sản phẩm')
            self.library_goal.setCurrentIndex(dialog.goal.currentIndex())
            self._show_notice('info', ('Áp dụng cho lượt tới · ' + values['product_name'][:64]) if self.product_defaults else 'Mỗi tệp dùng dữ liệu sản phẩm riêng nếu có.')
            return
        jobs = self.controller.prepare_pair(ids, [dialog.a.currentData(), dialog.b.currentData()], {**self._auto_run_options(), **values})
        if jobs:
            self._clear_product()
            self._open_new_drafts(jobs)
            self._show_notice('info', f'Đã xếp {len(jobs)} bản cho hai kênh. Duyệt riêng từng bản và bổ sung cảnh thực tế nếu thiếu.')

    def _open_new_drafts(self, jobs):
        self.nav.setCurrentRow(6)
        self.auto_search.clear()
        self.auto_status_filter.setCurrentIndex(0)
        row = next((i for i,d in enumerate(self.drafts) if d.get('generating_job_id') == jobs[0]), -1)
        if row >= 0:
            self.auto_table.setCurrentCell(row, 0)
            self.auto_table.selectRow(row)
            self.auto_table.scrollToItem(self.auto_table.item(row,0))

    def _review_product(self):
        draft = self._auto_draft()
        if not draft or not self._auto_ready(draft):
            return
        self.auto_player.pause()
        dialog = ReviewDialog(self, draft)
        if dialog.exec() != QDialog.Accepted or not dialog.request:
            return
        if self._auto_draft() != draft or self._auto_dirty(draft):
            self._show_notice('warning', 'Bản đang mở đã thay đổi hoặc có lời chưa lưu. Dựng lại lời trước khi thay thiết lập.')
            return
        if dialog.request[0] == 'suggest':
            self.auto_transcript.setPlainText(dialog.request[1])
            self.auto_transcript.setFocus()
            self.auto_script_scroll.ensureWidgetVisible(self.auto_transcript)
        else:
            _, changes, keep = dialog.request
            jobs = self.controller.reprocess_auto([draft['id']], changes, reset_script=not keep)
            if jobs:
                self._open_new_drafts(jobs)
                self._show_notice('info', 'Đã xếp dựng lại với thiết lập riêng. Hãy nghe lại và duyệt bản mới.')

    def _prepare_auto(self):
        ids = self._selected_library_ids()
        if not ids:
            self._show_notice('warning', 'Chọn một hoặc nhiều video trong Thư viện để tự động dựng.')
            return
        opts = {**self._auto_run_options(), **self.product_defaults}
        if self.library_goal.currentData() != 'smart':
            opts['channel_goal'] = self.library_goal.currentData()
        jobs = self.controller.prepare_auto(ids, opts)
        if jobs:
            self._clear_product()
            self._open_new_drafts(jobs)
            self._show_notice('info', f'Đã xếp {len(jobs)} video tự động dựng. Theo dõi tiến độ trong Hàng đợi; bản hoàn tất xuất hiện tại đây.')

    @staticmethod
    def _auto_token(draft):
        return (draft.get('preview_path', ''), draft.get('revision', 0), draft.get('transcript', ''), draft.get('source_transcript', ''), draft.get('market', 'vn'), draft.get('target_language', 'vi'))

    def _auto_draft(self, ident=None):
        ident = ident or self._auto_current_id
        return next((d for d in self.drafts if d['id'] == ident), None)

    def _auto_dirty(self, draft):
        return draft['id'] in self._auto_edits and self._auto_edits[draft['id']] != (draft.get('transcript') or '')

    def _auto_reviewed(self, draft):
        return self._auto_reviews.get(draft['id']) == self._auto_token(draft)

    def _auto_ready(self, draft):
        return draft.get('status') in ('ready', 'exported') and bool(draft.get('preview_path'))

    def _auto_exportable(self, draft):
        if draft.get('target_channel_id') and draft.get('review', {}).get('goal') in ('guide', 'review') and draft.get('narration_mode') != 'ai':
            return False
        return self._auto_ready(draft) and not self._auto_dirty(draft) and (not self._auto_needs_review(draft) or self._auto_reviewed(draft))

    @staticmethod
    def _auto_needs_review(draft):
        return bool(draft.get('market') == 'ph' or draft.get('translation_review_required') or draft.get('content_review_required', draft.get('narration_mode') == 'ai'))

    def _auto_visible_ids(self):
        return [self.auto_table.item(row, 0).data(Qt.UserRole) for row in range(self.auto_table.rowCount()) if not self.auto_table.isRowHidden(row) and self.auto_table.item(row, 0)]

    def _auto_selected_ids(self):
        visible = set(self._auto_visible_ids())
        return [ident for ident in self._ids(self.auto_table) if ident in visible]

    def _auto_targets(self, statuses):
        selected = self._auto_selected_ids()
        scope = set(selected or self._auto_visible_ids())
        return [d for d in self.drafts if d['id'] in scope and d.get('status') in statuses]

    def _apply_auto_filters(self, *_):
        if not hasattr(self, 'auto_table'):
            return
        query = self.auto_search.text().strip().casefold()
        mode = self.auto_status_filter.currentData()
        blocked = self.auto_table.blockSignals(True)
        visible = []
        for row, draft in enumerate(self.drafts):
            status = draft.get('status')
            fits = (mode == 'all' or mode == 'review' and self._auto_ready(draft) and self._auto_needs_review(draft) and not self._auto_reviewed(draft)
                    or mode == 'ready' and status == 'ready' or mode == 'active' and status in ('queued', 'preparing', 'exporting')
                    or mode == 'failed' and status in ('failed', 'cancelled') or mode == 'exported' and status == 'exported'
                    or mode == 'original' and draft.get('narration_mode') != 'ai'
                    or mode == 'approved' and status == 'ready' and self._auto_reviewed(draft)
                    or mode in draft.get('review', {}).get('issues', []))
            haystack = ' '.join(str(draft.get(k) or '') for k in ('name', 'source', 'transcript', 'channel_name', 'source_transcript')).casefold()
            haystack += ' ' + draft.get('review', {}).get('product', {}).get('name', '').casefold()
            show = bool(fits and (not query or query in haystack))
            self.auto_table.setRowHidden(row, not show)
            if show:
                visible.append(row)
            else:
                self.auto_table.selectionModel().select(self.auto_table.model().index(row, 0), QItemSelectionModel.Deselect | QItemSelectionModel.Rows)
        current = self.auto_table.currentRow()
        if visible and current not in visible:
            self.auto_table.setCurrentCell(visible[0], 0)
            self.auto_table.selectRow(visible[0])
        self.auto_table.blockSignals(blocked)
        self._select_auto_draft()
        self._update_auto_summary()

    def _update_auto_summary(self):
        if not hasattr(self, 'auto_summary'):
            return
        active = sum(d.get('status') in ('queued', 'preparing', 'exporting') for d in self.drafts)
        ready = sum(d.get('status') == 'ready' for d in self.drafts)
        review = sum(self._auto_ready(d) and self._auto_needs_review(d) and not self._auto_reviewed(d) for d in self.drafts)
        errors = sum(d.get('status') in ('failed', 'cancelled') for d in self.drafts)
        exported = sum(d.get('status') == 'exported' for d in self.drafts)
        visible = len(self._auto_visible_ids())
        self.auto_summary.setText(f'Hiện {visible}/{len(self.drafts)} | Chờ/chạy {active} | Sẵn sàng {ready} | Cần kiểm tra {review} | Lỗi/hủy {errors} | Đã xuất {exported}' if self.drafts else 'Chưa có bản dựng. Chọn video trong Thư viện rồi bấm Tự động dựng.')

    def _auto_select_unexported(self):
        visible = set(self._auto_visible_ids())
        self.auto_table.clearSelection()
        for row, draft in enumerate(self.drafts):
            if draft['id'] in visible and draft.get('status') != 'exported':
                self.auto_table.selectionModel().select(self.auto_table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self._auto_action_state()

    def _auto_move_review(self, step):
        rows = [row for row in range(self.auto_table.rowCount()) if not self.auto_table.isRowHidden(row)]
        if not rows:
            return
        current = self.auto_table.currentRow()
        index = rows.index(current) if current in rows else 0
        index = max(0, min(len(rows) - 1, index + step))
        self.auto_table.setCurrentCell(rows[index], 0)
        self.auto_table.selectRow(rows[index])
        self.auto_table.scrollToItem(self.auto_table.item(rows[index], 0))

    def _reprocess_auto(self):
        drafts = self._auto_targets(('ready', 'exported', 'failed', 'cancelled'))
        plans = drafts[:100]
        if not plans or any(self._auto_dirty(d) for d in plans):
            self._show_notice('warning', 'Dựng lại phần lời đang sửa trước khi áp dụng thiết lập hàng loạt.')
            return
        jobs = self.controller.reprocess_auto([d['id'] for d in plans], self._auto_run_options())
        if jobs:
            remaining = len(drafts) - len(jobs)
            self._show_notice('info', f'Đã xếp {len(jobs)} bản dựng lại theo thiết lập nhận lời. Kịch bản đã sửa được giữ riêng cho từng video.' + (f' Còn {remaining} bản chưa xếp ở lượt này; mỗi lượt tối đa 100.' if remaining else ''))

    def _retry_auto(self):
        ids = [d['id'] for d in self._auto_targets(('failed', 'cancelled'))]
        if ids:
            jobs = self.controller.retry_auto(ids[:100])
            if jobs:
                remaining = len(ids) - len(jobs)
                self._show_notice('info', f'Đã xếp {len(jobs)} bản lỗi để thử lại.' + (f' Còn {remaining} bản lỗi chưa xếp; mỗi lượt tối đa 100.' if remaining else ''))

    def _cancel_auto(self):
        ids = [d['id'] for d in self._auto_targets(('queued', 'preparing', 'exporting'))]
        if ids:
            self.controller.cancel_auto(ids)

    def _auto_listen_processed(self):
        draft = self._auto_draft()
        path = (draft or {}).get('asr_metrics', {}).get('preprocessing', {}).get('processed_path')
        if path and Path(path).is_file():
            self.auto_player.pause()
            self.controller.open_path(path)

    def _drafts_changed(self, drafts):
        selected = self._ids(self.auto_table)
        current = self._auto_current_id
        old = {d['id']: dict(d) for d in self.drafts}
        self.drafts = [dict(d) for d in drafts]
        for d in self.drafts:
            if d['id'] in old and self._auto_token(old[d['id']]) != self._auto_token(d):
                self._auto_reviews.pop(d['id'], None)
                local = self._auto_edits.get(d['id'])
                if local is None or local == (old[d['id']].get('transcript') or '') or local.strip() == (d.get('transcript') or '').strip():
                    self._auto_edits.pop(d['id'], None)
        self.auto_table.blockSignals(True)
        self.auto_table.setRowCount(len(self.drafts))
        self.auto_table.clearSelection()
        for row, draft in enumerate(self.drafts):
            mode = ('Google Filipino' if draft.get('market') == 'ph' else 'Giọng AI Việt') if draft.get('narration_mode') == 'ai' else 'Giữ tiếng nguồn'
            review = draft.get('review', {})
            prefix = (draft.get('channel_name') + ' · ') if draft.get('channel_name') else ''
            draft_name = draft.get('name') or Path(draft.get('source', '')).name
            short_name = draft_name if len(draft_name) <= 22 else draft_name[:7] + '…' + Path(draft_name).stem[-5:]
            values = [prefix + short_name, {'ready': 'Sẵn sàng xem', 'exported': 'Đã xuất', 'exporting': 'Đang xuất', 'preparing': 'Đang dựng', 'queued': 'Đang chờ', 'failed': 'Lỗi', 'cancelled': 'Đã hủy'}.get(draft.get('status'), draft.get('status', '')),
                      mode, 'Đã kiểm tra' if self._auto_reviewed(draft) else ('Cần kiểm tra' if self._auto_needs_review(draft) else 'Xem lại'), review.get('summary') or ' · '.join(draft.get('warnings') or [])]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, draft['id'])
                item.setToolTip(str(value))
                if col == 0:
                    item.setToolTip(prefix + draft_name)
                if col == 4 and review.get('issues'):
                    item.setForeground(QColor('#94461c'))
                    item.setToolTip('\n'.join(draft.get('warnings', [])))
                self.auto_table.setItem(row, col, item)
            if draft['id'] in selected:
                self.auto_table.selectionModel().select(self.auto_table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.auto_table.blockSignals(False)
        row = next((i for i, d in enumerate(self.drafts) if d['id'] == current), 0)
        if self.drafts:
            if not selected:
                self.auto_table.selectRow(row)
            self.auto_table.setCurrentCell(row, 0, QItemSelectionModel.NoUpdate)
        self._apply_auto_filters()

    def _select_auto_draft(self):
        row = self.auto_table.currentRow()
        self._auto_current_id = self.auto_table.item(row, 0).data(Qt.UserRole) if row >= 0 and not self.auto_table.isRowHidden(row) and self.auto_table.item(row, 0) else None
        draft = self._auto_draft()
        self.auto_transcript.blockSignals(True)
        self.auto_transcript.setPlainText(self._auto_edits.get(draft['id'], draft.get('transcript') or '') if draft else '')
        self.auto_transcript.blockSignals(False)
        philippines = bool(draft and draft.get('market') == 'ph')
        review = (draft or {}).get('review', {})
        self.auto_script_title.setText(('Lời Filipino' if review.get('intent') in ('guide','review','manual') else 'Bản dịch Filipino / Tagalog') if philippines else 'Lời đọc của video')
        self.auto_product_button.setText('Kiểm tra sản phẩm và cảnh' + ('  ·  ' + GOALS.get(review.get('goal'), '') if review.get('goal') in ('guide','review') else ''))
        self.auto_source_toggle.setVisible(philippines or bool(review))
        self.auto_source_toggle.setText('Đối chiếu lời nguồn' if review else 'Xem bản chép nguồn để đối chiếu bản dịch')
        self.auto_source_transcript.setPlainText((draft or {}).get('source_transcript') or '')
        self.auto_source_transcript.setVisible((philippines or bool(review)) and self.auto_source_toggle.isChecked())
        self.auto_transcript.setPlaceholderText('Lời Filipino của video này. Sửa rồi tạo lại giọng Google; không tự dịch lại lời đã sửa.' if philippines else 'Bản nhận lời riêng của video. Sửa rồi tạo lại bản xem trước.')
        self.auto_review.setText('Đã kiểm tra hình, lời, sản phẩm và âm thanh' if review else ('Đã đối chiếu bản dịch, lời đọc và nội dung' if philippines else 'Đã kiểm tra lời đọc và nội dung'))
        self.auto_review.blockSignals(True)
        self.auto_review.setChecked(bool(draft and self._auto_reviewed(draft)))
        self.auto_review.blockSignals(False)
        warnings = (draft or {}).get('warnings') or []
        warning = warnings[0] if warnings else ('Giọng AI cần nghe và kiểm tra với nguồn.' if draft and draft.get('narration_mode') == 'ai' else 'Tiếng nguồn được giữ lại. Xem và nghe trước khi xuất.')
        self.auto_warning.setText(warning if draft else 'Chọn một bản dựng để xem và kiểm tra nội dung.')
        if philippines and draft.get('narration_mode') != 'ai':
            self.auto_warning.setText('Chưa có giọng Filipino trong bản này; đang giữ tiếng nguồn. ' + self.auto_warning.text())
        self.auto_warning.setToolTip('\n'.join(warnings) or self.auto_warning.text())
        metrics = (draft or {}).get('asr_metrics', {})
        processed = metrics.get('preprocessing', {})
        details = []
        if metrics.get('profile'):
            details.append('Chính xác hơn' if metrics['profile'] == 'accurate' else 'Nhanh')
        if processed.get('enabled'):
            raw_rms = processed.get('raw_audio', {}).get('rms_dbfs')
            new_rms = processed.get('processed_audio', {}).get('rms_dbfs')
            details.append(f'Cân âm/lọc nhiễu: {raw_rms:g} → {new_rms:g} dBFS' if isinstance(raw_rms, (int, float)) and isinstance(new_rms, (int, float)) else 'Đã cân âm/lọc nhiễu')
        self.auto_asr_info.setText(' | '.join(details))
        self.auto_asr_info.setVisible(bool(details))
        self.auto_asr_info.setToolTip(str(metrics.get('model_name') or '') + '\nMức âm không phải độ chính xác nhận lời.')
        audio_path = processed.get('processed_path')
        self.auto_processed_button.setVisible(bool(audio_path))
        self.auto_processed_button.setEnabled(bool(audio_path and Path(audio_path).is_file()))
        token = (draft['id'], self._auto_token(draft)) if draft else None
        if token != self._auto_loaded_token:
            self._auto_preview_source(False)
            self._auto_loaded_token = token
        self._auto_action_state()

    def _auto_text_changed(self):
        draft = self._auto_draft()
        if draft:
            self._auto_edits[draft['id']] = self.auto_transcript.toPlainText()
            self._auto_reviews.pop(draft['id'], None)
            self.auto_review.blockSignals(True)
            self.auto_review.setChecked(False)
            self.auto_review.blockSignals(False)
        self._auto_action_state()
        self._update_auto_summary()

    def _auto_review_changed(self, checked):
        draft = self._auto_draft()
        if draft and checked and not self._auto_dirty(draft):
            self._auto_reviews[draft['id']] = self._auto_token(draft)
        elif draft:
            self._auto_reviews.pop(draft['id'], None)
        if draft:
            row = next(i for i, d in enumerate(self.drafts) if d['id'] == draft['id'])
            self.auto_table.item(row, 3).setText('Đã kiểm tra' if self._auto_reviewed(draft) else 'Cần kiểm tra')
        if self.auto_status_filter.currentData() in ('review','approved'):
            self._apply_auto_filters()
        else:
            self._auto_action_state()
            self._update_auto_summary()

    def _auto_action_state(self):
        if not hasattr(self, 'auto_export_button'):
            return
        draft = self._auto_draft()
        dirty = bool(draft and self._auto_dirty(draft))
        available = bool(draft and self._auto_ready(draft))
        text = self.auto_transcript.toPlainText().strip()
        self.auto_product_button.setEnabled(available and not dirty)
        self.auto_transcript.setEnabled(available)
        self.auto_regenerate_button.setEnabled(available and 0 < len(text) <= 5000)
        self.auto_review.setEnabled(available and not dirty)
        if available and draft.get('target_channel_id') and draft.get('review', {}).get('goal') in ('guide','review') and draft.get('narration_mode') != 'ai':
            self.auto_review.setEnabled(False)
            self.auto_warning.setText('Cần tạo giọng riêng để xuất hai kênh. Kiểm tra tên sản phẩm hoặc sửa lời rồi dựng lại.')
        self.auto_original_button.setEnabled(bool(draft and draft.get('source')))
        self.auto_result_button.setEnabled(available)
        self.auto_enlarge_button.setEnabled(available)
        self.auto_play_button.setEnabled(bool(self.auto_player.source().toLocalFile()))
        self.auto_edit_note.setText('Lời đọc đã sửa. Bấm Tạo lại bản xem trước, nghe và duyệt lại rồi mới xuất.' if dirty else 'Mỗi dấu kiểm chỉ áp dụng cho đúng bản xem trước hiện tại.')
        chosen_ids = set(self._auto_selected_ids())
        selected = [d for d in self.drafts if d['id'] in chosen_ids]
        visible = set(self._auto_visible_ids())
        ready = [d for d in self.drafts if d['id'] in visible and d.get('status') == 'ready' and self._auto_ready(d)]
        self.auto_discard_button.setEnabled(bool(selected) and all(d.get('status') != 'exporting' for d in selected))
        reprocess = self._auto_targets(('ready', 'exported', 'failed', 'cancelled'))[:100]
        self.auto_reprocess_button.setEnabled(bool(reprocess) and not any(self._auto_dirty(d) for d in reprocess))
        self.auto_retry_button.setEnabled(bool(self._auto_targets(('failed', 'cancelled'))))
        self.auto_cancel_button.setEnabled(bool(self._auto_targets(('queued', 'preparing', 'exporting'))))
        self.auto_select_unexported_button.setEnabled(any(d['id'] in visible and d.get('status') != 'exported' for d in self.drafts))
        rows = [row for row in range(self.auto_table.rowCount()) if not self.auto_table.isRowHidden(row)]
        position = rows.index(self.auto_table.currentRow()) if self.auto_table.currentRow() in rows else -1
        self.auto_previous_button.setEnabled(position > 0)
        self.auto_next_button.setEnabled(0 <= position < len(rows) - 1)
        channel = bool(self.auto_channel.currentData())
        self.auto_export_button.setEnabled(channel and bool(selected) and all(self._auto_exportable(d) for d in selected[:100]))
        self.auto_export_all_button.setEnabled(channel and bool(ready) and all(self._auto_exportable(d) for d in ready[:100]))
        planned = [d for d in ready + selected if d.get('target_channel_id')]
        self.auto_export_note.setText(('Bản có tên kênh sẽ tự xuất đúng kênh đó. Các bản khác dùng kênh mặc định. Duyệt từng video trước khi xuất.' if planned else 'Kiểm tra nội dung và đánh dấu từng bản có giọng AI trong lượt để xuất. Bản đang sửa lời cần dựng lại.' if any(not self._auto_exportable(d) for d in ready[:100]) else 'Bản xuất là đúng tệp bạn đã xem trước; mỗi video được lưu thành một tệp riêng.') + (f' Lượt này tối đa 100 bản, còn {len(ready) - 100} bản sẵn sàng cho lượt sau.' if len(ready) > 100 else ''))

    def _auto_preview_source(self, original=False):
        draft = self._auto_draft()
        path = (draft.get('source') if original else draft.get('preview_path')) if draft else ''
        self.auto_player.pause()
        self._auto_last_frame = None
        self.auto_poster.clear()
        self.auto_player.setSource(QUrl.fromLocalFile(path) if path else QUrl())
        self.auto_preview_empty.setText('Bấm Phát để xem hình và nghe âm thanh.' if path else 'Chọn một bản dựng hoàn tất\nđể xem hình và nghe âm thanh.')
        self.auto_preview_stack.setCurrentIndex(0)
        self.auto_preview_title.setText('Video nguồn' if original else 'Bản xem trước')
        self.auto_play_button.setEnabled(bool(path))

    def _auto_play_pause(self):
        if self.auto_player.playbackState() == QMediaPlayer.PlayingState:
            self.auto_player.pause()
        elif not self.auto_player.source().isEmpty():
            self.auto_player.play()

    def _auto_open_large(self):
        if not self.auto_player.source().isEmpty():
            self.auto_player.pause()
            self.controller.open_path(self.auto_player.source().toLocalFile())

    def _auto_position_changed(self, value):
        if not self.auto_seek.isSliderDown():
            self.auto_seek.setValue(int(value))
        self.auto_time.setText(duration_text(value / 1000))

    def _auto_frame(self, frame):
        if frame.isValid():
            image = frame.toImage()
            if not image.isNull():
                self._auto_last_frame = image
                self._auto_refresh_poster()
                self.auto_preview_stack.setCurrentIndex(1 if self.auto_player.playbackState() == QMediaPlayer.PlayingState else 2)

    def _auto_refresh_poster(self):
        if getattr(self, '_auto_last_frame', None) is not None:
            self.auto_poster.setPixmap(QPixmap.fromImage(self._auto_last_frame).scaled(self.auto_poster.size() - QSize(24, 24), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _auto_playback_changed(self, state):
        self.auto_play_button.setText('Tạm dừng' if state == QMediaPlayer.PlayingState else 'Phát')
        if state == QMediaPlayer.PlayingState:
            self.auto_preview_stack.setCurrentIndex(1)
        elif self._auto_last_frame is not None:
            self._auto_refresh_poster()
            self.auto_preview_stack.setCurrentIndex(2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'auto_poster'):
            self._auto_refresh_poster()

    def _auto_preview_error(self, *_):
        if not self.auto_player.source().isEmpty():
            self.auto_preview_empty.setText('Không phát được video trong cửa sổ.\nMở tệp trong Hàng đợi hoặc kiểm tra lại bản dựng.')
            self.auto_preview_stack.setCurrentIndex(0)

    def _regenerate_auto(self):
        draft = self._auto_draft()
        if draft and self._auto_ready(draft):
            text = self.auto_transcript.toPlainText().strip()
            job = self.controller.regenerate_auto(draft['id'], text)
            if job:
                self._auto_reviews.pop(draft['id'], None)
                self._show_notice('info', 'Đã xếp hàng dựng lại riêng video này theo lời bạn sửa. Nghe và duyệt bản mới trước khi xuất.')
                self._auto_action_state()

    def _export_auto(self, all_ready=False):
        visible = set(self._auto_visible_ids())
        candidates = [d['id'] for d in self.drafts if d['id'] in visible and d.get('status') == 'ready' and self._auto_ready(d)] if all_ready else self._auto_selected_ids()
        ids = candidates[:100]
        drafts = [d for d in self.drafts if d['id'] in ids]
        if not drafts or not all(self._auto_exportable(d) for d in drafts):
            self._show_notice('warning', 'Dựng lại phần lời đã sửa và đánh dấu kiểm tra nội dung cho từng bản có giọng AI trước khi xuất.')
            return
        options = {'reviewed_ids': [d['id'] for d in drafts if self._auto_reviewed(d)]}
        if any(d.get('target_channel_id') for d in drafts):
            options['planned_channels'] = True
        jobs = self.controller.export_auto(ids, self.auto_channel.currentData(), options)
        if jobs:
            remaining = len(candidates) - len(jobs)
            self._show_notice('info', f'Đã xếp {len(jobs)} bản để xuất. Tệp xuất dùng đúng hình và tiếng của bản xem trước đã chọn.' + (f' Còn {remaining} bản chưa xếp; mỗi lượt tối đa 100.' if remaining else ''))

    def _discard_auto(self):
        ids = self._auto_selected_ids()
        if ids:
            self.controller.discard_auto(ids)

    def _analysis_page(self):
        _, lo = self._page('Phân tích & bằng chứng', 'Đọc metadata, hash, codec và cấu trúc nhị phân. Mỗi lần phân tích có báo cáo riêng để lưu và đối chiếu.')
        row = QHBoxLayout()
        self.analysis_combo = QComboBox()
        self.analysis_combo.setMinimumWidth(260)
        row.addWidget(self.analysis_combo, 1)
        self.deep_check = QCheckBox('Giải mã sâu')
        self.deep_check.setChecked(True)
        row.addWidget(self.deep_check)
        row.addWidget(button('Chạy phân tích', self._analyze_combo, True))
        lo.addLayout(row)
        self.analysis_info = label('Chọn một video và chạy phân tích. Kết quả sẽ hiển thị tại đây.', 'notice', True)
        lo.addWidget(self.analysis_info)
        self.analysis_tree = QTreeWidget()
        self.analysis_tree.setHeaderLabels(['Thuộc tính', 'Giá trị'])
        self.analysis_tree.setColumnWidth(0, 310)
        self.analysis_tree.setAlternatingRowColors(True)
        lo.addWidget(self.analysis_tree, 1)
        row = QHBoxLayout()
        self.analysis_report_button = button('Mở báo cáo HTML', lambda: self._open_result(self.analysis_result, 'report_html'))
        self.analysis_json_button = button('Mở dữ liệu JSON', lambda: self._open_result(self.analysis_result, 'report_json'))
        self.analysis_report_button.setEnabled(False)
        self.analysis_json_button.setEnabled(False)
        row.addWidget(self.analysis_report_button)
        row.addWidget(self.analysis_json_button)
        row.addStretch()
        lo.addLayout(row)

    def _compare_page(self):
        _, lo = self._page('Đối chiếu hai video', 'Phân biệt tệp thay đổi với nội dung thay đổi. Các phép đo cục bộ không dự đoán quyết định kiểm duyệt của Shopee.')
        form = QGridLayout()
        form.addWidget(label('Video A'), 0, 0)
        self.compare_a = QComboBox()
        self.compare_a.setObjectName('compareACombo')
        form.addWidget(self.compare_a, 0, 1)
        form.addWidget(label('Video B'), 1, 0)
        self.compare_b = QComboBox()
        self.compare_b.setObjectName('compareBCombo')
        form.addWidget(self.compare_b, 1, 1)
        self.full_decode = QCheckBox('So hash toàn bộ hình / tiếng sau giải mã (chậm hơn)')
        self.full_decode.setChecked(True)
        form.addWidget(self.full_decode, 2, 1)
        self.quality_check = QCheckBox('Đo thêm SSIM / PSNR theo cấu hình trong báo cáo')
        self.quality_check.setObjectName('qualityCheck')
        self.quality_check.setToolTip('Đo tại kích thước và nhịp hình chung; dùng để so sánh cục bộ, không phải điểm xét duyệt.')
        form.addWidget(self.quality_check, 3, 1)
        self.compare_button = button('Đối chiếu video', self._compare, True, 'compareButton')
        form.addWidget(self.compare_button, 0, 2, 2, 1)
        form.setColumnStretch(1, 1)
        lo.addLayout(form)
        self.compare_info = label('Thêm ít nhất hai video vào thư viện để bắt đầu.', 'notice', True)
        lo.addWidget(self.compare_info)
        self.compare_tree = QTreeWidget()
        self.compare_tree.setHeaderLabels(['Phép đo', 'Kết quả'])
        self.compare_tree.setColumnWidth(0, 350)
        self.compare_tree.setAlternatingRowColors(True)
        lo.addWidget(self.compare_tree, 1)
        row = QHBoxLayout()
        self.compare_report_button = button('Mở báo cáo đối chiếu', lambda: self._open_result(self.comparison_result, 'report_html'))
        self.compare_report_button.setEnabled(False)
        row.addWidget(self.compare_report_button)
        row.addStretch()
        lo.addLayout(row)

    def _render_page(self):
        _, lo = self._page('Dựng phiên bản cho từng kênh', 'Chọn cảnh và lời dẫn phù hợp cho từng bài. Bản xuất được mã hóa mới, giữ nguyên các tệp đầu vào.')
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(label('Hồ sơ kênh'))
        self.channel_combo = QComboBox()
        self.channel_combo.setObjectName('channelCombo')
        self.channel_combo.currentIndexChanged.connect(self._channel_recipe_changed)
        top.addWidget(self.channel_combo, 1)
        top.addWidget(button('Lưu cấu hình cho kênh', self._save_recipe))
        body.addLayout(top)
        segment_toolbar = QHBoxLayout()
        segment_toolbar.addWidget(label('Danh sách cảnh', 'subheading'))
        segment_toolbar.addStretch()
        segment_toolbar.addWidget(button('Thêm video', self._choose_segment))
        segment_toolbar.addWidget(button('Lên', lambda: self._move_segment(-1)))
        segment_toolbar.addWidget(button('Xuống', lambda: self._move_segment(1)))
        segment_toolbar.addWidget(button('Bỏ cảnh', self._remove_segment))
        body.addLayout(segment_toolbar)
        self.segment_table = table(['Cảnh / nguồn', 'Bắt đầu (giây)', 'Kết thúc (giây)'], 'segmentTable', editable=True)
        self.segment_table.setMinimumHeight(160)
        self.segment_table.setMaximumHeight(220)
        self.segment_table.setColumnWidth(0, 400)
        self.segment_table.setColumnWidth(1, 130)
        body.addWidget(self.segment_table)
        body.addWidget(label('Thứ tự trong bảng là thứ tự ghép. Để trống kết thúc để dùng đến hết tệp.', 'muted', True))
        group = QGroupBox('Hình ảnh & tiêu đề')
        form = QGridLayout(group)
        self.title_input = QLineEdit()
        self.title_input.setObjectName('titleInput')
        self.title_input.setPlaceholderText('Tiêu đề hiển thị trên video, có thể để trống')
        form.addWidget(label('Tiêu đề'), 0, 0)
        form.addWidget(self.title_input, 0, 1, 1, 3)
        self.resolution_combo = QComboBox()
        self.resolution_combo.setObjectName('resolutionCombo')
        for text, value in [('Theo nguồn đầu tiên', 'keep'), ('540 × 960', '540x960'), ('720 × 1280', '720x1280'), ('1080 × 1920', '1080x1920')]:
            self.resolution_combo.addItem(text, value)
        self.fps_combo = QComboBox()
        for text, value in [('Theo nguồn', 'keep'), ('25 fps', 25), ('30 fps', 30)]:
            self.fps_combo.addItem(text, value)
        self.fit_combo = QComboBox()
        self.fit_combo.addItem('Giữ đủ ảnh, thêm viền nếu cần', 'pad')
        self.fit_combo.addItem('Lấp đầy khung, cắt phần dư', 'crop')
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.5, 2.0)
        self.speed_spin.setSingleStep(0.05)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setValue(1.0)
        self.speed_spin.setSuffix(' ×')
        form.addWidget(label('Kích thước'), 1, 0)
        form.addWidget(self.resolution_combo, 1, 1)
        form.addWidget(label('Nhịp hình'), 1, 2)
        form.addWidget(self.fps_combo, 1, 3)
        form.addWidget(label('Khớp khung'), 2, 0)
        form.addWidget(self.fit_combo, 2, 1)
        form.addWidget(label('Tốc độ'), 2, 2)
        form.addWidget(self.speed_spin, 2, 3)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        body.addWidget(group)
        group = QGroupBox('Âm thanh & phụ đề')
        form = QGridLayout(group)
        self.audio_input = QLineEdit()
        self.audio_input.setPlaceholderText('Giữ âm thanh nguồn; chọn tệp để thay bằng giọng / nhạc riêng')
        form.addWidget(label('Tệp âm thanh'), 0, 0)
        form.addWidget(self.audio_input, 0, 1)
        form.addWidget(button('Chọn...', self._choose_audio), 0, 2)
        self.subtitle_input = QLineEdit()
        self.subtitle_input.setPlaceholderText('Phụ đề .srt, có thể để trống')
        form.addWidget(label('Phụ đề'), 1, 0)
        form.addWidget(self.subtitle_input, 1, 1)
        form.addWidget(button('Chọn...', self._choose_subtitle), 1, 2)
        volume = QHBoxLayout()
        self.volume_spin = QDoubleSpinBox()
        self.volume_spin.setRange(0, 2)
        self.volume_spin.setSingleStep(.1)
        self.volume_spin.setValue(1)
        self.volume_spin.setSuffix(' ×')
        self.mute_check = QCheckBox('Xuất không có âm thanh')
        volume.addWidget(self.volume_spin)
        volume.addWidget(self.mute_check)
        volume.addStretch()
        form.addWidget(label('Âm lượng'), 2, 0)
        form.addLayout(volume, 2, 1, 1, 2)
        body.addWidget(group)
        body.addStretch()
        scroll.setWidget(content)
        lo.addWidget(scroll, 1)
        row = QHBoxLayout()
        row.addWidget(label('Xử lý cục bộ. Chọn báo cáo sau khi hoàn tất để kiểm tra bản xuất.', 'muted', True), 1)
        self.render_button = button('Xuất phiên bản', self._render, True, 'renderButton')
        row.addWidget(self.render_button)
        lo.addLayout(row)

    def _queue_page(self):
        _, lo = self._page('Hàng đợi xử lý', 'Theo dõi tiến độ, xem thông báo và hủy tác vụ khi cần. Tác vụ đã xuất giữ báo cáo trong lịch sử.')
        self.job_table = table(['Tác vụ', 'Trạng thái', 'Tiến độ', 'Thông báo'], 'jobTable')
        self.job_table.setColumnWidth(0, 260)
        self.job_table.setColumnWidth(1, 115)
        self.job_table.setColumnWidth(2, 130)
        self.job_table.itemSelectionChanged.connect(self._selected_job_changed)
        lo.addWidget(self.job_table, 1)
        self.job_details = QPlainTextEdit()
        self.job_details.setReadOnly(True)
        self.job_details.setPlaceholderText('Chọn một tác vụ để xem chi tiết.')
        self.job_details.setMaximumHeight(140)
        lo.addWidget(self.job_details)
        row = QHBoxLayout()
        self.cancel_button = button('Hủy tác vụ đã chọn', self._cancel_job)
        row.addWidget(self.cancel_button)
        self.retry_button = button('Thử lại tác vụ', self._retry_job, False, 'retryJobButton')
        self.retry_button.setEnabled(False)
        row.addWidget(self.retry_button)
        row.addStretch()
        self.job_report_button = button('Mở báo cáo', self._open_job_report)
        row.addWidget(self.job_report_button)
        lo.addLayout(row)

    def _history_page(self):
        _, lo = self._page('Lịch sử & hồ sơ kênh', 'Lưu kết quả xuất và ghi nhận tình trạng đăng. Điểm vi phạm là số liệu bạn nhập, không đồng bộ từ Shopee.')
        tabs = QTabWidget()
        hist = QWidget()
        hl = QVBoxLayout(hist)
        hl.setContentsMargins(12, 12, 12, 12)
        self.history_table = table(['Thời gian', 'Công việc / kênh', 'Tình trạng', 'Tệp xuất'], 'historyTable')
        self.history_table.setColumnWidth(0, 165)
        self.history_table.setColumnWidth(1, 205)
        self.history_table.setColumnWidth(2, 115)
        self.history_table.itemSelectionChanged.connect(self._selected_history_changed)
        hl.addWidget(self.history_table, 1)
        row = QHBoxLayout()
        row.addWidget(button('Mở tệp', lambda: self._open_history('output')))
        row.addWidget(button('Mở báo cáo', lambda: self._open_history('report_html')))
        row.addWidget(button('Mở thư mục', lambda: self._open_history('folder')))
        self.import_output_button = button('Đưa bản xuất vào thư viện', self._import_history_output, False, 'importOutputButton')
        self.import_output_button.setEnabled(False)
        row.addWidget(self.import_output_button)
        row.addStretch()
        hl.addLayout(row)
        form = QHBoxLayout()
        self.history_status = QComboBox()
        for value in ['exported', 'checked', 'posted', 'restricted']:
            self.history_status.addItem(STATUSES[value], value)
        self.history_note = QLineEdit()
        self.history_note.setPlaceholderText('Ghi chú sau đăng, lý do hạn chế nếu có')
        form.addWidget(self.history_status)
        form.addWidget(self.history_note, 1)
        form.addWidget(button('Lưu tình trạng', self._update_history))
        hl.addLayout(form)
        tabs.addTab(hist, 'Lịch sử xử lý')
        ch = QWidget()
        cl = QVBoxLayout(ch)
        cl.setContentsMargins(16, 16, 16, 16)
        self.channel_table = table(['Kênh', 'Điểm đã ghi nhận', 'Ngưỡng tự đặt'], 'channelTable')
        self.channel_table.setColumnWidth(0, 290)
        self.channel_table.setColumnWidth(1, 190)
        self.channel_table.setMaximumHeight(230)
        self.channel_table.itemSelectionChanged.connect(self._selected_channel_changed)
        cl.addWidget(self.channel_table)
        form = QFormLayout()
        self.channel_name_input = QLineEdit()
        self.point_limit = QSpinBox()
        self.point_limit.setRange(1, 1000)
        self.point_limit.setValue(15)
        form.addRow('Tên kênh', self.channel_name_input)
        form.addRow('Ngưỡng theo dõi', self.point_limit)
        cl.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(button('Lưu hồ sơ', self._save_channel))
        row.addStretch()
        cl.addLayout(row)
        group = QGroupBox('Ghi nhận điểm')
        point = QHBoxLayout(group)
        self.point_amount = QSpinBox()
        self.point_amount.setRange(-100, 100)
        self.point_amount.setValue(5)
        self.point_amount.setPrefix('Điều chỉnh: ')
        point.addWidget(self.point_amount)
        self.point_note = QLineEdit()
        self.point_note.setPlaceholderText('Ngày, video và thông báo bạn nhận được')
        point.addWidget(self.point_note, 1)
        point.addWidget(button('Ghi nhận', self._record_points))
        cl.addWidget(group)
        self.point_events = QPlainTextEdit()
        self.point_events.setReadOnly(True)
        self.point_events.setPlaceholderText('Điểm tăng dùng số dương. Hoàn điểm hoặc điều chỉnh dùng số âm. Dữ liệu chỉ lưu trên máy này.')
        cl.addWidget(self.point_events, 1)
        tabs.addTab(ch, 'Hồ sơ kênh & điểm')
        lo.addWidget(tabs, 1)

    def _ids(self, widget):
        return [widget.item(i.row(), 0).data(Qt.UserRole) for i in widget.selectionModel().selectedRows() if widget.item(i.row(), 0)]

    def _selected_library_ids(self):
        return self._ids(self.library_table)

    def _record(self, ident):
        return next((v for v in self.library if v['id'] == ident), None)

    def _add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Thêm video vào thư viện', '', VIDEO_FILTER)
        if paths:
            self.controller.add_files(paths)

    def _add_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Chọn thư mục chứa video')
        if path:
            self.controller.add_folder(path)

    def _remove_files(self):
        ids = self._selected_library_ids()
        if ids:
            self.player.stop()
            self.controller.remove_files(ids)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        files = []
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if Path(path).is_dir():
                self.controller.add_folder(path)
            else:
                files.append(path)
        if files:
            self.controller.add_files(files)
        event.acceptProposedAction()

    def _library_changed(self, records):
        selected = set(self._selected_library_ids())
        self.library = list(records)
        self.library_table.blockSignals(True)
        self.library_table.setRowCount(len(self.library))
        for row, record in enumerate(self.library):
            width, height = record.get('width'), record.get('height')
            values = [record.get('name') or Path(record.get('path', '')).name, duration_text(record.get('duration')), f'{width} × {height}' if width and height else '-', str(record.get('fps') or '-'), size_text(record.get('size'))]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, record['id'])
                item.setToolTip(record.get('error') or record.get('path', ''))
                if record.get('error'):
                    item.setForeground(QColor('#a34339'))
                self.library_table.setItem(row, col, item)
            if record['id'] in selected:
                self.library_table.selectRow(row)
        self.library_table.blockSignals(False)
        self.library_count.setText(f'{len(self.library)} video')
        for combo in [self.analysis_combo, self.compare_a, self.compare_b]:
            current = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for record in self.library:
                combo.addItem(record.get('name') or Path(record.get('path', '')).name, record['id'])
            idx = combo.findData(current)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)
        if self.compare_b.count() > 1 and self.compare_a.currentData() == self.compare_b.currentData():
            self.compare_b.setCurrentIndex(1)
        self.compare_button.setEnabled(len(self.library) >= 2)
        self.compare_info.setText('Chọn hai video và chạy đối chiếu. Có thể kiểm tra bản gốc với bản làm sạch hoặc bản dựng.' if len(self.library) >= 2 else 'Thêm ít nhất hai video vào thư viện để bắt đầu.')
        if not self.library_table.selectedItems() and self.library:
            self.library_table.selectRow(0)
        self._selection_changed()

    def _selection_changed(self):
        ids = self._selected_library_ids()
        self.analyze_button.setEnabled(bool(ids))
        self.clean_button.setEnabled(bool(ids))
        self.batch_export_button.setEnabled(bool(ids))
        self.rework_button.setEnabled(bool(ids))
        self.auto_prepare_button.setEnabled(bool(ids))
        if not ids:
            self.preview_stack.setCurrentIndex(0)
            self.preview_info.setText('Không có video được chọn.')
            self.play_button.setEnabled(False)
            return
        record = self._record(ids[0])
        if not record:
            return
        path = record.get('path', '')
        self.preview_title.setText('Xem trước' if len(ids) == 1 else f'Đã chọn {len(ids)} video')
        display_name = record.get('name', Path(path).name)
        if len(display_name) > 37:
            display_name = display_name[:18] + '…' + display_name[-16:]
        self.preview_info.setText(f"{display_name}\n{duration_text(record.get('duration'))}  |  {record.get('width', '-')} × {record.get('height', '-')}  |  {record.get('fps', '-')} fps\n{record.get('video_codec', '-')} / {record.get('audio_codec', '-')}  |  {size_text(record.get('size'))}")
        self.preview_info.setToolTip(path)
        if hasattr(self, 'player') and self.player.source().toLocalFile() != path:
            self.player.setSource(QUrl.fromLocalFile(path))
        self.preview_stack.setCurrentIndex(1)
        self.play_button.setEnabled(True)

    def _play_pause(self):
        if self._selected_library_ids():
            if self.player.playbackState() == QMediaPlayer.PlayingState:
                self.player.pause()
            else:
                self.player.play()

    def _position_changed(self, value):
        if not self.seek.isSliderDown():
            self.seek.setValue(int(value))
        self.play_time.setText(duration_text(value / 1000))

    def _preview_error(self):
        self.preview_empty.setText('Không phát được video trong cửa sổ.\nBạn vẫn có thể phân tích hoặc mở bằng trình phát trên máy.')
        self.preview_stack.setCurrentIndex(0)

    def _open_selected_video(self):
        ids = self._selected_library_ids()
        if ids:
            record = self._record(ids[0])
            self.controller.open_path(record['path'])

    def _analyze_selected(self):
        ids = self._selected_library_ids()
        if ids:
            self.controller.analyze(ids, deep=True)
            self.nav.setCurrentRow(4)

    def _analyze_combo(self):
        ident = self.analysis_combo.currentData()
        if ident:
            self.analysis_info.setText('Đã thêm vào hàng đợi. Kết quả sẽ cập nhật khi phân tích hoàn tất.')
            self.controller.analyze([ident], deep=self.deep_check.isChecked())

    def _clean_selected(self):
        ids = self._selected_library_ids()
        if ids:
            self.controller.clean(ids, {'remove_sei': self.remove_sei.isChecked(), 'verify': self.verify_clean.isChecked()})
            self.nav.setCurrentRow(4)

    def _rework_downloads(self):
        ids = self._selected_library_ids()
        if not ids:
            self._show_notice('warning', 'Chọn video đã tải về trong thư viện trước khi chỉnh sửa.')
            return
        records = [self._record(ident) for ident in ids]
        if any(not record or record.get('importing') or record.get('error') for record in records):
            self._show_notice('warning', 'Chờ đọc xong thông tin và kiểm tra lỗi của các video đã chọn.')
            return
        if not self.channels:
            self._show_notice('warning', 'Lưu ít nhất một hồ sơ kênh trước khi xuất.')
            return
        self._make_rework_dialog(ids).exec()

    def _make_rework_dialog(self, ids):
        dialog=QDialog(self)
        dialog.setObjectName('reworkDialog')
        dialog.setWindowTitle('Chỉnh sửa video')
        dialog.setWindowIcon(app_icon())
        dialog.resize(860,760)
        dialog.setMinimumSize(700,650)
        self._active_rework_dialog=dialog
        def closed(*_):
            if self._active_rework_dialog is dialog:
                self._active_rework_dialog=None
        dialog.finished.connect(closed)
        lo=QVBoxLayout(dialog)
        lo.setContentsMargins(22,20,22,18)
        lo.setSpacing(12)
        lo.addWidget(label('Chỉnh sửa và xuất video', 'subheading'))
        lo.addWidget(label(f'{len(ids)} video đã chọn. Giữ tệp gốc, xuất thành bản riêng.', 'muted', True))
        channel=QComboBox()
        channel.setObjectName('reworkChannel')
        for record in self.channels:
            channel.addItem(record.get('name') or record['id'],record['id'])
        channel.setCurrentIndex(max(0,channel.findData(self.channel_combo.currentData())))
        row=QHBoxLayout()
        row.addWidget(label('Kênh nhận bản xuất'))
        row.addWidget(channel,1)
        lo.addLayout(row)
        tabs=QTabWidget()
        tabs.setObjectName('reworkSteps')
        lo.addWidget(tabs,1)
        def page(name,icon_name):
            scroll=QScrollArea()
            scroll.setWidgetResizable(True)
            content=QWidget()
            body=QVBoxLayout(content)
            body.setContentsMargins(16,16,16,16)
            body.setSpacing(12)
            scroll.setWidget(content)
            tabs.addTab(scroll,icon(icon_name),name)
            return body
        picture=page('Hình ảnh','image')
        picture.addWidget(label('Giữ đủ cảnh và tốc độ. Chọn cách trình bày phù hợp, không tự đảo cảnh hoặc làm mờ phần hình chính.', 'muted',True))
        image_form=QFormLayout()
        layout=QComboBox()
        layout.setObjectName('reworkLayout')
        layout.addItem('Hình đầy đủ trên nền mờ', 'blur_background')
        layout.addItem('Giữ nguyên bố cục', 'plain')
        layout.addItem('Khung có tiêu đề và chú thích', 'caption_frame')
        image_form.addRow('Bố cục',layout)
        quality=QComboBox()
        quality.setObjectName('reworkQuality')
        quality.addItem('Cao - ưu tiên giữ chi tiết', 'high')
        quality.addItem('Tiêu chuẩn - tệp nhỏ hơn', 'standard')
        image_form.addRow('Chất lượng xuất',quality)
        picture.addLayout(image_form)
        text_toggle=QCheckBox('Thêm tiêu đề hoặc chú thích')
        picture.addWidget(text_toggle)
        text_box=QWidget()
        texts=QFormLayout(text_box)
        texts.setContentsMargins(0,0,0,0)
        title=QLineEdit()
        title.setObjectName('reworkTitle')
        title.setMaxLength(300)
        title.setPlaceholderText('Tiêu đề do bạn viết')
        caption=QPlainTextEdit()
        caption.setObjectName('reworkCaption')
        caption.setMaximumHeight(90)
        caption.setPlaceholderText('Nhận xét hoặc chú thích riêng, tối đa 500 ký tự')
        texts.addRow('Tiêu đề',title)
        texts.addRow('Chú thích',caption)
        text_box.hide()
        text_toggle.toggled.connect(text_box.setVisible)
        picture.addWidget(text_box)
        composition_note=label('Hình chính được giữ đầy đủ; nền mờ chỉ lấp phần trống.', 'muted',True)
        composition_note.setObjectName('reworkCompositionNote')
        picture.addWidget(composition_note)
        picture.addStretch()

        audio_body=page('Âm thanh','audio')
        voice_group=QGroupBox('Lời đọc và giọng AI')
        voice_lo=QVBoxLayout(voice_group)
        speech_note=label('Chép lời, kiểm tra nội dung rồi tạo giọng. Google Filipino cần văn bản Filipino/Tagalog.', 'muted',True)
        speech_note.setObjectName('reworkSpeechStatus')
        voice_lo.addWidget(speech_note)
        source_text=QPlainTextEdit()
        source_text.setObjectName('reworkSourceTranscript')
        source_text.setMaximumHeight(75)
        source_text.setPlaceholderText('Bản chép nguồn. Sửa tên sản phẩm và con số tại đây trước khi dịch sang Filipino.')
        source_text.hide()
        voice_lo.addWidget(source_text)
        transcript=QPlainTextEdit()
        transcript.setObjectName('reworkTranscript')
        transcript.setPlaceholderText('Lời đọc cần giữ lại hoặc thay thế. Hãy kiểm tra bản chép lời trước khi tạo giọng.')
        transcript.setMinimumHeight(90)
        transcript.setMaximumHeight(130)
        voice_lo.addWidget(transcript)
        speech_row=QHBoxLayout()
        transcribe_button=button('Chép lời từ video',name='transcribeButton')
        voice_combo=QComboBox()
        voice_combo.setObjectName('reworkVoiceCombo')
        status=self.speech_status
        for voice in status.get('voices',[]):
            voice_combo.addItem(voice.get('name') or voice['id'],voice['id'])
        if self.library_market.currentData() == 'ph' and voice_combo.findData('google_tl') >= 0:
            voice_combo.setCurrentIndex(voice_combo.findData('google_tl'))
        if not voice_combo.count():
            voice_combo.addItem('Chưa có giọng trên máy', '')
        synth_button=button('Tạo giọng AI',name='synthesizeButton')
        transcribe_button.setEnabled(bool(status.get('asr_available')))
        synth_button.setEnabled(bool(status.get('tts_available')))
        speech_row.addWidget(transcribe_button)
        speech_row.addWidget(voice_combo,1)
        speech_row.addWidget(synth_button)
        voice_lo.addLayout(speech_row)
        translate_button=button('Dịch nguồn sang Filipino',name='translateFilipinoButton')
        translate_button.setIcon(icon('compare'))
        voice_lo.addWidget(translate_button)
        google_note=label('Google nhận văn bản để dịch/tạo giọng; video và tiếng nguồn vẫn xử lý trên máy.', 'muted',True)
        voice_lo.addWidget(google_note)
        if not status.get('asr_available') or not status.get('tts_available'):
            voice_lo.addWidget(label('Bộ giọng/nhận dạng chưa sẵn sàng. Bạn vẫn có thể chọn tệp giọng đã tạo trên máy.', 'muted',True))
        use_voice=QCheckBox('Dùng giọng đọc này thay tiếng gốc')
        use_voice.setObjectName('reworkUseVoice')
        voice_lo.addWidget(use_voice)
        voice_path=QLineEdit()
        voice_path.setObjectName('reworkVoicePath')
        voice_path.setPlaceholderText('Tệp giọng AI hoặc lời đọc của bạn')
        voice_row=QHBoxLayout()
        voice_row.addWidget(voice_path,1)
        def choose_audio(field):
            chosen=QFileDialog.getOpenFileName(dialog,'Chọn âm thanh',field.text(),'Âm thanh (*.wav *.mp3 *.m4a *.aac *.flac *.ogg);;Tất cả tệp (*)')[0]
            if chosen:
                field.setText(chosen)
        voice_row.addWidget(button('Chọn...',lambda:choose_audio(voice_path)))
        listen=button('Nghe thử',lambda:self.controller.open_path(voice_path.text().strip()) if voice_path.text().strip() else None)
        voice_row.addWidget(listen)
        voice_lo.addLayout(voice_row)
        voice_fit=QComboBox()
        voice_fit.setObjectName('reworkVoiceFit')
        voice_fit.addItem('Giữ nhịp đọc; báo lỗi nếu lời dài hơn video','pad')
        voice_fit.addItem('Căn lời đọc vừa video trong giới hạn cho phép','fit')
        voice_lo.addWidget(voice_fit)
        voice_gain=QDoubleSpinBox()
        voice_gain.setObjectName('reworkVoiceGain')
        voice_gain.setRange(0,2);voice_gain.setSingleStep(.1);voice_gain.setValue(1)
        source_gain=QDoubleSpinBox()
        source_gain.setObjectName('reworkSourceGain')
        source_gain.setRange(0,2);source_gain.setSingleStep(.1);source_gain.setValue(1)
        gains=QFormLayout()
        gains.addRow('Âm lượng giọng mới',voice_gain)
        gains.addRow('Âm lượng tiếng gốc',source_gain)
        voice_lo.addLayout(gains)
        duck_note=label('Giữ tiếng gốc. Khi dùng giọng AI, mặc định tắt toàn bộ tiếng gốc; thêm nhạc riêng bên dưới nếu cần.', 'muted',True)
        voice_lo.addWidget(duck_note)
        def voice_toggled(checked):
            source_gain.setValue(0 if checked else 1)
            duck_note.setText('Thay toàn bộ tiếng gốc; thêm nhạc riêng nếu cần. Bạn có thể tăng lại tiếng gốc bằng ô âm lượng.' if checked else 'Giữ tiếng gốc và trộn thêm các tệp bạn chọn.')
        use_voice.toggled.connect(voice_toggled)
        voice_path.textChanged.connect(lambda text: use_voice.setChecked(bool(text.strip())))
        audio_body.addWidget(voice_group)
        mix_group=QGroupBox('Nhạc nền và hiệu ứng')
        mix_lo=QVBoxLayout(mix_group)
        mix_lo.addWidget(label('Thêm tối đa 8 tệp. Mức 1,0 là âm lượng gốc của tệp; nên hạ nhạc nền để nghe rõ lời.', 'muted',True))
        mix_table=table(['Tệp âm thanh','Âm lượng','Vào (giây)','Lặp','Tăng dần','Giảm dần'],'reworkMixTable',True)
        mix_table.setSelectionMode(QAbstractItemView.SingleSelection)
        mix_table.setMinimumHeight(150)
        mix_table.setMaximumHeight(210)
        mix_table.setColumnWidth(0,220)
        for col in range(1,6):mix_table.setColumnWidth(col,85)
        mix_lo.addWidget(mix_table)
        def add_mix():
            if mix_table.rowCount()>=8:
                speech_note.setText('Mỗi bản xuất hỗ trợ tối đa 8 tệp âm thanh bổ sung.')
                return
            paths=QFileDialog.getOpenFileNames(dialog,'Thêm nhạc hoặc hiệu ứng','','Âm thanh (*.wav *.mp3 *.m4a *.aac *.flac *.ogg);;Tất cả tệp (*)')[0]
            for path in paths[:8-mix_table.rowCount()]:
                row=mix_table.rowCount();mix_table.insertRow(row)
                for col,value in enumerate([path,'0.2','0','Không','0.3','0.5']):
                    item=QTableWidgetItem(value);item.setToolTip(value);mix_table.setItem(row,col,item)
                mix_table.selectRow(row)
        mix_row=QHBoxLayout()
        mix_row.addWidget(button('Thêm âm thanh',add_mix,name='addMixButton'))
        mix_row.addWidget(button('Bỏ tệp đã chọn',lambda:mix_table.removeRow(mix_table.currentRow()) if mix_table.currentRow()>=0 else None))
        mix_row.addStretch();mix_lo.addLayout(mix_row)
        audio_body.addWidget(mix_group)
        audio_body.addStretch()

        export=page('Xuất','export')
        export.addWidget(label('Giữ kích thước và nhịp hình nguồn là lựa chọn mặc định. Chỉ cắt đoạn khi bạn chủ động nhập mốc thời gian.', 'muted',True))
        form=QFormLayout()
        resolution=QComboBox();resolution.setObjectName('reworkResolution')
        for text,value in [('Giữ kích thước nguồn','keep'),('540 × 960','540x960'),('720 × 1280','720x1280'),('1080 × 1920','1080x1920')]:resolution.addItem(text,value)
        fps=QComboBox();fps.setObjectName('reworkFps')
        for text,value in [('Giữ nhịp hình nguồn','keep'),('25 fps',25),('30 fps',30)]:fps.addItem(text,value)
        start=QDoubleSpinBox();start.setObjectName('reworkStart');start.setRange(0,1800);start.setDecimals(3);start.setSuffix(' giây')
        end=QLineEdit();end.setObjectName('reworkEnd');end.setPlaceholderText('Để trống để dùng đến hết video')
        form.addRow('Kích thước',resolution);form.addRow('Nhịp hình',fps);form.addRow('Bắt đầu',start);form.addRow('Kết thúc (giây)',end)
        export.addLayout(form)
        advanced=QGroupBox('Phụ đề và âm thanh thay thế có sẵn')
        adv=QVBoxLayout(advanced)
        for key,heading,name,file_filter in [('audio_path','Thay toàn bộ tiếng bằng tệp','reworkAudio','Âm thanh (*.wav *.mp3 *.m4a *.aac *.flac *.ogg);;Tất cả tệp (*)'),('subtitles_path','Phụ đề SRT','reworkSubtitles','Phụ đề (*.srt);;Tất cả tệp (*)')]:
            row=QHBoxLayout();row.addWidget(label(heading))
            field=QLineEdit();field.setObjectName(name);field.setPlaceholderText('Không dùng nếu để trống');row.addWidget(field,1)
            def choose(checked=False,field=field,file_filter=file_filter):
                path=QFileDialog.getOpenFileName(dialog,'Chọn tệp',field.text(),file_filter)[0]
                if path:field.setText(path)
            row.addWidget(button('Chọn...',choose));adv.addLayout(row)
        export.addWidget(advanced)
        strip_sei=QCheckBox('Bỏ nhãn encoder / SEI khi bộ kiểm tra cho phép');strip_sei.setObjectName('reworkStripSei');strip_sei.setChecked(True)
        compare=QCheckBox('Tự đối chiếu nguồn với bản xuất');compare.setObjectName('reworkCompare');compare.setChecked(True)
        export.addWidget(strip_sei);export.addWidget(compare)
        export.addWidget(label('Bản xuất được giải mã kiểm tra, tệp nguồn giữ nguyên. Kết quả đo không phải quyết định đăng video của Shopee.', 'muted',True))
        export.addStretch()
        error=label('','notice',True);error.setObjectName('reworkError');error.hide();lo.addWidget(error)
        footer=QHBoxLayout()
        back=button('Quay lại',lambda:tabs.setCurrentIndex(max(0,tabs.currentIndex()-1)))
        back.setIcon(icon('back'))
        next_button=button('Tiếp theo',lambda:tabs.setCurrentIndex(min(2,tabs.currentIndex()+1)))
        next_button.setIcon(icon('next'))
        step_label=label('','muted')
        footer.addWidget(back);footer.addWidget(next_button);footer.addWidget(step_label);footer.addStretch()
        footer.addWidget(button('Hủy',dialog.reject))
        submit=button('Chỉnh sửa và xuất',primary=True,name='reworkSubmit')
        footer.addWidget(submit);lo.addLayout(footer)
        def step_changed(index):
            back.setEnabled(index>0);next_button.setVisible(index<2);step_label.setText(f'Bước {index+1} / 3')
        tabs.currentChanged.connect(step_changed);step_changed(0)
        def update_note():
            if layout.currentData()=='blur_background':composition_note.setText('Giữ đủ hình phía trước, dùng bản mờ làm nền. Không tự đảo hoặc cắt cảnh.')
            elif layout.currentData()=='caption_frame':composition_note.setText('Giữ đủ hình trong vùng giữa; tiêu đề trên và chú thích dưới.')
            else:composition_note.setText('Giữ bố cục nguồn; chỉ áp dụng các chỉnh sửa bạn đã chọn.')
        layout.currentIndexChanged.connect(update_note)
        def transcribe():
            controls=dialog._speech
            controls['transcribe_jobs']=set()
            controls['transcribe_revision']=transcript.document().revision()
            jobs=self.controller.transcribe([ids[0]],{'language':self.library_language.currentData()})
            controls['transcribe_jobs']=set(jobs or [])
            speech_note.setText('Đã xếp hàng chép lời. Chờ kết quả, sau đó kiểm tra và sửa câu chữ trước khi tạo giọng.' if jobs else 'Chưa xếp được tác vụ chép lời. Kiểm tra thông báo của ứng dụng.')
        def synthesize():
            text=transcript.toPlainText().strip()
            if not text:
                speech_note.setText('Nhập hoặc chép lời đọc trước khi tạo giọng AI.')
                return
            controls=dialog._speech
            if voice_combo.currentData()=='google_tl' and not controls.get('google_ready'):
                speech_note.setText('Văn bản đã có từ giọng khác. Dịch sang Filipino hoặc nhập lại kịch bản Filipino đã kiểm tra trước khi tạo giọng Google.')
                return
            controls['voice_job']=None
            controls['voice_revision']=transcript.document().revision()
            controls['voice_selection']=voice_combo.currentData()
            controls['voice_path_before']=voice_path.text()
            job=self.controller.synthesize(text,{'voice_id':voice_combo.currentData(),'speed':1.0})
            controls['voice_job']=job
            speech_note.setText('Đã xếp hàng tạo giọng. Bạn có thể tiếp tục chọn hình và nhạc trong lúc chờ.' if job else 'Chưa xếp được tác vụ tạo giọng. Kiểm tra thông báo của ứng dụng.')
        def translate():
            controls=dialog._speech
            text=source_text.toPlainText().strip() or transcript.toPlainText().strip()
            if not text:
                speech_note.setText('Chép lời từ video hoặc nhập văn bản nguồn trước khi dịch.')
                return
            if not source_text.toPlainText().strip():
                source_text.setPlainText(text)
            controls['translation_job']=None
            controls['translation_revision']=transcript.document().revision()
            controls['translation_source']=text
            job=self.controller.translate_script(text,{'source_language':self.library_language.currentData(),'target_language':'tl'})
            controls['translation_job']=job
            speech_note.setText('Đang dịch văn bản sang Filipino. Kiểm tra bản dịch trước khi tạo giọng Google.' if job else 'Chưa xếp được bản dịch. Kiểm tra kết nối và thông báo của ứng dụng.')
        transcribe_button.clicked.connect(transcribe);synth_button.clicked.connect(synthesize)
        translate_button.clicked.connect(translate)
        dialog._speech={'transcript':transcript,'note':speech_note,'voice_path':voice_path,'ids':list(ids),
            'use_voice':use_voice,'voice_combo':voice_combo,'transcribe_jobs':set(),'voice_job':None,
            'generated_voice_path':'','generated_voice_revision':None,'source_text':source_text,
            'translation_job':None,'translation_source':'','translation_revision':None,'google_ready':True}
        def voice_selected():
            google=voice_combo.currentData()=='google_tl'
            source_text.setVisible(google)
            translate_button.setVisible(google)
            google_note.setVisible(google)
            dialog._speech['google_ready']=not google or not bool(transcript.toPlainText().strip())
            if dialog._speech['generated_voice_path'] and dialog._speech.get('voice_selection')!=voice_combo.currentData():
                use_voice.setChecked(False)
            transcript.setPlaceholderText('Văn bản Filipino / Tagalog sẽ được giọng Google đọc. Chép lời rồi dịch hoặc nhập kịch bản Filipino đã kiểm tra.' if google else 'Lời đọc tiếng Việt cần kiểm tra trước khi tạo giọng offline.')
            synth_button.setEnabled(bool(voice_combo.currentData()))
            if google:
                speech_note.setText('Google Filipino online: đọc và sửa bản dịch Filipino trước khi tạo giọng. Văn bản được gửi tới Google.')
            elif dialog._speech['generated_voice_path']:
                speech_note.setText('Đã đổi lựa chọn giọng. Tạo lại và nghe giọng mới trước khi dùng cho bản xuất.')
        voice_combo.currentIndexChanged.connect(voice_selected)
        voice_selected()
        def script_changed():
            controls=dialog._speech
            if voice_combo.currentData()=='google_tl':
                controls['google_ready']=True
            if controls['generated_voice_path'] and controls['generated_voice_path']==voice_path.text() and controls['generated_voice_revision']!=transcript.document().revision():
                use_voice.setChecked(False)
                speech_note.setText('Lời đọc đã thay đổi. Tạo lại giọng AI trước khi dùng giọng này cho bản xuất.')
        transcript.textChanged.connect(script_changed)
        def source_changed():
            if voice_combo.currentData()=='google_tl':
                dialog._speech['google_ready']=False
                use_voice.setChecked(False)
                speech_note.setText('Nguồn đã thay đổi. Dịch lại hoặc đối chiếu và sửa bản Filipino trước khi tạo giọng Google.')
        source_text.textChanged.connect(source_changed)
        def submit_rework():
            try:
                raw_end=end.text().strip().replace(',','.')
                stop=float(raw_end) if raw_end else None
                if stop is not None and (not math.isfinite(stop) or stop<=start.value()):raise ValueError('Điểm kết thúc phải lớn hơn bắt đầu.')
                text=caption.toPlainText().strip()
                if len(text)>500:raise ValueError('Chú thích tối đa 500 ký tự.')
                layers=[]
                for row in range(mix_table.rowCount()):
                    values=[mix_table.item(row,col).text().strip() if mix_table.item(row,col) else '' for col in range(6)]
                    numbers=[float(values[col].replace(',','.')) for col in (1,2,4,5)]
                    if not all(math.isfinite(n) for n in numbers):raise ValueError('Thông số âm thanh phải là số hữu hạn.')
                    if not 0<=numbers[0]<=2 or not 0<=numbers[1]<=1800 or not all(0<=n<=10 for n in numbers[2:]):raise ValueError('Âm lượng 0-2, mốc vào 0-1800 giây, tăng/giảm dần 0-10 giây.')
                    loop=values[3].casefold() in ('có','co','yes','true','1')
                    layers.append({'path':values[0],'gain':numbers[0],'start':numbers[1],'loop':loop,'fade_in':numbers[2],'fade_out':numbers[3]})
                voice_file=voice_path.text().strip() if use_voice.isChecked() else ''
                if use_voice.isChecked() and not voice_file:raise ValueError('Tạo hoặc chọn tệp giọng đọc trước khi xuất.')
                options={'layout':layout.currentData(),'title':title.text().strip(),'caption':text,
                    'audio_path':dialog.findChild(QLineEdit,'reworkAudio').text().strip(),
                    'subtitles_path':dialog.findChild(QLineEdit,'reworkSubtitles').text().strip(),
                    'trim_start':start.value(),'trim_end':stop,'resolution':resolution.currentData(),'fps':fps.currentData(),
                    'strip_encoder_sei':strip_sei.isChecked(),'auto_compare':compare.isChecked(),'quality':quality.currentData(),
                    'audio_mix':layers,'source_audio_gain':source_gain.value(),'voice_path':voice_file,
                    'voice_gain':voice_gain.value(),'voice_fit':voice_fit.currentData(),'duck_original':True}
                submit.setEnabled(False)
                jobs=self.controller.rework_downloads(ids,channel.currentData(),options)
                if jobs:dialog.accept();self.nav.setCurrentRow(4)
                else:error.setText(self.notice.text() or 'Kiểm tra lại nguồn và tùy chọn xuất.');error.show();submit.setEnabled(True)
            except (ValueError,TypeError) as exc:
                error.setText(str(exc));error.show();submit.setEnabled(True)
        submit.clicked.connect(submit_rework)
        return dialog

    def _transcription_ready(self, result):
        dialog=self._active_rework_dialog
        if dialog is None:return
        try:
            controls=dialog._speech
            job_id=result.get('job_id')
            if not job_id or job_id not in controls['transcribe_jobs']:return
            controls['transcribe_jobs'].discard(job_id)
            controls['source_text'].setPlainText(str(result.get('transcript') or ''))
            if controls['transcribe_revision']!=controls['transcript'].document().revision():
                controls['note'].setText('Chép lời đã xong nhưng bạn đã sửa nội dung. Giữ bản đang viết; kết quả chép lời được lưu trong Lịch sử.')
                return
            text=str(result.get('transcript') or '')
            if controls['voice_combo'].currentData()=='google_tl':
                controls['note'].setText('Đã chép nguồn. Kiểm tra phần nguồn rồi bấm Dịch nguồn sang Filipino; không dùng văn bản tiếng Việt làm giọng Filipino.' if text.strip() else 'Không nhận được lời nói rõ. Nhập kịch bản Filipino đã kiểm tra hoặc nhập lời nguồn để dịch.')
            else:
                controls['transcript'].setPlainText(text)
                controls['note'].setText('Đã chép lời. Kiểm tra và sửa nội dung rồi bấm Tạo giọng AI.' if text.strip() else 'Không nhận được lời nói rõ ràng. Bạn có thể nhập lời đọc trực tiếp.')
        except RuntimeError:
            self._active_rework_dialog=None

    def _translation_ready(self, result):
        dialog=self._active_rework_dialog
        if dialog is None:return
        try:
            controls=dialog._speech
            if not result.get('job_id') or result['job_id']!=controls.get('translation_job'):return
            controls['translation_job']=None
            current_source=controls['source_text'].toPlainText().strip() or controls['transcript'].toPlainText().strip()
            if controls['voice_combo'].currentData()!='google_tl' or controls['translation_revision']!=controls['transcript'].document().revision() or current_source!=controls['translation_source']:
                controls['note'].setText('Bản dịch đã lưu trong Lịch sử; giữ phần bạn đang sửa vì nội dung hoặc giọng đã thay đổi.')
                return
            text=str(result.get('text') or result.get('translated_text') or '').strip()
            if text:
                controls['transcript'].setPlainText(text)
                controls['note'].setText('Đã có bản dịch Filipino. Đối chiếu nguồn, sửa tên sản phẩm/con số rồi bấm Tạo giọng AI.')
            else:
                controls['note'].setText('Chưa nhận được bản dịch. Giữ nguồn và thử lại khi kết nối sẵn sàng.')
        except RuntimeError:
            self._active_rework_dialog=None

    def _voice_ready(self,result):
        dialog=self._active_rework_dialog
        if dialog is None:return
        try:
            controls=dialog._speech
            job_id=result.get('job_id')
            if not job_id or job_id!=controls['voice_job']:return
            controls['voice_job']=None
            if controls['voice_revision']!=controls['transcript'].document().revision() or controls['voice_selection']!=controls['voice_combo'].currentData() or controls['voice_path_before']!=controls['voice_path'].text():
                controls['note'].setText('Giọng đã tạo theo thiết lập trước đó, chưa gắn vào bản xuất vì bạn đã sửa lời hoặc đổi tệp/giọng. Tạo lại giọng theo nội dung hiện tại; tệp cũ được lưu trong Lịch sử.')
                return
            path=str(result.get('output') or result.get('voice_path') or '')
            controls['voice_path'].setText(path)
            controls['generated_voice_path']=path
            controls['generated_voice_revision']=controls['transcript'].document().revision()
            controls['note'].setText('Giọng đã tạo. Nghe thử và kiểm tra trước khi xuất video.')
        except RuntimeError:
            self._active_rework_dialog=None

    def _batch_export(self):
        ids = self._selected_library_ids()
        if not ids:
            self._show_notice('warning', 'Chọn video trong thư viện trước khi xuất theo hồ sơ kênh.')
            return
        if not self.channels:
            self._show_notice('warning', 'Tạo hoặc lưu hồ sơ kênh trước khi xuất hàng loạt.')
            return
        records = [self._record(ident) for ident in ids]
        if any(not record or record.get('importing') or record.get('error') for record in records):
            self._show_notice('warning', 'Chờ đọc xong thông tin và kiểm tra lỗi của các video đã chọn.')
            return
        dialog = self._make_batch_dialog(ids)
        dialog.exec()

    def _make_batch_dialog(self, ids):
        dialog = QDialog(self)
        dialog.setObjectName('batchDialog')
        dialog.setWindowTitle('Xuất theo hồ sơ kênh')
        dialog.resize(720, 650)
        dialog.setMinimumSize(590, 560)
        lo = QVBoxLayout(dialog)
        lo.setContentsMargins(22, 22, 22, 18)
        lo.setSpacing(12)
        lo.addWidget(label('Xuất video cho các kênh', 'subheading'))
        lo.addWidget(label(f'Đã chọn {len(ids)} video nguồn. Mỗi video được xuất riêng cho từng kênh đã chọn.', 'muted', True))
        lo.addWidget(label('Bản xuất dùng các cài đặt hình ảnh, âm thanh và phụ đề đã lưu của kênh. Danh sách cảnh trong bản dựng đã lưu không được dùng cho tác vụ này.', 'muted', True))
        channel_area = QScrollArea()
        channel_area.setWidgetResizable(True)
        channel_area.setMaximumHeight(170)
        channel_area.setMinimumHeight(95)
        channel_content = QWidget()
        channel_layout = QVBoxLayout(channel_content)
        channel_layout.setContentsMargins(0, 0, 4, 0)
        channel_layout.setSpacing(6)
        checks = []
        for channel in self.channels:
            check = QCheckBox(channel.get('name') or channel['id'])
            check.setObjectName('batchChannel_' + channel['id'])
            check.setChecked(True)
            check.setProperty('channelId', channel['id'])
            check.setAccessibleName('Xuất cho kênh ' + (channel.get('name') or channel['id']))
            channel_layout.addWidget(check)
            recipe = channel.get('recipe') or {}
            if recipe:
                resolution = recipe.get('resolution', 'keep')
                frame_rate = recipe.get('fps', 'keep')
                detail = 'Đã lưu cấu hình: ' + ('giữ kích thước nguồn' if resolution == 'keep' else str(resolution))
                detail += ', ' + ('giữ nhịp hình nguồn' if frame_rate == 'keep' else f'{frame_rate} fps')
            else:
                detail = 'Chưa lưu cấu hình, dùng mặc định'
            channel_layout.addWidget(label(detail, 'muted', True))
            checks.append(check)
        channel_layout.addStretch()
        channel_area.setWidget(channel_content)
        lo.addWidget(channel_area)
        form = QFormLayout()
        form.setSpacing(10)
        template = QLineEdit('{name} - {channel}')
        template.setObjectName('batchTitleTemplate')
        template.setAccessibleName('Mẫu tiêu đề bản xuất')
        template.setMaxLength(300)
        template.setToolTip('Chỉ hỗ trợ {name} là tên video và {channel} là tên kênh. Có thể để trống để không chèn tiêu đề.')
        form.addRow('Mẫu tiêu đề', template)
        start = QDoubleSpinBox()
        start.setObjectName('batchStart')
        start.setRange(0, 1800)
        start.setDecimals(3)
        start.setSuffix(' giây')
        start.setAccessibleName('Điểm bắt đầu của mỗi video')
        form.addRow('Bắt đầu mỗi video', start)
        end = QLineEdit()
        end.setObjectName('batchEnd')
        end.setAccessibleName('Điểm kết thúc của mỗi video')
        end.setPlaceholderText('Để trống để dùng đến hết từng video')
        form.addRow('Kết thúc (giây)', end)
        lo.addLayout(form)
        lo.addWidget(label('Các mốc cắt áp dụng cho mọi video đã chọn. Nếu một video quá ngắn hoặc cấu hình không hợp lệ, chưa có tác vụ nào được thêm.', 'muted', True))
        auto_compare = QCheckBox('Tự đối chiếu nguồn với từng bản xuất sau khi hoàn tất')
        auto_compare.setObjectName('batchCompareCheck')
        auto_compare.setChecked(True)
        lo.addWidget(auto_compare)
        count = label('', 'subheading', True)
        count.setObjectName('batchPlannedCount')
        lo.addWidget(count)
        error = label('', 'notice', True)
        error.setObjectName('batchError')
        error.hide()
        lo.addWidget(error)
        lo.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        submit = buttons.button(QDialogButtonBox.Ok)
        submit.setText('Thêm vào hàng đợi')
        submit.setObjectName('batchSubmit')
        submit.setProperty('primary', True)
        buttons.button(QDialogButtonBox.Cancel).setText('Hủy')
        buttons.rejected.connect(dialog.reject)
        lo.addWidget(buttons)

        def update_count():
            selected = sum(check.isChecked() for check in checks)
            total = len(ids) * selected
            count.setText(f'{len(ids)} video × {selected} kênh = {total} bản xuất' + (' (tối đa 200)' if total > 200 else ''))
            submit.setEnabled(0 < total <= 200)

        def show_error(message):
            error.setText(message)
            error.show()

        def submit_batch():
            try:
                fields = list(Formatter().parse(template.text()))
                if any(name is not None and (name not in ('name', 'channel') or spec or conversion) for _, name, spec, conversion in fields):
                    raise ValueError('Mẫu tiêu đề chỉ hỗ trợ {name} và {channel}, không có định dạng bổ sung.')
                raw_end = end.text().strip().replace(',', '.')
                end_value = float(raw_end) if raw_end else None
                if end_value is not None and (not math.isfinite(end_value) or end_value <= start.value()):
                    raise ValueError('Điểm kết thúc phải là số lớn hơn điểm bắt đầu.')
                channel_ids = [check.property('channelId') for check in checks if check.isChecked()]
                if not channel_ids or len(ids) * len(channel_ids) > 200:
                    raise ValueError('Chọn ít nhất một kênh, tối đa 200 bản xuất mỗi lần.')
                submit.setEnabled(False)
                jobs = self.controller.render_batch(ids, channel_ids, {'title_template': template.text().strip(),
                    'trim_start': start.value(), 'trim_end': end_value, 'auto_compare': auto_compare.isChecked()})
                if jobs:
                    dialog.accept()
                    self.nav.setCurrentRow(4)
                else:
                    show_error(self.notice.text() or 'Chưa tạo được tác vụ. Kiểm tra tệp nguồn và cấu hình kênh.')
                    update_count()
            except (ValueError, TypeError) as exc:
                show_error(str(exc))
                update_count()
        buttons.accepted.connect(submit_batch)
        for check in checks:
            check.toggled.connect(update_count)
        update_count()
        return dialog

    def _fill_tree(self, tree, data):
        tree.clear()
        def add(parent, key, value):
            if isinstance(value, (dict, list)):
                item = QTreeWidgetItem([str(key), f'{len(value)} mục'])
                parent.addChild(item) if isinstance(parent, QTreeWidgetItem) else parent.addTopLevelItem(item)
                for child_key, child_value in (value.items() if isinstance(value, dict) else enumerate(value)):
                    add(item, child_key, child_value)
            else:
                text = 'Có' if value is True else 'Không' if value is False else '' if value is None else str(value)
                item = QTreeWidgetItem([str(key), text])
                item.setToolTip(1, text)
                parent.addChild(item) if isinstance(parent, QTreeWidgetItem) else parent.addTopLevelItem(item)
        for key, value in data.items():
            add(tree, key, value)
        tree.expandToDepth(1)

    def _analysis_ready(self, result):
        self.analysis_result = result
        source = result.get('source', '')
        if isinstance(source, list):
            source = ', '.join(Path(x).name for x in source)
        else:
            source = Path(str(source)).name
        self.analysis_info.setText(f'Đã phân tích: {source}. Mở báo cáo để xem bảng đầy đủ và bằng chứng hex.')
        self._fill_tree(self.analysis_tree, {'Tổng hợp': result.get('summary', {}), 'Phép đo': result.get('metrics', {}), 'Tệp bằng chứng': result.get('artifacts', [])})
        self.analysis_report_button.setEnabled(bool(result.get('report_html')))
        self.analysis_json_button.setEnabled(bool(result.get('report_json')))

    def _compare(self):
        a, b = self.compare_a.currentData(), self.compare_b.currentData()
        if not a or not b:
            return
        if a == b:
            self._show_notice('warning', 'Hãy chọn hai tệp khác nhau để đối chiếu.')
            return
        self.compare_info.setText('Đang chờ đối chiếu. Tiến độ chi tiết nằm trong Hàng đợi.')
        self.controller.compare(a, b, {'full_decode': self.full_decode.isChecked(), 'quality': self.quality_check.isChecked()})

    def _comparison_ready(self, result):
        self.comparison_result = result
        self.compare_info.setText('Đã đối chiếu. Các giá trị bên dưới mô tả hai tệp, không phải điểm chấp nhận của Shopee.')
        self._fill_tree(self.compare_tree, {'Tổng hợp': result.get('summary', {}), 'Phép đo': result.get('metrics', {})})
        self.compare_report_button.setEnabled(bool(result.get('report_html')))

    def _open_result(self, result, key):
        if result and result.get(key):
            self.controller.open_path(result[key])

    def _append_segment(self, record, start=0, end=None):
        row = self.segment_table.rowCount()
        self.segment_table.insertRow(row)
        name = QTableWidgetItem(record.get('name') or Path(record.get('path', '')).name)
        name.setData(Qt.UserRole, record['id'])
        name.setFlags(name.flags() & ~Qt.ItemIsEditable)
        name.setToolTip(record.get('path', ''))
        self.segment_table.setItem(row, 0, name)
        self.segment_table.setItem(row, 1, QTableWidgetItem(str(start)))
        self.segment_table.setItem(row, 2, QTableWidgetItem('' if end is None else str(end)))
        self.segment_table.selectRow(row)

    def _add_selected_segments(self):
        for ident in self._selected_library_ids():
            record = self._record(ident)
            if record:
                self._append_segment(record)
        self.nav.setCurrentRow(3)

    def _choose_segment(self):
        if not self.library:
            self._show_notice('warning', 'Thêm video vào thư viện trước khi dựng phiên bản.')
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Chọn video làm cảnh')
        dialog.resize(550, 400)
        lo = QVBoxLayout(dialog)
        listing = QListWidget()
        listing.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for record in self.library:
            listing.addItem(record.get('name') or Path(record['path']).name)
            listing.item(listing.count() - 1).setData(Qt.UserRole, record['id'])
        lo.addWidget(listing)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Thêm cảnh')
        buttons.button(QDialogButtonBox.Cancel).setText('Hủy')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        lo.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            for item in listing.selectedItems():
                record = self._record(item.data(Qt.UserRole))
                if record:
                    self._append_segment(record)

    def _remove_segment(self):
        for row in sorted({x.row() for x in self.segment_table.selectedIndexes()}, reverse=True):
            self.segment_table.removeRow(row)

    def _move_segment(self, direction):
        row = self.segment_table.currentRow()
        target = row + direction
        if row < 0 or not 0 <= target < self.segment_table.rowCount():
            return
        for col in range(self.segment_table.columnCount()):
            source_item = self.segment_table.takeItem(row, col)
            target_item = self.segment_table.takeItem(target, col)
            self.segment_table.setItem(row, col, target_item)
            self.segment_table.setItem(target, col, source_item)
        self.segment_table.selectRow(target)

    def _recipe(self):
        segments = []
        for row in range(self.segment_table.rowCount()):
            item = self.segment_table.item(row, 0)
            start = float(self.segment_table.item(row, 1).text().strip().replace(',', '.') or 0)
            raw_end = self.segment_table.item(row, 2).text().strip().replace(',', '.')
            end = float(raw_end) if raw_end else None
            if start < 0 or (end is not None and end <= start):
                raise ValueError(f'Cảnh {row + 1}: thời gian kết thúc phải lớn hơn bắt đầu, bắt đầu không âm.')
            segments.append({'id': item.data(Qt.UserRole), 'start': start, 'end': end})
        return {'channel_id': self.channel_combo.currentData(), 'title': self.title_input.text().strip(), 'resolution': self.resolution_combo.currentData(), 'fps': self.fps_combo.currentData(), 'speed': self.speed_spin.value(), 'volume': self.volume_spin.value(), 'mute': self.mute_check.isChecked(), 'audio_path': self.audio_input.text().strip(), 'subtitles_path': self.subtitle_input.text().strip(), 'fit': self.fit_combo.currentData(), 'segments': segments}

    def _render(self):
        try:
            recipe = self._recipe()
            if not recipe['segments']:
                self._show_notice('warning', 'Thêm ít nhất một cảnh vào danh sách trước khi xuất.')
                return
            self.controller.render([x['id'] for x in recipe['segments']], recipe)
            self.nav.setCurrentRow(4)
        except ValueError as error:
            self._show_notice('warning', str(error))

    def _save_recipe(self):
        channel = next((x for x in self.channels if x['id'] == self.channel_combo.currentData()), None)
        if channel:
            try:
                recipe = self._recipe()
                self.controller.save_channel({**channel, 'recipe': recipe})
                self._show_notice('info', 'Đã lưu cấu hình dựng cho kênh.')
            except ValueError as error:
                self._show_notice('warning', str(error))

    def _channel_recipe_changed(self):
        channel = next((x for x in self.channels if x['id'] == self.channel_combo.currentData()), None)
        if not channel:
            return
        recipe = channel.get('recipe', {})
        self.title_input.setText(recipe.get('title', ''))
        for widget, key, fallback in [(self.resolution_combo, 'resolution', 'keep'), (self.fps_combo, 'fps', 'keep'), (self.fit_combo, 'fit', 'pad')]:
            index = widget.findData(recipe.get(key, fallback))
            widget.setCurrentIndex(max(0, index))
        self.speed_spin.setValue(float(recipe.get('speed', 1)))
        self.volume_spin.setValue(float(recipe.get('volume', 1)))
        self.mute_check.setChecked(bool(recipe.get('mute', False)))
        self.audio_input.setText(recipe.get('audio_path', ''))
        self.subtitle_input.setText(recipe.get('subtitles_path', ''))
        if recipe.get('segments'):
            self.segment_table.setRowCount(0)
            for segment in recipe['segments']:
                record = self._record(segment.get('id'))
                if record:
                    self._append_segment(record, segment.get('start', 0), segment.get('end'))

    def _choose_audio(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Chọn giọng hoặc nhạc thay thế', '', 'Âm thanh (*.wav *.mp3 *.m4a *.aac *.flac *.ogg);;Tất cả tệp (*)')
        if path:
            self.audio_input.setText(path)

    def _choose_subtitle(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Chọn phụ đề', '', 'Phụ đề SRT (*.srt)')
        if path:
            self.subtitle_input.setText(path)

    def _job_changed(self, job):
        self.jobs[job['id']] = dict(job)
        row = next((row for row in range(self.job_table.rowCount())
                    if self.job_table.item(row, 0) and self.job_table.item(row, 0).data(Qt.UserRole) == job['id']), self.job_table.rowCount())
        blocked = self.job_table.blockSignals(True)
        try:
            if row == self.job_table.rowCount():
                self.job_table.insertRow(row)
            values = [job.get('label') or KINDS.get(job.get('kind'), job.get('kind', '')), STATUSES.get(job.get('status'), job.get('status', '')), '', job.get('message', '')]
            for col, value in enumerate(values):
                item = self.job_table.item(row, col)
                if item is None:
                    item = QTableWidgetItem()
                    self.job_table.setItem(row, col, item)
                item.setText(str(value))
                item.setData(Qt.UserRole, job['id'])
                item.setToolTip(str(value))
            progress = self.job_table.cellWidget(row, 2)
            if progress is None:
                progress = QProgressBar()
                progress.setRange(0, 100)
                self.job_table.setCellWidget(row, 2, progress)
            progress.setValue(max(0, min(100, int(job.get('progress') or 0))))
            if not self.job_table.selectedItems():
                self.job_table.selectRow(row)
        finally:
            self.job_table.blockSignals(blocked)
        self._selected_job_changed()

    def _selected_job(self):
        ids = self._ids(self.job_table)
        return self.jobs.get(ids[0]) if ids else None

    def _selected_job_changed(self):
        job = self._selected_job()
        self.cancel_button.setEnabled(bool(job and job.get('status') in ('queued', 'running')))
        self.retry_button.setEnabled(bool(job and job.get('status') in ('failed', 'cancelled')))
        result = job.get('result', {}) if job else {}
        self.job_report_button.setEnabled(bool(result.get('report_html')))
        summary = result.get('summary')
        detail = job.get('message', '') if job else ''
        if summary:
            detail += '\n\n' + json.dumps(summary, ensure_ascii=False, indent=2)
        elif result.get('item'):
            detail += '\n' + result['item'].get('name', '')
        self.job_details.setPlainText(detail)

    def _cancel_job(self):
        for ident in self._ids(self.job_table):
            if self.jobs.get(ident, {}).get('status') in ('queued', 'running'):
                self.controller.cancel_job(ident)

    def _retry_job(self):
        for ident in self._ids(self.job_table):
            if self.jobs.get(ident, {}).get('status') in ('failed', 'cancelled'):
                self.controller.retry_job(ident)

    def _open_job_report(self):
        job = self._selected_job()
        if job:
            self._open_result(job.get('result'), 'report_html')

    def _history_changed(self, records):
        self.history = list(records)
        selected = self._ids(self.history_table)
        self.history_table.setRowCount(len(self.history))
        for row, record in enumerate(reversed(self.history)):
            kind = KINDS.get(record.get('kind'), record.get('kind', ''))
            channel = record.get('channel_name', '')
            values = [str(record.get('created_at', '')).replace('T', ' ')[:19], kind + (f' / {channel}' if channel else ''), STATUSES.get(record.get('status'), record.get('status', '')), Path(str(record.get('output') or '')).name]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, record['id'])
                item.setToolTip(str(record.get('message') or record.get('output') or ''))
                self.history_table.setItem(row, col, item)
            if record['id'] in selected:
                self.history_table.selectRow(row)
        if self.history and not self.history_table.selectedItems():
            self.history_table.selectRow(0)
        self._selected_history_changed()

    def _selected_history(self):
        ids = self._ids(self.history_table)
        return next((x for x in self.history if ids and x['id'] == ids[0]), None)

    def _selected_history_changed(self):
        record = self._selected_history()
        self.import_output_button.setEnabled(bool(record and record.get('kind') in ('clean','render','auto_export') and record.get('output') and Path(record['output']).is_file()))
        if record:
            index = self.history_status.findData(record.get('status'))
            self.history_status.setCurrentIndex(max(0, index))
            self.history_note.setText(record.get('message', ''))

    def _import_history_output(self):
        record = self._selected_history()
        if record and record.get('kind') in ('clean','render','auto_export') and record.get('output') and Path(record['output']).is_file():
            self.controller.import_history_output(record['id'])

    def _open_history(self, key):
        record = self._selected_history()
        if not record:
            return
        value = record.get('output') or record.get('report_html') if key == 'folder' else record.get(key)
        if value:
            self.controller.open_path(str(Path(value).parent) if key == 'folder' else value)
        else:
            self._show_notice('info', 'Tác vụ này không có tệp tương ứng.')

    def _update_history(self):
        record = self._selected_history()
        if record:
            self.controller.update_history(record['id'], self.history_status.currentData(), self.history_note.text().strip())

    def _channels_changed(self, channels):
        self.channels = list(channels)
        current = self.channel_combo.currentData()
        self.channel_combo.blockSignals(True)
        self.channel_combo.clear()
        for channel in channels:
            self.channel_combo.addItem(channel.get('name', channel['id']), channel['id'])
        index = self.channel_combo.findData(current)
        self.channel_combo.setCurrentIndex(max(0, index))
        self.channel_combo.blockSignals(False)
        current_auto = self.auto_channel.currentData()
        self.auto_channel.clear()
        for channel in channels:
            self.auto_channel.addItem(channel.get('name', channel['id']), channel['id'])
        self.auto_channel.setCurrentIndex(max(0, self.auto_channel.findData(current_auto)))
        self.channel_table.setRowCount(len(channels))
        for row, channel in enumerate(channels):
            for col, value in enumerate([channel.get('name', ''), channel.get('points', 0), channel.get('point_limit', 15)]):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, channel['id'])
                self.channel_table.setItem(row, col, item)
        if channels and not self.channel_table.selectedItems():
            self.channel_table.selectRow(0)
        self._selected_channel_changed()
        self._refresh_point_events()

    def _selected_channel(self):
        ids = self._ids(self.channel_table)
        return next((x for x in self.channels if ids and x['id'] == ids[0]), None)

    def _selected_channel_changed(self):
        channel = self._selected_channel()
        if channel:
            self.channel_name_input.setText(channel.get('name', ''))
            self.point_limit.setValue(int(channel.get('point_limit', 15)))

    def _save_channel(self):
        channel = self._selected_channel()
        if channel:
            name = self.channel_name_input.text().strip()
            if not name:
                self._show_notice('warning', 'Tên kênh không được để trống.')
                return
            self.controller.save_channel({**channel, 'name': name, 'point_limit': self.point_limit.value()})

    def _record_points(self):
        channel = self._selected_channel()
        if channel:
            self.controller.record_points(channel['id'], self.point_amount.value(), self.point_note.text().strip())
            self.point_note.clear()
            self._refresh_point_events()

    def _refresh_point_events(self):
        try:
            state = self.controller.get_state()
            events = state.get('point_events', [])
            names = {x['id']: x['name'] for x in self.channels}
            self.point_events.setPlainText('\n'.join(f"{x.get('created_at', '')}  |  {names.get(x.get('channel_id'), '')}  |  {int(x.get('amount', 0)):+d}  |  {x.get('note', '')}" for x in reversed(events)))
        except (AttributeError, TypeError, ValueError):
            pass

    def _settings_changed(self, settings):
        self.settings = dict(settings)

    def _show_notice(self, level, message):
        self.notice.setText(message)
        self.notice.setStyleSheet('QLabel { background: #fff1e6; color: #754221; border-color: #ddbc9e; }' if level in ('error', 'warning') else '')
        self.notice.setVisible(bool(message))
        self.statusBar().showMessage(message, 15000)

    def _settings_dialog(self):
        dialog = QDialog(self)
        dialog.setObjectName('settingsDialog')
        dialog.setWindowTitle('Cài đặt VideoChannel Studio')
        dialog.resize(720, 410)
        lo = QVBoxLayout(dialog)
        lo.addWidget(label('Thư mục xuất và bộ công cụ cục bộ', 'subheading'))
        lo.addWidget(label('Để trống đường dẫn công cụ để dùng bản đi kèm hoặc tự tìm trong PATH.', 'muted', True))
        form = QGridLayout()
        inputs = {}
        for row, (key, title) in enumerate([('output_dir', 'Thư mục xuất'), ('ffmpeg', 'FFmpeg'), ('ffprobe', 'FFprobe')]):
            form.addWidget(label(title), row, 0)
            edit = QLineEdit(str(self.settings.get(key, '') or ''))
            inputs[key] = edit
            form.addWidget(edit, row, 1)
            def choose(checked=False, key=key, edit=edit):
                path = QFileDialog.getExistingDirectory(dialog, 'Chọn thư mục xuất', edit.text()) if key == 'output_dir' else QFileDialog.getOpenFileName(dialog, 'Chọn công cụ', edit.text(), 'Chương trình (*.exe);;Tất cả tệp (*)')[0]
                if path:
                    edit.setText(path)
            form.addWidget(button('Chọn...', choose), row, 2)
        form.setColumnStretch(1, 1)
        lo.addLayout(form)
        auto_import = QCheckBox('Tự đưa bản xuất hoàn tất vào thư viện')
        auto_import.setObjectName('autoImportCheck')
        auto_import.setChecked(bool(self.settings.get('auto_import_outputs', True)))
        lo.addWidget(auto_import)
        auto_compare = QCheckBox('Tự đối chiếu nguồn với bản làm sạch hoặc bản dựng')
        auto_compare.setObjectName('autoCompareCheck')
        auto_compare.setChecked(bool(self.settings.get('auto_compare_outputs', False)))
        lo.addWidget(auto_compare)
        lo.addWidget(label('Đối chiếu tự động là phép đo cục bộ và tạo thêm tác vụ. Với bản dựng nhiều cảnh, báo cáo ghi rõ nguồn được dùng để đối chiếu.', 'muted', True))
        lo.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText('Lưu cài đặt')
        buttons.button(QDialogButtonBox.Save).setObjectName('saveSettingsButton')
        buttons.button(QDialogButtonBox.Cancel).setText('Hủy')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        lo.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            self.controller.update_settings({**self.settings, **{key: edit.text().strip() for key, edit in inputs.items()},
                'auto_import_outputs': auto_import.isChecked(), 'auto_compare_outputs': auto_compare.isChecked()})

    def closeEvent(self, event):
        self.player.stop()
        self.auto_player.stop()
        event.accept()
