/** Coggan Intensity Factor: Normalized Power relative to FTP. */
export const IF_DEFINITION =
  "Intensity Factor (IF) is Normalized Power divided by FTP. 1.00 is an hour at threshold; endurance rides typically sit around 0.65–0.75.";

/** Coggan Training Stress Score: duration scaled by IF squared. */
export const TSS_DEFINITION =
  "Training Stress Score (TSS) estimates training load from duration and intensity: hours × IF² × 100. One hour at FTP is 100 TSS.";

/** Banister/Coggan Chronic Training Load. */
export const FITNESS_DEFINITION =
  "Fitness (CTL) is Chronic Training Load: an exponentially weighted average of daily TSS with a ~42-day time constant. It rises slowly with consistent training.";

/** Banister/Coggan Acute Training Load. */
export const FATIGUE_DEFINITION =
  "Fatigue (ATL) is Acute Training Load: an exponentially weighted average of daily TSS with a ~7-day time constant. It responds quickly to recent work.";

/** Banister/Coggan Training Stress Balance. */
export const FORM_DEFINITION =
  "Form (TSB) is Training Stress Balance: Fitness minus Fatigue. Positive form means freshness; negative form means accumulated fatigue.";
