# Рассчитать прогноз и сохранить его для Telegram-бота.
# Запускать в RStudio из корня проекта AttendAI.

install.packages("forecast") # выполнить один раз
library(forecast)

data <- read.csv("data/attendance.csv", stringsAsFactors = FALSE)
values <- as.numeric(data$attendance)
model <- auto.arima(ts(values, frequency = 1))
prediction <- forecast(model, h = 3)

result <- data.frame(
  week = paste("Прогноз", seq_along(prediction$mean)),
  predicted = round(as.numeric(prediction$mean), 1)
)
write.csv(result, "forecasts/forecast.csv", row.names = FALSE, fileEncoding = "UTF-8")
