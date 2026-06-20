# POLARIS Report — RISK_DAILY
**Run ID:** `2026-02-22_RISK_DAILY_4d4b58d4` | **Date:** 2026-02-22

> ⚠️ Status: **DRAFT** — Pending compliance review

---

## Executive Summary

Executive Summary: 
The RISK_DAILY run on 2026-02-22 has identified multiple anomalies in the PnL and RiskFactors series, with several **CRITICAL** severity events. The most important finding is a **CRITICAL** anomaly on 2025-03-27 in the PnL series, with a structural break detected and a 169.8% jump. This requires immediate investigation into potential regime changes, such as market events, data source changes, or model input errors. The forecast metrics for Volatility show a high Mean Absolute Percentage Error (MAPE) of 3370.25%, indicating potential issues with the forecasting model. 

**CRITICAL** anomalies were detected on the following dates: 2025-03-27, 2025-04-24, and 2025-12-25, all related to structural breaks in the PnL series. 

Required actions include reviewing source data, confirming no erroneous entries, and investigating regime changes for the **CRITICAL** anomalies. The high MAPE in the Volatility forecast metrics also warrants further review and potential model adjustments.

---

## Data Quality

**Data Quality**
The data quality score is 1.0000, indicating high-quality data. There are 0 issues identified, suggesting a clean dataset. The most critical issues section is empty, as no problems were found. With 1 table and 252 rows checked, the data hash is consistent, confirming data integrity. Overall, the data quality is excellent, with no anomalies or errors detected.

---

## Anomaly Analysis

## Anomaly Analysis
The following HIGH and CRITICAL anomalies were detected:

* **PnL**: 
  - **CRITICAL** on 2025-03-27: Observed value -22268.24, expected range [25539.69, 38309.54]. Investigate regime change.
  - **CRITICAL** on 2025-04-24: Observed value -78597.01, expected range [-40006.86, -60010.28]. Investigate regime change.
  - **CRITICAL** on 2025-12-25: Observed value 5156.75, expected range [-37077.43, -55616.14]. Investigate regime change.
  - **HIGH** on 2025-12-11: Observed value 72035.94, expected range [-118531.96, 1484.37]. Review source data.
  - **HIGH** on 2025-11-06: Observed value -55632.58, expected range [-66838.76, -100258.14]. Investigate regime change.
* **VaR_1d** and **RiskFactors**: No HIGH or CRITICAL anomalies requiring immediate attention.

## What Changed
Multiple structural breaks and outliers were detected in the PnL series, indicating potential regime changes or data errors.

## Why
The anomalies were detected by the zscore_rolling and ruptures_pelt detectors, suggesting that the observed values were significantly different from the expected ranges.

## Risk Assessment
The CRITICAL anomalies in the PnL series pose a significant risk to the bank's financial stability, as they may indicate underlying issues with the data or models used to calculate PnL.

## Required Actions
1. Investigate the regime changes detected on 2025-03-27, 2025-04-24, and 2025-12-25 to determine the cause and potential impact on the bank's financial stability.
2. Review the source data for the HIGH anomaly on 2025-12-11 to confirm that there are no erroneous entries.
3. Consider re-running the models with updated data or parameters to ensure that the anomalies are properly accounted for.

---

## Forecast

**Forecast**
Based on the provided forecast data, the key forecast values for Volatility are:
- p50 for 2026-02-23: 43.6179
- p50 for 2026-02-24 to 2026-02-27: 0.0
Model performance metrics indicate:
- MAE: 4.39
- Coverage at 90% confidence: 1.00 (100.00%)
Confidence in the forecast is moderate to high, given the low MAE and perfect coverage at the 90% confidence level. However, the extremely high MAPE of 3370.25% suggests potential issues with the model's performance on certain data points. **CRITICAL**: The high MAPE value may indicate significant forecasting errors and warrants further investigation.

---

## Required Actions

Based on the provided context, here are 2-5 concrete required actions ranked by urgency:

1. **HIGH** - Investigate CRITICAL anomalies in PnL series (2025-03-27, 2025-04-24, 2025-12-25) to determine the cause of structural breaks, potentially due to market events, data source changes, or model input errors - Owner: **Risk**
2. **MEDIUM** - Review source data for HIGH severity anomalies in PnL series (2025-12-11, 2025-11-06) to confirm no erroneous entries - Owner: **Risk**
3. **MEDIUM** - Examine multivariate outliers in RiskFactors series (2025-07-30, 2025-08-07, 2025-09-22, 2025-09-29, 2025-10-02, 2025-10-22, 2025-12-11, 2026-02-20) to identify potential issues - Owner: **Quant**
4. **LOW** - Verify data quality and forecasting performance for Volatility series, given high MAPE (3370.25) and low coverage - Owner: **IT**
5. **LOW** - Monitor forecasted Volatility values for the next 5 days (2026-02-23 to 2026-02-27) to ensure they remain within expected ranges - Owner: **Front Office**

---


*Generated at 2026-02-22T00:07:25.924204 UTC by POLARIS Multi-Agent System*
