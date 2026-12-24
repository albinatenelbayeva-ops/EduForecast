"""EduForecast — Telegram-бот для статистики и прогноза посещаемости."""

from __future__ import annotations

import csv
import io
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters


logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
)
log = logging.getLogger("eduforecast")

TOKEN = os.getenv("BOT_TOKEN", "")
DATA_FILE = Path(os.getenv("ATTENDANCE_FILE", "data/attendance.csv"))
FORECAST_FILE = Path(os.getenv("FORECAST_FILE", "forecasts/forecast.csv"))
ADMIN_IDS = {
    int(value)
    for value in os.getenv("ADMIN_IDS", "").replace(";", ",").replace(" ", ",").split(",")
    if value.strip().lstrip("-").isdigit()
}

MENU = [
    ["📊 Статистика", "📈 График"],
    ["🔮 Прогноз", "⚠️ Риски"],
    ["ℹ️ О модели ARIMA", "🏠 Главное меню"],
]
MENU_KB = ReplyKeyboardMarkup(MENU, resize_keyboard=True)
ADMIN_BUTTON = "⚙️ Админ-панель"


def menu_keyboard(user_id: int | None = None) -> ReplyKeyboardMarkup:
    rows = [*MENU]
    if user_id in ADMIN_IDS:
        rows.append([ADMIN_BUTTON])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def is_admin(user_id: int | None) -> bool:
    return user_id in ADMIN_IDS


@dataclass(frozen=True)
class AttendancePoint:
    week: str
    value: float


DEMO_DATA = [
    AttendancePoint("Неделя 1", 86),
    AttendancePoint("Неделя 2", 82),
    AttendancePoint("Неделя 3", 79),
    AttendancePoint("Неделя 4", 76),
    AttendancePoint("Неделя 5", 74),
]


def read_attendance() -> tuple[list[AttendancePoint], bool]:
    """Read week,attendance CSV. Returns demo data when the file is absent/invalid."""
    if not DATA_FILE.exists():
        return DEMO_DATA, True

    points: list[AttendancePoint] = []
    try:
        with DATA_FILE.open("r", encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                week = (row.get("week") or row.get("неделя") or "").strip()
                raw_value = (row.get("attendance") or row.get("посещаемость") or "").strip()
                if not week or not raw_value:
                    continue
                points.append(AttendancePoint(week, float(raw_value.replace(",", "."))))
    except (OSError, ValueError, csv.Error):
        log.exception("Не удалось прочитать %s", DATA_FILE)
        return DEMO_DATA, True

    return (points, False) if points else (DEMO_DATA, True)


def read_forecast() -> list[tuple[str, float]]:
    """Read pre-calculated forecast.csv created by RStudio or another model."""
    if not FORECAST_FILE.exists():
        return []
    result: list[tuple[str, float]] = []
    try:
        with FORECAST_FILE.open("r", encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                week = (row.get("week") or row.get("неделя") or "").strip()
                raw_value = (row.get("predicted") or row.get("прогноз") or "").strip()
                if week and raw_value:
                    result.append((week, float(raw_value.replace(",", "."))))
    except (OSError, ValueError, csv.Error):
        log.exception("Не удалось прочитать %s", FORECAST_FILE)
    return result


def clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def fallback_forecast(points: list[AttendancePoint]) -> list[tuple[str, float]]:
    """Small demo fallback; real forecasts come from forecasts/forecast.csv."""
    if not points:
        return []
    change = points[-1].value - points[-2].value if len(points) > 1 else 0
    return [(f"Прогноз {index}", round(clamp(points[-1].value + change * index), 1)) for index in range(1, 4)]


def forecast(points: list[AttendancePoint]) -> tuple[list[tuple[str, float]], bool]:
    values = read_forecast()
    return (values, False) if values else (fallback_forecast(points), True)


def fmt(value: float) -> str:
    return f"{value:.1f}%".replace(".0%", "%")


def statistics_text(points: list[AttendancePoint], demo: bool) -> str:
    values = [p.value for p in points]
    average = sum(values) / len(values)
    trend = values[-1] - values[0]
    source = "демонстрационные данные" if demo else DATA_FILE.name
    return (
        "📊 Статистика посещаемости\n\n"
        f"Источник: {source}\n"
        f"Наблюдений: {len(points)} занятий\n"
        f"Средняя посещаемость: {fmt(average)}\n"
        f"Последнее занятие: {fmt(values[-1])}\n"
        f"Изменение за период: {trend:+.1f} п.п."
    )


def risks_text(points: list[AttendancePoint]) -> str:
    last = points[-1].value
    previous = points[-2].value if len(points) > 1 else last
    change = last - previous
    if last < 60 or change <= -5:
        level = "🔴 Высокий"
        advice = "Нужно проверить причины пропусков и связаться с группой."
    elif last < 75 or change < 0:
        level = "🟡 Средний"
        advice = "Посещаемость снижается. Стоит наблюдать следующее занятие."
    else:
        level = "🟢 Низкий"
        advice = "Критичного снижения не видно."
    return f"⚠️ Риски\n\nУровень: {level}\nПоследнее значение: {fmt(last)}\nИзменение за занятие: {change:+.1f} п.п.\n\n{advice}"


def make_chart(points: list[AttendancePoint], predictions: list[tuple[str, float]]) -> bytes:
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(8, 4.5), dpi=150)
    values = [p.value for p in points]
    axis.plot(range(1, len(values) + 1), values, marker="o", linewidth=2, label="Факт")
    if predictions:
        axis.plot(
            range(len(values), len(values) + len(predictions) + 1),
            [values[-1], *[value for _, value in predictions]],
            marker="o",
            linestyle="--",
            label="Прогноз",
        )
    axis.set_ylim(0, 100)
    axis.set_ylabel("Посещаемость, %")
    axis.set_xlabel("Номер занятия")
    axis.grid(alpha=0.25)
    axis.legend()
    figure.tight_layout()
    output = io.BytesIO()
    figure.savefig(output, format="png")
    plt.close(figure)
    return output.getvalue()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_chat.send_message(
        "👋 Добро пожаловать в EduForecast!\n\n"
        "Я показываю статистику посещаемости и прогноз на следующие занятия.\n"
        "Выберите нужный раздел:",
        reply_markup=menu_keyboard(update.effective_user.id),
    )


async def show_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_chat.send_message(
        f"Ваш Telegram ID: {update.effective_user.id}\n\n"
        "Передайте это число владельцу бота, чтобы вас добавили в ADMIN_IDS."
    )


async def show_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.effective_chat.send_message("⛔ У вас нет доступа к админ-панели.")
        return
    await update.effective_chat.send_message(
        "⚙️ Админ-панель\n\n"
        f"Ваш ID: {update.effective_user.id}\n"
        f"Администраторов в списке: {len(ADMIN_IDS)}\n\n"
        "Сейчас доступны просмотр служебной информации и проверка данных. "
        "Редактирование CSV добавим следующим этапом.",
        reply_markup=menu_keyboard(update.effective_user.id),
    )


async def show_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    points, demo = read_attendance()
    await update.effective_chat.send_message(statistics_text(points, demo), reply_markup=menu_keyboard(update.effective_user.id))


async def show_chart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    points, _ = read_attendance()
    predictions, _ = forecast(points)
    try:
        await update.effective_chat.send_photo(
            photo=make_chart(points, predictions), caption="📈 Посещаемость: факт и прогноз", reply_markup=menu_keyboard(update.effective_user.id)
        )
    except ImportError:
        await update.effective_chat.send_message("График временно недоступен: не установлен matplotlib.", reply_markup=menu_keyboard(update.effective_user.id))


async def show_forecast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    points, _ = read_attendance()
    values, demo = forecast(points)
    title = "🔮 Прогноз посещаемости"
    if demo:
        title += "\n\nПока используется демонстрационный прогноз. Загрузите результат ARIMA в forecasts/forecast.csv."
    body = "\n".join(f"• {week}: {fmt(value)}" for week, value in values) or "Прогноз пока не загружен."
    if not demo:
        try:
            with FORECAST_FILE.open(encoding="utf-8-sig", newline="") as source:
                rows = list(csv.DictReader(source))
            if rows and rows[0].get("model"):
                title += f"\n{rows[0]['model']}"
            intervals = []
            for row in rows:
                if all(row.get(key) for key in ("week", "lower95", "upper95")):
                    intervals.append(
                        f"• {row['week']}: {fmt(float(row['lower95']))} – {fmt(float(row['upper95']))}"
                    )
            if intervals:
                body += "\n\n95% прогнозный интервал\n" + "\n".join(intervals)
        except (OSError, ValueError, csv.Error):
            log.exception("Не удалось прочитать интервалы прогноза")
    await update.effective_chat.send_message(f"{title}\n\n{body}", reply_markup=menu_keyboard(update.effective_user.id))


async def show_risks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    points, _ = read_attendance()
    await update.effective_chat.send_message(risks_text(points), reply_markup=menu_keyboard(update.effective_user.id))


async def show_about(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_chat.send_message(
        "ℹ️ О модели ARIMA\n\n"
        "ARIMA анализирует последовательность значений по времени. В этом проекте модель можно рассчитать в RStudio, "
        "сохранить прогноз в CSV, а бот покажет его пользователю.\n\n"
        "Кнопки бота управляют просмотром результатов и не требуют мини-приложения.",
        reply_markup=menu_keyboard(update.effective_user.id),
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    handlers = {
        "📊 Статистика": show_statistics,
        "📈 График": show_chart,
        "🔮 Прогноз": show_forecast,
        "⚠️ Риски": show_risks,
        "ℹ️ О модели ARIMA": show_about,
        "🏠 Главное меню": start,
    }
    if update.message.text == ADMIN_BUTTON:
        await show_admin(update, context)
        return
    handler = handlers.get(update.message.text)
    if handler:
        await handler(update, context)
    else:
        await update.effective_chat.send_message("Выберите раздел кнопкой ниже.", reply_markup=menu_keyboard(update.effective_user.id))


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Ошибка обработки обновления", exc_info=context.error)


def main() -> None:
    if not TOKEN:
        raise SystemExit("Не задана переменная BOT_TOKEN")
    application = Application.builder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("id", show_id))
    application.add_handler(CommandHandler("admin", show_admin))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_error_handler(on_error)
    application.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
