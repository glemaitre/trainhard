/** Coggan Functional Threshold Power. */
export const FTP_DEFINITION =
  "Functional Threshold Power (FTP) is the highest power you can sustain for about an hour. It anchors Coggan zones and TSS. CP-based estimates here take FTP as 96% of Critical Power.";

/** Pinot & Grappe Maximal Aerobic Power. */
export const MAP_DEFINITION =
  "Maximal Aerobic Power (MAP) is the highest power sustainable at VO₂max. It is estimated from Pinot & Grappe’s log-linear power–duration fit and anchors Grappe ESIE zones.";

/** Critical Power from the hyperbolic power–duration model. */
export const CP_DEFINITION =
  "Critical Power (CP) is the asymptote of the power–duration curve: theoretically sustainable for a long time. Work above CP draws down W′.";

/** Anaerobic work capacity above CP. */
export const W_PRIME_DEFINITION =
  "W′ (W-prime) is the finite anaerobic work capacity above Critical Power, in kilojoules. Hard efforts deplete it; easy riding below CP restores it.";

/** Morton 3-parameter time constant. */
export const K_DEFINITION =
  "k is Morton’s time constant in the 3-parameter CP model P = W′/(t − k) + CP. It is fitted in seconds and is unused in the 2-parameter model.";
