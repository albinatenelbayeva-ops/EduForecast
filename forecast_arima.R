# Run from the project root with Rscript forecast_arima.R
# Requires the forecast package. Install once with install.packages("forecast").
library(forecast)

data <- read.csv("data/attendance.csv", fileEncoding = "UTF-8", stringsAsFactors = FALSE)
values <- as.numeric(data$attendance)
stopifnot(length(values) >= 12, all(is.finite(values)), all(values >= 0 & values <= 100))
y <- ts(values, frequency = 2)

# The supplied analysis uses two differences. Compare the same eight orders.
orders <- rbind(c(0,2,0), c(1,2,0), c(0,2,1), c(1,2,1),
                c(2,2,0), c(0,2,2), c(2,2,1), c(1,2,2))
models <- lapply(seq_len(nrow(orders)), function(i) {
  tryCatch(Arima(y, order = orders[i, ], seasonal = c(0,0,0)),
           error = function(e) NULL)
})
scores <- vapply(models, function(m) if (is.null(m)) Inf else m$aic, numeric(1))
if (!any(is.finite(scores))) stop("No ARIMA model could be fitted")
best <- which.min(scores)
model <- models[[best]]
name <- sprintf("ARIMA(%d,%d,%d)", orders[,1], orders[,2], orders[,3])
comparison <- data.frame(model = name, AIC = ifelse(is.finite(scores), scores, NA))
dir.create("forecasts", showWarnings = FALSE)
write.csv(comparison, "forecasts/model_comparison.csv", row.names = FALSE, na = "")
prediction <- forecast(model, h = 5, level = c(80, 95))
result <- data.frame(
  week = paste("Занятие", nrow(data) + seq_along(prediction$mean)),
  predicted = as.numeric(prediction$mean),
  lower80 = as.numeric(prediction$lower[, "80%"]),
  upper80 = as.numeric(prediction$upper[, "80%"]),
  lower95 = as.numeric(prediction$lower[, "95%"]),
  upper95 = as.numeric(prediction$upper[, "95%"]),
  model = name[best]
)
write.csv(result, "forecasts/forecast.csv", row.names = FALSE, fileEncoding = "UTF-8")
cat("Selected:", name[best], "AIC:", scores[best], "\n")
print(accuracy(model))
print(Box.test(residuals(model), lag = min(10, length(values) %/% 2),
               type = "Ljung-Box", fitdf = sum(orders[best, c(1,3)])))
