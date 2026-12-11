"""Russian and English interface strings."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QSettings, QTranslator

from .. import __version__

EN = {
    "choose_backup": "Choose backup",
    "backup_none": "No backup selected",
    "backup_open_error": "Could not open the backup. {error}",
    "restore_tip": "Restore WH-1000XM4 settings on firmware 3.0.1",
    "verify_guidance": "Check selected settings",
    "guidance_restore_start": "Restoring selected settings from {name}",
    "guidance_verify_start": "Checking selected settings against {name}",
    "guidance_reboot": "Check the last selected settings against a fresh full NVDM snapshot?",
    "select_all_settings": "Select all",
    "setting_unavailable": "missing from backup or unsupported format",
    "restored": "written and read back",
    "already_matches": "already matches · skipped",
    "unconfirmed": "unconfirmed",
    "not_attempted": "not attempted",
    "verified": "matches in MDR and NVDM",
    "differs": "differs from backup",
    "settings_result": "Settings results",
    "stage_settings_restore": "Restoring settings · {done} of {total} processed",
    "cancel_settings": "Stop before the next setting? Changes already applied will be kept.",
    "beep_guidance": "Voice guidance",
    "assignable_btn": "CUSTOM button · primary record",
    "assignable_btn_remote": "CUSTOM button · additional record",
    "eq_manual": "Equalizer · manual profile",
    "eq_custom1": "Equalizer · Custom 1",
    "eq_custom2": "Equalizer · Custom 2",
    "eq_preset": "Equalizer · selected preset",
    "nc_asm_step": "Ambient Sound · level",
    "nc_asm_mode": "Ambient Sound Control · current mode",
    "dsee": "DSEE Extreme",
    "touch_panel_disabled": "Touch panel · disabled",
    "auto_playback_stop": "Pause when headphones are removed",
    "stc_sense_mode": "Speak-to-Chat · sensitivity",
    "stc_enable": "Speak-to-Chat · enabled",
    "sound_quality": "Bluetooth · quality or stability priority",
    "multi_device": "Connect to two devices",
    "restore": "Restore selected settings",
    "apply_guidance": "Write to headphones",
    "guidance_failed": "Could not confirm the result. {error}",
    "app_title": f"XM4 Controls {__version__}",
    "view": "View",
    "language": "Language",
    "theme": "Theme",
    "theme_system": "System",
    "theme_light": "Light",
    "theme_dark": "Dark",
    "log_filter": "Warnings and errors",
    "compare": "Compare with backup",
    "compare_select": "Select a reference NVDM backup",
    "compare_result": "NVDM comparison",
    "compare_reference": "Reference backup: {name}",
    "compare_summary": "Unchanged: {unchanged}   Changed: {changed}   Added: {added}   Removed: {removed}",
    "compare_changed": "Changed on headset",
    "compare_added": "Added on headset",
    "compare_removed": "Absent from headset",
    "compare_equal": "All active records match.",
    "compare_failed": "Comparison failed: {error}",
    "compare_cancel": "Stop comparing with the backup?",
    "headset": "Headphones",
    "refresh": "Find",
    "searching": "Searching for connected headphones…",
    "no_devices": "No connected headphones found. Turn the WH-1000XM4 on, connect it in the system Bluetooth settings and press “Find”.",
    "not_xm4": "The selected device does not look like a WH-1000XM4.",
    "firmware": "Firmware",
    "battery": "Battery",
    "battery_threshold": "Min. charge",
    "copy_log": "Copy log",
    "charging": "charging",
    "unknown": "—",
    "status_failed": "Could not read the headphone status: {error}",
    "update": "Firmware update",
    "backup": "Back up calibration (NVDM)…",
    "backup_tip": "Saves the 512 KB calibration store of this headset. The file contains pairing keys: keep it private.",
    "backup_save_title": "Save NVDM backup",
    "backup_done": "Backup saved: {path}",
    "backup_bad_magic": "Backup saved, but its header is not NVDM. Do not rely on it.",
    "backup_failed": "Backup failed: {error}",
    "choose_fw": "Choose file",
    "choose_fw_title": "Choose a WH-1000XM4 firmware file",
    "fw_filter": "Firmware (*.bin);;All files (*)",
    "where_fw": "Where to get the firmware?",
    "where_fw_url": "https://github.com/SharpRoma/xm4-gui#firmware-images",
    "fw_none": "No file selected",
    "fw_none_status": "No firmware file selected",
    "fw_known": "Official {model} firmware {version}",
    "fw_read_failed": "Could not read the file: {error}",
    "allow_unknown": "Allow unknown images",
    "allow_unknown_confirm": "Flashing a file that is not a known official image can brick the headphones. Enable anyway?",
    "statuses": "Checks",
    "operation_status": "Status",
    "status_unknown": "Not evaluated",
    "status_warning": "Warning",
    "version_unavailable": "Version comparison unavailable",
    "file_unrecognized": "Image not recognized as official",
    "backup_missing": "Calibration backup recommended",
    "status_yes": "Condition met",
    "status_no": "Condition not met",
    "check_connected": "Headphones connected",
    "check_battery": "Battery at least {min}%",
    "check_backup": "Calibration backup made (recommended)",
    "check_version": "Selected version differs from the installed one",
    "check_same_version": "This version is already installed",
    "check_file": "Official firmware file selected",
    "flash": "Install firmware",
    "flash_confirm_title": "Install firmware?",
    "flash_confirm": "Install firmware {version} on the headphones?\n\nIt takes about {minutes} minutes. Keep the headphones on and close to the computer, do not turn them off and do not close the laptop lid. The headphones reboot at the end.",
    "flash_same": "\n\nThis version is already installed.",
    "flash_no_backup": "\n\nYou have not made a calibration backup in this session.",
    "cancel": "Cancel",
    "cancel_operation": "Cancel operation",
    "cancel_confirm": "Stop the update? The installed firmware stays as it is.",
    "stage_connect": "Connecting",
    "stage_erase": "Erasing the update area",
    "stage_program": "Writing firmware",
    "stage_verify": "Checking integrity",
    "stage_commit": "Applying update",
    "stage_reconnect": "Waiting for the headphones to reboot…",
    "stage_backup": "Reading calibration",
    "step": "Step {n}/{total}: {name}",
    "eta": "{speed:.1f} KB/s, about {left} left",
    "flash_done": "Done. The headphones now run firmware {version}.",
    "flash_done_no_status": "Firmware was committed, but the headphones did not reconnect yet ({error}). Turn them on and press “Find”.",
    "flash_failed": "Firmware update failed: {error}\n\nThe update was not applied, the headphones keep the installed firmware. Reconnect them and try again.",
    "cancelled": "Cancelled. Nothing was changed on the headphones.",
    "busy_close": "An operation is in progress. Wait until it finishes before closing the window.",
    "log": "Log",
    "save_log": "Save log",
    "save_log_title": "Save log",
    "error": "Error",
    "done": "Done",
    "warning": "Warning",
}

RU = {
    "choose_backup": "Выбрать бэкап",
    "backup_none": "Бэкап не выбран",
    "backup_open_error": "Не удалось открыть бэкап. {error}",
    "restore_tip": "Восстановление настроек WH-1000XM4 на прошивке 3.0.1",
    "verify_guidance": "Сверить выбранные настройки",
    "guidance_restore_start": "Восстановление выбранных настроек из {name}",
    "guidance_verify_start": "Чтение выбранных настроек для сверки с {name}",
    "guidance_reboot": "Сверить последние выбранные настройки с новым полным снимком NVDM?",
    "select_all_settings": "Выбрать все",
    "setting_unavailable": "нет в бэкапе или формат неизвестен",
    "restored": "записано и перечитано",
    "already_matches": "уже совпадает · запись пропущена",
    "unconfirmed": "результат не подтверждён",
    "not_attempted": "не обработано",
    "verified": "совпало по MDR и NVDM",
    "differs": "отличается от бэкапа",
    "settings_result": "Результаты по настройкам",
    "stage_settings_restore": "Восстановление настроек · обработано {done} из {total}",
    "cancel_settings": "Остановиться перед следующей настройкой? Уже применённые изменения сохранятся.",
    "beep_guidance": "Голосовые подсказки",
    "assignable_btn": "Кнопка CUSTOM · основная запись",
    "assignable_btn_remote": "Кнопка CUSTOM · дополнительная запись",
    "eq_manual": "Эквалайзер · ручной профиль",
    "eq_custom1": "Эквалайзер · Custom 1",
    "eq_custom2": "Эквалайзер · Custom 2",
    "eq_preset": "Эквалайзер · выбранный пресет",
    "nc_asm_step": "Ambient Sound · уровень",
    "nc_asm_mode": "Управление окружающим звуком · текущий режим",
    "dsee": "DSEE Extreme",
    "touch_panel_disabled": "Сенсорная панель · отключение",
    "auto_playback_stop": "Автопауза при снятии",
    "stc_sense_mode": "Speak-to-Chat · чувствительность",
    "stc_enable": "Speak-to-Chat · включение",
    "sound_quality": "Bluetooth · приоритет качества или стабильности",
    "multi_device": "Подключение к двум устройствам",
    "restore": "Восстановить выбранные настройки",
    "apply_guidance": "Записать в наушники",
    "guidance_failed": "Не удалось подтвердить результат. {error}",
    "app_title": f"XM4 Controls {__version__}",
    "view": "Вид",
    "language": "Язык",
    "theme": "Тема",
    "theme_system": "Системная",
    "theme_light": "Светлая",
    "theme_dark": "Тёмная",
    "log_filter": "Предупреждения и ошибки",
    "compare": "Сравнить с бэкапом",
    "compare_select": "Выберите исходный бэкап NVDM",
    "compare_result": "Сравнение NVDM",
    "compare_reference": "Исходный бэкап: {name}",
    "compare_summary": "Совпало: {unchanged}   Изменено: {changed}   Добавлено: {added}   Удалено: {removed}",
    "compare_changed": "Изменились в наушниках",
    "compare_added": "Появились в наушниках",
    "compare_removed": "Отсутствуют в наушниках",
    "compare_equal": "Все активные записи совпадают.",
    "compare_failed": "Не удалось сравнить с бэкапом: {error}",
    "compare_cancel": "Остановить сравнение с бэкапом?",
    "headset": "Наушники",
    "refresh": "Найти",
    "searching": "Ищу подключённые наушники…",
    "no_devices": "Подключённые наушники не найдены. Включите WH-1000XM4, подключите их в системных настройках Bluetooth и нажмите «Найти».",
    "not_xm4": "Выбранное устройство не похоже на WH-1000XM4.",
    "firmware": "Прошивка",
    "battery": "Батарея",
    "battery_threshold": "Мин. заряд",
    "copy_log": "Копировать журнал",
    "charging": "заряжается",
    "unknown": "—",
    "status_failed": "Не удалось прочитать состояние наушников: {error}",
    "update": "Обновление прошивки",
    "backup": "Резервная копия калибровки (NVDM)…",
    "backup_tip": "Сохраняет 512 КБ калибровочных данных этих наушников. В файле есть ключи сопряжения, никому его не отправляйте.",
    "backup_save_title": "Сохранить резервную копию NVDM",
    "backup_done": "Резервная копия сохранена: {path}",
    "backup_bad_magic": "Копия сохранена, но её заголовок не NVDM. Не полагайтесь на неё.",
    "backup_failed": "Не удалось сделать резервную копию: {error}",
    "choose_fw": "Выбрать файл",
    "choose_fw_title": "Выберите файл прошивки WH-1000XM4",
    "fw_filter": "Прошивка (*.bin);;Все файлы (*)",
    "where_fw": "Где взять прошивку?",
    "where_fw_url": "https://github.com/SharpRoma/xm4-gui#образы-прошивки",
    "fw_none": "Файл не выбран",
    "fw_none_status": "Файл прошивки не выбран",
    "fw_known": "Официальная прошивка {model} {version}",
    "fw_read_failed": "Не удалось прочитать файл: {error}",
    "allow_unknown": "Разрешить неизвестные образы",
    "allow_unknown_confirm": "Прошивка файла, который не является известным официальным образом, может превратить наушники в кирпич. Всё равно включить?",
    "statuses": "Проверки",
    "operation_status": "Статус",
    "status_unknown": "Нет данных для проверки",
    "status_warning": "Предупреждение",
    "version_unavailable": "Сравнение версий недоступно",
    "file_unrecognized": "Образ не распознан как официальный",
    "backup_missing": "Рекомендуется сделать резервную копию калибровки",
    "status_yes": "Условие выполнено",
    "status_no": "Условие не выполнено",
    "check_connected": "Наушники подключены",
    "check_battery": "Заряд не меньше {min}%",
    "check_backup": "Сделана резервная копия калибровки (рекомендуется)",
    "check_version": "Выбранная версия отличается от установленной",
    "check_same_version": "Эта версия уже установлена",
    "check_file": "Выбран официальный файл прошивки",
    "flash": "Установить прошивку",
    "flash_confirm_title": "Установить прошивку?",
    "flash_confirm": "Установить прошивку {version} на наушники?\n\nЭто займёт около {minutes} минут. Держите наушники включёнными и рядом с компьютером, не выключайте их и не закрывайте крышку ноутбука. В конце наушники перезагрузятся.",
    "flash_same": "\n\nЭта версия уже установлена.",
    "flash_no_backup": "\n\nВ этой сессии не сделана резервная копия калибровки.",
    "cancel": "Отмена",
    "cancel_operation": "Отмена операции",
    "cancel_confirm": "Остановить обновление? Установленная прошивка останется прежней.",
    "stage_connect": "Подключение",
    "stage_erase": "Очистка области обновления",
    "stage_program": "Запись прошивки",
    "stage_verify": "Проверка целостности",
    "stage_commit": "Применение обновления",
    "stage_reconnect": "Ждём перезагрузку наушников…",
    "stage_backup": "Чтение калибровки",
    "step": "Шаг {n}/{total}: {name}",
    "eta": "{speed:.1f} КБ/с, осталось около {left}",
    "flash_done": "Готово. На наушниках прошивка {version}.",
    "flash_done_no_status": "Прошивка применена, но наушники ещё не переподключились ({error}). Включите их и нажмите «Найти».",
    "flash_failed": "Не удалось обновить прошивку: {error}\n\nОбновление не применено, на наушниках осталась прежняя прошивка. Переподключите их и попробуйте снова.",
    "cancelled": "Отменено. На наушниках ничего не изменилось.",
    "busy_close": "Идёт операция. Дождитесь её окончания, прежде чем закрывать окно.",
    "log": "Журнал",
    "save_log": "Сохранить журнал",
    "save_log_title": "Сохранить журнал",
    "error": "Ошибка",
    "done": "Готово",
    "warning": "Внимание",
}

assert EN.keys() == RU.keys()


_TABLE = RU
_qt_translator = None


def _system_ui_languages() -> list[str]:
    if sys.platform == "darwin":
        # Qt can report the process locale ("C") even when macOS has a UI language.
        preferences = Path.home() / "Library/Preferences/.GlobalPreferences.plist"
        languages = QSettings(str(preferences), QSettings.Format.NativeFormat).value("AppleLanguages")
        if isinstance(languages, list) and languages and isinstance(languages[0], str):
            return languages
    return QLocale.system().uiLanguages()


def set_language(preference: str | None) -> str:
    global _TABLE, _qt_translator
    code = preference or os.environ.get("XM4GUI_LANG")
    if not code:
        languages = _system_ui_languages()
        code = languages[0] if languages else "en"
    language = code.replace("_", "-").split("-", 1)[0].lower()
    code = "ru" if language == "ru" else "en"
    _TABLE = EN if code == "en" else RU

    app = QCoreApplication.instance()
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    if code == "ru":
        translator = QTranslator()
        directory = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load("qtbase_ru", directory):
            app.installTranslator(translator)
            _qt_translator = translator
    return code


def t(key: str, **kwargs: object) -> str:
    text = _TABLE[key]
    return text.format(**kwargs) if kwargs else text


def format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    minutes, sec = divmod(seconds, 60)
    if _TABLE is RU:
        return f"{minutes} мин {sec:02d} с" if minutes else f"{sec} с"
    return f"{minutes} min {sec:02d} s" if minutes else f"{sec} s"
