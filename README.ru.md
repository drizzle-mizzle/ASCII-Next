# <img src="src/ascii_next/assets/icon.png" alt="ASCII Next" width="96" valign="middle"> ASCII Next – Advanced ASCII Art Generator

Кроссплатформенный редактор изображений и видео с живым ASCII‑превью и гибкой обработкой на Python, PySide6 и OpenCV.

<p align="center">
  <img src="docs/images/ascii-next-interface.jpg" alt="Основное окно ASCII Next" width="400">
  <img src="docs/images/ascii-next-crop.jpg" alt="Кадрирование и предпросмотр фильтров в ASCII Next" width="400">
</p>

## Возможности

- Классический, дизеринговый и контурный алгоритмы; дизеринг Floyd–Steinberg и Bayer 8×8.
- Наборы ASCII, блоков и Брайля; пользовательские символы, системные шрифты и пресеты шрифтов.
- Настройка яркости, контраста, гаммы, резкости и автоконтраста.
- Билатеральное сглаживание, CLAHE и постеризация от 2 до 16 уровней.
- Живой предпросмотр ASCII, сетка семплирования, сравнение с исходником, кадрирование и независимая ужимка по ширине и высоте.
- Живой предпросмотр GIF и популярных видеоформатов (MP4, MOV, MKV, AVI, WebM, M4V, MPG, MPEG, WMV), пауза и ограничения потребления ресурсов.
- Настройки FPS, скорости и границ видеофрагмента с точностью до 0,01 с; центрирование ASCII и ползунки масштаба с шагом 5 % в обоих превью.
- Русский и английский интерфейсы, выбор языка по системным настройкам и необязательное запоминание настроек.
- Экспорт в TXT и PNG, копирование результата в буфер обмена.

## Пример

| Исходное изображение | Экспорт PNG |
| :---: | :---: |
| ![Исходное изображение](docs/images/example-source.png) | ![ASCII-арт, экспортированный в PNG](docs/images/example-ascii.png) |

## Готовая сборка

[Скачать последнюю сборку для Windows x64](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest).

## Разработка

Требуется Python 3.11 или новее. В командах используется Python 3.12.

### Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
python -m ascii_next
```

### Linux и macOS

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m ascii_next
```

Для воспроизводимого окружения с зафиксированными зависимостями используйте `uv`:

```bash
uv sync --frozen --extra dev
uv run python -m ascii_next
```

### Тесты и проверки

```bash
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m pre_commit run --all-files
```

В CI Ruff и pytest запускаются на Ubuntu и Windows с Python 3.11 и 3.12.

## Сборка приложения

После установки зависимостей для разработки запустите PyInstaller:

### Windows — `dist\ASCII-Next.exe`

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ascii_next.spec
```

### Linux — `dist/ASCII-Next`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_next.spec
chmod +x dist/ASCII-Next
./dist/ASCII-Next
```

### macOS — `dist/ASCII-Next.app`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_next.spec
open dist/ASCII-Next.app
```

Для запуска сборок Python не требуется. Для Windows и Linux создаётся один исполняемый файл, для macOS — переносимый пакет `.app`.

### Ярлык в меню Linux

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

## Ограничения

- Поддерживается только сборка для текущих ОС и архитектуры.
- Однофайловые сборки распаковывают содержимое во временный каталог при запуске.
- Linux-сборки зависят от glibc и системных графических библиотек. Для более широкой совместимости собирайте приложение на более старом поддерживаемом LTS-дистрибутиве.
- Установщики, цифровая подпись, нотаризация macOS и автоматические обновления не предусмотрены.
