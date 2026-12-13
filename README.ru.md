# <img src="src/ascii_next/assets/icon.png" alt="" width="56" align="middle"> ASCII Next | Advanced ASCII Art Generator

**Превращайте изображения и видео в ASCII-арт.**

[![Проверки кода](https://github.com/drizzle-mizzle/ASCII-Next/actions/workflows/code-style.yml/badge.svg?branch=main)](https://github.com/drizzle-mizzle/ASCII-Next/actions/workflows/code-style.yml)

[English](README.md) | **Русский** <sup><img src=".github/flag-ru.svg" alt="" width="18" height="12" align="middle"></sup>

Кадрируйте изображение, настраивайте яркость и контраст, пробуйте разные наборы символов и сразу смотрите результат. Сохраните отдельный кадр или экспортируйте анимацию в GIF с повтором.

**[Скачать для Windows x64](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest/download/ASCII-Next.exe)** · [Все релизы](https://github.com/drizzle-mizzle/ASCII-Next/releases) · [Сборка из исходников](#сборка-из-исходников)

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

## Запуск из исходников

Приложение написано на Python. Интерфейс работает на PySide6, медиа обрабатывают Pillow и OpenCV. Установите [uv](https://docs.astral.sh/uv/getting-started/installation/) и выполните команды в корне репозитория.

```bash
uv sync --frozen --extra dev --python 3.12
uv run --no-sync python -m ascii_next
```

### Тесты

```bash
uv run --no-sync python -m pytest -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

CI запускает pytest на Ubuntu и Windows с Python 3.11 и 3.12. Ruff запускается на Ubuntu с Python 3.12.

## Сборка из исходников

В релизе доступен исполняемый файл для Windows x64 с контрольной суммой SHA-256. Чтобы собрать приложение для своей ОС и архитектуры, подготовьте окружение по инструкции выше и выполните команду.

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
```

| Платформа | Файл сборки | Запуск или проверка |
| --- | --- | --- |
| Windows | `dist/ASCII-Next.exe` | `uv run --no-sync python scripts/verify_windows_bundle.py` |
| Linux | `dist/ASCII-Next` | `./dist/ASCII-Next` |
| macOS | `dist/ASCII-Next.app` | `open dist/ASCII-Next.app` |

Готовые сборки запускаются без установки Python. Для Linux нужны совместимые версии glibc и системных графических библиотек.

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
