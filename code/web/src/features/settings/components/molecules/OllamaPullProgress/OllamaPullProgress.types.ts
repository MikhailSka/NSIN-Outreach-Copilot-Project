/** The live byte-progress of an in-flight pull (a slice of `PullProgressView`). */
export interface PullProgressSnapshot {
  status: string;
  completed: number;
  total: number;
}

export interface OllamaPullProgressProps {
  /** The model tag being downloaded (named in the heading). */
  model: string;
  /**
   * The latest progress snapshot, or `null` before the first poll returns (the
   * bar then renders indeterminate while the download spins up).
   */
  progress: PullProgressSnapshot | null;
}
