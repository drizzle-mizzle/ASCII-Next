# <img src="src/ascii_next/assets/icon.png" alt="" width="56" align="middle"> ASCII Next | Advanced ASCII Art Generator

**Превращайте изображения и видео в ASCII-арт.**

[![Проверки кода](https://github.com/drizzle-mizzle/ASCII-Next/actions/workflows/code-style.yml/badge.svg?branch=main)](https://github.com/drizzle-mizzle/ASCII-Next/actions/workflows/code-style.yml)

[English](README.md) | **Русский** <sup><img src=".github/flag-ru.svg" alt="" width="18" height="12" align="middle"></sup>

Кадрируйте изображение, настраивайте яркость и контраст, пробуйте разные наборы символов и сразу смотрите результат. Сохраните отдельный кадр или экспортируйте анимацию в GIF с повтором.

**[Установить для Windows x64](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest/download/ASCII-Next-Setup-x64.exe)** · [Переносимый EXE](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest/download/ASCII-Next.exe) · [Все релизы](https://github.com/drizzle-mizzle/ASCII-Next/releases) · [Сборка из исходников](#сборка-из-исходников)

<p align="center">
  <img src="docs/images/ascii-next-live-preview.jpg" alt="Цветной пейзаж с луной и его ASCII-предпросмотр в ASCII Next" width="820">
</p>

<p align="center">
  <img src="docs/images/ascii-next-animation-preview.gif" alt="Анимация и её ASCII-предпросмотр одновременно воспроизводятся в ASCII Next" width="680">
</p>

## Возможности

- **Преобразование.** Классический режим, дизеринг и контуры. Наборы ASCII, блочных символов и Брайля, собственные символы и выбор шрифта.
- **Редактирование.** Кадрируйте изображение, меняйте масштаб по каждой оси, сравнивайте результат фильтров с исходником и сохраняйте настройки в пресеты. Доступны три темы оформления.
- **Воспроизведение.** Открывайте файлы или вставляйте изображения и анимацию из буфера обмена. Настраивайте скорость, частоту кадров и границы фрагмента для видео, GIF, анимированных WebP, APNG и AVIF при наличии декодера.
- **Экспорт.** Копируйте ASCII-текст или сохраняйте его в TXT. Выбирайте разрешение для кадров PNG и зацикленных GIF. Для GIF можно сохранить прозрачность.

## Примеры

| Исходная анимация | Экспорт в ASCII GIF |
| :---: | :---: |
| <img src="docs/images/femme-source.gif" alt="Исходная цветная анимация с Femme" width="350"> | <img src="docs/images/femme-ascii.gif" alt="Анимация с Femme, экспортированная из ASCII Next в GIF" width="350"> |

| Исходник | Пресет «Универсальный» |
| :---: | :---: |
| ![Исходное изображение](docs/images/example-source.png) | ![PNG, экспортированный из ASCII Next](docs/images/example-ascii.png) |

## Обновления в Windows

Установщик распаковывает библиотеки один раз, поэтому программа запускается быстрее. С версии 1.0 и более ранних версий нужно один раз обновиться вручную. Оставьте включённым пункт об обновлениях в установщике, чтобы программа скачивала новые версии в фоне и устанавливала их при выходе. Позднее это можно изменить в разделе **Настройки → Обновления**.

Во время работы программа раз в сутки проверяет наличие стабильной версии на [GitHub Releases](https://github.com/drizzle-mizzle/ASCII-Next/releases). Можно проверить обновления вручную или отменить запланированную установку. Перед запуском установщика программа сверяет его размер и SHA-256 с данными релиза на GitHub. Переносимый EXE запрашивает согласие на загрузку установщика и сохраняет исходный файл. При запуске из исходников проверка отключена.

## Запуск из исходников

Приложение написано на Python. Интерфейс работает на PySide6, медиа обрабатывают Pillow и OpenCV. Установите [uv](https://docs.astral.sh/uv/getting-started/installation/) и выполните команды в корне репозитория.

```bash
uv sync --frozen --extra dev --python 3.12
uv run --no-sync python -m ascii_next
```

### Ускорение подготовки тона и Floyd–Steinberg

По умолчанию доступна оптимизированная версия на Python. Чтобы использовать расширение PyO3, установите [Rust](https://rustup.rs/) версии 1.88 или новее с компоновщиком для вашей ОС. После `uv sync` выполните команды из корня проекта.

```bash
uv pip install --reinstall --no-deps ./native
uv run --no-sync python -m scripts.benchmark_tone --gif
uv run --no-sync python -m scripts.benchmark_floyd --gif
```

При следующем запуске приложение автоматически использует установленное расширение для предпросмотра и экспорта. Переменная окружения `ASCII_NEXT_DISABLE_NATIVE=1` возвращает версию на Python. Чтобы включить Rust в сборку PyInstaller, установите расширение перед сборкой. Если `uv sync` удалит расширение, установите его снова.

Каждый бенчмарк меняет только одну стадию и проверяет точное совпадение трёх реализаций. [Результаты подготовки тона](docs/prepare-tone-benchmarks.ru.md) · [Результаты Floyd–Steinberg](docs/rust-migration-benchmarks.ru.md)

### Тесты

```bash
uv run --no-sync python -m pytest -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

CI запускает pytest на Ubuntu и Windows с Python 3.11 и 3.12. Ruff запускается на Ubuntu с Python 3.12.

## Сборка из исходников

В релизе доступны установщик и переносимый EXE для Windows x64 с контрольными суммами SHA-256. Чтобы собрать приложение для своей ОС и архитектуры, подготовьте окружение по инструкции выше и выполните команду.

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
```

| Платформа | Файл сборки | Запуск или проверка |
| --- | --- | --- |
| Windows | `dist/ASCII-Next.exe` | `uv run --no-sync python scripts/verify_windows_bundle.py` |
| Linux | `dist/ASCII-Next` | `./dist/ASCII-Next` |
| macOS | `dist/ASCII-Next.app` | `open dist/ASCII-Next.app` |

Готовые сборки запускаются без установки Python. Для Linux нужны совместимые версии glibc и системных графических библиотек.

### Установщик для Windows x64

Для одного файла загрузки и быстрого запуска соберите установщик. Нужны 64-разрядный Python для Windows x64 и [Inno Setup 6](https://jrsoftware.org/inno-setup/downloads) версии 6.6 или новее. Для ускорения рендера установите расширение Rust перед сборкой.

```bash
uv run --no-sync python scripts/build_windows_installer.py
```

Скрипт собирает приложение в отдельной папке, проверяет его запуск и экспорт, затем создаёт `dist/ASCII-Next-Setup-x64.exe` и файл `.sha256`. Если компилятор установлен в нестандартный каталог, передайте `--iscc "путь к ISCC.exe"`.

Установщик распаковывает библиотеки один раз. По умолчанию программа устанавливается в `%LOCALAPPDATA%\Programs\ASCII Next` для текущего пользователя без запроса прав администратора. Запускайте её через меню «Пуск». Ярлык на рабочем столе можно включить при установке. Чтобы обновить приложение, закройте его и запустите новый установщик. Для удаления откройте «Установленные приложения» в параметрах Windows. Настройки и пресеты сохраняются.

### Быстрый запуск в Windows без установки

Чтобы при каждом запуске не тратить время на распаковку библиотек, соберите приложение в папку. Запускайте `dist/ASCII-Next/ASCII-Next.exe`. При переносе копируйте всю папку вместе с `_internal`.

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec -- --onedir
uv run --no-sync python scripts/verify_windows_bundle.py dist/ASCII-Next/ASCII-Next.exe
```

Для [сравнения времени запуска](docs/startup-benchmarks.ru.md) соберите оба варианта из текущих исходников и выполните команду.

```bash
uv run --no-sync python scripts/benchmark_startup.py dist/ASCII-Next.exe dist/ASCII-Next/ASCII-Next.exe
```

<details>
<summary>Добавить ASCII Next в меню приложений Linux</summary>

Поместите исполняемый файл в каталог из `PATH` графического сеанса и установите значок и ярлык.

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

</details>

## Ограничения форматов и предпросмотра

- Поддержка видео зависит от доступных кодеков OpenCV. Видео воспроизводится без звука и прозрачности. В роликах с переменной частотой кадров границы фрагмента могут быть неточными.
- По умолчанию предпросмотр следует частоте кадров источника и замедляется при высокой нагрузке. При ручном выборе FPS короткие кадры могут пропускаться, а длинные задержки сохраняются.

<details>
<summary>Ограничения размера файлов и кадров</summary>

| Входные данные | Ограничения |
| --- | --- |
| Статические изображения | 256 МиБ, 40 Мп, 16 384 пикселя по стороне |
| Видео и анимированные изображения | 33,2 Мп, 8 192 пикселя по стороне. В предпросмотре длинная сторона уменьшается до 1 280 пикселей. |
| WebP и AVIF | 256 МиБ. Pillow считывает сжатый файл целиком. |

</details>

---

<sup><img src=".github/codex-icon.png" alt="" width="14" height="14" align="middle"> &nbsp;Built with Codex</sup>
