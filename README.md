# EduForecast

Telegram-бот для просмотра посещаемости студентов и результатов прогноза.

## Что умеет первая версия

- показывает статистику по CSV;
- строит график фактических значений и прогноза;
- показывает прогноз из `forecasts/forecast.csv`;
- оценивает риск снижения посещаемости;
- объясняет простыми словами, что такое ARIMA;
- управляется обычными кнопками Telegram, без мини-приложения.

## Запуск локально

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:BOT_TOKEN = "НОВЫЙ_ТОКЕН_ИЗ_BOTFATHER"
python bot.py
```

## Формат данных

`data/attendance.csv` должен содержать колонки `week,attendance`, например:

```csv
week,attendance
Неделя 1,86
Неделя 2,82
```

Готовый результат ARIMA кладётся в `forecasts/forecast.csv` с колонками `week,predicted`.

## Fly.io

Перед деплоем создай приложение с уникальным именем, затем задай токен секретом:

```powershell
fly launch --no-deploy
fly secrets set BOT_TOKEN="НОВЫЙ_ТОКЕН_ИЗ_BOTFATHER"
fly deploy
```

Токен не хранится в репозитории и не должен отправляться в чат.
