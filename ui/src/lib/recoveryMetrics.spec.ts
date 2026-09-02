import { describe, expect, it } from "vitest";
import { ansChargeBand, sleepScoreBand } from "./recoveryMetrics";

describe("recovery metric bands", () => {
  it("treats -2 to +2 as the usual ANS charge band", () => {
    expect(ansChargeBand(-3)).toBe("low");
    expect(ansChargeBand(-2)).toBe("mid");
    expect(ansChargeBand(2)).toBe("mid");
    expect(ansChargeBand(2.5)).toBe("high");
    expect(ansChargeBand(null)).toBe("low");
  });

  it("treats 70 to 85 as a typical sleep score", () => {
    expect(sleepScoreBand(69)).toBe("low");
    expect(sleepScoreBand(70)).toBe("mid");
    expect(sleepScoreBand(85)).toBe("mid");
    expect(sleepScoreBand(86)).toBe("high");
    expect(sleepScoreBand(null)).toBe("low");
  });
});
