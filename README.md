# <img src="src/ascii_live/assets/icon.png" alt="ASCII Live" width="96" valign="middle"> ASCII Live

Кроссплатформенный конвертер изображений в ASCII-арт на Python, PySide6 и OpenCV.

![Основной интерфейс ASCII Live](docs/images/ascii-live-interface.jpg)

![Кадрирование и предпросмотр фильтров в ASCII Live](docs/images/ascii-live-crop.jpg)

## Возможности

- Классический, дизеринговый и структурный алгоритмы; Floyd–Steinberg и Bayer 8×8.
- Наборы ASCII, блоков и Брайля; пользовательские символы, системные шрифты и веб-пресеты.
- Настройка яркости, контраста, гаммы, резкости и автоконтраста.
- Билатеральное сглаживание, CLAHE и постеризация от 2 до 16 уровней.
- Живое предпросмотр, сетка семплирования, сравнение с исходником и кадрирование.
- Экспорт TXT и PNG, копирование в буфер обмена.

## Пример

| Исходное изображение | ASCII-арт, экспорт PNG |
| :---: | :---: |
| ![Исходное изображение](docs/images/example-source.png) | ![Экспортированный ASCII-арт](docs/images/example-ascii.png) |

## Запуск из исходников

Требуется Python 3.11 или новее (64-bit). В примерах используется Python 3.12; команды выполняются из корня репозитория.

### Windows — PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m ascii_live
```

### Linux и macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m ascii_live
```

### Тесты

- Windows: `.\.venv\Scripts\python.exe -m pytest`
- Linux и macOS: `.venv/bin/python -m pytest`

### Воспроизводимое окружение

Полный граф зависимостей зафиксирован в `uv.lock`. При установленном `uv` можно воспроизвести окружение разработки и сборки:

```bash
uv sync --frozen --extra dev
uv run python -m ascii_live
```

### Стиль и качество кода

Проект использует Ruff с длиной строки 100 символов. Линтер проверяет ошибки, импорты, современный синтаксис Python и типичные проблемные конструкции. Версии Ruff и pre-commit зафиксированы в dev-зависимостях.

После установки dev-зависимостей и активации виртуального окружения:

```bash
python -m pre_commit install       # один раз: автоформатирование при commit
python -m ruff check --fix .       # линтинг и безопасные исправления
python -m ruff format .            # форматирование всего Python-кода
python -m pre_commit run --all-files  # все проверки, как в Git-хуке
```

Ruff и pytest выполняются в CI для push и pull request на Ubuntu и Windows с Python 3.11 и 3.12. Форматтер не заменяет тесты: после автоматических исправлений нужно запускать `pytest`.

## Автономная сборка

Сборка выполняется на целевой ОС после установки зависимостей проекта через pip или `uv sync --frozen --extra dev`.

### Windows — `dist\ASCII-Live.exe`

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ascii_live.spec
```

### Linux — `dist/ASCII-Live`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_live.spec
chmod +x dist/ASCII-Live
./dist/ASCII-Live
```

### macOS — `dist/ASCII-Live.app`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_live.spec
open dist/ASCII-Live.app
```

Windows и Linux: один исполняемый файл в формате onefile. macOS: переносимый `.app`-бандл. Установленный Python на целевой системе не требуется.

Windows EXE и macOS-бандл содержат иконку. Для установки иконки и ярлыка в меню Linux:

```bash
install -Dm644 src/ascii_live/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-live.png
install -Dm644 packaging/ASCII-Live.desktop ~/.local/share/applications/ascii-live.desktop
```

## Ограничения

- Поддерживается только нативная сборка для текущей ОС и архитектуры.
- Onefile-сборки распаковывают содержимое во временный каталог при запуске.
- Linux-сборка зависит от glibc и системных графических библиотек; для совместимости рекомендуется старая поддерживаемая LTS-среда.
- Цифровая подпись, нотаризация macOS, установщики и автообновления не предусмотрены.

---

<p align="center">
  <img src=".github/kimi-footer.png" alt="Создано с помощью Kimi K3.1 Pro" width="223" height="20">
</p>
