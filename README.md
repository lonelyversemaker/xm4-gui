# XM4 Controls

Утилита для **Sony WH-1000XM4** на macOS, Windows и Linux. Устанавливает прошивку по Bluetooth, сохраняет бэкап NVDM, сравнивает активные записи и восстанавливает выбранные настройки наушников. Форк [XM4 Firmware Tool](https://github.com/lonelyversemaker/xm4-gui).

Форк доработан SharpRoma при участии OpenAI Codex.

**[English below](#english)**

**Скачать XM4 Controls 0.1.5** · [macOS (Intel / Apple Silicon)](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/XM4-Controls-0.1.5-macOS.zip) · [Windows x64](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/XM4-Controls-0.1.5-Windows-x64.zip) · [Linux x86_64](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/XM4-Controls-0.1.5-Linux-x86_64.tar.gz)

[Описание и загрузка прошивок на русском](firmware/3.0.1/README.md) · [Работа с NVDM](#работа-с-nvdm) · [Контрольные суммы пакетов](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/SHA256SUMS)

**Перед любой операцией отключите наушники от Sony | Sound Connect и разорвите Bluetooth-соединение с телефоном и другими устройствами. Оставьте WH-1000XM4 подключёнными только к компьютеру, на котором запущена утилита.** Это относится и к чтению бэкапа, и к проверкам, в том числе при включённом подключении к двум устройствам.

В **0.1.5** можно восстановить выбранные настройки из бэкапа и проверить их на наушниках. Прошивка, бэкап и восстановление проверены на физических WH-1000XM4 с **macOS**. **Windows и Linux — экспериментальные сборки. Работа с реальными WH-1000XM4 на этих платформах не проверялась.** Автоматическая проверка охватывает тесты приложения и запуск упакованной программы. Русские и английские скриншоты сняты на Mac с демонстрационными данными.

![Главное окно XM4 Controls 0.1.5 на русском в тёмной теме](docs/main-ru-dark-0.1.5.png)

### Образы прошивки

Все четыре образа предназначены для WH-1000XM4 и отображаются в наушниках как **3.0.1**. Выбирайте по поведению при включении без аудиокабеля. CUSTOM в таблице предполагает, что кнопке назначено управление окружающим звуком.

| Образ | После «Power on» без кабеля | Как включить шумоподавление (ANC) |
| --- | --- | --- |
| Оригинал Sony | Включено шумоподавление | Штатное переключение |
| Старт с выключенными режимами | ANC и Ambient Sound выключены | Доступно через CUSTOM и Sound Connect |
| Старт с Ambient Sound | Включён Ambient Sound, слышно окружение | Доступно через CUSTOM и Sound Connect |
| Без шумоподавления | ANC и Ambient Sound выключены | ANC недоступно. CUSTOM переключает «Выкл.» ↔ Ambient Sound. В Sound Connect кнопка шумоподавления не нажимается |

Проверки на реальных наушниках для этого форка проводились только на macOS. Владелец проверил все три модификации на своей паре WH-1000XM4 с Mac, включая обе новые версии — со стартом в Ambient Sound и без шумоподавления. [Скачать BIN, посмотреть подробные описания и сверить SHA-256](firmware/3.0.1/README.md)

### Установка прошивки

1. **macOS** — распакуйте ZIP, перенесите **XM4 Controls.app** в «Программы» и разрешите доступ к Bluetooth. У приложения локальная подпись, нотариальной проверки Apple оно не проходило. **Windows x64** — извлеките ZIP целиком и запустите `xm4gui\xm4gui.exe`. **Linux x86_64** — распакуйте архив командой `tar -xzf XM4-Controls-0.1.5-Linux-x86_64.tar.gz` и запустите `./xm4gui/xm4gui` из графического сеанса. Linux-сборка подготовлена на Ubuntu 24.04. Нужны работающий BlueZ, команда `bluetoothctl` и Bluetooth Classic с RFCOMM.
2. Подключите наушники только к этому компьютеру и нажмите **Найти**. Проверьте модель, версию и заряд. Порог **Мин. заряд** по умолчанию равен 50%. Перед установкой сохраните бэкап NVDM.
3. Выберите скачанный BIN прошивки или перетащите его в окно. Для экспериментального образа сверьте SHA-256 и включите **Разрешить неизвестные образы**. Нажмите **Установить прошивку** и подтвердите. Оставьте наушники включёнными рядом с компьютером и не переводите компьютер в сон до завершения операции.
4. **После перезагрузки при любой перепрошивке синий индикатор мигает. Это нормально.** Дождитесь окончания операции в утилите, затем проверьте подключение к компьютеру и версию через **Найти**. Цвет сам по себе не подтверждает окончание записи. В проверенном случае переустановка оригинальной 3.0.1 поверх той же версии заняла около 16 минут до переподключения. [Значения сигналов индикатора у Sony](https://helpguide.sony.net/mdr/wh1000xm4/v1/en/contents/TP0002752775.html)

### Работа с NVDM

NVDM хранит калибровку, настройки и данные сопряжения конкретных наушников. Перед прошивкой нажмите **Резервная копия калибровки (NVDM)…**. Утилита сохранит 512 КиБ в файл `.bin` и создаст рядом `.sha256`. Храните оба файла у себя — бэкап содержит ключи сопряжения. Загрузчик прошивки принимает образы из раздела выше. Бэкап выбирают в блоке **NVDM**.

| Что нужно сделать | Как это работает |
| --- | --- |
| Посмотреть всё, что изменилось | **Сравнить с бэкапом** заново читает весь NVDM и перечисляет изменённые, добавленные и удалённые активные записи. Даже обычное переподключение может изменить записи Bluetooth. Сначала нажмите **Выбрать бэкап** и проверьте имя файла рядом с кнопкой. |
| Вернуть конкретные настройки (прошивка 3.0.1) | Выберите исходный бэкап этих наушников → **Восстановить выбранные настройки**. Отметьте нужные пункты или нажмите **Выбрать все**, затем **Записать в наушники**. Утилита пропускает совпадения, записывает отличия по одному и перечитывает значения. Запись целого раздела и восстановление заводской калибровки из дампа не поддерживаются. |
| Проверить результат (прошивка 3.0.1) | Нажмите **Сверить выбранные настройки** с тем же исходным бэкапом. Для каждого отмеченного пункта утилита проверяет и значение через интерфейс управления (MDR), и значение в свежем снимке NVDM. Чтобы проверить сохранение после выключения, перезапустите наушники, подключите только к этому компьютеру и повторите сверку. |

В список из **16 пунктов** входят голосовые подсказки, две записи назначения CUSTOM, ручной профиль эквалайзера, Custom 1, Custom 2, выбранный пресет, уровень Ambient Sound, текущий режим окружающего звука, DSEE Extreme, сенсорная панель, автопауза при снятии, чувствительность и включение Speak-to-Chat, приоритет качества или стабильности Bluetooth, подключение к двум устройствам. В тесте на WH-1000XM4 девять значений были записаны и перечитаны, семь уже совпадали. При последующей сверке все 16 совпали с исходным бэкапом по MDR и NVDM.

![Выбор настроек для записи из бэкапа в 0.1.5](docs/settings-ru-dark-0.1.5.png)

### Журнал и диагностика

При чтении NVDM утилита запрашивает по одной странице и сверяет адрес каждого ответа. После 4 секунд без данных она сообщает о паузе и продолжает ждать на том же соединении до 15 секунд с момента получения последних байтов. При тайм-ауте журнал показывает блок, страницу, адрес и число полученных байтов. На macOS он также показывает счётчики принятых и переданных байтов Bluetooth-моста.

Блок **Статус** показывает текущий шаг, скорость и оставшееся время. В блоке **Проверки** серый кружок означает, что данных пока нет, зелёный — проверка пройдена, жёлтый — предупреждение, красный — обязательное условие не выполнено. **Отмена операции** доступна на прерываемых этапах. Уже записанные настройки сохраняются.

В развёрнутом журнале фильтр **Предупреждения и ошибки** меняет только видимые строки. Копирование и сохранение включают полный журнал и полные Bluetooth-адреса устройств. Язык и тема доступны в меню **Вид**. При первом запуске 0.1.5 выбирает русский интерфейс для русскоязычной системы и английский для остальных, затем запоминает выбор пользователя.

![Развёрнутый журнал в тёмной теме с русскими подписями](docs/log-ru-dark-0.1.5.png)

## English

XM4 Controls installs firmware over Bluetooth, backs up and compares NVDM, and restores selected settings on **Sony WH-1000XM4** headphones. Packages are available for macOS, Windows and Linux.

This fork was developed further by SharpRoma with help from OpenAI Codex.

**Download XM4 Controls 0.1.5** · [macOS (Intel / Apple Silicon)](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/XM4-Controls-0.1.5-macOS.zip) · [Windows x64](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/XM4-Controls-0.1.5-Windows-x64.zip) · [Linux x86_64](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/XM4-Controls-0.1.5-Linux-x86_64.tar.gz)

[Firmware guide and downloads in English](firmware/3.0.1/README.en.md) · [Working with NVDM](#working-with-nvdm) · [Package checksums](https://github.com/SharpRoma/xm4-gui/releases/download/v0.1.5/SHA256SUMS)

**Before every operation, disconnect the headset from Sony | Sound Connect and disconnect the phone and all other devices over Bluetooth. Keep the headset connected only to the computer running XM4 Controls.** This includes backups and read-only checks, even when multipoint is enabled.

**0.1.5** can restore selected settings from a backup and verify them on the headset. Flashing, backup and restore were tested on physical WH-1000XM4 headphones with **macOS**. **The Windows and Linux builds are experimental and have not been tested with physical WH-1000XM4 headphones.** Automated checks cover the application tests and launching the packaged executable. The screenshots show macOS with sample data.

![XM4 Controls 0.1.5 main window in English in dark mode](docs/main-en-dark-0.1.5.png)

### Firmware images

All four images target the WH-1000XM4 and report version **3.0.1**. Choose by behaviour when powering on with the audio cable unplugged. The CUSTOM examples assume the button is assigned to Ambient Sound Control.

| Image | After “Power on” without a cable | Switching to noise cancelling (ANC) |
| --- | --- | --- |
| Sony stock | Noise cancelling is on | Standard controls |
| Start with both modes off | ANC and Ambient Sound are off | Available via CUSTOM and Sound Connect |
| Start with Ambient Sound | Ambient Sound is on | Available via CUSTOM and Sound Connect |
| No noise cancelling | ANC and Ambient Sound are off | ANC is unavailable. CUSTOM cycles between Off and Ambient Sound. The noise-cancelling button in Sound Connect cannot be pressed |

The owner tested all three modifications on one WH-1000XM4 using a Mac, including both new images, **Start with Ambient Sound** and **No noise cancelling**. [Download the BIN files, read the descriptions and check SHA-256](firmware/3.0.1/README.en.md)

### Installing firmware

1. **macOS** — unzip **XM4 Controls.app**, move it to Applications and grant Bluetooth access. The app is ad-hoc signed and has not been notarized by Apple. **Windows x64** — extract the entire ZIP and run `xm4gui\xm4gui.exe`. **Linux x86_64** — run `tar -xzf XM4-Controls-0.1.5-Linux-x86_64.tar.gz`, then launch `./xm4gui/xm4gui` from a graphical session. The Linux package is built on Ubuntu 24.04 and requires working BlueZ, `bluetoothctl` and Bluetooth Classic with RFCOMM.
2. Connect the headset only to this computer and click **Find**. Check the model, firmware and battery level. **Min. charge** defaults to 50%. Make an NVDM backup before flashing.
3. Select the firmware BIN or drop it onto the window. For a community image, verify its SHA-256 and enable **Allow unknown images**. Click **Install firmware** and confirm. Keep the headset powered on and near the computer, and keep the computer awake until the operation finishes.
4. **After any reflash, the headset flashes blue when it reboots. This is normal.** Wait for the utility to finish, reconnect to the computer and use **Find** to check the firmware version. The LED colour alone does not confirm completion. In the stock 3.0.1 reinstall test, it took about 16 minutes from the start of the operation to reconnection. [Sony’s indicator guide](https://helpguide.sony.net/mdr/wh1000xm4/v1/en/contents/TP0002752775.html)

### Working with NVDM

NVDM holds this headset’s calibration, settings and Bluetooth pairing data. Before flashing, click **Back up calibration (NVDM)…** to save a 512 KiB `.bin` and a matching `.sha256` file. Keep both private because the backup contains pairing keys. Select backups in the **NVDM** panel. The firmware installer takes a firmware image from the guide above.

| Task | What the app does |
| --- | --- |
| See everything that changed | **Compare with backup** reads the whole NVDM again and lists changed, added and removed active records. Bluetooth records can change during an ordinary reconnection. Click **Choose backup** first and check the filename beside the button. |
| Restore individual settings (firmware 3.0.1) | Choose this headset’s original backup, click **Restore selected settings**, tick individual items or **Select all**, then click **Write to headphones**. The app skips matching values, writes each difference and reads it back. Whole-partition writes and restoration of factory calibration from a dump are unsupported. |
| Verify the result (firmware 3.0.1) | Use **Check selected settings** with the same original backup. For each selected item the app checks both the value read through the control interface (MDR) and the value in a fresh NVDM snapshot. To check persistence after power-off, restart the headset, reconnect only to this computer and repeat the check. |

The **16 items** cover voice guidance, two CUSTOM button assignments, manual EQ, Custom 1, Custom 2, the selected EQ preset, Ambient Sound level, current ambient control mode, DSEE Extreme, the touch panel, pause when removed, Speak-to-Chat sensitivity and enablement, Bluetooth sound quality or stability priority, and multipoint. In the hardware test, nine values were written and read back and seven already matched. A subsequent check found that all 16 matched the original backup through both MDR and NVDM.

![Choosing settings to restore in 0.1.5](docs/settings-en-dark-0.1.5.png)

### Log and diagnostics

The reader requests one NVDM page at a time and checks each response address. After 4 seconds without data it logs a pause and waits on the same connection for up to 15 seconds from the last received bytes. On timeout the log shows the block, page, address and received byte count. On macOS it also shows the Bluetooth bridge’s received and forwarded byte counts.

The **Status** panel shows the current step, speed and time remaining. In **Checks**, grey means pending, green means passed, yellow flags a warning and red indicates an unmet requirement. **Cancel operation** is available during interruptible stages. Settings already written are kept.

Expand **Log** and select **Warnings and errors** to filter the display. Copy and save always include the full session and full Bluetooth device addresses. Language and theme are available under **View**. On first launch, 0.1.5 uses Russian on a Russian-language system and English elsewhere. The app remembers your choice.

![Expanded log with English controls in dark mode](docs/log-en-dark-0.1.5.png)

## Сборка из исходников / Build from source

Скрипты запускаются на целевой ОС. Для Windows используйте 64-битный Python 3.13, для универсальной сборки macOS — universal2 Python 3.13 с python.org и Xcode Command Line Tools. Linux-пакет релиза собран на Ubuntu 24.04 x86_64. Ниже приведены команды для тех же версий Python и Qt.

Build on the target operating system. Use x64 CPython 3.13 on Windows. The universal macOS build requires the python.org universal2 Python 3.13 and Xcode Command Line Tools. The Linux release targets Ubuntu 24.04 x86_64. Clone the repository and create a virtual environment.

```sh
git clone https://github.com/SharpRoma/xm4-gui.git
cd xm4-gui
git checkout v0.1.5
```

**macOS / Linux**

```sh
python3.13 -m venv .venv
. .venv/bin/activate
```

**Windows PowerShell**

```powershell
py -3.13-64 -m venv .venv
.venv\Scripts\Activate.ps1
```

**Dependencies and tests** (all platforms)

```sh
python -m pip install PySide6-Essentials==6.9.2 pyinstaller pillow pytest pytest-qt
python -m pip install --no-deps "xm4_optimizer @ git+https://github.com/lonelyversemaker/wh1000xm4-anc-optimizer@v0.1.1-macos"
python -m pip install --no-deps -e .
python -m pytest
```

| Platform | Build command | Output in `dist/` |
| --- | --- | --- |
| macOS | `./packaging/build_macos.sh` | `XM4 Controls.app` |
| Windows x64 (PowerShell) | `.\packaging\build_windows.ps1` | `XM4-Controls-0.1.5-Windows-x64.zip` |
| Linux x86_64 | `./packaging/build_linux.sh` | `XM4-Controls-0.1.5-Linux-x86_64.tar.gz` |

With `appimagetool` on PATH, the Linux script also creates a versioned AppImage alongside the tarball.

The Windows and Linux build workflow runs the tests, builds the archive and opens the extracted program to check its window title. The app uses the [macOS port](https://github.com/lonelyversemaker/wh1000xm4-anc-optimizer) of [wh1000xm4-anc-optimizer](https://github.com/randwardatake/wh1000xm4-anc-optimizer). See [NOTICE](NOTICE) and [LICENSE](LICENSE).
