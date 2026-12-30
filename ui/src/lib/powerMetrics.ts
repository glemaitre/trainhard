/** Coggan Functional Threshold Power. */
export const FTP_DEFINITION =
  "Functional Threshold Power (FTP) is the highest power you can sustain for about an hour. It anchors Coggan zones and TSS. CP-based estimates here take FTP as 96% of Critical Power.";

/** Pinot & Grappe Maximal Aerobic Power. */
export const MAP_DEFINITION =
  "Maximal Aerobic Power (MAP) is the highest power sustainable at VO₂max. It is estimated from Pinot & Grappe’s log-linear power–duration fit and anchors ESIE zones.";

/** First lactate threshold power. */
export const LT1_DEFINITION =
  "LT1 is the first lactate threshold: the highest power before lactate rises substantially above baseline. It separates moderate from heavy exercise.";

/** Second lactate threshold power. */
export const LT2_DEFINITION =
  "LT2 is the second lactate threshold: the highest power before lactate accumulation rises sharply. It separates heavy from severe exercise.";

/** First ventilatory threshold power. */
export const VT1_DEFINITION =
  "VT1 is the first ventilatory threshold, identified from breathing and gas-exchange responses. It separates moderate from heavy exercise.";

/** Second ventilatory threshold power. */
export const VT2_DEFINITION =
  "VT2 is the second ventilatory threshold, identified from breathing and gas-exchange responses. It separates heavy from severe exercise.";

/** Critical Power from the hyperbolic power–duration model. */
export const CP_DEFINITION =
  "Critical Power (CP) is the asymptote of the power–duration curve: theoretically sustainable for a long time. Work above CP draws down W′.";

/** Anaerobic work capacity above CP. */
export const W_PRIME_DEFINITION =
  "W′ (W-prime) is the finite anaerobic work capacity above Critical Power, in kilojoules. Hard efforts deplete it; easy riding below CP restores it.";

/** Morton 3-parameter time constant. */
export const K_DEFINITION =
  "k is Morton’s time constant in the 3-parameter CP model P = W′/(t − k) + CP. It is fitted in seconds and is unused in the 2-parameter model.";

/** Athlete body mass used for W/kg scaling. */
export const WEIGHT_DEFINITION =
  "Body weight is date-effective mass in kilograms used to express power in W/kg and effort levels in kJ/kg.";
