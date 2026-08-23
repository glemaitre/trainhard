export type ActivityDescriptor =
  | {
      key: `planned-${number}`;
      kind: "planned";
      athleteId: string;
      plannedId: number;
      workoutId: number | null;
      day: string;
      title: string;
    }
  | {
      key: `workout-${number}`;
      kind: "workout";
      athleteId: string;
      workoutId: number;
      day: string;
      title: string;
    };
