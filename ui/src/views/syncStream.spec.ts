import { describe, expect, it } from "vitest";
import { LOST_SYNC_PROGRESS_MESSAGE, syncStreamFailure } from "./syncStream";

describe("syncStreamFailure", () => {
  it("reports a stream that ends without done or error", () => {
    expect(syncStreamFailure(false, false)).toBe(LOST_SYNC_PROGRESS_MESSAGE);
  });

  it.each([
    [true, false],
    [false, true],
    [true, true],
  ])("accepts a terminal event (done=%s, error=%s)", (sawDone, sawError) => {
    expect(syncStreamFailure(sawDone, sawError)).toBeNull();
  });
});
