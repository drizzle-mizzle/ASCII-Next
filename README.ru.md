# <img src="src/ascii_next/assets/icon.png" alt="ASCII Next" width="96" valign="middle"> ASCII Next — генератор ASCII-арта

ASCII Next превращает изображения, GIF и видео в ASCII-арт. Результат виден во время редактирования. Кадры можно сохранить в PNG или TXT, а анимацию — в зацикленный GIF.

[Скачать последнюю сборку для Windows x64](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest).

[English version](README.md)

<p align="center">
  <img src="docs/images/ascii-next-interface.jpg" alt="Лунная ночь и панель пресетов" width="270">
  <img src="docs/images/ascii-next-crop.jpg" alt="Лунный день и кадрирование" width="270">
  <img src="docs/images/ascii-next-monochrome.jpg" alt="Монохромная тема с ASCII-элементами" width="270">
</p>

## Возможности

- Классическое преобразование, контуры и дизеринг. Готовые и пользовательские наборы символов, шрифты и фильтры изображения.
- Предпросмотр ASCII, кадрирование, масштаб по осям и сравнение с исходником. Можно открыть файл или вставить изображение из буфера обмена.
- Воспроизведение GIF, анимированных WebP, APNG, AVIF при наличии декодера и видео. Настраиваются скорость, частота кадров и границы фрагмента.
- Пользовательские пресеты и три темы. Кнопка ↻ возвращает отдельный параметр к значению в выбранном пресете, а **Сбросить всё** восстанавливает настройки левой панели по умолчанию.
- Копирование ASCII, экспорт кадра в PNG или TXT и экспорт фрагмента в зацикленный GIF с прозрачностью по выбору.

## Пример

Пресет «Универсальный».

| Исходное изображение | Экспорт PNG |
| :---: | :---: |
| ![Исходное изображение](docs/images/example-source.png) | ![ASCII-арт, экспортированный в PNG](docs/images/example-ascii.png) |

## Разработка

Для интерфейса используется PySide6, для изображений и видео — Pillow и OpenCV.

Установите [uv](https://docs.astral.sh/uv/getting-started/installation/) и выполните команды в корне репозитория.

```bash
uv sync --frozen --extra dev --python 3.12
uv run --no-sync python -m ascii_next
```

### Тесты и проверки

```bash
uv run --no-sync python -m pytest -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

CI запускает pytest на Ubuntu и Windows с Python 3.11 и 3.12, а Ruff — на Ubuntu с Python 3.12.

## Сборка приложения

### Windows — `dist\ASCII-Next.exe`

```powershell
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
uv run --no-sync python scripts/verify_windows_bundle.py
Get-FileHash -Algorithm SHA256 dist/ASCII-Next.exe
```

### Linux — `dist/ASCII-Next`

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
chmod +x dist/ASCII-Next
./dist/ASCII-Next
```

### macOS — `dist/ASCII-Next.app`

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
open dist/ASCII-Next.app
```

Для запуска сборок Python не требуется. Для Windows и Linux создаётся один исполняемый файл, для macOS — переносимый пакет `.app`.

### Ярлык в меню Linux

Установите исполняемый файл в каталог, который входит в PATH графического сеанса.

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

## Ограничения

- Видеоконтейнеры MP4, MOV, MKV, AVI, WebM, M4V, MPG, MPEG и WMV открываются при наличии подходящего декодера OpenCV. Временная шкала видео рассчитана на постоянную частоту кадров. Возможны неточные границы у VFR-видео. Звук не воспроизводится. Декодер OpenCV отдаёт непрозрачные видеокадры.
- Видео и GIF декодируются без хранения истории кадров. Pillow считывает сжатые WebP и AVIF в память, поэтому для них действует лимит входного файла 256 МиБ. Ограничения декодированного кадра составляют 8 192 пикселя по стороне и около 33,2 Мп, рабочее превью уменьшает длинную сторону до 1 280 пикселей. Статические изображения ограничены 16 384 пикселями по стороне, 40 Мп и 256 МиБ.
- Живой предпросмотр показывает до 15 кадров/с и сообщает фактическую частоту. При высокой нагрузке воспроизведение замедляется. Лимит размера зависит от алгоритма, при его превышении приложение ставит воспроизведение на паузу и сохраняет качество статического превью. В анимированных изображениях длинные задержки сохраняются, а короткие кадры могут пропускаться, чтобы не превышать выбранную частоту.
- Сбой декодера может задержать завершение приложения.
- Поддерживается только сборка для текущих ОС и архитектуры.
- Однофайловые сборки распаковывают содержимое во временный каталог при запуске.
- Linux-сборки зависят от glibc и системных графических библиотек. Для более широкой совместимости собирайте приложение на более старом поддерживаемом LTS-дистрибутиве.
- Установщики, цифровая подпись, нотаризация macOS и автоматические обновления не предусмотрены.

---

<sup><img src=".github/codex-icon.png" alt="" width="14" height="14" valign="middle"> &nbsp;Built with Codex</sup>
