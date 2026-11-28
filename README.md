# PoE2 Trade Search — Web UI v2

Desktop application with HTML/CSS/JavaScript interface and Python bridge to the Path of Exile 2 Trade API.

## Run

1. Install Python 3.15.2 (64-bit) for the EXE build script.
2. Run `pip install -r requirements.txt`.
3. Optionally place the background image at `assets/background.jpg`.
4. Run `python main.py`.

## Included features

- Trade2 search with item name/base type, category, rarity, seller status, purchase mode, sort, item level, quality, gem level and price filters.
- Official dictionaries for leagues, item bases, categories and modifiers.
- AND / OR / NOT modifier groups with min/max values.
- Item-name suggestions from official item dictionaries and local recent-name history.
- Seller aggregation, minimum prices, token availability and Travel to Hideout.
- Preset saving, selection/application and deletion. POESESSID is deliberately excluded from preset files.
- Official PoE authorization with automatic POESESSID capture and storage in Windows Credential Manager.
- POESESSID paste via the Python clipboard bridge and optional save/restore through Windows Credential Manager.
- Optional post-travel automation, disabled by default; F10 emergency stop.
- Stash scan grid coordinates remain internal defaults (origin 1731,821; step 71x71); they are no longer exposed in the UI.
- Search results render item-name grammatical markup as a readable name instead of displaying raw directives.
- No fixed 0.35-second delay between successful Fetch batches; 429/Retry-After handling remains in place.

## Data locations

Presets: `%USERPROFILE%\\.poe2_trade_client\\presets.json`
POESESSID: Windows Credential Manager (`poe2_trade_client` / `POESESSID`)
Item-name history: WebView local storage.
Network diagnostics: `network_debug.txt` in the project directory. The log avoids printing cookie/token values.

## Notes

- The Search API result ID list is still limited by the official API response; the client fetches all IDs returned by Search API but does not invent pagination beyond what the API provides.
- Keep the game in focus before using the post-travel scanner. F10 stops automation without closing the app or disabling subsequent searches.


### v2.3
- Убрана кнопка ручного чтения буфера для POESESSID; поле оставлено обычным текстовым полем с поддержкой Ctrl+V.
- Исправлена инициализация JavaScript: ранее обработчики `applyPreset` и `deletePreset` привязывались к отсутствующим элементам, из-за чего выполнение скрипта прерывалось до загрузки списка пресетов.
- Добавлены видимые кнопки «Выбрать» и «Удалить», список пресетов загружается при старте.
- Отображение локализованных названий сокращено до первой грамматической формы с общим окончанием.

## Поиск и загрузка результатов (v2.4)
- Размер Fetch-пакета оставлен равным 10 ID — увеличение до 20 ранее приводило к HTTP 400.
- Подробные Fetch-запросы выполняются параллельно, максимум 3 одновременно. При HTTP 429 учитывается Retry-After и запрос повторяется.
- Результаты появляются в интерфейсе по мере завершения пакетов; порядок завершения пакетов не меняет исходный порядок отображения.
- Поле «Количество лотов» задаёт желаемое число ID (минимум 10, округление вверх до десятков). После первой страницы приложение пробует получить следующие страницы Search API через `start=N`, пока не достигнет указанного количества или сервер не перестанет возвращать новые ID.
- Если API не отдаёт следующие страницы, приложение явно сообщает, сколько ID реально удалось получить. `total` — общее число совпадений, но само по себе не означает, что все ID были переданы клиенту.


## Seller automation (v2.5)

- Replaced the "Автоматически" checkbox with a dedicated "Запустить автоматизацию" button.
- Automation processes sellers in the current sorted order and calls the existing official `/api/trade2/whisper` action directly; it does not click the seller table's Travel button.
- Sellers without `hideout_token` are skipped. A seller whose Travel request fails is also skipped and the loop continues.
- After each successful Travel request, the game is activated and the program waits up to 30 seconds for the saved `assets/trade_marker.png` image.
- Marker detection uses OpenCV template matching in a small configured screen region. It checks once per second and confirms a first match again after 0.3 seconds.
- After the marker is confirmed, the 12x12 stash grid is inspected. Each cell is hovered, copied with Ctrl+C, and checked for item name and buyout price. A matching item is immediately Ctrl+clicked.
- The counter is cumulative across sellers. At 60 successful Ctrl-click calls, the program stops scanning and presses F5 once.
- F6 requests a normal stop at the next safe checkpoint. F10 is the emergency stop and releases held modifier keys.
- The marker and grid coordinates are internal settings in `poe2_trade/config.py`. The defaults are based on the supplied 2048x1152 screenshot at Windows 150% scaling. Recalibrate `LOAD_MARKER_REGION` and `STASH_GRID_*` if the game resolution or UI layout differs.
- The game must already be running and its "Торговля" stash/tab header must be visible after the transition. This build activates an existing game window; it does not guess the location of a standalone game executable or open the stash UI by an undocumented hotkey.
- Install the new dependency with `pip install -r requirements.txt` (`opencv-python-headless` is used for the marker matcher).

## Диагностика автоматизации (v2.5.1)

После запуска автоматизации подробный журнал создаётся в `automation.log` рядом с `main.py`.
В нём записываются переходы к продавцам, результат поиска маркера, координаты сетки,
содержимое буфера обмена при проверке каждой ячейки, проверки цены и выполненные CTRL-клики.

Если маркер «Торговля» не найден за 30 секунд, полный скриншот текущего экрана сохраняется
в `automation_debug/marker_timeout_*.png`. Это позволяет понять, не совпала ли область поиска
с реальным расположением окна игры.

Окно приложения больше не использует режим `fullscreen=True` WebView. Вместо него Windows
создаёт безрамочное окно с размерами физического экрана, включая область панели задач.

## Live UI editing (v2.6)

Hot reload включён автоматически при запуске приложения. Редактируйте файлы в папке `web`:

- `style.css` — изменения применяются сразу к открытому окну без перезагрузки страницы; текущий поиск и состояние интерфейса сохраняются.
- `index.html` — WebView перезагружает страницу, Python-процесс и backend остаются запущенными.
- `app.js` — WebView перезагружает страницу, чтобы применить новый JavaScript; Python-процесс и автоматизация на стороне Python не перезапускаются.

Наблюдатель проверяет файлы примерно каждые 0,4 секунды и ждёт окончания записи файла перед применением изменений. Перезапускать приложение после обычного редактирования HTML/CSS/JS не нужно. Для CSS лучше использовать отдельные правки, поскольку именно они сохраняют текущее состояние интерфейса.

## Waystone / advanced filters

The expandable **Фильтры карт / Waystone и другие** section provides the official Trade2 map filter keys recorded from the supplied HAR: Tier, Packsize, Monster Effectiveness, IIQ, Monster Rarity, Revives, Drop Chance, Gold, Experience, and Ultimatum Trial Hint. It also exposes item requirement ranges (Level/Strength/Dexterity/Intelligence), Gem Level/Sockets, Area Level, Stack Size, Sanctum Gold, unidentified tier, and supported boolean flags. Map filters are sent only for map/Waystone searches. Advanced values are saved in presets.

## License (offline device-bound)

The client uses Ed25519-signed license blobs tied to the device fingerprint. The public verification key is included in the application; the private issuer key is kept outside the application and is not included in EXE builds.

- The user copies the displayed Device ID and sends it to the license owner.
- The license owner can run the small GUI with `.\.venv\Scripts\python.exe tools\license_issuer_gui.py`, enter the Device ID, generate and copy a 365-day key. The CLI `tools/issue_license.py DEVICE_ID --days 365` remains available (`--days 0` for no expiration).
- Both issuers use the private key stored separately at `~/poe_trade_license_issuer_private/issuer_private.pem`.
- Back up that private key securely. Replacing it requires updating the app's embedded public key; keys signed by the previous issuer key will then stop validating.
- The user pastes the issued key into the License panel.
- Search, Travel, and seller automation are disabled until a valid key is activated.

This is offline licensing, not a server-based activation/revocation system. Device binding and signature validation make casual copying or key fabrication harder, but offline licenses cannot be centrally revoked. Protect the issuer private key and never distribute it with the client.

## EXE build

On Windows, run `build_exe.bat`. It installs the Python requirements and builds a PyInstaller onedir package. Distribute the entire `dist\PoE2TradeSearch` folder, not just the EXE. The build excludes the issuer private key; WebView2 Runtime must be installed on the target Windows system.

## Диагностика зависаний/крашей (debug build)
- Приложение пишет `startup_debug.log` рядом с EXE. В лог добавляются этапы запуска окна, события окна, этапы загрузки лицензии/сессии/справочников/пресетов и JS-ошибки. POESESSID и значения формы не записываются.
- Запускайте `debug_start.bat`, чтобы включить режим WebView debug/DevTools (`POE2_WEBVIEW_DEBUG=1`).
- Для диагностики пришлите `startup_debug.log` после зависания/краша. Если приложение не успело создать лог, сообщите об этом.
- В этой диагностической версии окно стартует в обычном оконном режиме (не fullscreen), чтобы исключить проблемы перехода в полноэкранный режим при старте.
  
## выдача ключа
- .\.venv\Scripts\python.exe tools\issue_license.py ID_УСТРОЙСТВА --days 365
  
.\.venv\Scripts\python.exe tools\issue_license.py ID_УСТРОЙСТВА --days 0
