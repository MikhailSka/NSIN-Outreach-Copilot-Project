export interface AnalysisStatusWatcherProps {
  /**
   * The conversation ids currently shown as "analyzing" on this page. The watcher
   * polls each until it flips away, then refreshes the route. An empty list means
   * nothing is in flight and the watcher does no work.
   */
  ids: string[];
  /** Poll interval in ms. Defaults to 2000. */
  intervalMs?: number;
}
