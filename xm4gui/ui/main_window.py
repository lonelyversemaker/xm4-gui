"""Main window: headset status and the backup/flash workflow."""

from __future__ import annotations

import datetime
from itertools import islice
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QRect, QSettings, QTimer, Qt
from PySide6.QtGui import QActionGroup, QFontDatabase, QPainter
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QScrollArea, QSpinBox, QSplitter, QFrame,
    QSizePolicy, QStyle, QStyleOptionButton, QVBoxLayout, QWidget,
)

from xm4_optimizer.firmware import KnownFirmware, identify_firmware

from ..engine import device
from ..engine.backup import backup_nvdm
from ..engine.compare import BackupReference, Comparison, compare_backup
from ..engine.events import LogLevel, Progress, Reporter
from ..engine.flash import FlashResult, flash_firmware
from ..engine.settings_restore import FORMATS, SettingsBackup, SettingsResult, restore_settings, supported, verify_settings
from ..engine.keepawake import KeepAwake
from .buttons import PushButton, ToolButton
from .log_view import LogView
from .strings import format_duration, set_language, t
from .workers import Worker

DEFAULT_MIN_BATTERY = 50
FLASH_STAGES = ["connect", "erase", "program", "verify", "commit", "reconnect"]
# Throughput measured on a real headset (~2.7 KB/s), used for the time estimate in the dialog.
EXPECTED_KB_PER_S = 2.7


THEMES = {"system": Qt.ColorScheme.Unknown, "light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}

STATUS_COLORS = {"status_yes": "#27ae60", "status_warning": "#e6ad19", "status_no": "#c0392b",
                 "status_unknown": "#808080"}

PANEL_STYLE = """
    QGroupBox {
        background-color: rgba(128, 128, 128, 18);
        border: 1px solid rgba(128, 128, 128, 52);
        border-radius: 6px;
        margin-top: 9px;
        padding: 6px 4px 2px;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 10px;
        padding: 0 3px;
    }
    QPushButton, QToolButton {
        background-color: palette(button);
        color: palette(button-text);
        border: 1px solid palette(mid);
        border-radius: 6px;
        padding: 3px 8px;
    }
    QPushButton:pressed, QToolButton:pressed, QToolButton:checked {
        background-color: palette(midlight);
    }
    QPushButton:disabled, QToolButton:disabled { color: palette(mid); }
    QPushButton:focus, QToolButton:focus, QPlainTextEdit:focus {
        border: 1px solid palette(highlight);
    }
    QFrame#thresholdFrame, QPlainTextEdit {
        background-color: palette(base);
        border: 1px solid palette(mid);
        border-radius: 6px;
        padding: 2px 4px;
    }

"""


class FileNameLabel(QLabel):
    # QLabel's default word wrapping clips long filenames without spaces.
    @property
    def flags(self) -> int:
        return self.alignment() | Qt.TextFlag.TextWrapAnywhere

    def heightForWidth(self, width: int) -> int:
        return self.fontMetrics().boundingRect(QRect(0, 0, max(1, width), 0), self.flags, self.text()).height()

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.setMinimumHeight(self.heightForWidth(event.size().width()))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.contentsRect(), self.flags, self.text())


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("xm4gui", "XM4 Firmware Tool")
        self.language = set_language(self.settings.value("language"))
        self.text_bindings: list[tuple[Callable[[str], None], str, str]] = []
        self.message_key = ""
        self.message_args = {}
        self.last_progress: Optional[Progress] = None
        self.setWindowTitle(t("app_title"))
        self.setAcceptDrops(True)
        self.setMinimumWidth(560)

        self.devices: list[tuple[str, str]] = []
        self.status: Optional[device.HeadsetStatus] = None
        self.fw_path: Optional[Path] = None
        self.fw_bytes: Optional[bytes] = None
        self.fw_known: Optional[KnownFirmware] = None
        self.backup_done = False
        self.backup_reference: Optional[BackupReference] = None
        self.settings_backup: Optional[SettingsBackup] = None
        self.last_restore_selection: Optional[tuple[str, tuple[str, ...]]] = None
        self.worker: Optional[Worker] = None
        self.busy: Optional[str] = None
        self.log_entries: list[tuple[str, LogLevel]] = []
        self.expanded_height: Optional[int] = None
        self.expanded_sizes: list[int] = []

        central = QWidget()
        central.setStyleSheet(PANEL_STYLE)
        root = QVBoxLayout(central)
        self.controls_panel = QWidget()
        controls = QVBoxLayout(self.controls_panel)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(11)
        controls.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._build_view_menu()
        controls.addWidget(self._build_headset_box())
        controls.addWidget(self._build_nvdm_box())
        controls.addWidget(self._build_update_box())
        controls.addWidget(self._build_status_box())
        self.controls_scroll = QScrollArea()
        self.controls_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.controls_scroll.setWidgetResizable(True)
        self.controls_scroll.setWidget(self.controls_panel)
        upper = QWidget()
        upper_layout = QVBoxLayout(upper)
        upper_layout.setContentsMargins(0, 0, 0, 0)
        upper_layout.setSpacing(controls.spacing())
        upper_layout.addWidget(self.controls_scroll, 1)
        self.progress_panel = self._build_progress_panel()
        upper_layout.addWidget(self.progress_panel)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(upper)
        self.splitter.addWidget(self._build_log_box())
        root.addWidget(self.splitter, 1)
        self._reset_progress()
        self.setCentralWidget(central)
        QApplication.instance().paletteChanged.connect(self._refresh_theme, Qt.ConnectionType.QueuedConnection)
        self.controls_scroll.viewport().installEventFilter(self)
        self.controls_panel.installEventFilter(self)
        central.installEventFilter(self)
        self.resize(680, self._compact_height())
        self._fit_collapsed()

        self._update_controls()
        self.refresh()

    # ---------- layout ----------

    def _bind_text(self, setter: Callable[[str], None], key: str, suffix: str = "") -> None:
        self.text_bindings.append((setter, key, suffix))
        setter(t(key) + suffix)

    def _change_language(self, code: str) -> None:
        self.language = set_language(code.lower())
        self.settings.setValue("language", self.language)
        for setter, key, suffix in self.text_bindings:
            setter(t(key) + suffix)
        self._show_status()
        self._update_firmware_link()
        if self.fw_path is None:
            self.file_label.setText(t("fw_none"))
        self._headset_message(self.message_key, **self.message_args)
        self._update_controls()
        if self.last_progress is not None:
            self._on_progress(self.last_progress)

    def _change_theme(self, theme: str) -> None:
        QApplication.styleHints().setColorScheme(THEMES[theme])
        self.settings.setValue("theme", theme)

    def _refresh_theme(self) -> None:
        # Qt resolves palette(...) in style sheets at polish time.
        central = self.centralWidget()
        central.setStyleSheet("")
        central.setStyleSheet(PANEL_STYLE)
        self._update_firmware_link()
        self.allow_unknown.setStyleSheet("color: " + self._theme_ink("#c0392b", "#ff8e88"))

    @staticmethod
    def _theme_ink(light: str, dark: str) -> str:
        return dark if QApplication.palette().base().color().lightness() < 128 else light

    def _update_firmware_link(self) -> None:
        color = self._theme_ink("#175fbf", "#84baff")
        self.firmware_link.setText(f'<a style="color: {color}" href="{t("where_fw_url")}">{t("where_fw")}</a>')

    def _build_view_menu(self) -> None:
        view = self.menuBar().addMenu(t("view"))
        self._bind_text(view.setTitle, "view")
        language_menu = view.addMenu(t("language"))
        self._bind_text(language_menu.setTitle, "language")
        self.language_group = QActionGroup(language_menu)
        for code, label in (("ru", "Русский"), ("en", "English")):
            action = language_menu.addAction(label)
            self.language_group.addAction(action)
            action.setData(code)
            action.setCheckable(True)
            action.setChecked(code == self.language)
        self.language_group.triggered.connect(lambda action: self._change_language(action.data()))

        theme_menu = view.addMenu(t("theme"))
        self._bind_text(theme_menu.setTitle, "theme")
        self.theme_group = QActionGroup(theme_menu)
        selected = self.settings.value("theme", "system")
        if selected not in THEMES:
            selected = "system"
        for code in THEMES:
            action = theme_menu.addAction(t("theme_" + code))
            self._bind_text(action.setText, "theme_" + code)
            self.theme_group.addAction(action)
            action.setData(code)
            action.setCheckable(True)
            action.setChecked(code == selected)
        QApplication.styleHints().setColorScheme(THEMES[selected])
        self.theme_group.triggered.connect(lambda action: self._change_theme(action.data()))

    def _build_headset_box(self) -> QGroupBox:
        box = QGroupBox()
        self._bind_text(box.setTitle, "headset")
        lay = QVBoxLayout(box)
        row = QHBoxLayout()
        self.device_combo = QComboBox()
        self.device_combo.currentIndexChanged.connect(self._on_device_selected)
        self.refresh_btn = PushButton()
        self._bind_text(self.refresh_btn.setText, "refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        row.addWidget(self.device_combo, 1)
        row.addWidget(self.refresh_btn)
        lay.addLayout(row)

        self.fw_label = QLabel(t("unknown"))
        self.battery_label = QLabel(t("unknown"))
        self.threshold = QSpinBox()
        self.threshold.setRange(0, 100)
        self.threshold.setSuffix("%")
        self._bind_text(self.threshold.setAccessibleName, "battery_threshold")
        try:
            threshold = int(self.settings.value("batteryThreshold", DEFAULT_MIN_BATTERY))
        except (ValueError, TypeError):
            threshold = DEFAULT_MIN_BATTERY
        self.threshold.setValue(threshold if 0 <= threshold <= 100 else DEFAULT_MIN_BATTERY)
        self.threshold.valueChanged.connect(self._set_threshold)
        threshold_frame = QFrame()
        threshold_frame.setObjectName("thresholdFrame")
        threshold_row = QHBoxLayout(threshold_frame)
        threshold_row.setContentsMargins(2, 0, 0, 0)
        self.threshold.setFrame(False)
        threshold_row.addWidget(self.threshold)
        details = QHBoxLayout()
        details.setSpacing(16)
        for key, field in (("firmware", self.fw_label), ("battery", self.battery_label),
                           ("battery_threshold", self.threshold)):
            caption = QLabel()
            caption.setBuddy(field)
            self._bind_text(caption.setText, key, ":")
            line = QHBoxLayout()
            line.setSpacing(4)
            line.addWidget(caption)
            line.addWidget(threshold_frame if field is self.threshold else field)
            details.addLayout(line)
        details.addStretch()
        self.cancel_btn = PushButton()
        self._bind_text(self.cancel_btn.setText, "cancel_operation")
        self.cancel_btn.clicked.connect(self._cancel)
        details.addWidget(self.cancel_btn)
        lay.addLayout(details)

        return box

    def _build_nvdm_box(self) -> QGroupBox:
        box = QGroupBox("NVDM")

        self.backup_btn = PushButton()
        self._bind_text(self.backup_btn.setText, "backup")
        self._bind_text(self.backup_btn.setToolTip, "backup_tip")
        self.backup_btn.clicked.connect(self._start_backup)
        self.compare_btn = PushButton()
        self._bind_text(self.compare_btn.setText, "compare")
        self.compare_btn.clicked.connect(self._start_compare)
        layout = QVBoxLayout(box)
        picker = QHBoxLayout()
        self.select_backup_btn = PushButton()
        self._bind_text(self.select_backup_btn.setText, "choose_backup")
        self.select_backup_btn.clicked.connect(self._choose_backup)
        picker.addWidget(self.select_backup_btn)
        self.backup_label = FileNameLabel()
        self.backup_label.setAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
        self.backup_label.setTextFormat(Qt.TextFormat.PlainText)
        self.backup_label.setWordWrap(True)
        self.backup_label.setMinimumWidth(1)
        picker.addWidget(self.backup_label, 1)
        layout.addLayout(picker)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        actions.addWidget(self.backup_btn)
        actions.addWidget(self.compare_btn)
        restore_row = QHBoxLayout()
        layout.addLayout(restore_row)
        self.restore_btn = PushButton()
        self._bind_text(self.restore_btn.setText, "restore")
        self.restore_btn.clicked.connect(self._start_settings_restore)
        restore_row.addWidget(self.restore_btn)
        self.verify_btn = PushButton()
        self._bind_text(self.verify_btn.setText, "verify_guidance")
        self.verify_btn.clicked.connect(self._verify_selected_settings)
        restore_row.addWidget(self.verify_btn)
        return box

    def _build_update_box(self) -> QGroupBox:
        box = QGroupBox()
        self._bind_text(box.setTitle, "update")
        lay = QVBoxLayout(box)

        row = QHBoxLayout()
        self.choose_btn = PushButton()
        self._bind_text(self.choose_btn.setText, "choose_fw")
        self.choose_btn.clicked.connect(self._choose_firmware)
        row.addWidget(self.choose_btn)
        self.file_label = FileNameLabel(t("fw_none"))
        self.file_label.setAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
        self.file_label.setTextFormat(Qt.TextFormat.PlainText)
        self.file_label.setWordWrap(True)
        self.file_label.setMinimumWidth(1)
        row.addWidget(self.file_label, 1)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.allow_unknown = QCheckBox(box)
        self._bind_text(self.allow_unknown.setText, "allow_unknown")
        self.allow_unknown.setStyleSheet("color: " + self._theme_ink("#c0392b", "#ff8e88"))
        self.allow_unknown.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        self.allow_unknown.clicked.connect(self._on_allow_unknown)
        row.addWidget(self.allow_unknown)

        self.firmware_link = QLabel()
        self._update_firmware_link()
        self.firmware_link.setOpenExternalLinks(True)
        self.firmware_link.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.firmware_link, 1)
        lay.addLayout(row)
        self.flash_btn = PushButton()
        self._bind_text(self.flash_btn.setText, "flash")
        self.flash_btn.setDefault(True)
        self.flash_btn.clicked.connect(self._start_flash)
        lay.addWidget(self.flash_btn)

        return box

    def _build_status_box(self) -> QGroupBox:
        box = QGroupBox()
        self._bind_text(box.setTitle, "statuses")
        lay = QVBoxLayout(box)
        option = QStyleOptionButton()
        self.allow_unknown.initStyleOption(option)
        option.rect.setSize(self.allow_unknown.sizeHint())
        style = self.allow_unknown.style()
        indicator = style.subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self.allow_unknown)
        contents = style.subElementRect(QStyle.SubElement.SE_CheckBoxContents, option, self.allow_unknown)
        native_layout = style.subElementRect(QStyle.SubElement.SE_CheckBoxLayoutItem, option, self.allow_unknown)
        visible_height = option.rect.height() - 2 * max(0, native_layout.top())
        diameter = min(indicator.width(), indicator.height(), visible_height)
        left = indicator.x() + (indicator.width() - diameter) // 2

        self.checks: dict[str, tuple[QLabel, QLabel]] = {}
        for key in ("check_connected", "check_battery", "check_file", "check_version", "check_backup"):
            row = QHBoxLayout()
            row.setContentsMargins(left, 0, 0, 0)
            row.setSpacing(max(0, contents.x() - left - diameter))
            dot = QLabel()
            dot.setFixedSize(diameter, diameter)
            caption = QLabel()
            self.checks[key] = (dot, caption)
            row.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(caption, 1)
            lay.addLayout(row)

        return box

    def _build_progress_panel(self) -> QGroupBox:
        panel = QGroupBox()
        self._bind_text(panel.setTitle, "operation_status")
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(panel)
        lay.setSpacing(2)
        self.headset_msg = QLabel()
        self.headset_msg.setWordWrap(True)
        self.headset_msg.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(self.headset_msg)
        self.stage_label = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setTextVisible(False)
        self.eta_label = QLabel()
        lay.addWidget(self.stage_label)
        lay.addWidget(self.eta_label)
        lay.addWidget(self.progress_bar)
        return panel

    def _build_log_box(self) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.log_toggle = ToolButton()
        self._bind_text(self.log_toggle.setText, "log")
        self.log_toggle.setCheckable(True)
        self.log_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.log_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.log_toggle.toggled.connect(self._toggle_log)
        save = PushButton()
        self._bind_text(save.setText, "save_log")
        save.clicked.connect(self._save_log)
        row.addWidget(self.log_toggle)
        self.log_filter = QCheckBox()
        self._bind_text(self.log_filter.setText, "log_filter")
        self.log_filter.hide()
        self.log_filter.toggled.connect(self._filter_log)
        row.addWidget(self.log_filter)
        row.addStretch(1)
        self.copy_btn = PushButton()
        self._bind_text(self.copy_btn.setText, "copy_log")
        self.copy_btn.clicked.connect(self._copy_log)
        self.copy_btn.setVisible(False)
        row.addWidget(self.copy_btn)
        row.addWidget(save)
        for control in (self.log_filter, self.copy_btn, save):
            control.setAttribute(Qt.WidgetAttribute.WA_MacSmallSize)
        lay.addLayout(row)
        self.log_view = LogView()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        self.log_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.log_view.setVisible(False)
        lay.addWidget(self.log_view, 1)
        wrap.setMaximumHeight(wrap.sizeHint().height())
        return wrap

    # ---------- state ----------

    @property
    def mac(self) -> Optional[str]:
        idx = self.device_combo.currentIndex()
        return self.devices[idx][0] if 0 <= idx < len(self.devices) else None

    def _set_threshold(self, value: int) -> None:
        self.settings.setValue("batteryThreshold", value)
        self._update_controls()

    def _battery_level(self) -> Optional[int]:
        if self.status is not None and 0 <= self.status.battery <= 100:
            return self.status.battery
        return None

    def _battery_ready(self) -> bool:
        level = self._battery_level()
        return level is not None and level >= self.threshold.value()

    def _flash_blockers(self) -> list[str]:
        problems = []
        if self.status is None:
            problems.append("check_connected")
        elif not self._battery_ready():
            problems.append("check_battery")
        if self.fw_bytes is None or (self.fw_known is None and not self.allow_unknown.isChecked()):
            problems.append("check_file")
        return problems

    def _update_controls(self) -> None:
        idle = self.busy is None
        connected = self.status is not None
        self.refresh_btn.setEnabled(idle)
        self.device_combo.setEnabled(idle)
        self.threshold.setEnabled(idle)
        self.backup_btn.setEnabled(idle and self._battery_ready())
        ref = self.backup_reference
        self.select_backup_btn.setEnabled(idle)
        self.backup_label.setText(ref.path.name if ref else t("backup_none"))
        self.backup_label.setToolTip(str(ref.path) if ref else "")
        self.compare_btn.setEnabled(idle and self._battery_ready() and ref is not None)
        ready = bool(idle and self.settings_backup and self._battery_ready() and self.status and self.status.mac == self.mac
                     and self.status.firmware == "3.0.1" and device.is_xm4_name(
                         self.devices[self.device_combo.currentIndex()][1]))
        self.restore_btn.setEnabled(ready)
        self.restore_btn.setToolTip(t("restore_tip"))
        self.verify_btn.setEnabled(ready)
        self.choose_btn.setEnabled(idle)
        self.allow_unknown.setEnabled(idle)
        self.flash_btn.setEnabled(idle and not self._flash_blockers())
        self.cancel_btn.setVisible(self.busy in ("flash", "backup", "compare", "verify_guidance", "restore"))

        file_state, file_text = "status_unknown", t("fw_none_status")
        version_state, version_text = "status_unknown", t("version_unavailable")
        if self.fw_known:
            file_state, file_text = "status_yes", t("fw_known", model=self.fw_known.model, version=self.fw_known.version)
            if connected and self.status.firmware:
                if self.fw_known.version == self.status.firmware:
                    version_state, version_text = "status_warning", t("check_same_version")
                else:
                    version_state, version_text = "status_yes", t("check_version")
        elif self.fw_bytes is not None:
            file_state, file_text = "status_warning", t("file_unrecognized")

        connection_state = "status_unknown"
        battery_state = "status_unknown"
        backup_state = "status_unknown"
        if connected:
            connection_state = "status_yes"
            if self._battery_level() is not None:
                battery_state = "status_yes" if self._battery_ready() else "status_no"
            backup_state = "status_yes" if self.backup_done else "status_warning"
        elif self.busy != "status" and self.message_key in ("no_devices", "not_xm4"):
            connection_state = "status_no"

        marks = {
            "check_connected": (connection_state, t("check_connected")),
            "check_battery": (battery_state, t("check_battery", min=self.threshold.value())),
            "check_file": (file_state, file_text),
            "check_version": (version_state, version_text),
            "check_backup": (backup_state, t("check_backup" if self.backup_done else "backup_missing")),
        }
        for key, (state, text) in marks.items():
            color = STATUS_COLORS[state]
            dot, caption = self.checks[key]
            dot.setStyleSheet(f"background-color: {color}; border-radius: {dot.width() / 2:g}px;")
            caption.setText(text)
            caption.setAccessibleDescription(t(state))
            dot.setToolTip(t(state))

    def _show_status(self) -> None:
        s = self.status
        if s is None:
            for label in (self.fw_label, self.battery_label):
                label.setText(t("unknown"))
            return
        self.fw_label.setText(s.firmware or t("unknown"))
        level = self._battery_level()
        charge = f"{level}%" if level is not None else t("unknown")
        self.battery_label.setText(charge + (f" ({t('charging')})" if s.charging else ""))

    # ---------- background work ----------

    def _run(self, kind: str, fn: Callable[[Reporter], object], on_success: Callable[[object], None],
             on_failure: Callable[[str], None], on_cancel: Optional[Callable[[], None]] = None) -> None:
        self.busy = kind
        worker = Worker(fn, self)
        worker.log_entry.connect(self.append_log)
        worker.progress.connect(self._on_progress)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failure)
        if on_cancel:
            worker.cancelled.connect(on_cancel)
        worker.finished.connect(self._on_worker_finished)
        self.worker = worker
        self._update_controls()
        worker.start()

    def _on_worker_finished(self) -> None:
        self.busy = None
        self.worker = None
        self._update_controls()

    def append_log(self, text: str, level: LogLevel = "info") -> None:
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        for line in text.splitlines() or [""]:
            entry = f"{stamp}  {line}"
            self.log_entries.append((entry, level))
            if not self.log_filter.isChecked() or level in ("warning", "error"):
                self.log_view.append_entry(entry, level)

    def _filter_log(self, warnings_only: bool) -> None:
        latest = reversed(self.log_entries)
        matches = (entry for entry in latest if not warnings_only or entry[1] in ("warning", "error"))
        visible = list(islice(matches, self.log_view.maximumBlockCount() or None))
        visible.reverse()
        self.log_view.show_entries(visible)

    # ---------- headset ----------

    def refresh(self) -> None:
        if self.busy:
            return
        self._headset_message("searching")
        self.status = None
        self._show_status()
        previous = self.mac

        def work(report: Reporter):
            devices = device.list_devices()
            report.log(f"Connected devices: {', '.join(f'{name} ({mac})' for mac, name in devices) or 'none'}")
            macs = [m for m, _ in devices]
            target = previous if previous in macs else next((m for m, n in devices if device.is_xm4_name(n)), None)
            status, error = None, None
            if target:
                try:
                    status = device.read_status(target)
                    report.log(f"Status: firmware {status.firmware}, battery {status.battery}%", "success")
                except Exception as e:
                    error = str(e)
                    report.log(f"Status query failed: {e}", "error")
            return devices, target, status, error

        self._run("status", work, self._on_refreshed, self._on_status_failed)

    def _on_refreshed(self, result) -> None:
        devices, target, status, error = result
        self.devices = devices
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        for mac, name in devices:
            self.device_combo.addItem(f"{name}  ({mac})")
        if target:
            self.device_combo.setCurrentIndex([m for m, _ in devices].index(target))
        self.device_combo.blockSignals(False)
        self.status = status
        self._show_status()
        if not devices:
            self._headset_message("no_devices")
        elif error:
            self._headset_message("status_failed", error=error)
        elif target is None:
            self._headset_message("not_xm4")
        else:
            self._headset_message("")

    def _headset_message(self, key: str, **kwargs: object) -> None:
        self.message_key, self.message_args = key, kwargs
        text = t(key, **kwargs) if key else ""
        self.headset_msg.setText(text)
        self._update_status_panel_visibility()

    def _on_status_failed(self, error: str) -> None:
        self._headset_message("status_failed", error=error)

    def _on_device_selected(self, _index: int) -> None:
        mac = self.mac
        if mac is None or self.busy:
            return
        self.status = None
        self._show_status()

        def work(report: Reporter):
            return self.devices, mac, device.read_status(mac), None

        self._run("status", work, self._on_refreshed, self._on_status_failed)

    # ---------- backup ----------

    def _start_backup(self) -> None:
        mac = self.mac
        if mac is None or self.busy or not self._battery_ready():
            return
        default = Path.home() / f"xm4_nvdm_{datetime.date.today():%Y%m%d}.bin"
        path, _ = QFileDialog.getSaveFileName(self, t("backup_save_title"), str(default), "NVDM (*.bin)")
        if not path:
            return

        def work(report: Reporter):
            with KeepAwake("Backing up headphone calibration"):
                return backup_nvdm(mac, Path(path), report)

        self._run("backup", work, self._on_backup_done, self._on_backup_failed, self._on_cancelled)

    def _on_backup_done(self, result) -> None:
        self._reset_progress()
        if result.magic_valid:
            self.backup_done = True
            QMessageBox.information(self, t("done"), t("backup_done", path=result.path))
        else:
            QMessageBox.warning(self, t("warning"), t("backup_bad_magic"))

    def _on_backup_failed(self, error: str) -> None:
        self._reset_progress()
        QMessageBox.critical(self, t("error"), t("backup_failed", error=error))

    def _start_compare(self) -> None:
        mac = self.mac
        reference = self.backup_reference
        if not mac or reference is None or not self.compare_btn.isEnabled():
            return

        def work(report: Reporter):
            with KeepAwake("Comparing headphone settings"):
                return compare_backup(mac, reference, report)

        self._run("compare", work, self._on_compare_done, self._on_compare_failed, self._on_cancelled)

    def _on_compare_done(self, result: Comparison) -> None:
        self._reset_progress()
        summary = t("compare_summary", unchanged=result.unchanged, changed=len(result.changed),
                    added=len(result.added), removed=len(result.removed))
        title = t("compare_reference", name=result.reference.name)
        lines = []
        for label, keys in (("compare_changed", result.changed), ("compare_added", result.added),
                            ("compare_removed", result.removed)):
            if keys:
                lines += [t(label), *(f"  {group}/{name}" for group, name in keys), ""]
        body = "\n".join(lines).rstrip() or t("compare_equal")
        self.append_log("\n".join((title, summary, body)), "warning" if lines else "success")

        dialog = QDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(t("compare_result"))
        layout = QVBoxLayout(dialog)
        heading = QLabel()
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setText(title + "\n" + summary)
        heading.setWordWrap(True)
        layout.addWidget(heading)
        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setPlainText(body)
        layout.addWidget(details)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.resize(520, 300 if lines else 180)
        dialog.open()

    def _on_compare_failed(self, error: str) -> None:
        self._reset_progress()
        QMessageBox.critical(self, t("error"), t("compare_failed", error=error))

    def _choose_backup(self) -> None:
        if self.busy:
            return
        start = self.backup_reference.path.parent if self.backup_reference else Path.home()
        path, _ = QFileDialog.getOpenFileName(self, t("compare_select"), str(start), "NVDM (*.bin)")
        if not path:
            return
        try:
            self.backup_reference = BackupReference.load(Path(path))
        except Exception as error:
            self.backup_reference = None
            self.settings_backup = None
            self.last_restore_selection = None
            self._update_controls()
            QMessageBox.warning(self, t("error"), t("backup_open_error", error=error))
            return
        self.settings_backup = SettingsBackup.from_reference(self.backup_reference)
        self.last_restore_selection = None
        self._update_controls()

    def _select_settings(self, mac: str, backup: SettingsBackup, *, verify: bool = False) -> tuple[str, ...]:
        dialog = QDialog(self)
        dialog.setStyleSheet(PANEL_STYLE + """
            QScrollArea#settingsList {
                border: 1px solid palette(mid);
                border-radius: 6px;
                background-color: palette(base);
                padding: 3px;
            }
        """)
        dialog.setWindowTitle(t("verify_guidance" if verify else "restore"))
        layout = QVBoxLayout(dialog)
        reference = QLabel(t("compare_reference", name=backup.path.name) + "\nWH-1000XM4  " + mac)
        reference.setTextFormat(Qt.TextFormat.PlainText)
        reference.setWordWrap(True)
        layout.addWidget(reference)
        select_all = PushButton(t("select_all_settings"))
        select_all.setAutoDefault(False)
        select_all.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        layout.addWidget(select_all, 0, Qt.AlignmentFlag.AlignLeft)
        scroll = QScrollArea()
        scroll.setObjectName("settingsList")
        scroll.setWidgetResizable(True)
        content = QWidget()
        choices = QVBoxLayout(content)
        checks = {}
        initial = ("beep_guidance",)
        if verify and self.last_restore_selection and self.last_restore_selection[0] == mac:
            initial = self.last_restore_selection[1]
        for key in FORMATS:
            value = backup.values.get(key, b"")
            available = supported(key, value)
            description = value.decode("ascii") if available else t("setting_unavailable")
            check = QCheckBox(f"{t(key)}  ·  {description}")
            check.setToolTip(f"config/{key}")
            check.setObjectName(key)
            check.setEnabled(available)
            check.setChecked(available and key in initial)
            choices.addWidget(check)
            checks[key] = check
        choices.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        apply = buttons.addButton(t("verify_guidance" if verify else "apply_guidance"), QDialogButtonBox.ButtonRole.AcceptRole)
        apply.setDefault(True)

        def refresh_selection():
            apply.setEnabled(any(check.isChecked() for check in checks.values()))

        def select_available():
            for check in checks.values():
                check.setChecked(check.isEnabled())

        select_all.clicked.connect(select_available)
        for check in checks.values():
            check.toggled.connect(refresh_selection)
        refresh_selection()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.resize(min(530, self.screen().availableGeometry().width()), min(560, self._screen_height()))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return ()
        return tuple(key for key, check in checks.items() if check.isChecked())

    def _start_settings_restore(self) -> None:
        mac = self.mac
        if not mac or not self.restore_btn.isEnabled():
            return
        backup = self.settings_backup
        if backup is None:
            return
        selected = self._select_settings(mac, backup)
        if not selected:
            return
        self.last_restore_selection = mac, selected
        self.append_log(t("guidance_restore_start", name=backup.path.name))

        def work(report: Reporter):
            with KeepAwake("Restoring selected headphone settings"):
                return restore_settings(mac, backup, selected, report)

        self._run("restore", work, self._on_settings_result, self._settings_failed, self._on_cancelled)

    def _verify_selected_settings(self) -> None:
        mac = self.mac
        if not mac or not self.verify_btn.isEnabled():
            return
        backup = self.settings_backup
        if backup is None:
            return
        selected = self._select_settings(mac, backup, verify=True)
        if not selected:
            return
        self.append_log(t("guidance_verify_start", name=backup.path.name))

        def work(report: Reporter):
            with KeepAwake("Checking selected headphone settings"):
                return verify_settings(mac, backup, selected, report)

        self._run("verify_guidance", work, self._on_settings_result, self._settings_failed, self._on_cancelled)

    def _on_settings_result(self, result: SettingsResult) -> None:
        self._reset_progress()
        lines = [f"{t(key)} — {t(status)}" for key, status in result.entries.items()]
        message = "\n".join(lines)
        warning = any(status in ("unconfirmed", "differs", "not_attempted") for status in result.entries.values())
        self.append_log(message, "warning" if warning else "success")
        show = QMessageBox.warning if warning else QMessageBox.information
        show(self, t("settings_result"), message)

    def _settings_failed(self, error: str) -> None:
        self._reset_progress()
        QMessageBox.warning(self, t("settings_result"), t("guidance_failed", error=error))

    # ---------- firmware ----------

    def _choose_firmware(self) -> None:
        start = str(self.fw_path.parent) if self.fw_path else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, t("choose_fw_title"), start, t("fw_filter"))
        if path:
            self.load_firmware(Path(path))

    def load_firmware(self, path: Path) -> None:
        try:
            data = path.read_bytes()
        except OSError as e:
            QMessageBox.critical(self, t("error"), t("fw_read_failed", error=e))
            return
        self.fw_path = path
        self.fw_bytes = data
        self.fw_known = identify_firmware(data)
        self.file_label.setText(f"{path.name}  ({len(data):,} B)")
        self.append_log(f"Selected {path} ({len(data):,} bytes): "
                        f"{'official ' + self.fw_known.version if self.fw_known else 'unknown image'}",
                        "success" if self.fw_known else "warning")
        self._update_controls()

    def _on_allow_unknown(self, checked: bool) -> None:
        if checked:
            answer = QMessageBox.warning(self, t("warning"), t("allow_unknown_confirm"),
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                         QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                self.allow_unknown.setChecked(False)
        self._update_controls()

    def _start_flash(self) -> None:
        mac = self.mac
        if mac is None or self.busy or self._flash_blockers():
            return
        version = self.fw_known.version if self.fw_known else "?"
        minutes = max(1, round(len(self.fw_bytes) / 1024 / EXPECTED_KB_PER_S / 60))
        text = t("flash_confirm", version=version, minutes=minutes)
        if self.fw_known and self.status and self.fw_known.version == self.status.firmware:
            text += t("flash_same")
        if not self.backup_done:
            text += t("flash_no_backup")
        answer = QMessageBox.question(self, t("flash_confirm_title"), text,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return

        fw_bytes = self.fw_bytes
        allow_unknown = self.allow_unknown.isChecked()

        def work(report: Reporter):
            with KeepAwake():
                result = flash_firmware(mac, fw_bytes, report, allow_unknown=allow_unknown)
                report.progress(Progress("reconnect", 0, 1))
                report.log("Waiting for the headset to reboot and reconnect...")
                try:
                    status = device.wait_for_reconnect(mac, Reporter(log=report.log))
                    report.log(f"Reconnected: firmware {status.firmware}", "success")
                    return result, status, None
                except Exception as e:
                    report.log(f"Reconnect failed: {e}", "error")
                    return result, None, str(e)

        self._run("flash", work, self._on_flash_done, self._on_flash_failed, self._on_cancelled)

    def _on_flash_done(self, outcome) -> None:
        result, status, error = outcome
        self._reset_progress()
        self.status = status
        self._show_status()
        if status is not None:
            QMessageBox.information(self, t("done"), t("flash_done", version=status.firmware))
        else:
            QMessageBox.warning(self, t("warning"), t("flash_done_no_status", error=error))

    def _on_flash_failed(self, error: str) -> None:
        self._reset_progress()
        QMessageBox.critical(self, t("error"), t("flash_failed", error=error))
        self.status = None
        self._show_status()

    def _on_cancelled(self) -> None:
        self._reset_progress()
        QMessageBox.information(self, t("done"), t("cancelled"))

    def _cancel(self) -> None:
        if self.worker is None:
            return
        prompt = {"restore": "cancel_settings", "compare": "compare_cancel", "verify_guidance": "compare_cancel"}
        answer = QMessageBox.question(self, t("cancel"), t(prompt.get(self.busy, "cancel_confirm")),
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes and self.worker is not None:
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)

    # ---------- progress ----------

    def _update_status_panel_visibility(self) -> None:
        progress = self.last_progress is not None
        self.headset_msg.setVisible(bool(self.message_key))
        self.stage_label.setVisible(progress)
        self.eta_label.setVisible(progress and bool(self.eta_label.text()))
        self.progress_bar.setVisible(progress)
        self.progress_panel.setVisible(progress or bool(self.message_key))

    def _reset_progress(self) -> None:
        self.last_progress = None
        self.stage_label.setText("")
        self.eta_label.setText("")
        self.progress_bar.setValue(0)
        self._update_status_panel_visibility()
        self.cancel_btn.setEnabled(True)

    def _on_progress(self, p: Progress) -> None:
        if self.busy not in ("flash", "backup", "compare", "verify_guidance", "restore"):
            return
        self.last_progress = p
        if self.busy == "flash" and p.stage in FLASH_STAGES:
            n = FLASH_STAGES.index(p.stage) + 1
            self.stage_label.setText(t("step", n=n, total=len(FLASH_STAGES), name=t(f"stage_{p.stage}")))
        elif p.stage == "settings_restore":
            self.stage_label.setText(t("stage_settings_restore", done=p.done, total=p.total))
        else:
            self.stage_label.setText(t(f"stage_{p.stage}"))
        if p.stage == "reconnect":
            self.progress_bar.setRange(0, 0)  # busy indicator
        else:
            self.progress_bar.setRange(0, 1000)
            self.progress_bar.setValue(int(p.fraction * 1000))
        # Past this point the update cannot be undone.
        if p.stage in ("commit", "reconnect"):
            self.cancel_btn.setEnabled(False)
        if p.bytes_per_s > 0 and p.total:
            unit = 4096 if p.stage == "backup" else 256
            left = (p.total - p.done) * unit / p.bytes_per_s
            self.eta_label.setText(t("eta", speed=p.bytes_per_s / 1024, left=format_duration(left)))
        else:
            self.eta_label.setText("")
        self._update_status_panel_visibility()

    # ---------- log ----------

    def _screen_height(self) -> int:
        frame_height = self.frameGeometry().height() - self.geometry().height()
        return self.screen().availableGeometry().height() - max(0, frame_height)

    def _compact_height(self) -> int:
        margins = self.centralWidget().layout().contentsMargins()
        width = self.controls_scroll.maximumViewportSize().width() if self.isVisible() else self.minimumWidth()
        panel_layout = self.controls_panel.layout()
        controls_height = max(panel_layout.minimumSize().height(), panel_layout.totalHeightForWidth(width))
        if self.isVisible():
            # The native style adds spacing around layout items. Measure the actual
            # space outside the viewport once Qt has laid out the window.
            overhead = self.height() - self.controls_scroll.viewport().height()
            return min(self._screen_height(), controls_height + overhead)
        progress_height = 0 if self.progress_panel.isHidden() else (
            self.progress_panel.sizeHint().height() + self.progress_panel.parentWidget().layout().spacing()
        )
        menu_height = 0 if self.menuBar().isNativeMenuBar() else self.menuBar().sizeHint().height()
        return min(self._screen_height(), menu_height + progress_height + controls_height + self.splitter.widget(1).sizeHint().height()
                   + self.splitter.handleWidth() + margins.top() + margins.bottom())

    def _fit_collapsed(self) -> None:
        # Windows fonts and translated buttons can need more space than the 560 px baseline.
        margins = self.centralWidget().layout().contentsMargins()
        needed = (self.controls_panel.minimumSizeHint().width() + margins.left() + margins.right()
                  + self.controls_scroll.verticalScrollBar().sizeHint().width() + 2 * self.controls_scroll.frameWidth())
        self.setMinimumWidth(min(self.screen().availableGeometry().width(), max(560, needed)))
        if not self.log_toggle.isChecked() and not self.isMaximized() and not self.isFullScreen():
            height = self._compact_height()
            self.setMaximumHeight(height)
            self.resize(self.width(), height)

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.LayoutRequest and obj in (self.controls_panel, self.centralWidget())
                or event.type() == QEvent.Type.Resize and obj is self.controls_scroll.viewport()):
            QTimer.singleShot(0, self._fit_collapsed)
        return super().eventFilter(obj, event)

    def _toggle_log(self, shown: bool) -> None:
        pane = self.splitter.widget(1)
        if not shown:
            self.expanded_sizes = self.splitter.sizes()
            self.expanded_height = self.height()
        self.log_filter.setVisible(shown)
        self.copy_btn.setVisible(shown)
        self.log_view.setVisible(shown)
        self.log_toggle.setArrowType(Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow)
        pane.layout().activate()
        if shown:
            self.setMaximumHeight(16777215)
            pane.setMaximumHeight(16777215)  # Qt's QWIDGETSIZE_MAX
            self.log_view.setMinimumHeight(120)
            controls_height = self.controls_panel.sizeHint().height()
            if not self.isMaximized() and not self.isFullScreen():
                target = self.expanded_height or controls_height + 284
                self.resize(self.width(), min(target, self._screen_height()))
            available = self.splitter.height() - self.splitter.handleWidth()
            top = min(controls_height, max(1, available - 213))
            self.splitter.setSizes(self.expanded_sizes or [top, available - top])
        else:
            pane.setMaximumHeight(pane.sizeHint().height())
            self._fit_collapsed()

    def _log_text(self) -> str:
        return "\n".join(text for text, _ in self.log_entries) + "\n"

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self._log_text())

    def _save_log(self) -> None:
        default = Path.home() / f"xm4_gui_{datetime.datetime.now():%Y%m%d_%H%M%S}.log"
        path, _ = QFileDialog.getSaveFileName(self, t("save_log_title"), str(default), "Log (*.log *.txt)")
        if path:
            Path(path).write_text(self._log_text(), encoding="utf-8")

    # ---------- window events ----------

    def dragEnterEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if self.busy is None and len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.load_firmware(Path(event.mimeData().urls()[0].toLocalFile()))

    def closeEvent(self, event) -> None:
        if self.busy in ("flash", "backup", "compare", "verify_guidance", "restore"):
            QMessageBox.warning(self, t("warning"), t("busy_close"))
            event.ignore()
            return
        if self.worker is not None:
            self.worker.wait(5000)
        event.accept()
