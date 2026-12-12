# ASCII Live

Кроссплатформенный конвертер изображений в ASCII-арт на Python и Qt.

![ASCII Live — предпросмотр и кадрирование изображения](docs/images/ascii-live-window.png)

В разделе «Символы и шрифт» доступны пресеты ASCII, блоков и Брайля, а также моноширинный и распространённые веб-шрифты: Arial, Verdana, Tahoma, Trebuchet MS, Times New Roman, Georgia, Palatino, Courier New и Impact. Пресет «Steam — отзывы» использует стек `Arial → Helvetica → sans-serif`. Можно выбрать любой другой установленный шрифт, включая Motiva Sans; файлы этого коммерческого шрифта не входят в приложение. Для пропорциональных шрифтов сетка и выравнивание ASCII приблизительны.

## Быстрый запуск из исходников

Протестировано с Python 3.12 (64-bit). Если `.venv` уже существует, создавать его повторно не нужно. При смене версии Python удалите старый `.venv` и создайте новый, чтобы не смешивать несовместимые бинарные пакеты.

### Windows (PowerShell)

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

Запуск тестов: `.\.venv\Scripts\python.exe -m pytest` в Windows или `.venv/bin/python -m pytest` в Linux/macOS.

## Self-contained сборка

Сначала выполните установку из раздела выше. Команды запускаются из корня проекта на **целевой ОС** и используют готовый `ascii_live.spec`.

### Windows — один `.exe`

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ascii_live.spec
```

Результат: `dist\ASCII-Live.exe`. Его можно оставить на рабочем столе, перенести на другой Windows-ПК и удалить исходники. Установленный Python не нужен.

### Linux — один исполняемый файл

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_live.spec
chmod +x dist/ASCII-Live
./dist/ASCII-Live
```

Результат: `dist/ASCII-Live`. Это один self-contained файл, который можно переносить и запускать без установки Python.

### macOS — приложение `.app`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_live.spec
open dist/ASCII-Live.app
```

Результат: `dist/ASCII-Live.app`. Переносить нужно весь `.app`-бандл; для macOS он предпочтительнее onefile.

## Ограничения

- Кросс-компиляции нет: Windows-сборка создаётся в Windows, Linux — в Linux, macOS — в macOS. Архитектура сборки должна совпадать с целевой.
- Windows/Linux onefile при запуске распаковывает содержимое во временный каталог, поэтому стартует медленнее папочной сборки. Исходники после сборки не нужны.
- Linux-сборка зависит от glibc и системных графических библиотек. Для широкой совместимости собирайте на старой поддерживаемой LTS-версии дистрибутива.
- Цифровая подпись, нотаризация macOS, установщики и автообновления не настроены.

---

<p align="center">
  <img src=".github/kimi-footer.png" alt="Создано с помощью Kimi K3.1 Pro" width="223" height="20">
</p>
