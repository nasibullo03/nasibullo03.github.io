# Насибулло Халилов — Портфолио Junior C# (.NET) разработчика

Статический одностраничный сайт-портфолио и резюме для публикации на GitHub Pages (`https://nasibullo03.github.io/nasibullo03/`) без использования сборщиков и внешних тяжёлых библиотек.

## Стек и особенности

- **Zero-build:** чистые `HTML5`, `CSS3` (CSS Variables, Grid/Flexbox, `clamp()`, Scroll-Driven Animations, `@starting-style`) и `Vanilla JS (ES6+)` без модульных CORS-ограничений при локальном открытии (`file://`).
- **Темы оформления:** тёмная (по умолчанию) и светлая темы с предотвращением мигания (FOUC) и сохранением выбора в `localStorage`.
- **Адаптация под устройства:** Sticky Header на десктопе/планшете и плавающий **Bottom Tab Bar** на мобильных экранах (`< 768px`).
- **Интерактивность:**
  - Переключаемая IDE-карточка в Hero (`Developer.cs`, `Skills.linq`, `Contacts.json`) с симуляцией `dotnet run`.
  - Связка «Навыки ↔ Проекты» с фильтрацией и `document.startViewTransition` (с fallback).
  - Модальный инспектор проектов на нативном `<dialog>` с реальными фрагментами кода и ленивой загрузкой GIF-демо.
  - Копирование контактов с `aria-live` уведомлением и скачивание резюме (`assets/resume.pdf`).

## Проекты в портфолио

1. [`Programing-Labs`](https://github.com/nasibullo03/Programing-Labs) — Сборник математических и графических задач (`C#`, `WPF`, `.NET Framework 4.7.2`, `ScottPlot`).
2. [`Matrix`](https://github.com/nasibullo03/Matrix) — Калькулятор «Квадратная матрица» (`C#`, `Windows Forms`, `SVG.NET`).
3. [`console-text-editor`](https://github.com/nasibullo03/console-text-editor) — Консольный текстовый редактор (`C#`, `.NET 5.0`, паттерн `Memento`, `XmlSerializer`, `P/Invoke`).
4. [`OOP-C-Sharp`](https://github.com/nasibullo03/OOP-C-Sharp) — Иерархия электронных документов на ООП (`C#`, `.NET 5.0`).

## Локальный запуск

- **Через HTTP-сервер:**
  ```sh
  python -m http.server 8080
  ```
  и откройте `http://localhost:8080`.
- **Напрямую:** откройте `index.html` в браузере.

## Автотесты

```sh
python tests/verify_portfolio.py --all
```
